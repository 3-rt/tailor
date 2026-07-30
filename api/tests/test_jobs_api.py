import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db import get_session, get_session_factory
from app.library.embedder import FakeEmbedder
from app.main import app
from app.models import Event, Job
from app.pipeline.state import ParsedJD, ResearchBrief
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


def test_pasted_job_runs_through_worker_and_replays_progress(client, session):
    """Exercise the same API, queue, worker, checkpoint, and SSE path the run page uses."""

    class FakeMessages:
        def parse(self, **kwargs):
            schema = kwargs["output_format"]
            parsed = (
                ParsedJD(
                    company="Acme Robotics",
                    role="Senior Backend Engineer",
                    requirements=["Python", "Postgres"],
                    questions=[],
                )
                if schema is ParsedJD
                else ResearchBrief(summary="Acme Robotics builds warehouse robots.")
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

    created = client.post(
        "/jobs",
        json={"source": "Senior Backend Engineer at Acme Robotics. Requires Python and Postgres."},
    )
    job_id = created.json()["id"]
    assert client.post(f"/jobs/{job_id}/run").status_code == 202

    assert process_one(session, client.fake_redis, SimpleNamespace(messages=FakeMessages()), FakeEmbedder()) is True

    checkpoint = client.get(f"/jobs/{job_id}").json()
    assert checkpoint["status"] == "researched"
    assert checkpoint["company"] == "Acme Robotics"
    assert checkpoint["state"]["brief"]["sources"] == ["https://www.anthropic.com/company"]

    with client.stream("GET", f"/jobs/{job_id}/events/stream") as response:
        body = "".join(response.iter_text())
    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [(item["type"], item["node"]) for item in payloads] == [
        ("run.started", None),
        ("node.started", "ingest"),
        ("node.finished", "ingest"),
        ("node.started", "research"),
        ("node.finished", "research"),
        ("run.finished", None),
    ]
    finished = [event for event in session.scalars(select(Event).order_by(Event.id)) if event.type == "node.finished"]
    assert all(event.duration_ms is not None for event in finished)
    assert finished[-1].web_searches == 1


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
