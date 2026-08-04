DEFAULT_TOLERANCE = 0.3
RECALL_TOLERANCE = 0.05
MAX_FAILURE_RATE = 0.1


def _tolerance_for(
    axis: str,
    tolerance: dict[str, float] | None,
) -> float:
    if tolerance is None:
        return DEFAULT_TOLERANCE
    return tolerance.get(axis, DEFAULT_TOLERANCE)


def check(
    report: dict,
    baseline: dict,
    tolerance: dict[str, float] | None = None,
) -> list[str]:
    """Return every way the report regressed from its committed baseline."""
    failures: list[str] = []

    baseline_judge_model = baseline.get("judge_model")
    report_judge_model = report.get("judge_model")
    if (
        baseline_judge_model is not None
        and report_judge_model != baseline_judge_model
    ):
        failures.append(
            f"judge_model changed to {report_judge_model!r} from "
            f"{baseline_judge_model!r}; establish a new baseline before comparing scores"
        )

    baseline_axes = baseline.get("axes", {})
    report_axes = report.get("axes", {})
    for axis, base in baseline_axes.items():
        current = report_axes.get(axis)
        if current is None:
            failures.append(
                f"axis {axis} was scored in the baseline (mean {base['mean']:.2f}) "
                "but is not scored in this report"
            )
            continue
        allowed = _tolerance_for(axis, tolerance)
        if current["mean"] < base["mean"] - allowed:
            failures.append(
                f"axis {axis} mean fell to {current['mean']:.2f} from "
                f"{base['mean']:.2f} (tolerance {allowed:.2f})"
            )
        if current.get("min", 5) <= 1 and base.get("min", 5) > 1:
            failures.append(
                f"axis {axis} has an answer scored 1, which the baseline did not; "
                "a single unsupported claim is not averaged away"
            )

    baseline_retrieval = baseline.get("retrieval")
    if isinstance(baseline_retrieval, dict):
        current_retrieval = report.get("retrieval")
        if not isinstance(current_retrieval, dict):
            failures.append(
                "retrieval report is missing but the baseline gates retrieval"
            )
        else:
            baseline_k = baseline_retrieval.get("k")
            current_k = current_retrieval.get("k")
            if current_k != baseline_k:
                failures.append(
                    f"retrieval k changed to {current_k} from {baseline_k}"
                )

            baseline_retrieval_count = baseline_retrieval.get("case_count", 0)
            current_retrieval_count = current_retrieval.get("case_count", 0)
            if current_retrieval_count < baseline_retrieval_count:
                failures.append(
                    "retrieval corpus shrank: case_count "
                    f"{current_retrieval_count} is below the baseline's "
                    f"{baseline_retrieval_count}"
                )

            base_recall = (
                baseline_retrieval.get("modes", {})
                .get("hybrid", {})
                .get("recall_at_5")
            )
            current_recall = (
                current_retrieval.get("modes", {})
                .get("hybrid", {})
                .get("recall_at_5")
            )
            if base_recall is not None and current_recall is None:
                failures.append(
                    "hybrid recall is missing but the baseline gates it"
                )
            elif (
                base_recall is not None
                and current_recall < base_recall - RECALL_TOLERANCE
            ):
                failures.append(
                    f"hybrid recall@5 fell to {current_recall:.3f} from "
                    f"{base_recall:.3f} (tolerance {RECALL_TOLERANCE})"
                )

    case_count = report.get("case_count", 0)
    failed_cases = report.get("failed_cases", 0)
    if case_count and failed_cases / case_count > MAX_FAILURE_RATE:
        failures.append(
            f"{failed_cases} of {case_count} cases failed to produce an answer, "
            f"above the {MAX_FAILURE_RATE:.0%} ceiling"
        )

    baseline_count = baseline.get("case_count", 0)
    if case_count < baseline_count:
        failures.append(
            f"corpus shrank: case_count {case_count} is below the baseline's "
            f"{baseline_count}"
        )

    return failures
