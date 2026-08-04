import pytest

from app.evals.corpus import EvalCase, VoiceSample
from app.evals.judge import AXES, AxisVerdict, judge_answer
from app.library.search import SearchResult
from app.pipeline.state import Answer, Citation


class FakeJudgeClient:
    """Record prompts and return a fixed verdict for each axis."""

    def __init__(self, scores=None, raises=False):
        self.scores = scores or {"grounding": 5, "voice": 4, "coverage": 3}
        self.raises = raises
        self.prompts = []

    @property
    def messages(self):
        return self

    def parse(
        self,
        *,
        model,
        max_tokens,
        output_format,
        output_config,
        messages,
    ):
        prompt = messages[0]["content"]
        self.prompts.append(prompt)
        if self.raises:
            raise RuntimeError("judge unavailable")
        axis = next(axis for axis in AXES if f"AXIS: {axis}" in prompt)
        return _FakeResponse(
            AxisVerdict(
                score=self.scores[axis],
                rationale=f"because {axis}",
            )
        )


class _FakeResponse:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        self.usage = _FakeUsage()


class _FakeUsage:
    input_tokens = 100
    output_tokens = 20
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0
    server_tool_use = None


def _case():
    return EvalCase(
        case_id="c01",
        company="Cortex Labs",
        role="Agent Infrastructure Engineer",
        requirements=["Experience building agentic workflows with LangGraph"],
        brief="Cortex Labs builds agent infrastructure.",
        question="Tell us about an agentic system you have built.",
        word_limit=200,
    )


def _answer():
    return Answer(
        question="Tell us about an agentic system you have built.",
        word_limit=200,
        answer="I built Lattice, a multi-agent orchestration system.",
        citations=[
            Citation(
                claim="I built Lattice",
                entry_id="e1",
                source_ref="master.md#projects-lattice",
            )
        ],
        unsupported_claims=[],
    )


def _entries():
    return [
        SearchResult(
            entry_id="e1",
            source_ref="master.md#projects-lattice",
            title="Lattice",
            content="Multi-agent orchestration with a Thompson Sampling router.",
            source="master_md",
            verified=True,
            score=0.5,
        )
    ]


def _voice():
    return [VoiceSample(question="q", answer="a") for _ in range(3)]


def test_the_judge_scores_every_axis():
    client = FakeJudgeClient()
    result = judge_answer(client, _case(), _answer(), _entries(), _voice())
    assert result.scores == {"grounding": 5, "voice": 4, "coverage": 3}
    assert set(result.rationales) == set(AXES)
    assert result.error is None
    assert len(client.prompts) == 3


def test_the_grounding_prompt_carries_the_entries_and_the_citations():
    client = FakeJudgeClient()
    judge_answer(client, _case(), _answer(), _entries(), _voice())
    grounding = next(
        prompt for prompt in client.prompts if "AXIS: grounding" in prompt
    )
    assert "master.md#projects-lattice" in grounding
    assert "Thompson Sampling router" in grounding
    assert "I built Lattice" in grounding


def test_the_coverage_prompt_carries_the_posting_requirements():
    client = FakeJudgeClient()
    judge_answer(client, _case(), _answer(), _entries(), _voice())
    coverage = next(
        prompt for prompt in client.prompts if "AXIS: coverage" in prompt
    )
    assert "Experience building agentic workflows with LangGraph" in coverage


def test_voice_is_skipped_when_the_corpus_is_too_thin():
    """One accepted answer is not enough evidence to define a voice."""
    client = FakeJudgeClient()
    result = judge_answer(
        client,
        _case(),
        _answer(),
        _entries(),
        [VoiceSample(question="q", answer="a")],
    )
    assert "voice" not in result.scores
    assert "voice" in result.skipped
    assert "3" in result.skipped["voice"]
    assert len(client.prompts) == 2


def test_a_judge_failure_is_recorded_and_never_raised():
    """A judge failure is advisory and must not abort the eval run."""
    result = judge_answer(
        FakeJudgeClient(raises=True),
        _case(),
        _answer(),
        _entries(),
        _voice(),
    )
    assert result.scores == {}
    assert result.error is not None
    assert "judge unavailable" in result.error


def test_a_truncated_verdict_is_retried_once_with_a_larger_budget():
    class TruncatedOnce(FakeJudgeClient):
        def __init__(self):
            super().__init__()
            self.budgets = []

        def parse(self, **kwargs):
            self.budgets.append(kwargs["max_tokens"])
            if len(self.budgets) == 1:
                response = _FakeResponse(
                    AxisVerdict(score=5, rationale="unfinished")
                )
                response.stop_reason = "max_tokens"
                return response
            return super().parse(**kwargs)

    client = TruncatedOnce()
    result = judge_answer(client, _case(), _answer(), _entries(), _voice())

    assert result.error is None
    assert result.scores == {"grounding": 5, "voice": 4, "coverage": 3}
    assert client.budgets == [2048, 4096, 2048, 2048]
    assert result.usage.input_tokens == 400


def test_an_invalid_structured_verdict_is_retried_once():
    class InvalidOnce(FakeJudgeClient):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def parse(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                AxisVerdict.model_validate_json('{"score": 2, "rationale": "cut')
            return super().parse(**kwargs)

    client = InvalidOnce()
    result = judge_answer(client, _case(), _answer(), _entries(), _voice())

    assert result.error is None
    assert result.scores == {"grounding": 5, "voice": 4, "coverage": 3}
    assert client.calls == 4


def test_the_judge_sums_usage_across_axes():
    result = judge_answer(
        FakeJudgeClient(),
        _case(),
        _answer(),
        _entries(),
        _voice(),
    )
    assert result.usage.input_tokens == 300
    assert result.usage.output_tokens == 60


def test_a_verdict_outside_one_to_five_is_rejected():
    with pytest.raises(ValueError):
        AxisVerdict(score=6, rationale="too high")
    with pytest.raises(ValueError):
        AxisVerdict(score=0, rationale="too low")
