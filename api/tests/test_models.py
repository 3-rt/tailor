import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models import Draft, Edit, Event, Job, LibraryEntry, Memory, ResumeVersion


def test_library_entry_round_trip(session):
    entry = LibraryEntry(
        source="master_md",
        source_ref="master.md#lattice",
        title="Lattice",
        content="Multi-agent orchestration project.",
        verified=True,
        embedding=[0.1] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    row = session.execute(select(LibraryEntry)).scalar_one()
    assert row.verified is True
    assert len(row.embedding) == settings.embed_dim


def test_verified_defaults_to_false(session):
    entry = LibraryEntry(
        source="github_repo",
        source_ref="o/r/README.md#intro",
        title="intro",
        content="Repo readme.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    assert entry.verified is False


def test_job_and_event_round_trip(session):
    job = Job(status="saved", source_kind="text", source_value="Senior Engineer at Acme")
    session.add(job)
    session.flush()

    session.add(Event(job_id=job.id, type="run.started", data={"note": "hello"}))
    session.add(
        Event(
            job_id=job.id,
            type="node.finished",
            node="ingest",
            data={},
            input_tokens=120,
            output_tokens=40,
            duration_ms=1500,
        )
    )
    session.commit()

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [e.type for e in events] == ["run.started", "node.finished"]
    assert events[1].id > events[0].id, "event ids must be monotonic to act as an SSE cursor"
    assert events[1].input_tokens == 120
    assert job.status == "saved"
    assert job.state == {}


def test_job_state_stores_nested_json(session):
    job = Job(
        status="researched",
        source_kind="url",
        source_value="https://example.com/jobs/1",
        state={"parsed": {"company": "Acme", "questions": [{"text": "Why us?", "word_limit": 200}]}},
    )
    session.add(job)
    session.commit()
    session.expire(job)

    assert job.state["parsed"]["questions"][0]["word_limit"] == 200


def test_resume_version_round_trip(session):
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="Senior Engineer at Acme",
    )
    session.add(job)
    session.flush()

    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={
                "roles": [
                    {
                        "title": "Engineer",
                        "bullets": [{"text": "Shipped X", "entry_id": "e1"}],
                    }
                ]
            },
            tex="\\documentclass{article}",
            pdf_path=f"{job.id}/resume.pdf",
        )
    )
    session.commit()

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.plan["roles"][0]["bullets"][0]["entry_id"] == "e1"
    assert row.pdf_path.endswith("resume.pdf")
    assert row.compile_error is None


def test_resume_version_records_a_compile_failure_without_a_pdf(session):
    """A LaTeX failure ships the tex plus the plan and flags it, rather than losing the run."""
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.flush()

    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={},
            tex="broken",
            compile_error="! Undefined control sequence.",
        )
    )
    session.commit()

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.pdf_path is None
    assert "Undefined control sequence" in row.compile_error


def test_draft_round_trip(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()

    session.add(
        Draft(
            job_id=job.id,
            question="Why do you want to work here?",
            word_limit=200,
            answer="Because I have shipped agent tooling.",
            citations=[
                {
                    "claim": "shipped agent tooling",
                    "entry_id": "e1",
                    "source_ref": "master.md#projects-lattice",
                }
            ],
            unsupported_claims=["I have used your product for years"],
        )
    )
    session.commit()

    row = session.scalars(select(Draft).where(Draft.job_id == job.id)).one()
    assert row.citations[0]["source_ref"] == "master.md#projects-lattice"
    assert row.unsupported_claims == ["I have used your product for years"]
    assert row.char_limit is None
    assert row.over_limit is False
    assert row.version == 1


def test_artifacts_survive_a_job_delete_only_by_cascade(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(ResumeVersion(job_id=job.id, plan={}, tex="x"))
    session.add(Draft(job_id=job.id, question="q", answer="a"))
    session.commit()

    session.delete(job)
    session.commit()

    assert session.scalars(select(ResumeVersion)).all() == []
    assert session.scalars(select(Draft)).all() == []


def test_job_tracks_board_state_separately_from_worker_state(session):
    job = Job(
        status="in_review",
        run_status="running",
        current_stage="draft",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()
    session.expire(job)

    assert job.status == "in_review"
    assert job.run_status == "running"
    assert job.current_stage == "draft"


def test_resume_and_draft_versions_are_unique_within_their_lineage(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(job_id=job.id, version=1, plan={}, tex="v1"),
            ResumeVersion(job_id=job.id, version=2, plan={}, tex="v2"),
            Draft(job_id=job.id, question="Why us?", version=1, answer="v1"),
            Draft(job_id=job.id, question="Why us?", version=2, answer="v2"),
        ]
    )
    session.commit()

    resumes = session.scalars(
        select(ResumeVersion).where(ResumeVersion.job_id == job.id).order_by(ResumeVersion.version)
    ).all()
    drafts = session.scalars(
        select(Draft).where(Draft.job_id == job.id).order_by(Draft.version)
    ).all()
    assert [row.version for row in resumes] == [1, 2]
    assert [row.version for row in drafts] == [1, 2]


def test_edit_links_an_immutable_diff_to_one_extracted_memory(session):
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    draft = Draft(job_id=job.id, question="Why us?", answer="I build agents.")
    session.add(draft)
    session.flush()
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
        before_text="I build agents.",
        after_text="I build reliable agents.",
        edit_distance=9,
        memory_id=memory.id,
        memory_status="complete",
    )
    session.add(edit)
    session.commit()
    session.expire(edit)

    assert edit.before_text == "I build agents."
    assert edit.after_text == "I build reliable agents."
    assert edit.edit_distance == 9
    assert edit.memory_id == memory.id
    assert memory.active is True


def test_artifacts_record_the_memories_they_were_generated_under(session):
    from app.models import Draft, Job, ResumeVersion

    job = Job(status="saved", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()

    draft = Draft(job_id=job.id, question="Why us?", answer="Because.")
    resume = ResumeVersion(job_id=job.id, tex="\\documentclass{article}")
    attributed_draft = Draft(
        job_id=job.id,
        question="Why this role?",
        answer="Because.",
        applied_memory_ids=["4f1a0e1c-0000-4000-8000-000000000001"],
    )
    session.add_all([draft, resume, attributed_draft])
    session.flush()
    session.expire_all()

    assert session.get(Draft, draft.id).applied_memory_ids == []
    assert session.get(ResumeVersion, resume.id).applied_memory_ids == []
    assert session.get(Draft, attributed_draft.id).applied_memory_ids == [
        "4f1a0e1c-0000-4000-8000-000000000001"
    ]


def test_duplicate_draft_version_is_rejected(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            Draft(job_id=job.id, question="Why us?", version=1, answer="first"),
            Draft(job_id=job.id, question="Why us?", version=1, answer="second"),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()
