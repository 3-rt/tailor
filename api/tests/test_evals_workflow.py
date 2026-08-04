import os
import pathlib
import subprocess

import yaml

WORKFLOW = pathlib.Path(__file__).parents[2] / ".github" / "workflows" / "evals.yml"


def _run_configuration_check(tmp_path, *, event: str, configured: bool):
    workflow = yaml.safe_load(WORKFLOW.read_text())
    step = next(
        (
            candidate
            for candidate in workflow["jobs"]["evals"]["steps"]
            if candidate.get("name") == "Check eval configuration"
        ),
        {"run": ""},
    )
    output = tmp_path / "github-output"
    secret = "configured-for-test" if configured else ""
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        capture_output=True,
        check=False,
        text=True,
        env={
            "PATH": os.environ["PATH"],
            "GITHUB_EVENT_NAME": event,
            "GITHUB_OUTPUT": str(output),
            "ANTHROPIC_API_KEY": secret,
            "VOYAGE_API_KEY": secret,
            "TAILOR_EVAL_CORPUS": secret,
        },
    )
    values = dict(
        line.split("=", 1)
        for line in output.read_text().splitlines()
    ) if output.exists() else {}
    return result, values


def test_a_secretless_pull_request_skips_the_paid_eval(tmp_path):
    result, values = _run_configuration_check(
        tmp_path,
        event="pull_request",
        configured=False,
    )

    assert result.returncode == 0
    assert values.get("enabled") == "false"


def test_a_secretless_manual_eval_fails_as_misconfigured(tmp_path):
    result, values = _run_configuration_check(
        tmp_path,
        event="workflow_dispatch",
        configured=False,
    )

    assert result.returncode != 0
    assert "enabled" not in values


def test_a_complete_eval_configuration_enables_the_paid_eval(tmp_path):
    result, values = _run_configuration_check(
        tmp_path,
        event="pull_request",
        configured=True,
    )

    assert result.returncode == 0
    assert values.get("enabled") == "true"
