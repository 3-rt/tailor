import uuid

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from sqlalchemy import select

from app import tracing
from app.models import Event, Job
from app.pipeline import graph as graph_module
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.graph import run_pipeline
from app.pipeline.state import (
    BulletPlan,
    ParsedJD,
    PlannedBullet,
    PlannedProject,
    ResearchBrief,
)


def _usage(n=1):
    return Usage(input_tokens=n, output_tokens=n, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)


def _job(session, **kw) -> Job:
    job = Job(**{"status": "saved", "source_kind": "text", "source_value": "raw jd", **kw})
    session.add(job)
    session.flush()
    return job


def _patch_nodes(monkeypatch, ingest=None, research=None, tailor=None, draft=None):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    brief = ResearchBrief(summary="Acme builds robots.")
    plan = BulletPlan(
        rationale="fit",
        projects=[
            PlannedProject(
                name="Lattice",
                stack="TypeScript",
                dates="2026",
                bullets=[
                    PlannedBullet(
                        text="Shipped a router",
                        entry_id="e1",
                    )
                ],
            )
        ],
    )
    monkeypatch.setitem(
        graph_module.RUNNERS,
        "ingest",
        ingest or (lambda s, c: (s.model_copy(update={"parsed": parsed}), _usage())),
    )
    monkeypatch.setitem(
        graph_module.RUNNERS,
        "research",
        research or (lambda s, c: (s.model_copy(update={"brief": brief}), _usage(2))),
    )
    monkeypatch.setitem(
        graph_module.RUNNERS,
        "tailor",
        tailor
        or (lambda s, c: (s.model_copy(update={"plan": plan}), _usage(3))),
    )
    monkeypatch.setitem(
        graph_module.RUNNERS,
        "draft",
        draft
        or (lambda s, c: (s.model_copy(update={"answers": []}), _usage(4))),
    )


def test_run_pipeline_walks_every_node_and_lands_drafted(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert state.parsed.company == "Acme"
    assert state.brief.summary == "Acme builds robots."
    assert state.plan is not None
    assert state.answers == []
    assert job.status == "drafted"
    assert job.run_status == "completed"
    assert job.current_stage is None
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
        ("node.started", "tailor"),
        ("node.finished", "tailor"),
        ("node.started", "draft"),
        ("node.finished", "draft"),
        ("run.finished", None),
    ]

    finished = [e for e in events if e.type == "node.finished"]
    assert all(e.duration_ms is not None for e in finished), "latency per node must be recorded"
    assert finished[1].input_tokens == 2, "token usage must be attributed to the node that spent it"


def test_run_pipeline_emits_a_run_span_with_one_child_per_node(
    session,
    monkeypatch,
):
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-lf-graph-{uuid.uuid4()}",
        secret_key="sk-lf-test",
        span_exporter=exporter,
        tracing_enabled=True,
    )
    tracing.reset_tracing()
    tracing.configure_tracing(client=client)
    try:
        _patch_nodes(monkeypatch)
        job = _job(session)

        run_pipeline(session, job, NodeDeps(llm=object()))
        tracing.flush_tracing()

        names = [span.name for span in exporter.get_finished_spans()]
        assert names == [
            "node.ingest",
            "node.research",
            "node.tailor",
            "node.draft",
            "pipeline.run",
        ]
    finally:
        client.shutdown()
        tracing.reset_tracing()


def test_an_unexpected_node_error_is_visible_in_the_trace(session, monkeypatch):
    def boom(state, dependencies):
        raise RuntimeError("model unavailable")

    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-lf-error-{uuid.uuid4()}",
        secret_key="sk-lf-test",
        span_exporter=exporter,
        tracing_enabled=True,
    )
    tracing.reset_tracing()
    tracing.configure_tracing(client=client)
    try:
        _patch_nodes(monkeypatch, research=boom)
        job = _job(session)

        with pytest.raises(RuntimeError, match="model unavailable"):
            run_pipeline(session, job, NodeDeps(llm=object()))
        tracing.flush_tracing()

        errors = {
            span.name: span.attributes.get("langfuse.observation.level")
            for span in exporter.get_finished_spans()
        }
        assert errors["node.research"] == "ERROR"
        assert errors["pipeline.run"] == "ERROR"
    finally:
        client.shutdown()
        tracing.reset_tracing()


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
    assert job.status == "saved", "a failed run must not move the application board"
    assert job.run_status == "failed"
    assert job.current_stage == "ingest"

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    types = [e.type for e in events]
    assert "run.failed" in types
    assert "node.started" not in [e.type for e in events if e.node == "research"], "research must not run after ingest fails"
    assert "node.started" not in [
        e.type for e in events if e.node == "tailor"
    ]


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
        status="saved",
        run_status="running",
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
    assert job.status == "drafted"


def test_run_pipeline_releases_a_fully_checkpointed_rerun(session, monkeypatch):
    """POST /jobs/{id}/run can replay a finished job, and every node is satisfied by the checkpoint.

    No stage checkpoint runs, so the terminal lifecycle update is the only thing that can move the
    row back out of the `running` claim() set on it. The board must not be rewound by a replay.
    """
    ran = []

    def should_not_run(s, c):
        ran.append("node")
        return s, Usage.zero()

    _patch_nodes(
        monkeypatch,
        ingest=should_not_run,
        research=should_not_run,
        tailor=should_not_run,
        draft=should_not_run,
    )

    job = _job(
        session,
        status="in_review",
        run_status="running",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "placeholder",
            "source_kind": "text",
            "source_value": "raw jd",
            "parsed": {"company": "Acme", "role": "Engineer", "requirements": [], "questions": []},
            "brief": {"summary": "Acme builds robots."},
            "plan": {
                "rationale": "fit",
                "roles": [],
                "projects": [],
                "skills": [],
                "dropped": [],
            },
            "answers": [],
            "failed_node": None,
            "error": None,
        },
    )

    run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert ran == [], "every node is already satisfied by the checkpoint"
    assert job.run_status == "completed", "a rerun must not strand the job in `running`"
    assert job.current_stage is None
    assert job.status == "in_review", "a replay must not rewind the application board"

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [e.type for e in events][-1] == "run.finished"


def test_a_tailor_failure_stops_the_run_before_drafting(session, monkeypatch):
    """Drafting without a resume is not a partial success, it is a run that has to be retried."""
    _patch_nodes(
        monkeypatch,
        tailor=lambda s, c: (
            s.model_copy(
                update={"failed_node": "tailor", "error": "library empty"}
            ),
            Usage.zero(),
        ),
    )
    job = _job(session)

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert state.failed_node == "tailor"
    assert job.status == "researched", "research finished, so the board keeps that milestone"
    assert job.run_status == "failed"
    assert job.current_stage == "tailor"
    events = session.scalars(
        select(Event).where(Event.job_id == job.id).order_by(Event.id)
    ).all()
    assert "node.started" not in [
        e.type for e in events if e.node == "draft"
    ]


def test_a_tailor_retry_does_not_skip_a_failed_plan(session, monkeypatch):
    """A rejected plan is diagnostics, not a completed tailor checkpoint."""
    attempts = []
    rejected = BulletPlan(rationale="rejected")

    def fail_after_validation(state, deps):
        attempts.append("failed")
        return state.model_copy(
            update={
                "plan": rejected,
                "failed_node": "tailor",
                "error": "all bullets were rejected",
            }
        ), Usage.zero()

    def successful_retry(state, deps):
        attempts.append("retried")
        return state.model_copy(
            update={"plan": rejected}
        ), Usage.zero()

    _patch_nodes(monkeypatch, tailor=fail_after_validation)
    job = _job(session)

    run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()

    _patch_nodes(monkeypatch, tailor=successful_retry)
    state = run_pipeline(session, job, NodeDeps(llm=object()))

    assert attempts == ["failed", "retried"]
    assert state.failed_node is None
