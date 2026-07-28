from sqlalchemy import select
from typer.testing import CliRunner

import app.cli as cli_mod
from app.models import LibraryEntry

runner = CliRunner()


def test_verify_by_source(session, monkeypatch):
    entry = LibraryEntry(
        source="github_repo",
        source_ref="o/r/README.md#overview",
        title="Overview",
        content="Repo overview content that is long enough.",
        embedding=[0.0] * 1024,
    )
    session.add(entry)
    session.commit()

    class FakeMaker:
        def __call__(self):
            return session

        def __enter__(self):
            return session

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(cli_mod, "SessionLocal", lambda: FakeMaker())
    result = runner.invoke(cli_mod.cli, ["verify", "--source", "github_repo"])
    assert result.exit_code == 0
    assert "verified 1" in result.output
    assert session.execute(select(LibraryEntry)).scalar_one().verified is True


def test_verify_requires_a_filter():
    result = runner.invoke(cli_mod.cli, ["verify"])
    assert result.exit_code == 1
