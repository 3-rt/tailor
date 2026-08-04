import json
import pathlib

import pytest
from sqlalchemy import select

from app.config import settings
from app.evals.corpus import (
    EvalCase,
    VoiceSample,
    install_snapshot,
    load_snapshot,
)
from app.evals.run import evals_engine, run_eval
from app.library.embedder import FakeEmbedder
from app.models import Job
from app.pipeline.state import Citation, DraftedAnswer

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"


class FakeGenerator:
    """Return one drafted answer per call, citing the first entry in the prompt."""

    def __init__(
        self,
        answer="I built Lattice, a multi-agent orchestrator.",
        unsupported=None,
    ):
        self.answer = answer
        self.unsupported = unsupported or []
        self.calls = 0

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
        self.calls += 1
        prompt = messages[0]["content"]
        entry_id = prompt.split("[", 1)[1].split("]", 1)[0]
        return _Response(
            DraftedAnswer(
                answer=self.answer,
                citations=[Citation(claim="I built Lattice", entry_id=entry_id)],
                unsupported_claims=list(self.unsupported),
            )
        )


class FakeJudge:
    def __init__(self, scores=None):
        self.scores = scores or {"grounding": 5, "voice": 4, "coverage": 4}
        self.calls = 0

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
        from app.evals.judge import AXES, AxisVerdict

        self.calls += 1
        axis = next(
            axis
            for axis in AXES
            if f"AXIS: {axis}" in messages[0]["content"]
        )
        return _Response(
            AxisVerdict(
                score=self.scores[axis],
                rationale="ok",
            )
        )


class _Response:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        self.usage = _Usage()


class _Usage:
    input_tokens = 10
    output_tokens = 5
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0
    server_tool_use = None


def _cases(count=2):
    return [
        EvalCase(
            case_id=f"c{index}",
            company="Cortex Labs",
            role="Agent Infrastructure Engineer",
            requirements=["LangGraph"],
            brief="Cortex Labs builds agent infrastructure.",
            question="Tell us about an agentic system you have built.",
            word_limit=200,
        )
        for index in range(count)
    ]


def _voice(count=3):
    return [VoiceSample(question="q", answer="a") for _ in range(count)]


def test_same_eval_database_name_is_rejected_across_host_aliases_before_engine_creation(
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql+psycopg://live:secret@LOCALHOST/tailor?sslmode=disable",
    )
    monkeypatch.setattr(
        settings,
        "evals_database_url",
        "postgresql://eval:other@127.0.0.1:5432/tailor?application_name=evals",
    )

    def fail_if_called(*args, **kwargs):
        raise AssertionError("database engine creation must not be reached")

    monkeypatch.setattr("app.evals.run.create_engine", fail_if_called)

    with pytest.raises(
        ValueError,
        match="EVALS_DATABASE_URL must target a different database",
    ):
        evals_engine()


def test_the_runner_produces_one_outcome_per_case(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(),
        FakeJudge(),
        FakeEmbedder(),
        _cases(2),
        _voice(),
        artifacts_dir=tmp_path,
    )
    assert report.case_count == 2
    assert len(report.outcomes) == 2
    assert {outcome.case_id for outcome in report.outcomes} == {"c0", "c1"}
    assert all(outcome.error is None for outcome in report.outcomes)


def test_the_runner_reports_axis_means(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(),
        FakeJudge({"grounding": 5, "voice": 3, "coverage": 4}),
        FakeEmbedder(),
        _cases(2),
        _voice(),
        artifacts_dir=tmp_path,
    )
    assert report.axis_mean("grounding") == 5.0
    assert report.axis_mean("voice") == 3.0
    assert report.axis_mean("coverage") == 4.0


def test_the_runner_counts_deterministic_grounding_signals(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(unsupported=["I led a team of 40"]),
        FakeJudge(),
        FakeEmbedder(),
        _cases(1),
        _voice(),
        artifacts_dir=tmp_path,
    )
    assert report.answers_with_unsupported_claims == 1
    assert report.outcomes[0].unsupported_count == 1
    assert report.outcomes[0].unsupported_claims == ["I led a team of 40"]


def test_the_runner_preserves_private_context_for_hand_labelling(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(unsupported=["I led a team of 40"]),
        FakeJudge(),
        FakeEmbedder(),
        _cases(1),
        _voice(),
        artifacts_dir=tmp_path,
    )

    outcome = report.outcomes[0]
    assert outcome.question == "Tell us about an agentic system you have built."
    assert outcome.requirements == ["LangGraph"]
    assert outcome.cited_evidence[0].claim == "I built Lattice"
    assert outcome.cited_evidence[0].source_ref
    assert outcome.cited_evidence[0].content
    assert outcome.unsupported_claims == ["I led a team of 40"]


def test_the_runner_never_writes_into_the_jobs_table(session, tmp_path):
    """An eval run must never pollute the application board."""
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    before = len(session.scalars(select(Job)).all())
    run_eval(
        session,
        FakeGenerator(),
        FakeJudge(),
        FakeEmbedder(),
        _cases(2),
        _voice(),
        artifacts_dir=tmp_path,
    )
    after = session.scalars(select(Job)).all()
    assert len(after) == before
    assert all(
        job.status != "saved" or job.company != "Cortex Labs" for job in after
    )


def test_one_failing_case_does_not_abort_the_run(session, tmp_path):
    """One flaky model call must not erase the other case results."""

    class Flaky(FakeGenerator):
        def parse(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("model unavailable")
            return super().parse(**kwargs)

    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        Flaky(),
        FakeJudge(),
        FakeEmbedder(),
        _cases(2),
        _voice(),
        artifacts_dir=tmp_path,
    )
    assert report.case_count == 2
    assert report.failed_cases == 1
    assert sum(1 for outcome in report.outcomes if outcome.error) == 1


def test_the_report_serialises_to_json(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(),
        FakeJudge(),
        FakeEmbedder(),
        _cases(1),
        _voice(),
        artifacts_dir=tmp_path,
    )
    blob = json.loads(json.dumps(report.to_dict()))
    assert blob["case_count"] == 1
    assert "axes" in blob and "grounding" in blob["axes"]
    assert blob["voice_corpus_size"] == 3
    assert blob["evaluates"] == "draft stage only"


def test_the_report_records_a_thin_voice_corpus(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session,
        FakeGenerator(),
        FakeJudge(),
        FakeEmbedder(),
        _cases(1),
        _voice(1),
        artifacts_dir=tmp_path,
    )
    assert report.voice_corpus_size == 1
    assert "voice" not in report.to_dict()["axes"]
    assert "voice" in report.to_dict()["skipped_axes"]
