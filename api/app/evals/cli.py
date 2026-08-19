import json
from pathlib import Path

import typer
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db import SessionLocal
from app.evals.calibration import (
    calibrate,
    load_labels,
    self_consistency,
    suggested_tolerance,
)
from app.evals.corpus import (
    baselines_dir,
    corpus_dir,
    install_snapshot,
    labels_dir,
    load_cases,
    load_retrieval_cases,
    load_snapshot,
    load_voice_samples,
)
from app.evals.gate import check
from app.evals.judge import AXES
from app.evals.retrieval import DEFAULT_MODES, run_retrieval_eval
from app.evals.run import evals_engine, run_eval
from app.library.embedder import get_embedder
from app.models import Draft, Edit, LibraryEntry
from app.pipeline.llm import get_client

cli = typer.Typer(
    help="Tailor eval harness. Tests check the machinery, evals check the intelligence."
)

REPORTS = Path("evals/reports")
PRIVATE_OUTCOME_FIELDS = (
    "answer",
    "question",
    "requirements",
    "cited_evidence",
    "unsupported_claims",
)
AXIS_METRIC_FIELDS = ("mean", "min", "max", "n")
DETERMINISTIC_METRIC_FIELDS = (
    "answers_with_unsupported_claims",
    "answers_over_limit",
    "mean_citations_per_answer",
)


def _write(output_path: Path, payload: dict) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2) + "\n")


def _ci_summary(report: dict) -> dict:
    axes = {
        axis: {
            field: report["axes"][axis][field]
            for field in AXIS_METRIC_FIELDS
        }
        for axis in AXES
        if axis in report["axes"]
    }
    deterministic = {
        field: report["deterministic"][field]
        for field in DETERMINISTIC_METRIC_FIELDS
    }
    retrieval = report["retrieval"]
    if retrieval is not None:
        retrieval = {
            "case_count": retrieval["case_count"],
            "k": retrieval["k"],
            "modes": {
                mode: {
                    "recall_at_5": retrieval["modes"][mode]["recall_at_5"]
                }
                for mode in DEFAULT_MODES
                if mode in retrieval["modes"]
            },
            "delta": retrieval["delta"],
        }
    return {
        "generated_at": report["generated_at"],
        "model": report["model"],
        "judge_model": report["judge_model"],
        "evaluates": report["evaluates"],
        "case_count": report["case_count"],
        "failed_cases": report["failed_cases"],
        "voice_corpus_size": report["voice_corpus_size"],
        "axes": axes,
        "skipped_axes": [
            axis for axis in AXES if axis in report["skipped_axes"]
        ],
        "deterministic": deterministic,
        "retrieval": retrieval,
    }


# Corpus files that carry Basil's own material or real company postings. They are gitignored and
# reach CI only through the TAILOR_EVAL_CORPUS secret. The packer and the unpack allowlist read the
# same tuple so a file can never be packed without also being accepted on the way back out.
PRIVATE_CORPUS_FILES = ("library_snapshot.jsonl", "voice_samples.jsonl", "jd_cases.jsonl")


@cli.command("pack-secret")
def pack_secret():
    """Print the compressed corpus blob for the TAILOR_EVAL_CORPUS secret."""
    import base64
    import gzip
    import io
    import tarfile

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name in PRIVATE_CORPUS_FILES:
            source = corpus_dir() / name
            if source.exists():
                archive.add(source, arcname=name)
    typer.echo(base64.b64encode(gzip.compress(buffer.getvalue())).decode())


@cli.command("unpack-secret")
def unpack_secret():
    """Restore the private corpus from TAILOR_EVAL_CORPUS for CI."""
    import base64
    import gzip
    import io
    import os
    import tarfile

    blob = os.environ.get("TAILOR_EVAL_CORPUS", "")
    if not blob:
        typer.echo("TAILOR_EVAL_CORPUS is not set")
        raise typer.Exit(1)
    raw = gzip.decompress(base64.b64decode(blob))
    destination = corpus_dir()
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as archive:
        members = archive.getmembers()
        for member in members:
            if (
                member.name
                not in set(PRIVATE_CORPUS_FILES)
                or not member.isfile()
            ):
                raise ValueError(
                    f"unexpected member in corpus archive: {member.name}"
                )
        for member in members:
            source = archive.extractfile(member)
            if source is None:
                raise ValueError(f"could not read corpus archive member: {member.name}")
            (destination / member.name).write_bytes(source.read())
    typer.echo(f"restored corpus into {destination}")


@cli.command("export-library")
def export_library():
    """Refresh the private snapshot from verified, citable library entries."""
    with SessionLocal() as session:
        rows = session.scalars(
            select(LibraryEntry)
            .where(
                LibraryEntry.verified.is_(True),
                ~LibraryEntry.source_ref.contains("variant"),
                LibraryEntry.source_ref
                != "master.md#backlog-notes-company-d",
            )
            .order_by(LibraryEntry.source_ref)
        ).all()
        lines = [
            json.dumps(
                {
                    "source_ref": row.source_ref,
                    "title": row.title,
                    "content": row.content,
                    "source": row.source,
                    "category": row.category,
                    "details": row.details or {},
                    "verified": True,
                }
            )
            for row in rows
        ]
    output_path = corpus_dir() / "library_snapshot.jsonl"
    output_path.write_text("\n".join(lines) + "\n")
    typer.echo(f"exported {len(lines)} verified entries to {output_path}")


@cli.command("export-voice")
def export_voice():
    """Refresh the private voice corpus from accepted edits."""
    with SessionLocal() as session:
        rows = session.execute(
            select(Draft.question, Edit.after_text)
            .join(Draft, Draft.id == Edit.draft_id)
            .order_by(Edit.seq)
        ).all()
        lines = [json.dumps({"question": question, "answer": answer}) for question, answer in rows]
    output_path = corpus_dir() / "voice_samples.jsonl"
    output_path.write_text(("\n".join(lines) + "\n") if lines else "")
    typer.echo(f"exported {len(lines)} accepted answers to {output_path}")


@cli.command("retrieval")
def retrieval(
    k: int = typer.Option(5, "--k"),
    out: Path = typer.Option(REPORTS / "retrieval.json", "--out"),
):
    """Measure recall at k for hybrid against vector-only retrieval."""
    engine = evals_engine()
    embedder = get_embedder()
    with sessionmaker(bind=engine)() as session:
        entries = load_snapshot()
        install_snapshot(session, embedder, entries)
        session.commit()
        cases = load_retrieval_cases(
            known_refs={entry.source_ref for entry in entries}
        )
        report = run_retrieval_eval(session, embedder, cases, k=k)
    _write(out, report.to_dict())
    typer.echo(
        f"hybrid recall@{k} {report.modes['hybrid'].recall_at_5:.3f}  "
        f"vector {report.modes['vector'].recall_at_5:.3f}  "
        f"delta {report.delta:+.3f}  over {report.case_count} cases"
    )


@cli.command("run")
def run(
    out: Path = typer.Option(REPORTS / "latest.json", "--out"),
    limit: int = typer.Option(
        0,
        "--limit",
        help="run only the first N cases; 0 runs all",
    ),
    skip_retrieval: bool = typer.Option(False, "--skip-retrieval"),
):
    """Draft every case, judge it, and write the eval report."""
    engine = evals_engine()
    embedder = get_embedder()
    llm = get_client()
    with sessionmaker(bind=engine)() as session:
        entries = load_snapshot()
        install_snapshot(session, embedder, entries)
        session.commit()

        retrieval_report = None
        if not skip_retrieval:
            retrieval_report = run_retrieval_eval(
                session,
                embedder,
                load_retrieval_cases(
                    known_refs={entry.source_ref for entry in entries}
                ),
            )

        cases = load_cases()
        if limit:
            cases = cases[:limit]
        report = run_eval(
            session,
            llm,
            llm,
            embedder,
            cases,
            load_voice_samples(),
            retrieval_report=retrieval_report,
        )
        session.commit()

    _write(out, report.to_dict())
    for axis in AXES:
        mean = report.axis_mean(axis)
        typer.echo(
            f"{axis:>10}: {mean:.2f}"
            if mean is not None
            else f"{axis:>10}: skipped"
        )
    typer.echo(
        f"{report.case_count} cases, {report.failed_cases} failed, "
        f"{report.answers_with_unsupported_claims} with flagged claims -> {out}"
    )


@cli.command("label")
def label(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    count: int = typer.Option(20, "--count"),
):
    """Walk eval outputs and record Basil's hand labels by case."""
    blob = json.loads(report.read_text())
    already = {(entry.case_id, entry.axis) for entry in load_labels()}
    output_path = labels_dir() / "judge_labels.jsonl"
    labels_written = 0
    cases_written = 0

    for outcome in blob["outcomes"]:
        if cases_written >= count:
            break
        if outcome.get("error"):
            continue
        missing_context = [
            field
            for field in PRIVATE_OUTCOME_FIELDS
            if field not in outcome
        ]
        if missing_context:
            typer.echo(
                f"case {outcome['case_id']} lacks private label context "
                f"({', '.join(missing_context)}); rerun the eval"
            )
            raise typer.Exit(1)
        typer.echo("\n" + "=" * 72)
        typer.echo(f"case {outcome['case_id']}")
        typer.echo(f"\nQUESTION:\n{outcome['question']}")
        typer.echo("\nPOSTING REQUIREMENTS:")
        if outcome["requirements"]:
            for requirement in outcome["requirements"]:
                typer.echo(f"- {requirement}")
        else:
            typer.echo("none")
        typer.echo(f"\nANSWER:\n{outcome['answer']}")
        typer.echo("\nCITED EVIDENCE:")
        if outcome["cited_evidence"]:
            for index, evidence in enumerate(
                outcome["cited_evidence"],
                start=1,
            ):
                typer.echo(
                    f"\n[{index}] {evidence['title']} "
                    f"({evidence['source_ref']})"
                )
                typer.echo(f"claim: {evidence['claim']}")
                typer.echo(evidence["content"])
        else:
            typer.echo("none")
        typer.echo("\nUNSUPPORTED CLAIMS:")
        if outcome["unsupported_claims"]:
            for claim in outcome["unsupported_claims"]:
                typer.echo(f"- {claim}")
        else:
            typer.echo("none")
        typer.echo(
            f"\ncitations: {outcome['citation_count']}  "
            f"flagged claims: {outcome['unsupported_count']}"
        )
        labelled_case = False
        for axis in AXES:
            if (
                axis not in outcome["scores"]
                or (outcome["case_id"], axis) in already
            ):
                continue
            raw = typer.prompt(
                f"{axis} 1-5 (blank to skip)",
                default="",
                show_default=False,
            )
            if not raw.strip():
                continue
            with output_path.open("a") as handle:
                handle.write(
                    json.dumps(
                        {
                            "case_id": outcome["case_id"],
                            "axis": axis,
                            "score": int(raw),
                            "labeller": "basil",
                        }
                    )
                    + "\n"
                )
            labels_written += 1
            labelled_case = True
        if labelled_case:
            cases_written += 1
    typer.echo(
        f"\nwrote {labels_written} labels across {cases_written} cases to {output_path}"
    )


@cli.command("calibrate")
def calibrate_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    out: Path = typer.Option(REPORTS / "calibration.json", "--out"),
    require_labels: bool = typer.Option(False, "--require-labels"),
):
    """Report judge-human agreement without inventing missing labels."""
    from app.evals.run import CaseOutcome, EvalReport

    blob = json.loads(report.read_text())
    loaded = EvalReport(
        generated_at=blob["generated_at"],
        model=blob["model"],
        judge_model=blob["judge_model"],
        case_count=blob["case_count"],
        voice_corpus_size=blob["voice_corpus_size"],
        outcomes=[
            CaseOutcome(case_id=outcome["case_id"], scores=outcome["scores"])
            for outcome in blob["outcomes"]
        ],
    )
    labels = load_labels()
    if not labels:
        typer.echo("no hand labels found in evals/labels/judge_labels.jsonl")
        typer.echo(
            "judge-human agreement is unavailable until Basil labels; "
            "see evals/labels/README.md"
        )
        raise typer.Exit(1 if require_labels else 0)

    result = calibrate(loaded, labels)
    _write(out, {axis: value.to_dict() for axis, value in result.items()})
    for axis, value in result.items():
        if value.n == 0:
            typer.echo(f"{axis:>10}: no labels")
            continue
        kappa = f"{value.kappa:.3f}" if value.kappa is not None else "undefined"
        typer.echo(
            f"{axis:>10}: n={value.n}  exact={value.exact:.0%}  "
            f"within-1={value.within_one:.0%}  kappa={kappa}  "
            f"mae={value.mean_absolute_error:.2f}"
        )


@cli.command("consistency")
def consistency_cmd(
    first: Path = typer.Option(..., "--first"),
    second: Path = typer.Option(..., "--second"),
    out: Path = typer.Option(REPORTS / "consistency.json", "--out"),
):
    """Compare two runs and suggest per-axis gate tolerances."""
    from app.evals.run import CaseOutcome, EvalReport

    def load_report(report_path: Path) -> EvalReport:
        blob = json.loads(report_path.read_text())
        return EvalReport(
            generated_at=blob["generated_at"],
            model=blob["model"],
            judge_model=blob["judge_model"],
            case_count=blob["case_count"],
            voice_corpus_size=blob["voice_corpus_size"],
            outcomes=[
                CaseOutcome(
                    case_id=outcome["case_id"],
                    scores=outcome["scores"],
                )
                for outcome in blob["outcomes"]
            ],
        )

    result = self_consistency(load_report(first), load_report(second))
    tolerance = suggested_tolerance(result)
    _write(
        out,
        {
            "agreement": {
                axis: value.to_dict() for axis, value in result.items()
            },
            "suggested_tolerance": tolerance,
        },
    )
    for axis, value in result.items():
        typer.echo(
            f"{axis:>10}: n={value.n}  exact={value.exact:.0%}  "
            f"mae={value.mean_absolute_error:.2f}  "
            f"-> tolerance {tolerance[axis]:.2f}"
        )


@cli.command("redact")
def redact_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    out: Path = typer.Option(REPORTS / "summary.json", "--out"),
):
    """Write the allowlisted aggregate metrics that CI may upload."""
    _write(out, _ci_summary(json.loads(report.read_text())))
    typer.echo(f"wrote metrics-only summary {report} -> {out}")


@cli.command("baseline")
def baseline_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
):
    """Promote a deliberate report to the committed baseline."""
    blob = json.loads(report.read_text())
    blob.pop("outcomes", None)
    output_path = baselines_dir() / "current.json"
    _write(output_path, blob)
    typer.echo(f"baseline updated from {report} -> {output_path}")
    typer.echo("commit this file with the change that justified it")


@cli.command("gate")
def gate_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    baseline: Path | None = typer.Option(None, "--baseline"),
):
    """Fail when the report regresses beyond the committed baseline."""
    baseline = baseline or baselines_dir() / "current.json"
    if not baseline.exists():
        typer.echo(f"no baseline at {baseline}; run `baseline` once to establish one")
        raise typer.Exit(1)
    blob = json.loads(baseline.read_text())
    failures = check(
        json.loads(report.read_text()),
        blob,
        tolerance=blob.get("tolerance"),
    )
    if not failures:
        typer.echo("eval gate passed")
        return
    for failure in failures:
        typer.echo(f"FAIL: {failure}")
    raise typer.Exit(1)


if __name__ == "__main__":
    cli()
