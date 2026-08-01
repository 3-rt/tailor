import uuid
from threading import Event as ThreadEvent
from threading import Thread, current_thread

from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Draft, Edit, Event, Job, LibraryEntry, Memory, ResumeVersion
from app.routes import review


def _job_and_draft(session) -> tuple[Job, Draft]:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.flush()
    return job, draft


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


def _entry(session, ref: str, verified: bool = True) -> LibraryEntry:
    entry = LibraryEntry(
        source="master_md",
        source_ref=ref,
        title="Lattice",
        content="Built an agent router.",
        verified=verified,
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.flush()
    return entry


def test_review_returns_only_the_latest_generated_versions(client, session):
    entry = _entry(session, "master.md#projects-lattice")
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": ["Python"],
                "questions": [{"text": "Why us?"}],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {},
            "answers": [],
        },
    )
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(
                job_id=job.id,
                version=1,
                plan={"rationale": "old", "projects": []},
                tex="old",
            ),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={
                    "rationale": "current",
                    "roles": [],
                    "projects": [
                        {
                            "name": "Lattice",
                            "stack": "TypeScript",
                            "dates": "2026",
                            "bullets": [
                                {
                                    "text": "Built an agent router.",
                                    "entry_id": str(entry.id),
                                }
                            ],
                        }
                    ],
                    "skills": [],
                    "dropped": [],
                },
                tex="current",
                pdf_path=f"{job.id}/resume-v2.pdf",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=1,
                answer="Old answer.",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=2,
                answer="Current answer.",
                citations=[
                    {
                        "claim": "Built an agent router.",
                        "entry_id": str(entry.id),
                        "source_ref": entry.source_ref,
                    }
                ],
            ),
        ]
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/review").json()

    assert body["job"]["run_status"] == "completed"
    assert body["brief"]["summary"] == "Acme builds robots."
    assert body["resume"]["version"] == 2
    assert body["resume"]["plan"]["rationale"] == "current"
    assert body["resume"]["sources"][str(entry.id)] == {
        "source_ref": entry.source_ref,
        "title": "Lattice",
        "verified": True,
    }
    assert [(row["version"], row["original_answer"]) for row in body["drafts"]] == [
        (2, "Current answer.")
    ]


def test_review_reports_the_memories_each_artifact_was_generated_under(client, session):
    from app.library.embedder import FakeEmbedder
    from app.models import Draft, Job, Memory

    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Lead with the takeaway.",
        embedding=FakeEmbedder().embed(["Lead with the takeaway."])[0],
        active=False,
    )
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add_all([memory, job])
    session.flush()
    session.add(
        Draft(
            job_id=job.id,
            question="Why us?",
            answer="Because.",
            applied_memory_ids=[str(memory.id), "not-a-uuid"],
        )
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/review").json()

    applied = body["drafts"][0]["applied_memories"]
    assert [m["content"] for m in applied] == ["Lead with the takeaway."]
    # Deactivated memories still resolve: attribution is history, not current policy.
    assert applied[0]["active"] is False


def test_review_uses_the_latest_edit_as_current_answer(client, session):
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        version=1,
        answer="Original.",
    )
    session.add(draft)
    session.flush()
    first = Edit(
        draft_id=draft.id,
        before_text="Original.",
        after_text="First edit.",
        edit_distance=10,
        memory_status="skipped",
    )
    second = Edit(
        draft_id=draft.id,
        before_text="First edit.",
        after_text="Current edit.",
        edit_distance=7,
        memory_status="pending",
    )
    session.add_all([first, second])
    session.commit()

    row = client.get(f"/jobs/{job.id}/review").json()["drafts"][0]

    assert row["original_answer"] == "Original."
    assert row["current_answer"] == "Current edit."
    assert row["latest_edit"]["id"] == str(second.id)
    assert row["latest_edit"]["memory_status"] == "pending"


def test_resume_tex_returns_the_latest_fallback(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(job_id=job.id, version=1, plan={}, tex="old"),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={},
                tex="current tex",
                compile_error="compile failed",
            ),
        ]
    )
    session.commit()

    response = client.get(f"/jobs/{job.id}/resume.tex")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "current tex"


def test_edit_saves_before_after_distance_and_queues_learning(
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
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.commit()

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": "I enjoy building systems.",
            "after_text": "I build systems end to end.",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["memory_status"] == "pending"
    assert body["edit_distance"] > 0
    edit = session.get(Edit, uuid.UUID(body["id"]))
    assert edit.before_text == "I enjoy building systems."
    assert edit.after_text == "I build systems end to end."
    assert client.fake_redis.pushed == [
        (
            "tailor:runs",
            f'{{"id":"{edit.id}","kind":"memory"}}',
        )
    ]


def test_edit_rejects_a_stale_before_value(client, session):
    _, draft = _job_and_draft(session)
    session.add(
        Edit(
            draft_id=draft.id,
            before_text=draft.answer,
            after_text="Already saved.",
            edit_distance=10,
            memory_status="skipped",
        )
    )
    session.commit()

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": draft.answer,
            "after_text": "Conflicting save.",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "answer changed since this editor loaded; refresh before saving"
    )


def test_concurrent_edit_saves_serialize_stale_answer_rejection(
    session,
    test_engine,
    monkeypatch,
):
    _, draft = _job_and_draft(session)
    session.commit()

    first_ready = ThreadEvent()
    release_first = ThreadEvent()
    second_lock_attempted = ThreadEvent()
    outcomes = {}

    def pause_first_save(*args, **kwargs):
        if not first_ready.is_set():
            first_ready.set()
            assert release_first.wait(timeout=5)

    def observe_second_lock(
        conn,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        if "FOR UPDATE" in statement and current_thread().name == "second-save":
            second_lock_attempted.set()

    def save(name, after_text):
        maker = sessionmaker(bind=test_engine)
        with maker() as concurrent_session:
            try:
                outcomes[name] = review.save_edit(
                    draft.id,
                    review.SaveEdit(
                        before_text=draft.answer,
                        after_text=after_text,
                    ),
                    concurrent_session,
                    object(),
                )
            except HTTPException as exc:
                outcomes[name] = exc

    monkeypatch.setattr(review, "record_event", pause_first_save)
    monkeypatch.setattr(review, "enqueue_raw", lambda *args: None)
    event.listen(test_engine, "before_cursor_execute", observe_second_lock)
    first = Thread(target=save, args=("first", "First update."), name="first-save")
    second = Thread(target=save, args=("second", "Second update."), name="second-save")

    try:
        first.start()
        assert first_ready.wait(timeout=5)
        second.start()
        assert second_lock_attempted.wait(timeout=5)
        assert second.is_alive()
        release_first.set()
        first.join(timeout=5)
        second.join(timeout=5)
    finally:
        release_first.set()
        first.join(timeout=5)
        second.join(timeout=5)
        event.remove(test_engine, "before_cursor_execute", observe_second_lock)

    assert not first.is_alive()
    assert not second.is_alive()
    assert outcomes["first"]["after_text"] == "First update."
    assert outcomes["second"].status_code == 409
    assert outcomes["second"].detail == (
        "answer changed since this editor loaded; refresh before saving"
    )


def test_no_change_is_not_an_edit(client, session):
    _, draft = _job_and_draft(session)
    session.commit()

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": draft.answer,
            "after_text": draft.answer,
        },
    )

    assert response.status_code == 422


def test_edit_404s_for_an_unknown_draft(client):
    assert client.post(
        "/drafts/11111111-1111-1111-1111-111111111111/edits",
        json={"before_text": "a", "after_text": "b"},
    ).status_code == 404


def test_brief_edit_preserves_generated_artifacts_and_records_review(
    client,
    session,
):
    job = _complete_job(session)
    old_plan = job.state["plan"]
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/brief",
        json={
            "summary": "Corrected summary.",
            "product": "Robots",
            "funding": None,
            "stack": ["Python"],
            "recent_news": [],
            "sources": ["https://example.com/acme"],
        },
    )

    assert response.status_code == 200
    session.refresh(job)
    assert job.state["brief"]["summary"] == "Corrected summary."
    assert job.state["plan"] == old_plan
    event = session.scalars(
        select(Event)
        .where(Event.job_id == job.id)
        .order_by(Event.id.desc())
    ).first()
    assert event.type == "review.brief_updated"


def test_brief_edit_is_rejected_before_ingest_has_run(client, session):
    job = Job(status="saved", source_kind="text", source_value="jd")
    session.add(job)
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/brief",
        json={"summary": "Made up."},
    )

    assert response.status_code == 409


def test_failed_memory_can_be_retried(client, session):
    _, draft = _job_and_draft(session)
    edit = Edit(
        draft_id=draft.id,
        before_text=draft.answer,
        after_text="Edited.",
        edit_distance=8,
        memory_status="failed",
        memory_error="model unavailable",
    )
    session.add(edit)
    session.commit()

    response = client.post(f"/edits/{edit.id}/retry-memory")

    assert response.status_code == 202
    session.refresh(edit)
    assert edit.memory_status == "pending"
    assert edit.memory_error is None


def test_only_a_failed_memory_can_be_retried(client, session):
    _, draft = _job_and_draft(session)
    edit = Edit(
        draft_id=draft.id,
        before_text=draft.answer,
        after_text="Edited.",
        edit_distance=8,
        memory_status="complete",
    )
    session.add(edit)
    session.commit()

    assert client.post(f"/edits/{edit.id}/retry-memory").status_code == 409


def test_edit_polling_exposes_memory_progress(client, session):
    _, draft = _job_and_draft(session)
    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Prefer direct openings.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(memory)
    session.flush()
    edit = Edit(
        draft_id=draft.id,
        before_text=draft.answer,
        after_text="Edited.",
        edit_distance=8,
        memory_status="complete",
        memory_id=memory.id,
    )
    session.add(edit)
    session.commit()

    body = client.get(f"/edits/{edit.id}").json()

    assert body["memory_status"] == "complete"
    assert body["memory"]["content"] == "Prefer direct openings."
    assert body["memory"]["active"] is True


def test_memory_list_and_deactivate_are_human_controllable(
    client,
    session,
):
    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Prefer direct openings.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(memory)
    session.commit()

    listed = client.get("/memories").json()
    assert [row["id"] for row in listed] == [str(memory.id)]

    response = client.delete(f"/memories/{memory.id}")
    assert response.status_code == 204
    session.refresh(memory)
    assert memory.active is False
    assert client.get("/memories").json() == []
