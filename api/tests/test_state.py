import pytest
from pydantic import ValidationError

from app.pipeline.state import JobState, ParsedJD, Question, ResearchBrief


def test_state_round_trips_through_json():
    """jobs.state is JSONB, so the checkpoint has to survive a dump and load unchanged."""
    state = JobState(
        job_id="11111111-1111-1111-1111-111111111111",
        source_kind="text",
        source_value="Senior Engineer at Acme",
        parsed=ParsedJD(
            company="Acme",
            role="Senior Engineer",
            location="Remote",
            requirements=["Python", "Postgres"],
            questions=[Question(text="Why us?", word_limit=200)],
        ),
        brief=ResearchBrief(
            summary="Acme builds widgets.",
            product="Widgets",
            funding="Series B",
            stack=["Python"],
            recent_news=["Raised $50M"],
            sources=["https://example.com"],
        ),
    )

    restored = JobState.model_validate(state.model_dump(mode="json"))
    assert restored == state
    assert restored.parsed.questions[0].word_limit == 200


def test_state_starts_empty():
    state = JobState(job_id="x", source_kind="url", source_value="https://example.com/j/1")
    assert state.parsed is None
    assert state.brief is None
    assert state.failed_node is None


def test_question_limits_are_optional():
    q = Question(text="Tell us about yourself")
    assert q.word_limit is None and q.char_limit is None


def test_parsed_jd_requires_company_and_role():
    with pytest.raises(ValidationError):
        ParsedJD(role="Engineer", requirements=[], questions=[])


def test_source_kind_is_constrained():
    with pytest.raises(ValidationError):
        JobState(job_id="x", source_kind="carrier_pigeon", source_value="v")
