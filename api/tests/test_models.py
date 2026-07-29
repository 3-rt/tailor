from sqlalchemy import select

from app.config import settings
from app.models import Event, Job, LibraryEntry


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
