import httpx
import pytest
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


def test_fetch_failure_aborts_import_keeping_entries(session):
    import_github(session, FakeEmbedder(), "o/r", client=make_client())

    def rate_limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    failing = httpx.Client(transport=httpx.MockTransport(rate_limited))
    with pytest.raises(httpx.HTTPStatusError):
        import_github(session, FakeEmbedder(), "o/r", client=failing)
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert len(rows) == 2


def test_verified_flag_survives_reimport(session):
    import_github(session, FakeEmbedder(), "o/r", client=make_client())
    row = session.execute(select(LibraryEntry)).scalars().first()
    row.verified = True
    session.commit()
    import_github(session, FakeEmbedder(), "o/r", client=make_client())
    kept = session.get(LibraryEntry, row.id)
    assert kept.verified is True


NOISY_README = """## Architecture
Workers pull jobs from a durable queue and persist run state to Postgres on every node boundary.

### Configuration-driven routing
Routing policy is configured independently for every agent pool and selected at runtime.

### Configuration
Set ROUTER_MODE in the environment before starting the process locally.

## Prerequisites
You need Node 22 and a running Postgres instance before any of the following will work at all.

## Setup

### Step 2: Get the device token
Open the settings page, copy the device token, and paste it into your local environment file.

### Local environment - *Docker*
Run Docker Compose, copy the example environment file, and start every service locally.

### Troubleshooting
If the socket refuses to connect, check that the gateway prefix matches the one in your config.

## Tech Stack
TypeScript on the relay, React on the dashboard, SQLite for run state, Vitest across both sides.
"""


def noisy_client() -> httpx.Client:
    def noisy(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/o/r/readme":
            return httpx.Response(200, text=NOISY_README)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(noisy))


def test_setup_sections_are_not_imported(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    titles = {r.title for r in session.execute(select(LibraryEntry)).scalars().all()}
    assert titles == {
        "Architecture",
        "Configuration-driven routing",
        "Tech Stack",
    }


def test_filter_reaches_subsections_of_a_skipped_section(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    refs = [r.source_ref for r in session.execute(select(LibraryEntry)).scalars().all()]
    assert not any("get-the-device-token" in ref for ref in refs)


def test_substantive_heading_containing_a_noise_word_is_retained(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    titles = {r.title for r in session.execute(select(LibraryEntry)).scalars().all()}
    assert "Configuration-driven routing" in titles


def test_exact_noise_subheading_under_substantive_parent_is_dropped(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    titles = {r.title for r in session.execute(select(LibraryEntry)).scalars().all()}
    assert "Configuration" not in titles


def test_project_shaped_subheading_under_setup_is_dropped(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    titles = {r.title for r in session.execute(select(LibraryEntry)).scalars().all()}
    assert "Local environment" not in titles
