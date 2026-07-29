import time

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import Job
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


def build_graph() -> StateGraph:
    """The fixed four-stage graph from spec section 3. Day 2 wires the first two; tailor and draft attach on Day 3."""
    graph = StateGraph(JobState)
    graph.add_node("ingest", lambda state: state)
    graph.add_node("research", lambda state: state)
    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "research")
    graph.add_edge("research", END)
    return graph


def _load_state(job: Job) -> JobState:
    if job.state:
        # job_id in a stored checkpoint may be stale if the row was copied; the row id always wins.
        # The previous attempt's failure markers are cleared here rather than inside each node, so a
        # resume that succeeds cannot be mistaken for a repeat of the failure it is retrying.
        return JobState.model_validate({**job.state, "job_id": str(job.id), "failed_node": None, "error": None})
    return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)


def run_pipeline(session: Session, job: Job, llm_client) -> JobState:
    """Execute the pipeline for one job, checkpointing and emitting an event after every node.

    Commits after each node so a crash leaves completed work on disk. Returns the final state; a node that
    reports a failure stops the run and leaves the job in `failed` for a later resume.
    """
    state = _load_state(job)
    record_event(session, job.id, "run.started", data={"source_kind": job.source_kind})
    session.commit()

    runners = {"ingest": ingest_node, "research": research_node}

    for name, already_done in NODES:
        if already_done(state):
            record_event(session, job.id, "node.skipped", node=name, data={"reason": "checkpoint"})
            session.commit()
            continue

        record_event(session, job.id, "node.started", node=name)
        session.commit()

        started = time.monotonic()
        try:
            state, usage = runners[name](state, llm_client)
        except Exception as exc:
            # A node that keeps its contract turns failures into state, so reaching here means the node
            # itself broke. The SSE contract is that a run always ends on a terminal frame, so record one
            # before process_one rolls back and re-raises.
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
                session, job.id, "run.failed", node=name, data={"error": state.error}, usage=usage, duration_ms=duration_ms
            )
            session.commit()
            return state

        save_checkpoint(session, state, status=STATUS_AFTER[name])
        record_event(session, job.id, "node.finished", node=name, usage=usage, duration_ms=duration_ms)
        session.commit()

    # claim() moved the job to `running`, and a rerun whose nodes were all satisfied by the checkpoint
    # skips every save_checkpoint above. Writing the terminal status here is what keeps such a run from
    # stranding the job outside RUNNABLE forever.
    save_checkpoint(session, state, status=STATUS_AFTER[NODES[-1][0]])
    record_event(session, job.id, "run.finished")
    session.commit()
    return state
