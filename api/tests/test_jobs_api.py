import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.models import Draft, Event, Job, LibraryEntry, ResumeVersion
from app.pipeline.state import (
    BulletPlan,
    ParsedJD,
    PlannedBullet,
    PlannedProject,
    PlannedRole,
    ResearchBrief,
)
from app.queue import process_one


def _fake_pdf(out_dir, name="resume"):
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}.pdf"
    target.write_bytes(b"%PDF-1.7 fake")
    return target


def _complete_job(session) -> Job:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": [],
                "questions": [],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {
                "rationale": "fit",
                "roles": [],
                "projects": [],
                "skills": [],
                "dropped": [],
            },
            "resume_pdf_path": "job/resume-v1.pdf",
            "resume_compile_error": None,
            "answers": [],
            "failed_node": None,
            "error": None,
        },
    )
    session.add(job)
    session.flush()
    return job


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


def test_create_job_selects_the_same_earliest_duplicate_when_timestamps_tie(
    client, session
):
    source = "https://boards.example/jobs/tied"
    timestamp = datetime(2026, 8, 1, tzinfo=UTC)
    earliest = Job(
        id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        status="saved",
        source_kind="url",
        source_value=source,
        created_at=timestamp,
    )
    later = Job(
        id=uuid.UUID("00000000-0000-4000-8000-000000000002"),
        status="saved",
        source_kind="url",
        source_value=source,
        created_at=timestamp,
    )
    session.add_all([later, earliest])
    session.commit()

    first = client.post("/jobs", json={"source": source}).json()
    second = client.post("/jobs", json={"source": source}).json()

    assert first["duplicate_of"] == str(earliest.id)
    assert second["duplicate_of"] == str(earliest.id)


def test_create_job_rejects_empty_source(client):
    assert client.post("/jobs", json={"source": "   "}).status_code == 422


def test_run_enqueues_the_job(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    resp = client.post(f"/jobs/{job_id}/run")

    assert resp.status_code == 202
    assert client.fake_redis.pushed == [
        ("tailor:runs", f'{{"id":"{job_id}","kind":"pipeline"}}')
    ]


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
    assert resp.headers["content-disposition"].startswith("inline;")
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


def test_list_jobs_includes_board_and_run_summary(client, session):
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="jd",
        state={
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "questions": [{"text": "Why us?"}, {"text": "Why you?"}],
            }
        },
    )
    session.add(job)
    session.commit()

    body = client.get("/jobs").json()[0]
    assert body["status"] == "researched"
    assert body["run_status"] == "running"
    assert body["current_stage"] == "tailor"
    assert body["question_count"] == 2
    assert body["updated_at"] is not None


def test_status_change_moves_the_board_card_and_records_an_event(
    client,
    session,
):
    job = Job(
        status="drafted",
        run_status="completed",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/status",
        json={"status": "in_review"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "in_review"
    event = session.scalars(
        select(Event)
        .where(Event.job_id == job.id)
        .order_by(Event.id.desc())
    ).first()
    assert event.type == "job.status_changed"
    assert event.data == {
        "from": "drafted",
        "to": "in_review",
        "actor": "human",
    }


def test_status_change_is_blocked_while_a_run_is_active(client, session):
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/status",
        json={"status": "ready"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "wait for the active run to finish before moving this job"
    )


def test_status_change_rejects_a_status_that_is_not_on_the_board(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.commit()

    assert client.patch(
        f"/jobs/{job.id}/status",
        json={"status": "running"},
    ).status_code == 422


def test_status_change_404s_for_an_unknown_job(client):
    assert client.patch(
        "/jobs/11111111-1111-1111-1111-111111111111/status",
        json={"status": "ready"},
    ).status_code == 404


def test_run_marks_the_job_queued_before_enqueueing(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]

    response = client.post(f"/jobs/{job_id}/run")

    assert response.status_code == 202
    job = session.get(Job, uuid.UUID(job_id))
    assert job.run_status == "queued"
    assert client.fake_redis.pushed == [
        ("tailor:runs", f'{{"id":"{job_id}","kind":"pipeline"}}')
    ]


def test_run_is_rejected_while_a_run_is_already_active(client, session):
    job = Job(
        status="saved",
        run_status="queued",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()

    response = client.post(f"/jobs/{job.id}/run")

    assert response.status_code == 409
    assert response.json()["detail"] == "job is already queued or running"
    assert client.fake_redis.pushed == []


def test_finished_job_requires_an_explicit_rerun_stage(client, session):
    job = Job(
        status="drafted",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state={"answers": []},
    )
    session.add(job)
    session.commit()

    response = client.post(f"/jobs/{job.id}/run")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "finished jobs require an explicit rerun stage"
    )


def test_rerun_draft_invalidates_answers_and_queues_the_suffix(
    client,
    session,
):
    job = _complete_job(session)

    response = client.post(
        f"/jobs/{job.id}/rerun",
        json={"stage": "draft"},
    )

    assert response.status_code == 202
    session.refresh(job)
    assert job.state["plan"] is not None
    assert job.state["answers"] is None
    assert job.status == "researched"
    assert job.run_status == "queued"
    assert response.json()["invalidated"] == ["draft"]


def test_rerun_research_reports_every_dependent_stage(client, session):
    job = _complete_job(session)

    response = client.post(
        f"/jobs/{job.id}/rerun",
        json={"stage": "research"},
    )

    assert response.json()["invalidated"] == ["research", "tailor", "draft"]
    session.refresh(job)
    assert job.state["brief"] is None
    assert job.status == "saved"
    event = session.scalars(
        select(Event)
        .where(Event.job_id == job.id)
        .order_by(Event.id.desc())
    ).first()
    assert event.type == "run.rerun_requested"
    assert event.node == "research"
    assert event.data["invalidated"] == ["research", "tailor", "draft"]


def test_rerun_rejects_a_stage_the_graph_does_not_have(client, session):
    job = _complete_job(session)
    session.commit()

    assert client.post(
        f"/jobs/{job.id}/rerun",
        json={"stage": "compile"},
    ).status_code == 422


def test_rerun_rejects_a_stage_whose_prerequisite_is_missing(client, session):
    job = Job(
        status="saved",
        run_status="idle",
        source_kind="text",
        source_value="jd",
        state={"job_id": "x", "source_kind": "text", "source_value": "jd"},
    )
    session.add(job)
    session.commit()

    response = client.post(f"/jobs/{job.id}/rerun", json={"stage": "tailor"})

    assert response.status_code == 409
    assert "brief" in response.json()["detail"]
    session.refresh(job)
    assert job.run_status == "idle", "a rejected rerun must not queue anything"


def test_rerun_is_rejected_while_a_run_is_active(client, session):
    job = _complete_job(session)
    job.run_status = "running"
    job.current_stage = "draft"
    session.commit()

    response = client.post(f"/jobs/{job.id}/rerun", json={"stage": "draft"})

    assert response.status_code == 409
    assert response.json()["detail"] == "job is already queued or running"
    session.refresh(job)
    assert job.state["answers"] == [], "a rejected rerun must not invalidate anything"


def test_rerun_404s_for_an_unknown_job(client):
    assert client.post(
        "/jobs/11111111-1111-1111-1111-111111111111/rerun",
        json={"stage": "draft"},
    ).status_code == 404
