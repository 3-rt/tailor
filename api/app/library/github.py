import re

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.library.chunker import Chunk, chunk_markdown
from app.library.embedder import Embedder
from app.library.importer import ImportStats, sync_chunks

API = "https://api.github.com"
RAW = {"Accept": "application/vnd.github.raw+json"}


def _client(client: httpx.Client | None) -> httpx.Client:
    if client is not None:
        return client
    headers = {}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return httpx.Client(headers=headers, timeout=30)


def _get(c: httpx.Client, url: str, headers: dict | None = None) -> httpx.Response | None:
    """GET that treats 404 as absence (None) and raises on any other error status."""
    resp = c.get(url, headers=headers)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp


# Setup, prerequisite and troubleshooting sections describe how to run the repo, not what Basil
# built. A draft citing "Step 2: Get the device token" as evidence of engineering work is worse than
# having no second source at all, so they never enter the library. Matching the ref slug rather than
# the title also catches subsections nested under a skipped section.
SKIP_SLUG = re.compile(
    r"(^|-)("
    r"step-\d|prerequisite|prerequisites|requirement|requirements|troubleshooting|"
    r"installation|install|setup|getting-started|quickstart|quick-start|running|usage|"
    r"configuration|config|environment-variables|license|contributing|changelog|faq|support"
    r")(-|$)"
)


def is_substantive(chunk: Chunk) -> bool:
    return SKIP_SLUG.search(chunk.source_ref.rsplit("#", 1)[-1]) is None


def fetch_repo_docs(repo: str, client: httpx.Client | None = None) -> list[tuple[str, str]]:
    """(path, markdown) for the repo README plus every .md file directly under docs/."""
    c = _client(client)
    docs: list[tuple[str, str]] = []
    readme = _get(c, f"{API}/repos/{repo}/readme", headers=RAW)
    if readme is not None:
        docs.append(("README.md", readme.text))
    listing = _get(c, f"{API}/repos/{repo}/contents/docs")
    if listing is not None:
        for item in listing.json():
            if item["type"] == "file" and item["name"].endswith(".md"):
                f = _get(c, item["url"], headers=RAW)
                if f is not None:
                    docs.append((item["path"], f.text))
    return docs


def import_github(
    session: Session, embedder: Embedder, repo: str, client: httpx.Client | None = None
) -> ImportStats:
    chunks: list[Chunk] = []
    for path, text in fetch_repo_docs(repo, client):
        chunks.extend(c for c in chunk_markdown(text, source_prefix=f"{repo}/{path}") if is_substantive(c))
    return sync_chunks(session, embedder, chunks, source="github_repo", verified=False, ref_prefix=f"{repo}/")
