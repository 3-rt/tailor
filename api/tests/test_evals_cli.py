import json

from typer.testing import CliRunner

from app.evals.cli import cli

runner = CliRunner()


def test_help_exposes_the_eval_workflow_commands():
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    for command in ("run", "retrieval", "calibrate", "gate", "redact"):
        assert command in result.stdout


def test_redact_removes_generated_answers_from_the_upload(tmp_path):
    report = tmp_path / "latest.json"
    summary = tmp_path / "summary.json"
    report.write_text(
        json.dumps(
            {
                "case_count": 1,
                "outcomes": [
                    {
                        "case_id": "c1",
                        "answer": "private generated answer",
                        "rationales": {"grounding": "supported"},
                    }
                ],
            }
        )
    )

    result = runner.invoke(
        cli,
        ["redact", "--report", str(report), "--out", str(summary)],
    )

    assert result.exit_code == 0
    outcome = json.loads(summary.read_text())["outcomes"][0]
    assert "answer" not in outcome
    assert outcome["rationales"] == {"grounding": "supported"}


def test_label_count_means_cases_not_individual_axis_rows(tmp_path, monkeypatch):
    report = tmp_path / "latest.json"
    report.write_text(
        json.dumps(
            {
                "outcomes": [
                    {
                        "case_id": case_id,
                        "answer": f"answer {case_id}",
                        "citation_count": 1,
                        "unsupported_count": 0,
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
