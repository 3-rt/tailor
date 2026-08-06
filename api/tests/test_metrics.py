"""Pure metric calculations. Every fixture here is synthetic; nothing reads the real database."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.metrics import (
    OPUS_5_PRICES,
    EditRow,
    UsageTotals,
    estimate_claude_cost,
    summarize_edits,
    summarize_runs,
)

T0 = datetime(2026, 8, 1, 12, 0, 0, tzinfo=UTC)
NODES = ("ingest", "research", "tailor", "draft")


@dataclass
class Ev:
    """Stands in for an Event row: same attribute names, no database."""

    type: str
    created_at: datetime
    node: str | None = None
    duration_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    web_searches: int | None = None


def complete_run(start: datetime, seconds: int = 90, per_node_ms: int = 5000):
    events = [Ev("run.started", start)]
    for index, node in enumerate(NODES):
        events.append(
            Ev(
                "node.finished",
                start + timedelta(seconds=10 * (index + 1)),
                node=node,
                duration_ms=per_node_ms,
                input_tokens=1000,
                output_tokens=200,
                cache_read_tokens=500,
                cache_write_tokens=100,
                web_searches=1 if node == "research" else 0,
            )
        )
    events.append(Ev("run.finished", start + timedelta(seconds=seconds)))
    return events


def test_a_run_spans_started_to_the_next_terminal_event():
    metrics = summarize_runs(complete_run(T0, seconds=90))

    assert len(metrics) == 1
    assert metrics[0].wall_seconds == pytest.approx(90.0)
    assert metrics[0].complete is True


def test_stage_latency_is_the_sum_of_node_durations():
    metrics = summarize_runs(complete_run(T0, per_node_ms=5000))
    # Four nodes at 5s each. Deliberately different from wall time, which includes queue waits.
    assert metrics[0].stage_seconds == pytest.approx(20.0)


def test_only_runs_with_all_four_successful_nodes_count_as_complete():
    events = [Ev("run.started", T0)]
    for index, node in enumerate(("ingest", "research", "tailor")):
        events.append(
            Ev("node.finished", T0 + timedelta(seconds=index), node=node, duration_ms=1)
        )
    events.append(Ev("run.finished", T0 + timedelta(seconds=30)))

    metrics = summarize_runs(events)
    assert len(metrics) == 1
    assert metrics[0].complete is False


def test_a_failed_run_closes_the_boundary_and_is_incomplete():
    events = [
        Ev("run.started", T0),
        Ev("node.finished", T0 + timedelta(seconds=2), node="ingest", duration_ms=2000),
        Ev("run.failed", T0 + timedelta(seconds=5)),
    ]
    metrics = summarize_runs(events)

    assert len(metrics) == 1
    assert metrics[0].complete is False
    assert metrics[0].wall_seconds == pytest.approx(5.0)


def test_usage_is_summed_once_per_run_and_not_across_runs():
    events = complete_run(T0) + complete_run(T0 + timedelta(hours=1))
    metrics = summarize_runs(events)

    assert len(metrics) == 2
    for metric in metrics:
        # Four usage-bearing node.finished events per run.
        assert metric.usage.input_tokens == 4000
        assert metric.usage.output_tokens == 800
        assert metric.usage.cache_read_tokens == 2000
        assert metric.usage.cache_write_tokens == 400
        assert metric.usage.web_searches == 1


def test_events_outside_any_run_boundary_are_ignored():
    stray = Ev(
        "node.finished",
        T0 - timedelta(hours=1),
        node="draft",
        duration_ms=999,
        input_tokens=99999,
    )
    metrics = summarize_runs([stray, *complete_run(T0)])

    assert len(metrics) == 1
    assert metrics[0].usage.input_tokens == 4000


def test_an_unterminated_run_is_not_reported():
    """A run still in flight has no wall time, so reporting it would invent a number."""
    events = [Ev("run.started", T0), Ev("node.finished", T0, node="ingest", duration_ms=1)]
    assert summarize_runs(events) == []


def test_the_opus_5_price_card_matches_the_published_rates():
    assert OPUS_5_PRICES.model == "claude-opus-5"
    assert OPUS_5_PRICES.input_per_mtok == Decimal("5.00")
    assert OPUS_5_PRICES.output_per_mtok == Decimal("25.00")
    # Five-minute cache write is 1.25x input; cache read is 0.1x input.
    assert OPUS_5_PRICES.cache_write_per_mtok == Decimal("6.25")
    assert OPUS_5_PRICES.cache_read_per_mtok == Decimal("0.50")
    assert OPUS_5_PRICES.per_web_search == Decimal("0.01")


def test_cost_is_exact_decimal_arithmetic():
    usage = UsageTotals(
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
        web_searches=3,
    )
    cost = estimate_claude_cost(usage, OPUS_5_PRICES)

    # 5.00 + 25.00 + 0.50 + 6.25 + 0.03
    assert cost == Decimal("36.78")
    assert isinstance(cost, Decimal)


def test_zero_usage_costs_nothing():
    assert estimate_claude_cost(UsageTotals(), OPUS_5_PRICES) == Decimal(0)


def test_normalized_edit_distance_divides_by_the_longer_text():
    rows = [
        EditRow(edit_distance=351, before_text="a" * 554, after_text="b" * 491,
                applied_memory_count=0),
    ]
    points = summarize_edits(rows)

    assert points[0].ordinal == 1
    assert points[0].normalized_distance == pytest.approx(351 / 554)


def test_an_empty_pair_cannot_divide_by_zero():
    rows = [EditRow(edit_distance=0, before_text="", after_text="", applied_memory_count=0)]
    assert summarize_edits(rows)[0].normalized_distance == 0.0


def test_edit_ordinals_follow_input_order_and_carry_memory_counts():
    rows = [
        EditRow(351, "a" * 554, "b" * 491, 0),
        EditRow(452, "a" * 1278, "b" * 1337, 2),
        EditRow(68, "a" * 555, "b" * 573, 1),
    ]
    points = summarize_edits(rows)

    assert [p.ordinal for p in points] == [1, 2, 3]
    assert [p.applied_memory_count for p in points] == [0, 2, 1]
    # Basil's real three edits, which happen to decline.
    assert [round(p.normalized_distance, 3) for p in points] == [0.634, 0.338, 0.119]


def test_edit_points_expose_no_text():
    rows = [EditRow(10, "PHONE 647-555-0100", "basil@example.com", 0)]
    point = summarize_edits(rows)[0]

    rendered = repr(point)
    assert "647" not in rendered
    assert "basil@example.com" not in rendered


def test_node_latency_is_measurable_even_when_no_run_completed_all_four():
    """The normal case after a resume: a rerun emits node.skipped, so its boundary holds one node."""
    from app.metrics import summarize_node_latency

    events = [
        Ev("run.started", T0),
        Ev("node.finished", T0, node="ingest", duration_ms=3896),
        Ev("node.finished", T0, node="research", duration_ms=168013),
        Ev("run.failed", T0 + timedelta(seconds=200), node="tailor"),
        Ev("run.started", T0 + timedelta(hours=1)),
        Ev("node.skipped", T0 + timedelta(hours=1), node="ingest"),
        Ev("node.finished", T0 + timedelta(hours=1), node="draft", duration_ms=29436),
        Ev("run.finished", T0 + timedelta(hours=1, seconds=40)),
    ]

    latency = summarize_node_latency(events)

    assert sorted(latency) == ["draft", "ingest", "research"]
    assert latency["research"] == [pytest.approx(168.013)]
    # node.skipped carries no duration and must not become a zero that drags the mean down.
    assert latency["ingest"] == [pytest.approx(3.896)]


def test_skipped_nodes_do_not_count_toward_completeness():
    events = [
        Ev("run.started", T0),
        Ev("node.skipped", T0, node="ingest"),
        Ev("node.skipped", T0, node="research"),
        Ev("node.skipped", T0, node="tailor"),
        Ev("node.finished", T0, node="draft", duration_ms=1000),
        Ev("run.finished", T0 + timedelta(seconds=10)),
    ]
    metrics = summarize_runs(events)

    # A rerun that only re-drafted is not an end-to-end application run, and calling it one would
    # report a 10 second "full pipeline" latency.
    assert metrics[0].complete is False
