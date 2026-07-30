from sqlalchemy import select

from app.models import Event, Job
from app.pipeline import graph as graph_module
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.graph import run_pipeline
from app.pipeline.state import ParsedJD, ResearchBrief
from app.queue import RUNNABLE


def _usage(n=1):
    return Usage(input_tokens=n, output_tokens=n, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)


def _job(session, **kw) -> Job:
    job = Job(**{"status": "saved", "source_kind": "text", "source_value": "raw jd", **kw})
    session.add(job)
    session.flush()
    return job


def _patch_nodes(monkeypatch, ingest=None, research=None):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    brief = ResearchBrief(summary="Acme builds robots.")
    monkeypatch.setattr(
        "app.pipeline.graph.ingest_node",
        ingest or (lambda s, c: (s.model_copy(update={"parsed": parsed}), _usage())),
    )
    monkeypatch.setattr(
        "app.pipeline.graph.research_node",
        research or (lambda s, c: (s.model_copy(update={"brief": brief}), _usage(2))),
    )


def test_run_pipeline_walks_both_nodes_and_lands_researched(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert state.parsed.company == "Acme"
    assert state.brief.summary == "Acme builds robots."
    assert job.status == "researched"
    assert job.company == "Acme"
    assert job.state["brief"]["summary"] == "Acme builds robots."


def test_run_pipeline_executes_the_compiled_state_graph(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)
    original = graph_module.build_graph
    calls = []

    def tracked_build_graph(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(graph_module, "build_graph", tracked_build_graph)
    run_pipeline(session, job, NodeDeps(llm=object()))

    assert calls == [True]


def test_run_pipeline_emits_an_event_stream(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)
    run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [(e.type, e.node) for e in events] == [
        ("run.started", None),
        ("node.started", "ingest"),
        ("node.finished", "ingest"),
        ("node.started", "research"),
        ("node.finished", "research"),
        ("run.finished", None),
    ]

    finished = [e for e in events if e.type == "node.finished"]
    assert all(e.duration_ms is not None for e in finished), "latency per node must be recorded"
    assert finished[1].input_tokens == 2, "token usage must be attributed to the node that spent it"


def test_run_pipeline_checkpoints_after_every_node(session, monkeypatch):
    """A crash after ingest must leave the parsed JD on disk so the rerun resumes at research."""
    seen = {}

    def capture_then_fail(state, client):
        session.expire_all()
        seen["state_at_research"] = session.get(Job, state_uuid).state
        raise RuntimeError("worker died")

    _patch_nodes(monkeypatch, research=capture_then_fail)
    job = _job(session)
    state_uuid = job.id

    try:
        run_pipeline(session, job, NodeDeps(llm=object()))
    except RuntimeError:
        pass

    assert seen["state_at_research"]["parsed"]["company"] == "Acme", "ingest output must be committed before research runs"


def test_run_pipeline_records_run_failed_for_an_unexpected_exception(session, monkeypatch):
    """Nodes only turn LLMError into state, so the shared boundary must still emit a terminal frame."""

    def boom(state, client):
        raise RuntimeError("429 from the model")

    _patch_nodes(monkeypatch, research=boom)
    job = _job(session)

    try:
        run_pipeline(session, job, NodeDeps(llm=object()))
    except RuntimeError:
        pass

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    failed = [e for e in events if e.type == "run.failed"]
    assert len(failed) == 1, "the SSE stream tails until a terminal event, so one must always be recorded"
    assert failed[0].node == "research"
    assert "429 from the model" in failed[0].data["error"]


def test_run_pipeline_stops_and_marks_failed_when_a_node_reports_an_error(session, monkeypatch):
    _patch_nodes(
        monkeypatch,
        ingest=lambda s, c: (s.model_copy(update={"failed_node": "ingest", "error": "model unavailable"}), Usage.zero()),
    )
    job = _job(session)

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert state.failed_node == "ingest"
    assert job.status == "failed"

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    types = [e.type for e in events]
    assert "run.failed" in types
    assert "node.started" not in [e.type for e in events if e.node == "research"], "research must not run after ingest fails"


def test_run_pipeline_resumes_from_a_checkpoint(session, monkeypatch):
    """Re-running a job whose state already has a parsed JD skips ingest."""
    ran = []

    def ingest_should_not_run(s, c):
        ran.append("ingest")
        return s, Usage.zero()

    brief = ResearchBrief(summary="Acme builds robots.")
    _patch_nodes(
        monkeypatch,
        ingest=ingest_should_not_run,
        research=lambda s, c: (s.model_copy(update={"brief": brief}), _usage()),
    )

    job = _job(
        session,
        status="failed",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "placeholder",
            "source_kind": "text",
            "source_value": "raw jd",
            "parsed": {"company": "Acme", "role": "Engineer", "requirements": [], "questions": []},
            "brief": None,
            "failed_node": "research",
            "error": "search unavailable",
        },
    )

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()

    assert ran == [], "ingest must be skipped when the checkpoint already has a parsed JD"
    assert state.brief is not None
    assert job.status == "researched"


def test_run_pipeline_leaves_a_fully_checkpointed_rerun_claimable(session, monkeypatch):
    """`researched` is runnable, so POST /jobs/{id}/run can replay a finished job.

    Every node is then satisfied by the checkpoint and skipped, so the terminal checkpoint is the only
    thing that can move the row back out of the `running` claim() set on it.
    """
    ran = []

    def should_not_run(s, c):
        ran.append("node")
        return s, Usage.zero()

    _patch_nodes(monkeypatch, ingest=should_not_run, research=should_not_run)

    job = _job(
        session,
        status="running",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "placeholder",
            "source_kind": "text",
            "source_value": "raw jd",
            "parsed": {"company": "Acme", "role": "Engineer", "requirements": [], "questions": []},
            "brief": {"summary": "Acme builds robots."},
            "failed_node": None,
            "error": None,
        },
    )

    run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert ran == [], "both nodes are already satisfied by the checkpoint"
    assert job.status == "researched", "a rerun must not strand the job in `running`"
    assert job.status in RUNNABLE, "the job has to stay claimable for the next run"

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [e.type for e in events][-1] == "run.finished"
