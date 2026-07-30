import time

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import Job
from app.pipeline.deps import NodeDeps
from app.pipeline.events import record_event, save_checkpoint
from app.pipeline.nodes.ingest import ingest_node
from app.pipeline.nodes.research import research_node
from app.pipeline.state import JobState

# Ordered because a resume walks this list and skips whatever the checkpoint already satisfies.
NODES = [
    ("ingest", lambda state: state.parsed is not None),
    ("research", lambda state: state.brief is not None),
]

STATUS_AFTER = {"ingest": "researching", "research": "researched"}


def _execute_node(
    name: str,
    state: JobState,
    session: Session,
    job: Job,
    deps: NodeDeps,
) -> JobState:
    already_done = dict(NODES)[name]
    if already_done(state):
        record_event(session, job.id, "node.skipped", node=name, data={"reason": "checkpoint"})
        session.commit()
        return state

    record_event(session, job.id, "node.started", node=name)
    session.commit()

    runner = {"ingest": ingest_node, "research": research_node}[name]
    started = time.monotonic()
    try:
        state, usage = runner(state, deps)
    except Exception as exc:
        record_event(
            session,
            job.id,
            "run.failed",
            node=name,
            data={"error": str(exc)},
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        session.commit()
        raise
    duration_ms = int((time.monotonic() - started) * 1000)

    if state.failed_node is not None:
        save_checkpoint(session, state, status="failed")
        record_event(
            session,
            job.id,
            "run.failed",
            node=name,
            data={"error": state.error},
            usage=usage,
            duration_ms=duration_ms,
        )
        session.commit()
        return state

    save_checkpoint(session, state, status=STATUS_AFTER[name])
    record_event(session, job.id, "node.finished", node=name, usage=usage, duration_ms=duration_ms)
    session.commit()
    return state


def build_graph(session: Session, job: Job, deps: NodeDeps):
    """Compile the Day 2 graph with its checkpoint and event boundaries."""
    graph = StateGraph(JobState)
    graph.add_node("ingest", lambda state: _execute_node("ingest", state, session, job, deps))
    graph.add_node("research", lambda state: _execute_node("research", state, session, job, deps))
    graph.add_edge(START, "ingest")
    graph.add_conditional_edges(
        "ingest",
        lambda state: END if state.failed_node is not None else "research",
        {END: END, "research": "research"},
    )
    graph.add_edge("research", END)
    return graph.compile()


def _load_state(job: Job) -> JobState:
    if job.state:
        # job_id in a stored checkpoint may be stale if the row was copied; the row id always wins.
        # The previous attempt's failure markers are cleared here rather than inside each node, so a
        # resume that succeeds cannot be mistaken for a repeat of the failure it is retrying.
        return JobState.model_validate({**job.state, "job_id": str(job.id), "failed_node": None, "error": None})
    return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)


def run_pipeline(session: Session, job: Job, deps: NodeDeps) -> JobState:
    """Execute the pipeline for one job, checkpointing and emitting an event after every node.

    Commits after each node so a crash leaves completed work on disk. Returns the final state; a node that
    reports a failure stops the run and leaves the job in `failed` for a later resume.
    """
    state = _load_state(job)
    record_event(session, job.id, "run.started", data={"source_kind": job.source_kind})
    session.commit()

    result = build_graph(session, job, deps).invoke(state)
    state = JobState.model_validate(result)
    if state.failed_node is not None:
        return state

    save_checkpoint(session, state, status=STATUS_AFTER[NODES[-1][0]])
    record_event(session, job.id, "run.finished")
    session.commit()
    return state
