import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db import get_session, get_session_factory
from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.main import app
from app.models import Draft, Event, Job, LibraryEntry, ResumeVersion
from app.pipeline.state import (
    BulletPlan,
    ParsedJD,
    PlannedBullet,
    PlannedProject,
    PlannedRole,
    ResearchBrief,
)
from app.queue import get_redis, process_one


class FakeRedis:
    def __init__(self):
        self.pushed = []
        self.lists = {}

    def lpush(self, key, value):
        self.pushed.append((key, value))
        self.lists.setdefault(key, []).insert(0, value)

    def blmove(self, source, destination, timeout=0, src="LEFT", dest="RIGHT"):
        items = self.lists.get(source) or []
        if not items:
            return None
        value = items.pop() if src == "RIGHT" else items.pop(0)
        target = self.lists.setdefault(destination, [])
        target.append(value) if dest == "RIGHT" else target.insert(0, value)
        return value

    def lrem(self, key, count, value):
        items = self.lists.get(key) or []
        if value not in items:
            return 0
        items.remove(value)
        return 1


@pytest.fixture()
def client(session, test_engine):
    fake_redis = FakeRedis()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_redis] = lambda: fake_redis
    # The SSE generator opens its own sessions; point them at the test database.
    app.dependency_overrides[get_session_factory] = lambda: sessionmaker(bind=test_engine)
    with TestClient(app) as c:
        c.fake_redis = fake_redis
        yield c
    app.dependency_overrides.clear()


def _fake_pdf(out_dir, name="resume"):
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}.pdf"
    target.write_bytes(b"%PDF-1.7 fake")
    return target


def test_create_job_from_pasted_text(client, session):
    resp = client.post("/jobs", json={"source": "Senior Engineer at Acme"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "saved"
    assert body["duplicate_of"] is None

    job = session.get(Job, __import__("uuid").UUID(body["id"]))
    assert job.source_kind == "text"


def test_create_job_from_a_url(client):
    resp = client.post("/jobs", json={"source": "https://boards.example/jobs/1"})
    assert resp.json()["source_kind"] == "url"


def test_create_job_flags_an_exact_duplicate_source(client):
    first = client.post("/jobs", json={"source": "https://boards.example/jobs/1"}).json()
    second = client.post("/jobs", json={"source": "https://boards.example/jobs/1"}).json()
    assert second["duplicate_of"] == first["id"]


def test_create_job_rejects_empty_source(client):
    assert client.post("/jobs", json={"source": "   "}).status_code == 422


def test_run_enqueues_the_job(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    resp = client.post(f"/jobs/{job_id}/run")

    assert resp.status_code == 202
    assert client.fake_redis.pushed == [("tailor:runs", job_id)]


def test_pasted_job_runs_through_worker_and_replays_progress(
    client,
    session,
    monkeypatch,
):
    """Exercise the same API, queue, worker, checkpoint, and SSE path the run page uses."""

    class FakeMessages:
        def parse(self, **kwargs):
            schema = kwargs["output_format"]
            if schema is ParsedJD:
                parsed = ParsedJD(
                    company="Acme Robotics",
                    role="Senior Backend Engineer",
                    requirements=["Python", "Postgres"],
                    questions=[],
                )
            elif schema is BulletPlan:
                parsed = BulletPlan(
                    rationale="Lattice is the closest match.",
                    roles=[
                        PlannedRole(
                            title="Engineer",
                            org="Acme",
                            location="Toronto, ON",
                            dates="2026",
                            bullets=[
                                    PlannedBullet(
                                        text="Shipped a relay server",
                                        entry_id=entry_ids[
                                            "master.md#experience-engineer"
                                        ],
                                    )
                            ],
                        )
                    ],
                    projects=[
                        PlannedProject(
                            name="Lattice",
                            stack="TypeScript",
                            dates="2026",
                            bullets=[
                                PlannedBullet(
                                    text="Shipped a router",
                                    entry_id=entry_ids[
                                        "master.md#projects-lattice"
                                    ],
                                )
                            ],
                        )
                    ],
                    skills=["Languages: Python"],
                )
            else:
                parsed = ResearchBrief(
                    summary="Acme Robotics builds warehouse robots."
                )
            return SimpleNamespace(
                stop_reason="end_turn",
                parsed_output=parsed,
                usage=SimpleNamespace(input_tokens=40, output_tokens=12),
            )

        def create(self, **kwargs):
            return SimpleNamespace(
                stop_reason="end_turn",
                usage=SimpleNamespace(
                    input_tokens=60,
                    output_tokens=20,
                    server_tool_use=SimpleNamespace(web_search_requests=1),
                ),
                content=[
                    SimpleNamespace(
                        type="web_search_tool_result",
                        content=[
                            SimpleNamespace(
                                type="web_search_result",
                                url="https://www.anthropic.com/company",
                            )
                        ],
                    ),
                    SimpleNamespace(
                        type="text",
                        text="Acme Robotics builds warehouse robots.",
                    ),
                ],
            )

    sync_chunks(
        session,
        FakeEmbedder(),
        [
                Chunk(
                    "Lattice",
                    "## Projects\n### Lattice - *TypeScript*\n*2026*\n"
                    "Built a router for agent workflows.",
                    "master.md#projects-lattice",
                ),
                Chunk(
                    "Engineer",
                    "## Experience\n### Engineer - Acme (Toronto, ON)\n*2026*\n"
                    "Shipped a relay server routing tasks across agents.",
                    "master.md#experience-engineer",
                ),
                Chunk(
                    "Skills",
                    "## Skills\n- **Languages:** Python, TypeScript\n",
                    "master.md#skills",
                ),
            ],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    entry_ids = {
        r.source_ref: str(r.id)
        for r in session.execute(select(LibraryEntry)).scalars().all()
    }
    monkeypatch.setattr(
        "app.pipeline.nodes.tailor.compile_pdf",
        lambda tex, out_dir, name="resume": _fake_pdf(out_dir, name),
    )

    created = client.post(
        "/jobs",
        json={"source": "Senior Backend Engineer at Acme Robotics. Requires Python and Postgres."},
    )
    job_id = created.json()["id"]
    assert client.post(f"/jobs/{job_id}/run").status_code == 202

    assert process_one(session, client.fake_redis, SimpleNamespace(messages=FakeMessages()), FakeEmbedder()) is True

    checkpoint = client.get(f"/jobs/{job_id}").json()
    assert checkpoint["status"] == "drafted"
    assert checkpoint["company"] == "Acme Robotics"
    assert checkpoint["state"]["brief"]["sources"] == ["https://www.anthropic.com/company"]
    assert checkpoint["state"]["answers"] == []

    with client.stream("GET", f"/jobs/{job_id}/events/stream") as response:
        body = "".join(response.iter_text())
    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [(item["type"], item["node"]) for item in payloads] == [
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
    finished = [event for event in session.scalars(select(Event).order_by(Event.id)) if event.type == "node.finished"]
    assert all(event.duration_ms is not None for event in finished)
    research_event = next(event for event in finished if event.node == "research")
    assert research_event.web_searches == 1


def test_run_404s_for_an_unknown_job(client):
    assert client.post("/jobs/11111111-1111-1111-1111-111111111111/run").status_code == 404


def test_get_job_returns_the_checkpointed_state(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    job = session.get(Job, __import__("uuid").UUID(job_id))
    job.state = {"parsed": {"company": "Acme"}}
    job.company = "Acme"
    session.commit()

    body = client.get(f"/jobs/{job_id}").json()
    assert body["company"] == "Acme"
    assert body["state"]["parsed"]["company"] == "Acme"


def test_list_jobs_is_newest_first(client):
    client.post("/jobs", json={"source": "first"})
    second = client.post("/jobs", json={"source": "second"}).json()["id"]
    assert client.get("/jobs").json()[0]["id"] == second


def test_events_endpoint_supports_a_cursor(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    pk = __import__("uuid").UUID(job_id)
    for name in ("run.started", "node.started", "node.finished"):
        session.add(Event(job_id=pk, type=name, data={}))
    session.commit()

    all_events = client.get(f"/jobs/{job_id}/events").json()
    assert [e["type"] for e in all_events] == ["run.started", "node.started", "node.finished"]

    after = client.get(f"/jobs/{job_id}/events", params={"after_id": all_events[0]["id"]}).json()
    assert [e["type"] for e in after] == ["node.started", "node.finished"]


def test_event_stream_replays_history_then_closes_on_a_terminal_event(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    pk = __import__("uuid").UUID(job_id)
    session.add(Event(job_id=pk, type="run.started", data={}))
    session.add(Event(job_id=pk, type="node.finished", node="ingest", data={}, duration_ms=10))
    session.add(Event(job_id=pk, type="run.finished", data={}))
    session.commit()

    with client.stream("GET", f"/jobs/{job_id}/events/stream") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        body = "".join(resp.iter_text())

    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [p["type"] for p in payloads] == ["run.started", "node.finished", "run.finished"]
    assert "id: " in body, "each frame needs an SSE id so a reconnect can resume"


def test_event_stream_resumes_from_last_event_id_header(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    pk = __import__("uuid").UUID(job_id)
    events = [Event(job_id=pk, type=name, data={}) for name in ("run.started", "node.finished", "run.finished")]
    session.add_all(events)
    session.commit()

    with client.stream(
        "GET",
        f"/jobs/{job_id}/events/stream",
        headers={"Last-Event-ID": str(events[0].id)},
    ) as resp:
        body = "".join(resp.iter_text())

    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [p["type"] for p in payloads] == ["node.finished", "run.finished"]


def test_event_stream_ends_with_an_explicit_timeout_frame(client, session, monkeypatch):
    """A silent close is indistinguishable from a dropped connection, so the deadline says so."""
    monkeypatch.setattr("app.routes.jobs.STREAM_TIMEOUT_SECONDS", 0)
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]

    with client.stream("GET", f"/jobs/{job_id}/events/stream") as resp:
        body = "".join(resp.iter_text())

    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [p["type"] for p in payloads] == ["stream.timeout"]


def test_artifacts_returns_the_resume_and_the_drafts(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={
                "rationale": "Lattice leads",
                "dropped": [
                    "numbers not in master.md#projects-lattice (7): ..."
                ],
            },
            tex="\\documentclass{article}",
            pdf_path=f"{job.id}/resume.pdf",
        )
    )
    session.add(
        Draft(
            job_id=job.id,
            question="Why us?",
            word_limit=150,
            answer="Because I build agent tooling.",
            citations=[
                {
                    "claim": "build agent tooling",
                    "entry_id": "e1",
                    "source_ref": "master.md#projects-lattice",
                }
            ],
            unsupported_claims=["I have used your product for years"],
        )
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/artifacts").json()

    assert body["resume"]["rationale"] == "Lattice leads"
    assert body["resume"]["pdf_available"] is True
    assert body["resume"]["dropped"]
    assert body["drafts"][0]["question"] == "Why us?"
    assert (
        body["drafts"][0]["citations"][0]["source_ref"]
        == "master.md#projects-lattice"
    )
    assert body["drafts"][0]["unsupported_claims"] == [
        "I have used your product for years"
    ]


def test_artifacts_is_empty_for_a_job_that_has_not_run(client, session):
    job = Job(status="saved", source_kind="text", source_value="jd")
    session.add(job)
    session.commit()

    body = client.get(f"/jobs/{job.id}/artifacts").json()
    assert body == {"resume": None, "drafts": []}


def test_resume_pdf_404s_when_the_compile_failed(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={},
            tex="x",
            compile_error="! Undefined control sequence.",
        )
    )
    session.commit()

    assert client.get(f"/jobs/{job.id}/resume.pdf").status_code == 404


def test_resume_pdf_serves_the_compiled_file(
    client,
    session,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        "app.routes.jobs.settings",
        type("S", (), {"artifacts_dir": str(tmp_path)})(),
    )
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    (tmp_path / str(job.id)).mkdir()
    (tmp_path / str(job.id) / "resume.pdf").write_bytes(b"%PDF-1.7 fake")
    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={},
            tex="x",
            pdf_path=f"{job.id}/resume.pdf",
        )
    )
    session.commit()

    resp = client.get(f"/jobs/{job.id}/resume.pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")


def test_resume_pdf_refuses_a_path_outside_the_artifacts_root(
    client,
    session,
    tmp_path,
    monkeypatch,
):
    """pdf_path is written by our own code, but a traversal guard is cheaper than trusting that."""
    monkeypatch.setattr(
        "app.routes.jobs.settings",
        type("S", (), {"artifacts_dir": str(tmp_path)})(),
    )
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={},
            tex="x",
            pdf_path="../../etc/passwd",
        )
    )
    session.commit()

    assert client.get(f"/jobs/{job.id}/resume.pdf").status_code == 404
