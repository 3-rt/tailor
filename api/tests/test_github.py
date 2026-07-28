import httpx
from sqlalchemy import select

from app.library.embedder import FakeEmbedder
from app.library.github import fetch_repo_docs, import_github
from app.models import LibraryEntry

README = "## Overview\nAn orchestration engine that routes tasks across agents with sampling."
DOC = "## Architecture\nWorkers pull jobs from a queue and persist run state to Postgres always."


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/repos/o/r/readme":
        return httpx.Response(200, text=README)
    if path == "/repos/o/r/contents/docs":
        return httpx.Response(
            200,
            json=[
                {"type": "file", "name": "arch.md", "path": "docs/arch.md", "url": "https://api.github.com/repos/o/r/contents/docs/arch.md"},
                {"type": "file", "name": "logo.png", "path": "docs/logo.png", "url": "https://api.github.com/repos/o/r/contents/docs/logo.png"},
            ],
        )
    if path == "/repos/o/r/contents/docs/arch.md":
        return httpx.Response(200, text=DOC)
    return httpx.Response(404)


def make_client() -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_returns_readme_and_docs_md_only():
    docs = fetch_repo_docs("o/r", client=make_client())
    assert [p for p, _ in docs] == ["README.md", "docs/arch.md"]


def test_import_github_is_unverified(session):
    stats = import_github(session, FakeEmbedder(), "o/r", client=make_client())
    assert stats.imported == 2
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert all(r.source == "github_repo" and not r.verified for r in rows)
    assert all(r.source_ref.startswith("o/r/") for r in rows)


def test_verified_flag_survives_reimport(session):
    import_github(session, FakeEmbedder(), "o/r", client=make_client())
    row = session.execute(select(LibraryEntry)).scalars().first()
    row.verified = True
    session.commit()
    import_github(session, FakeEmbedder(), "o/r", client=make_client())
    kept = session.get(LibraryEntry, row.id)
    assert kept.verified is True
