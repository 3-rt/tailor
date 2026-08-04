import json

from typer.testing import CliRunner

from app.evals.cli import cli

runner = CliRunner()


def test_help_exposes_the_eval_workflow_commands():
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    for command in ("run", "retrieval", "calibrate", "gate", "redact"):
        assert command in result.stdout


def test_redact_uploads_only_allowlisted_aggregate_metrics(tmp_path):
    report = tmp_path / "latest.json"
    summary = tmp_path / "summary.json"
    report.write_text(
        json.dumps(
            {
                "generated_at": "2026-08-01T12:00:00+00:00",
                "model": "claude-opus-5",
                "judge_model": "claude-sonnet-5",
                "evaluates": "draft stage only",
                "case_count": 1,
                "failed_cases": 1,
                "voice_corpus_size": 1,
                "axes": {
                    "grounding": {
                        "mean": 4.0,
                        "min": 4,
                        "max": 4,
                        "n": 1,
                        "rationale": "private aggregate rationale",
                    },
                    "private-axis": {
                        "mean": 5.0,
                        "min": 5,
                        "max": 5,
                        "n": 1,
                    },
                },
                "skipped_axes": ["voice", "private skipped reason"],
                "deterministic": {
                    "answers_with_unsupported_claims": 1,
                    "answers_over_limit": 0,
                    "mean_citations_per_answer": 2.0,
                    "error": "private deterministic error",
                },
                "retrieval": {
                    "case_count": 1,
                    "k": 5,
                    "modes": {
                        "hybrid": {
                            "recall_at_5": 0.8,
                            "per_case": {"private-case-id": 0.8},
                        },
                        "vector": {
                            "recall_at_5": 0.7,
                            "per_case": {"private-case-id": 0.7},
                        },
                        "private-mode": {
                            "recall_at_5": 1.0,
                        },
                    },
                    "delta": 0.1,
                    "error": "private retrieval error",
                },
                "outcomes": [
                    {
                        "case_id": "c1",
                        "answer": "private generated answer",
                        "question": "private question",
                        "requirements": ["private requirement"],
                        "cited_evidence": [
                            {
                                "claim": "private claim",
                                "source_ref": "private-ref",
                                "title": "private title",
                                "content": "private evidence",
                            }
                        ],
                        "unsupported_claims": ["private unsupported claim"],
                        "rationales": {"grounding": "private rationale"},
                        "error": "private model error",
                    }
                ],
                "private_context": "private top-level context",
            }
        )
    )

    result = runner.invoke(
        cli,
        ["redact", "--report", str(report), "--out", str(summary)],
    )

    assert result.exit_code == 0
    assert json.loads(summary.read_text()) == {
        "generated_at": "2026-08-01T12:00:00+00:00",
        "model": "claude-opus-5",
        "judge_model": "claude-sonnet-5",
        "evaluates": "draft stage only",
        "case_count": 1,
        "failed_cases": 1,
        "voice_corpus_size": 1,
        "axes": {
            "grounding": {
                "mean": 4.0,
                "min": 4,
                "max": 4,
                "n": 1,
            }
        },
        "skipped_axes": ["voice"],
        "deterministic": {
            "answers_with_unsupported_claims": 1,
            "answers_over_limit": 0,
            "mean_citations_per_answer": 2.0,
        },
        "retrieval": {
            "case_count": 1,
            "k": 5,
            "modes": {
                "hybrid": {"recall_at_5": 0.8},
                "vector": {"recall_at_5": 0.7},
            },
            "delta": 0.1,
        },
    }


def test_label_count_means_cases_not_individual_axis_rows(tmp_path, monkeypatch):
    report = tmp_path / "latest.json"
    report.write_text(
        json.dumps(
            {
                "outcomes": [
                    {
                        "case_id": case_id,
                        "answer": f"answer {case_id}",
                        "question": f"question {case_id}",
                        "requirements": [f"requirement {case_id}"],
                        "cited_evidence": [
                            {
                                "claim": f"claim {case_id}",
                                "source_ref": f"source {case_id}",
                                "title": f"title {case_id}",
                                "content": f"evidence {case_id}",
                            }
                        ],
                        "unsupported_claims": [f"unsupported {case_id}"],
                        "citation_count": 1,
                        "unsupported_count": 1,
                        "scores": {
                            "grounding": 5,
                            "voice": 4,
                            "coverage": 3,
                        },
                        "error": None,
                    }
                    for case_id in ("c1", "c2")
                ]
            }
        )
    )
    monkeypatch.setattr("app.evals.cli.load_labels", list)
    monkeypatch.setattr("app.evals.cli.labels_dir", lambda: tmp_path)

    result = runner.invoke(
        cli,
        ["label", "--report", str(report), "--count", "2"],
        input="5\n4\n3\n5\n4\n3\n",
    )

    assert result.exit_code == 0
    rows = [
        json.loads(line)
        for line in (tmp_path / "judge_labels.jsonl").read_text().splitlines()
    ]
    assert len(rows) == 6
    assert {row["case_id"] for row in rows} == {"c1", "c2"}
    for context in (
        "question c1",
        "requirement c1",
        "claim c1",
        "source c1",
        "evidence c1",
        "unsupported c1",
    ):
        assert context in result.stdout
