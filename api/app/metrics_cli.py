"""Export aggregate-only product measurements.

The output is designed to be safe to read aloud. It contains no job id, draft id, UUID, company,
role, question, answer, evidence, source reference, or memory content: only counts, seconds, dollars
and normalized distances. That constraint is what lets the numbers go into a public README while the
reports they derive from stay gitignored.

Fails loudly rather than filling a missing measurement with zero.
"""

import json
import statistics
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import typer
from sqlalchemy import select

from app.db import SessionLocal
from app.metrics import (
    OPUS_5_PRICES,
    REQUIRED_NODES,
    EditRow,
    estimate_claude_cost,
    summarize_edits,
    summarize_node_latency,
    summarize_runs,
)
from app.models import Draft, Edit, Event

MIN_EDITS = 3

cli = typer.Typer(help="Aggregate product metrics")


@cli.callback()
def main():
    """Present so Typer keeps `export` as a named subcommand rather than collapsing the single
    command into the root, which is the interface the runbook and the plan both use."""


def _usd(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


@cli.command("export")
def export(
    out: Path = typer.Option(Path("evals/reports/product-metrics.json"), "--out"),
):
    with SessionLocal() as session:
        events = session.scalars(select(Event).order_by(Event.id)).all()
        rows = session.execute(
            select(Edit, Draft.applied_memory_ids)
            .join(Draft, Draft.id == Edit.draft_id)
            .order_by(Edit.seq)
        ).all()

    runs = summarize_runs(events)
    complete = [run for run in runs if run.complete]

    edit_rows = [
        EditRow(
            edit_distance=edit.edit_distance,
            before_text=edit.before_text,
            after_text=edit.after_text,
            applied_memory_count=len(applied or []),
        )
        for edit, applied in rows
    ]
    # The two sections are gated independently. Blocking a measurement that exists on one that does
    # not would mean the edit figure disappears because no single run happened to complete all four
    # nodes. Whichever section cannot be measured is null with a stated reason, never zero-filled.
    applications = None
    applications_unavailable = None
    if complete:
        walls = [run.wall_seconds for run in complete]
        stages = [run.stage_seconds for run in complete]
        costs = [estimate_claude_cost(run.usage, OPUS_5_PRICES) for run in complete]
        applications = {
            "n": len(complete),
            "runs_observed": len(runs),
            "mean_wall_latency_seconds": round(statistics.fmean(walls), 1),
            "median_wall_latency_seconds": round(statistics.median(walls), 1),
            "mean_stage_latency_seconds": round(statistics.fmean(stages), 1),
            "mean_claude_cost_usd": _usd(
                sum(costs, Decimal(0)) / Decimal(len(costs))
            ),
        }
    else:
        applications_unavailable = (
            f"no single run completed all of {', '.join(REQUIRED_NODES)}; {len(runs)} runs "
            "observed. A resumed run emits node.skipped for checkpointed work, so its boundary "
            "holds only the nodes it re-executed. Latency and cost per application require one "
            "uninterrupted end-to-end run."
        )

    edits = None
    edits_unavailable = None
    if len(edit_rows) >= MIN_EDITS:
        points = summarize_edits(edit_rows)
        edits = {
            "n": len(points),
            "points": [
                {
                    "ordinal": point.ordinal,
                    "normalized_distance": round(point.normalized_distance, 4),
                    "applied_memory_count": point.applied_memory_count,
                }
                for point in points
            ],
        }
    else:
        edits_unavailable = (
            f"only {len(edit_rows)} accepted edits; at least {MIN_EDITS} are needed and the "
            "figure will not be fabricated"
        )

    if applications is None and edits is None:
        typer.echo(applications_unavailable)
        typer.echo(edits_unavailable)
        raise typer.Exit(1)

    node_latency = summarize_node_latency(events)

    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "pricing": {
            "model": OPUS_5_PRICES.model,
            "effective_date": OPUS_5_PRICES.effective_date,
            "excludes": ["Voyage embeddings", "AWS infrastructure"],
        },
        "applications": applications,
        "applications_unavailable_reason": applications_unavailable,
        # Measurable even without one uninterrupted run, and the more honest latency number while
        # that is true: it reports where the time actually goes per stage.
        "node_latency_seconds": {
            node: {
                "n": len(values),
                "mean": round(statistics.fmean(values), 1),
                "median": round(statistics.median(values), 1),
            }
            for node, values in sorted(node_latency.items())
        },
        "edits": edits,
        "edits_unavailable_reason": edits_unavailable,
    }

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n")
    typer.echo(
        f"{len(complete)} complete runs of {len(runs)}, {len(edit_rows)} edits -> {out}"
    )
    for reason in (applications_unavailable, edits_unavailable):
        if reason:
            typer.echo(f"not measured: {reason}")


if __name__ == "__main__":
    cli()
