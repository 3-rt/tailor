import time
from itertools import pairwise

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import Job
from app.pipeline.deps import NodeDeps
from app.pipeline.events import record_event, save_checkpoint
from app.pipeline.nodes.draft import draft_node
from app.pipeline.nodes.ingest import ingest_node
from app.pipeline.nodes.research import research_node
from app.pipeline.nodes.tailor import tailor_node
from app.pipeline.state import JobState
from app.tracing import trace_node, trace_run

# Ordered because a resume walks this list and skips whatever the checkpoint already satisfies.
NODES = [
    ("ingest", lambda state: state.parsed is not None),
    ("research", lambda state: state.brief is not None),
    ("tailor", lambda state: state.plan is not None),
    # An empty answers list is a finished draft stage on a posting with no questions, so this tests
    # for None rather than for truthiness.
    ("draft", lambda state: state.answers is not None),
]

RUNNERS = {
    "ingest": ingest_node,
    "research": research_node,
    "tailor": tailor_node,
    "draft": draft_node,
}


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

    job.current_stage = name
    session.flush()
    record_event(session, job.id, "node.started", node=name)
    session.commit()

    runner = RUNNERS[name]
    started = time.monotonic()
    with trace_node(name) as span:
        try:
            state, usage = runner(state, deps)
        except Exception as exc:
            span.finish(None, str(exc))
            job.run_status = "failed"
            job.current_stage = name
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
        span.finish(
            usage,
            state.error if state.failed_node is not None else None,
        )
    duration_ms = int((time.monotonic() - started) * 1000)

    if state.failed_node is not None:
        # The board keeps the last milestone the stored data actually supports; only the run
        # lifecycle records the failure, so a retry resumes without losing application progress.
        job.state = state.model_dump(mode="json")
        job.run_status = "failed"
        job.current_stage = name
        session.flush()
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

    save_checkpoint(session, state, completed_stage=name)
    record_event(session, job.id, "node.finished", node=name, usage=usage, duration_ms=duration_ms)
    session.commit()
    return state


def build_graph(session: Session, job: Job, deps: NodeDeps):
    """Compile the four-stage graph with its checkpoint and event boundaries.

    Every hop is conditional so a node that reports a failure ends the run instead of handing a
    half-built state to the next stage.
    """
    graph = StateGraph(JobState)
    names = [name for name, _ in NODES]
    for name in names:
        graph.add_node(
            name,
            lambda state, name=name: _execute_node(
                name,
                state,
                session,
                job,
                deps,
            ),
        )
    graph.add_edge(START, names[0])
    for current, following in pairwise(names):
        graph.add_conditional_edges(
            current,
            lambda state, following=following: (
                END if state.failed_node is not None else following
            ),
            {END: END, following: following},
        )
    graph.add_edge(names[-1], END)
    return graph.compile()


def _load_state(job: Job) -> JobState:
    if job.state:
        # job_id in a stored checkpoint may be stale if the row was copied; the row id always wins.
        # The previous attempt's failure markers are cleared here rather than inside each node, so a
        # resume that succeeds cannot be mistaken for a repeat of the failure it is retrying.
        state = JobState.model_validate(
            {
                **job.state,
                "job_id": str(job.id),
                "failed_node": None,
                "error": None,
            }
        )
        if job.state.get("failed_node") == "tailor":
            # A rejected plan explains the failed attempt, but it is not a completed tailor
            # checkpoint. Clear it with the dependent outputs so this retry cannot skip tailoring.
            return state.model_copy(
                update={
                    "plan": None,
                    "resume_pdf_path": None,
                    "resume_compile_error": None,
                    "answers": None,
                }
            )
        return state
    return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)


def run_pipeline(session: Session, job: Job, deps: NodeDeps) -> JobState:
    """Execute the pipeline for one job, checkpointing and emitting an event after every node.

    Commits after each node so a crash leaves completed work on disk. Returns the final state; a node that
    reports a failure stops the run and leaves the job in `failed` for a later resume.
    """
    state = _load_state(job)
    record_event(session, job.id, "run.started", data={"source_kind": job.source_kind})
    session.commit()

    with trace_run(str(job.id), job.source_kind) as run_span:
        try:
            result = build_graph(session, job, deps).invoke(state)
            state = JobState.model_validate(result)
        except Exception as exc:
            run_span.finish(None, str(exc))
            raise
        run_span.finish(
            None,
            state.error if state.failed_node is not None else None,
        )

    if state.failed_node is not None:
        return state

    job.run_status = "completed"
    job.current_stage = None
    record_event(session, job.id, "run.finished")
    session.commit()
    return state
