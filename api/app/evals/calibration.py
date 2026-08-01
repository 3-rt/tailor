import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from app.evals.corpus import labels_dir
from app.evals.judge import AXES
from app.evals.run import EvalReport

MIN_TOLERANCE = 0.2


class HandLabel(BaseModel):
    """One score Basil assigned by hand. Never written by an agent."""

    case_id: str
    axis: str
    score: int = Field(ge=1, le=5)
    labeller: str = "basil"
    note: str = ""


@dataclass(frozen=True)
class AxisAgreement:
    axis: str
    n: int
    exact: float
    within_one: float
    mean_absolute_error: float
    kappa: float | None

    def to_dict(self) -> dict:
        return {
            "axis": self.axis,
            "n": self.n,
            "exact_agreement": self.exact,
            "within_one_agreement": self.within_one,
            "mean_absolute_error": self.mean_absolute_error,
            "quadratic_weighted_kappa": self.kappa,
        }


def load_labels(path: Path | None = None) -> list[HandLabel]:
    path = path or labels_dir() / "judge_labels.jsonl"
    if not path.exists():
        return []
    labels = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            labels.append(HandLabel.model_validate(json.loads(line)))
        except Exception as exc:
            raise ValueError(f"judge_labels.jsonl line {number}: {exc}") from exc
    return labels


def quadratic_weighted_kappa(
    a: list[int],
    b: list[int],
    scale: int = 5,
) -> float | None:
    """Return Cohen's kappa with quadratic weights for ordinal scores."""
    if not a or len(a) != len(b):
        return None
    count = len(a)
    observed = [[0.0] * scale for _ in range(scale)]
    for first, second in zip(a, b, strict=True):
        observed[first - 1][second - 1] += 1.0

    histogram_a = [sum(observed[index]) for index in range(scale)]
    histogram_b = [
        sum(observed[row][column] for row in range(scale))
        for column in range(scale)
    ]

    numerator = 0.0
    denominator = 0.0
    for row in range(scale):
        for column in range(scale):
            weight = ((row - column) ** 2) / ((scale - 1) ** 2)
            expected = histogram_a[row] * histogram_b[column] / count
            numerator += weight * observed[row][column]
            denominator += weight * expected
    if denominator == 0:
        return None
    return 1.0 - numerator / denominator


def agreement(
    judge_scores: list[int],
    human_scores: list[int],
    axis: str = "",
) -> AxisAgreement:
    count = len(judge_scores)
    if count == 0:
        return AxisAgreement(
            axis=axis,
            n=0,
            exact=0.0,
            within_one=0.0,
            mean_absolute_error=0.0,
            kappa=None,
        )
    differences = [
        abs(judge - human)
        for judge, human in zip(judge_scores, human_scores, strict=True)
    ]
    return AxisAgreement(
        axis=axis,
        n=count,
        exact=sum(difference == 0 for difference in differences) / count,
        within_one=sum(difference <= 1 for difference in differences) / count,
        mean_absolute_error=sum(differences) / count,
        kappa=quadratic_weighted_kappa(judge_scores, human_scores),
    )


def _paired(
    report: EvalReport,
    axis: str,
    wanted: dict[str, int],
) -> tuple[list[int], list[int]]:
    judge = []
    human = []
    for outcome in report.outcomes:
        if axis not in outcome.scores or outcome.case_id not in wanted:
            continue
        judge.append(outcome.scores[axis])
        human.append(wanted[outcome.case_id])
    return judge, human


def calibrate(
    report: EvalReport,
    labels: list[HandLabel],
) -> dict[str, AxisAgreement]:
    """Measure judge-human agreement on the labelled cases for each axis."""
    results: dict[str, AxisAgreement] = {}
    for axis in AXES:
        wanted = {
            label.case_id: label.score for label in labels if label.axis == axis
        }
        judge, human = _paired(report, axis, wanted)
        results[axis] = agreement(judge, human, axis=axis)
    return results


def self_consistency(
    first: EvalReport,
    second: EvalReport,
) -> dict[str, AxisAgreement]:
    """Measure run-to-run score noise over cases present in both reports."""
    results: dict[str, AxisAgreement] = {}
    for axis in AXES:
        wanted = {
            outcome.case_id: outcome.scores[axis]
            for outcome in second.outcomes
            if axis in outcome.scores
        }
        first_scores, second_scores = _paired(first, axis, wanted)
        results[axis] = agreement(first_scores, second_scores, axis=axis)
    return results


def suggested_tolerance(
    consistency: dict[str, AxisAgreement],
) -> dict[str, float]:
    """Derive per-axis gate tolerance from measured noise with a safety floor."""
    return {
        axis: max(MIN_TOLERANCE, round(result.mean_absolute_error, 2))
        for axis, result in consistency.items()
    }
