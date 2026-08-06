"""Pure product measurements: run latency, Claude cost, and accepted-edit distance.

No database access and no identifiers. Everything here takes plain values and returns plain values,
so the numbers that reach the README can be tested without the real library in the room.

Cost is Claude API generation only. Voyage embeddings and AWS infrastructure are excluded on
purpose; calling this "cost per application" would overstate what it measures.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

# The four graph nodes a run must complete to count as a full application.
REQUIRED_NODES = ("ingest", "research", "tailor", "draft")
_TERMINAL = ("run.finished", "run.failed")
_TOKENS_PER_MTOK = Decimal(1_000_000)


@dataclass(frozen=True)
class UsageTotals:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_searches: int = 0

    def __add__(self, other: "UsageTotals") -> "UsageTotals":
        return UsageTotals(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            web_searches=self.web_searches + other.web_searches,
        )


@dataclass(frozen=True)
class PriceCard:
    """A dated snapshot of published rates. Dated because prices change and the README cites it."""

    model: str
    effective_date: str
    input_per_mtok: Decimal
    output_per_mtok: Decimal
    cache_write_per_mtok: Decimal
    cache_read_per_mtok: Decimal
    per_web_search: Decimal


# Published Anthropic rates for claude-opus-5. Cache write is the five-minute TTL at 1.25x input;
# cache read is 0.1x input.
OPUS_5_PRICES = PriceCard(
    model="claude-opus-5",
    effective_date="2026-08-03",
    input_per_mtok=Decimal("5.00"),
    output_per_mtok=Decimal("25.00"),
    cache_write_per_mtok=Decimal("6.25"),
    cache_read_per_mtok=Decimal("0.50"),
    per_web_search=Decimal("0.01"),
)


@dataclass(frozen=True)
class RunMetric:
    complete: bool
    wall_seconds: float
    stage_seconds: float
    usage: UsageTotals


@dataclass(frozen=True)
class EditRow:
    """Input to `summarize_edits`, already ordered by the monotonic `seq`."""

    edit_distance: int
    before_text: str
    after_text: str
    applied_memory_count: int


@dataclass(frozen=True)
class EditMetric:
    """Deliberately carries no text: this is what reaches the exported JSON and the figure."""

    ordinal: int
    normalized_distance: float
    applied_memory_count: int


def estimate_claude_cost(usage: UsageTotals, prices: PriceCard) -> Decimal:
    """Claude API generation cost only. Exact Decimal arithmetic; quantize at display time."""
    return (
        Decimal(usage.input_tokens) / _TOKENS_PER_MTOK * prices.input_per_mtok
        + Decimal(usage.output_tokens) / _TOKENS_PER_MTOK * prices.output_per_mtok
        + Decimal(usage.cache_read_tokens) / _TOKENS_PER_MTOK * prices.cache_read_per_mtok
        + Decimal(usage.cache_write_tokens) / _TOKENS_PER_MTOK * prices.cache_write_per_mtok
        + Decimal(usage.web_searches) * prices.per_web_search
    )


def summarize_runs(events: Iterable) -> list[RunMetric]:
    """Group events into runs and measure each one.

    A run opens at `run.started` and closes at the next `run.finished` or `run.failed`. Events
    outside a boundary are ignored, and a run still in flight is not reported at all, because it has
    no wall time and inventing one would be a fabricated number.
    """
    ordered = sorted(events, key=lambda event: event.created_at)
    metrics: list[RunMetric] = []

    started = None
    usage = UsageTotals()
    stage_ms = 0
    nodes_done: set[str] = set()

    for event in ordered:
        if event.type == "run.started":
            started = event
            usage = UsageTotals()
            stage_ms = 0
            nodes_done = set()
            continue

        if started is None:
            continue

        if event.type in _TERMINAL:
            metrics.append(
                RunMetric(
                    complete=(
                        event.type == "run.finished"
                        and nodes_done.issuperset(REQUIRED_NODES)
                    ),
                    wall_seconds=(
                        event.created_at - started.created_at
                    ).total_seconds(),
                    stage_seconds=stage_ms / 1000,
                    usage=usage,
                )
            )
            started = None
            continue

        if event.type == "node.finished":
            if event.node:
                nodes_done.add(event.node)
            stage_ms += event.duration_ms or 0

        usage = usage + UsageTotals(
            input_tokens=event.input_tokens or 0,
            output_tokens=event.output_tokens or 0,
            cache_read_tokens=event.cache_read_tokens or 0,
            cache_write_tokens=event.cache_write_tokens or 0,
            web_searches=event.web_searches or 0,
        )

    return metrics


def summarize_node_latency(events: Iterable) -> dict[str, list[float]]:
    """Per-node durations in seconds, across every run.

    Measurable even when no single run completed all four nodes, which is the normal case once a run
    has been resumed: a rerun emits `node.skipped` for work already checkpointed, so its boundary
    contains only the nodes it actually re-executed.
    """
    latency: dict[str, list[float]] = {}
    for event in events:
        if event.type == "node.finished" and event.node and event.duration_ms:
            latency.setdefault(event.node, []).append(event.duration_ms / 1000)
    return latency


def summarize_edits(rows: Sequence[EditRow]) -> list[EditMetric]:
    """Normalize each accepted edit against the longer of its before/after text.

    Normalizing matters because a 68-character change to a 573-character answer and the same change
    to a 100-character answer are not comparable revisions.
    """
    return [
        EditMetric(
            ordinal=index,
            normalized_distance=row.edit_distance
            / max(len(row.before_text), len(row.after_text), 1),
            applied_memory_count=row.applied_memory_count,
        )
        for index, row in enumerate(rows, start=1)
    ]
