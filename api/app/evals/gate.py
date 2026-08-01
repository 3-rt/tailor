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

    base_recall = (
        baseline.get("retrieval", {})
        .get("modes", {})
        .get("hybrid", {})
        .get("recall_at_5")
    )
    current_recall = (
        report.get("retrieval", {})
        .get("modes", {})
        .get("hybrid", {})
        .get("recall_at_5")
    )
    if (
        base_recall is not None
        and current_recall is not None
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
