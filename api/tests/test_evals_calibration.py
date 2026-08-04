import pytest

from app.evals.calibration import (
    HandLabel,
    agreement,
    calibrate,
    quadratic_weighted_kappa,
    self_consistency,
    suggested_tolerance,
)
from app.evals.run import CaseOutcome, EvalReport


def _report(scores_by_case):
    return EvalReport(
        generated_at="now",
        model="m",
        judge_model="j",
        case_count=len(scores_by_case),
        voice_corpus_size=3,
        outcomes=[
            CaseOutcome(case_id=case_id, scores=scores)
            for case_id, scores in scores_by_case.items()
        ],
    )


def test_perfect_agreement():
    result = agreement([5, 4, 3], [5, 4, 3])
    assert result.n == 3
    assert result.exact == 1.0
    assert result.within_one == 1.0
    assert result.mean_absolute_error == 0.0
    assert result.kappa == 1.0


def test_within_one_agreement_is_looser_than_exact():
    result = agreement([5, 4, 3], [4, 4, 4])
    assert result.exact == pytest.approx(1 / 3)
    assert result.within_one == 1.0
    assert result.mean_absolute_error == pytest.approx(2 / 3)


def test_kappa_is_undefined_when_neither_rater_varies():
    """Constant labels cannot prove that the judge discriminates between quality levels."""
    assert quadratic_weighted_kappa([5, 5, 5], [5, 5, 5]) is None


def test_kappa_penalises_systematic_disagreement():
    good = quadratic_weighted_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    bad = quadratic_weighted_kappa([1, 2, 3, 4, 5], [5, 4, 3, 2, 1])
    assert good == 1.0
    assert bad is not None and bad < 0


def test_calibrate_lines_labels_up_with_the_judge_by_case_and_axis():
    report = _report(
        {
            "c1": {"grounding": 5, "coverage": 3},
            "c2": {"grounding": 4, "coverage": 4},
        }
    )
    labels = [
        HandLabel(case_id="c1", axis="grounding", score=5),
        HandLabel(case_id="c2", axis="grounding", score=4),
        HandLabel(case_id="c1", axis="coverage", score=2),
        HandLabel(case_id="c2", axis="coverage", score=4),
    ]
    result = calibrate(report, labels)
    assert result["grounding"].exact == 1.0
    assert result["coverage"].exact == 0.5
    assert result["grounding"].n == 2


def test_calibrate_ignores_a_label_for_a_case_the_judge_did_not_score():
    report = _report({"c1": {"grounding": 5}})
    labels = [
        HandLabel(case_id="c1", axis="grounding", score=5),
        HandLabel(case_id="ghost", axis="grounding", score=1),
    ]
    assert calibrate(report, labels)["grounding"].n == 1


def test_calibrate_reports_an_axis_with_no_labels_as_zero_n():
    report = _report({"c1": {"grounding": 5, "voice": 4}})
    result = calibrate(
        report,
        [HandLabel(case_id="c1", axis="grounding", score=5)],
    )
    assert result["voice"].n == 0
    assert result["voice"].kappa is None


def test_self_consistency_compares_two_judge_runs():
    first = _report({"c1": {"grounding": 5}, "c2": {"grounding": 3}})
    second = _report({"c1": {"grounding": 5}, "c2": {"grounding": 4}})
    result = self_consistency(first, second)
    assert result["grounding"].n == 2
    assert result["grounding"].exact == 0.5
    assert result["grounding"].mean_absolute_error == 0.5


def test_the_suggested_tolerance_comes_from_measured_noise():
    consistency = self_consistency(
        _report({"c1": {"grounding": 5}, "c2": {"grounding": 3}}),
        _report({"c1": {"grounding": 5}, "c2": {"grounding": 4}}),
    )
    tolerance = suggested_tolerance(consistency)
    assert tolerance["grounding"] == pytest.approx(0.5)


def test_the_suggested_tolerance_has_a_floor_when_the_judge_looks_perfect():
    consistency = self_consistency(
        _report({"c1": {"grounding": 5}}),
        _report({"c1": {"grounding": 5}}),
    )
    assert suggested_tolerance(consistency)["grounding"] >= 0.2


def test_a_label_outside_one_to_five_is_rejected():
    with pytest.raises(ValueError):
        HandLabel(case_id="c1", axis="grounding", score=7)
