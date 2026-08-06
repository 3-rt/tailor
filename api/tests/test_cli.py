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


def test_import_master_s3_reports_counts_and_never_echoes_content(monkeypatch):
    """The deployed seed path. Bucket and key are operational identifiers; content is not."""
    import app.cli as cli_module
    from app.library import s3 as s3_module

    secret = "# Master\n\n## Projects\n\n### Lattice - *TypeScript*\n\nPHONE 647-555-0100\n"
    captured = {}

    class FakeBody:
        def read(self, amount=None):
            return secret.encode()

    class FakeClient:
        def get_object(self, Bucket, Key):
            captured["args"] = (Bucket, Key)
            return {"Body": FakeBody(), "ContentLength": len(secret.encode())}

    class FakeBoto:
        @staticmethod
        def client(_service):
            return FakeClient()

    monkeypatch.setitem(__import__("sys").modules, "boto3", FakeBoto)
    monkeypatch.setattr(
        cli_module,
        "import_master_text",
        lambda *_a, **_k: s3_module and ImportStatsStub(imported=7, deleted=1),
    )
    monkeypatch.setattr(cli_module, "get_embedder", lambda: None)

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    monkeypatch.setattr(cli_module, "SessionLocal", lambda: FakeSession())

    result = CliRunner().invoke(
        cli_module.cli,
        ["import-master-s3", "--bucket", "seed-bucket", "--key", "master.md"],
    )

    assert result.exit_code == 0, result.output
    assert captured["args"] == ("seed-bucket", "master.md")
    assert "imported 7, deleted 1" in result.output
    # The object is Basil's resume and this output goes to CloudWatch.
    assert "647-555-0100" not in result.output
    assert "Lattice" not in result.output


class ImportStatsStub:
    def __init__(self, imported, deleted):
        self.imported = imported
        self.deleted = deleted
