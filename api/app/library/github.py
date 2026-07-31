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


NOISE_HEADINGS = {
    "prerequisite",
    "prerequisites",
    "requirement",
    "requirements",
    "troubleshooting",
    "installation",
    "install",
    "setup",
    "getting-started",
    "quickstart",
    "quick-start",
    "running",
    "usage",
    "configuration",
    "config",
    "environment-variables",
    "license",
    "contributing",
    "changelog",
    "faq",
    "support",
}
STEP_HEADING = re.compile(r"^step-\d+(?:-|$)")
H2_HEADING = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)
H3_HEADING = re.compile(r"^### +(.+?)\s*$", re.MULTILINE)


def _heading_slug(heading: str) -> str:
    return "-".join(
        re.sub(r"[^a-z0-9]+", " ", heading.casefold()).split()
    )


def _is_noise_heading(heading: str) -> bool:
    slug = _heading_slug(heading)
    return slug in NOISE_HEADINGS or STEP_HEADING.match(slug) is not None


def is_substantive(chunk: Chunk) -> bool:
    """False for setup, boilerplate and troubleshooting sections, which say nothing about Basil.

    The parent `##` is read out of the chunk body rather than taken from its title, because a
    subsection of `## Setup` carries an innocuous heading of its own (`Get the device token`); only
    the real Markdown hierarchy catches everything under a skipped section. This is a noise reducer,
    not a safety boundary: GitHub entries are imported unverified and are not citable until Basil
    approves them.
    """
    parent = H2_HEADING.search(chunk.content)
    current = H3_HEADING.search(chunk.content)
    headings = [
        parent.group(1) if parent else "",
        current.group(1) if current else chunk.title,
    ]
    return not any(_is_noise_heading(heading) for heading in headings)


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
