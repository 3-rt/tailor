import pytest
from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.models import Draft, Job, LibraryEntry, Memory
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.nodes.draft import draft_node
from app.pipeline.state import (
    Citation,
    DraftedAnswer,
    JobState,
    ParsedJD,
    Question,
)

LATTICE = (
    "## Projects\n### Lattice\nBuilt an agent orchestration platform with a Thompson Sampling router "
    "and 240+ automated tests."
)
GYM = (
    "## Backlog / Notes\n- Found an old-school gym inside an MMA place and learned more from "
    "the regulars than from years of videos."
)
UNVERIFIED = "## Overview\nAn unverified note that must never be cited in an application answer."


def _seed(session) -> dict[str, str]:
    sync_chunks(
        session,
        FakeEmbedder(),
        [
            Chunk("Lattice", LATTICE, "master.md#projects-lattice"),
            Chunk("Gym", GYM, "master.md#backlog-notes-gym"),
        ],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Overview", UNVERIFIED, "o/r/README.md#overview")],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )
    return {
        r.source_ref: str(r.id)
        for r in session.execute(select(LibraryEntry)).scalars().all()
    }


def _job(session) -> Job:
    job = Job(
        status="researched",
        run_status="running",
        current_stage="draft",
        source_kind="text",
        source_value="raw jd",
    )
    session.add(job)
    session.flush()
    return job


def _state(job, questions) -> JobState:
    return JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(
            company="Acme",
            role="Agent Engineer",
            requirements=["Python"],
            questions=questions,
        ),
    )


def _deps(session, tmp_path) -> NodeDeps:
    return NodeDeps(
        llm=object(),
        session=session,
        embedder=FakeEmbedder(),
        artifacts_dir=tmp_path,
    )


def _usage() -> Usage:
    return Usage(
        input_tokens=10,
        output_tokens=5,
        cache_read_tokens=0,
        cache_write_tokens=0,
        web_searches=0,
    )


@pytest.fixture()
def answers(monkeypatch):
    """Queue up one DraftedAnswer per model call, and record the prompts."""
    state = {"queue": [], "prompts": []}

    def fake_extract(client, prompt, schema, **kw):
        state["prompts"].append(prompt)
        state["effort"] = kw.get("effort")
        return state["queue"].pop(0), _usage()

    monkeypatch.setattr("app.pipeline.nodes.draft.extract", fake_extract)
    return state


def test_no_questions_is_a_first_class_no_op(session, tmp_path, answers):
    _seed(session)
    job = _job(session)

    state, usage = draft_node(_state(job, []), _deps(session, tmp_path))

    assert state.answers == [], "an empty list means the node ran; None would mean it never did"
    assert state.failed_node is None
    assert usage == Usage.zero()
    assert session.scalars(select(Draft)).all() == []
    assert answers["prompts"] == [], "a posting with no questions must not cost a model call"


def test_drafts_one_answer_per_question_with_citations(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice, an agent orchestration platform.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        ),
        DraftedAnswer(
            answer="I found an old-school gym.",
            citations=[
                Citation(
                    claim="gym",
                    entry_id=ids["master.md#backlog-notes-gym"],
                )
            ],
        ),
    ]

    state, usage = draft_node(
        _state(
            job,
            [
                Question(text="What have you built?"),
                Question(text="Tell us something recent."),
            ],
        ),
        _deps(session, tmp_path),
    )

    assert [a.question for a in state.answers] == [
        "What have you built?",
        "Tell us something recent.",
    ]
    assert (
        state.answers[0].citations[0].source_ref
        == "master.md#projects-lattice"
    )
    assert usage.input_tokens == 20, "usage across every question must be summed"
    assert answers["effort"] == "high"

    rows = session.scalars(
        select(Draft).where(Draft.job_id == job.id).order_by(Draft.created_at)
    ).all()
    assert len(rows) == 2
    assert rows[0].citations[0]["source_ref"] == "master.md#projects-lattice"


def test_a_citation_to_an_unretrieved_entry_becomes_an_unsupported_claim(
    session,
    tmp_path,
    answers,
):
    """Never invent facts: an unresolvable source is flagged, not shown as if it were sourced."""
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice and I have used your product for five years.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                ),
                Citation(
                    claim="used your product for five years",
                    entry_id="11111111-1111-1111-1111-111111111111",
                ),
            ],
        )
    ]

    state, _ = draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    answer = state.answers[0]
    assert [c.claim for c in answer.citations] == ["built Lattice"]
    assert "used your product for five years" in answer.unsupported_claims


def test_unverified_entries_are_never_offered_to_the_model(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [DraftedAnswer(answer="I built Lattice.")]

    draft_node(
        _state(job, [Question(text="What have you built?")]),
        _deps(session, tmp_path),
    )

    assert ids["o/r/README.md#overview"] not in answers["prompts"][0]
    assert "must never be cited" not in answers["prompts"][0]


def test_a_word_limit_is_stated_in_the_prompt(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [DraftedAnswer(answer="Short answer.")]

    draft_node(
        _state(job, [Question(text="Why us?", word_limit=150)]),
        _deps(session, tmp_path),
    )

    assert "150 words" in answers["prompts"][0]


def test_every_stated_limit_is_prompted_retried_and_enforced(
    session,
    tmp_path,
    answers,
):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer="lengthy " * 8),
        DraftedAnswer(answer="short answer"),
    ]

    state, _ = draft_node(
        _state(
            job,
            [
                Question(
                    text="Why us?",
                    word_limit=20,
                    char_limit=50,
                )
            ],
        ),
        _deps(session, tmp_path),
    )

    assert "20 words" in answers["prompts"][0]
    assert "50 characters" in answers["prompts"][0]
    assert len(answers["prompts"]) == 2
    assert state.answers[0].answer == "short answer"
    assert state.answers[0].over_limit is False
    row = session.scalars(select(Draft)).one()
    assert row.word_limit == 20
    assert row.char_limit == 50
    assert row.over_limit is False


def test_an_over_length_answer_is_retried_once_and_accepted_when_it_fits(
    session,
    tmp_path,
    answers,
):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer=" ".join(["word"] * 40)),
        DraftedAnswer(answer=" ".join(["word"] * 8)),
    ]

    state, usage = draft_node(
        _state(job, [Question(text="Why us?", word_limit=10)]),
        _deps(session, tmp_path),
    )

    assert len(answers["prompts"]) == 2, "exactly one retry, not a loop"
    assert state.answers[0].over_limit is False
    assert len(state.answers[0].answer.split()) == 8
    assert usage.input_tokens == 20, "the retry's spend is counted too"


def test_tightening_retry_includes_the_previous_answer_and_citations(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    previous = DraftedAnswer(
        answer="I built Lattice. " + " ".join(["word"] * 20),
        citations=[
            Citation(
                claim="built Lattice",
                entry_id=ids["master.md#projects-lattice"],
            )
        ],
    )
    answers["queue"] = [
        previous,
        DraftedAnswer(answer="I built Lattice."),
    ]

    draft_node(
        _state(job, [Question(text="Why us?", word_limit=10)]),
        _deps(session, tmp_path),
    )

    assert previous.answer in answers["prompts"][1]
    assert ids["master.md#projects-lattice"] in answers["prompts"][1]


def test_retry_failure_reports_usage_from_the_successful_first_draft(
    session,
    tmp_path,
    monkeypatch,
):
    _seed(session)
    job = _job(session)
    calls = 0

    def retry_fails(client, prompt, schema, **kw):
        nonlocal calls
        calls += 1
        if calls == 1:
            return DraftedAnswer(answer=" ".join(["word"] * 40)), _usage()
        raise RuntimeError("retry failed")

    monkeypatch.setattr("app.pipeline.nodes.draft.extract", retry_fails)

    state, usage = draft_node(
        _state(job, [Question(text="Why us?", word_limit=10)]),
        _deps(session, tmp_path),
    )

    assert state.failed_node == "draft"
    assert usage.input_tokens == 10
    assert session.scalars(select(Draft)).all() == []


def test_a_still_over_length_answer_keeps_the_shorter_draft_and_is_flagged(
    session,
    tmp_path,
    answers,
):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer=" ".join(["word"] * 40)),
        DraftedAnswer(answer=" ".join(["word"] * 25)),
    ]

    state, _ = draft_node(
        _state(job, [Question(text="Why us?", word_limit=10)]),
        _deps(session, tmp_path),
    )

    assert state.answers[0].over_limit is True
    assert len(state.answers[0].answer.split()) == 25, "the closer of the two drafts wins"
    assert session.scalars(select(Draft)).all()[0].over_limit is True


def test_a_char_limit_is_enforced_on_characters(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer="x" * 300),
        DraftedAnswer(answer="x" * 90),
    ]

    state, _ = draft_node(
        _state(job, [Question(text="Why us?", char_limit=100)]),
        _deps(session, tmp_path),
    )

    assert state.answers[0].over_limit is False
    assert len(state.answers[0].answer) == 90


def test_a_failure_on_the_second_question_writes_no_rows_at_all(
    session,
    tmp_path,
    answers,
    monkeypatch,
):
    """A half-written set of drafts plus a failed status would be re-inserted by the retry."""
    ids = _seed(session)
    job = _job(session)
    calls = {"n": 0}

    def flaky(client, prompt, schema, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return DraftedAnswer(
                answer="I built Lattice.",
                citations=[
                    Citation(
                        claim="Lattice",
                        entry_id=ids["master.md#projects-lattice"],
                    )
                ],
            ), _usage()
        raise RuntimeError("429 from the model")

    monkeypatch.setattr("app.pipeline.nodes.draft.extract", flaky)
    state, usage = draft_node(
        _state(job, [Question(text="One?"), Question(text="Two?")]),
        _deps(session, tmp_path),
    )

    assert state.failed_node == "draft"
    assert "429" in state.error
    assert state.answers is None, "a partial run must not look like a finished one"
    assert session.scalars(select(Draft)).all() == []
    assert usage.input_tokens == 10, "the first question's spend still happened and is still reported"


def test_draft_node_requires_a_parsed_jd(session, tmp_path):
    job = _job(session)
    bare = JobState(job_id=str(job.id), source_kind="text", source_value="jd")
    with pytest.raises(ValueError, match="parsed JD"):
        draft_node(bare, _deps(session, tmp_path))


def test_draft_rerun_increments_each_questions_version(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    generated = DraftedAnswer(
        answer="I built Lattice.",
        citations=[
            Citation(
                claim="built Lattice",
                entry_id=ids["master.md#projects-lattice"],
            )
        ],
    )
    answers["queue"] = [generated, generated]
    state = _state(job, [Question(text="What have you built?")])
    deps = _deps(session, tmp_path)

    first, _ = draft_node(state, deps)
    session.commit()
    rerun = first.model_copy(update={"answers": None})
    draft_node(rerun, deps)
    session.commit()

    rows = session.scalars(
        select(Draft)
        .where(Draft.job_id == job.id)
        .order_by(Draft.version)
    ).all()
    assert [row.version for row in rows] == [1, 2]


def _memory(session, content, *, type="voice_rule", scope="global", active=True):
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=FakeEmbedder().embed([content])[0],
        active=active,
    )
    session.add(memory)
    session.flush()
    return memory


def test_draft_prompt_carries_memories_as_instructions_not_evidence(
    session,
    tmp_path,
    answers,
):
    """The memory block must be present, labelled, and explicitly not citable."""
    ids = _seed(session)
    _memory(session, "Lead with the takeaway in the first sentence.")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "Lead with the takeaway in the first sentence." in prompt
    assert "[voice_rule]" in prompt
    assert "never be cited" in prompt


def test_draft_prompt_and_attribution_exclude_fact_memories(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    voice_rule = _memory(session, "Lead with the takeaway.")
    _memory(
        session,
        "Basil led the unverified Atlas launch.",
        type="fact",
    )
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "Lead with the takeaway." in prompt
    assert "unverified Atlas launch" not in prompt
    assert session.scalars(select(Draft)).one().applied_memory_ids == [
        str(voice_rule.id)
    ]


def test_a_fact_memory_can_never_become_a_citation(
    session,
    tmp_path,
    answers,
):
    """A memory id offered as a citation resolves to no entry, so the claim is flagged unsupported."""
    _seed(session)
    memory = _memory(
        session,
        "Basil shipped the router in 2025, not 2024.",
        type="fact",
    )
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I shipped the router in 2025.",
            citations=[
                Citation(
                    claim="shipped the router in 2025",
                    entry_id=str(memory.id),
                )
            ],
        )
    ]

    state, _ = draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    assert state.answers[0].citations == []
    assert state.answers[0].unsupported_claims == [
        "shipped the router in 2025"
    ]
    stored = session.scalars(select(Draft)).one()
    assert stored.citations == []


def test_draft_rows_record_the_memories_applied(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    memory = _memory(session, "Lead with the takeaway.")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    stored = session.scalars(select(Draft)).one()
    assert stored.applied_memory_ids == [str(memory.id)]


def test_a_memory_scoped_to_another_company_is_never_retrieved(
    session,
    tmp_path,
    answers,
):
    """_state builds a job at Acme, so a Globex-scoped rule must not reach the prompt."""
    ids = _seed(session)
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "Globex" not in prompt
    assert session.scalars(select(Draft)).one().applied_memory_ids == []


def test_draft_prompt_has_no_memory_block_when_nothing_is_stored(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "never be cited" not in prompt
    assert "[voice_rule]" not in prompt
