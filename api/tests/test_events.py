from types import SimpleNamespace

from sqlalchemy import select

from app.models import Event, Job
from app.pipeline.events import Usage, record_event, save_checkpoint
from app.pipeline.state import JobState, ParsedJD


def _job(session) -> Job:
    job = Job(status="saved", source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def test_record_event_persists_usage_and_duration(session):
    job = _job(session)
    record_event(
        session,
        job.id,
        "node.finished",
        node="ingest",
        usage=Usage(input_tokens=100, output_tokens=25, cache_read_tokens=5, cache_write_tokens=0, web_searches=0),
        duration_ms=900,
    )
    session.commit()

    event = session.scalars(select(Event)).one()
    assert event.type == "node.finished"
    assert event.node == "ingest"
    assert (event.input_tokens, event.output_tokens, event.cache_read_tokens) == (100, 25, 5)
    assert event.duration_ms == 900


def test_record_event_without_usage_leaves_token_columns_null(session):
    job = _job(session)
    record_event(session, job.id, "run.started")
    session.commit()

    event = session.scalars(select(Event)).one()
    assert event.input_tokens is None and event.duration_ms is None
    assert event.data == {}


def test_usage_from_response_reads_anthropic_usage_shape():
    resp = SimpleNamespace(
        usage=SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
            cache_read_input_tokens=30,
            cache_creation_input_tokens=40,
            server_tool_use=SimpleNamespace(web_search_requests=3),
        )
    )
    usage = Usage.from_response(resp)
    assert usage.input_tokens == 10
    assert usage.output_tokens == 20
    assert usage.cache_read_tokens == 30
    assert usage.cache_write_tokens == 40
    assert usage.web_searches == 3


def test_usage_from_response_tolerates_missing_optional_fields():
    """Responses without cache or server-tool activity omit those fields entirely."""
    resp = SimpleNamespace(usage=SimpleNamespace(input_tokens=1, output_tokens=2))
    usage = Usage.from_response(resp)
    assert usage.cache_read_tokens == 0
    assert usage.web_searches == 0


def test_usage_adds():
    a = Usage(input_tokens=1, output_tokens=2, cache_read_tokens=3, cache_write_tokens=4, web_searches=5)
    assert (a + a).input_tokens == 2
    assert (a + a).web_searches == 10


def _parsed_state(job) -> JobState:
    return JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[]),
    )


def test_save_checkpoint_writes_state_and_promotes_company_role(session):
    job = _job(session)

    save_checkpoint(session, _parsed_state(job), completed_stage="ingest")
    session.commit()
    session.expire(job)

    assert job.company == "Acme"
    assert job.role == "Engineer"
    assert job.state["parsed"]["company"] == "Acme"


def test_save_checkpoint_leaves_the_board_alone_for_an_execution_only_stage(session):
    """Ingest and tailor are worker detail; only research and draft are milestones a user acts on."""
    job = _job(session)

    save_checkpoint(session, _parsed_state(job), completed_stage="ingest")
    session.commit()
    session.expire(job)

    assert job.status == "saved"
    assert job.current_stage is None


def test_save_checkpoint_advances_the_board_on_a_milestone_stage(session):
    job = _job(session)
    job.current_stage = "research"
    session.flush()

    save_checkpoint(session, _parsed_state(job), completed_stage="research")
    session.commit()
    session.expire(job)

    assert job.status == "researched"
    assert job.current_stage is None
