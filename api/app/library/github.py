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


def fetch_repo_docs(repo: str, client: httpx.Client | None = None) -> list[tuple[str, str]]:
    """(path, markdown) for the repo README plus every .md file directly under docs/."""
    c = _client(client)
    docs: list[tuple[str, str]] = []
    readme = c.get(f"{API}/repos/{repo}/readme", headers=RAW)
    if readme.status_code == 200:
        docs.append(("README.md", readme.text))
    listing = c.get(f"{API}/repos/{repo}/contents/docs")
    if listing.status_code == 200:
        for item in listing.json():
            if item["type"] == "file" and item["name"].endswith(".md"):
                f = c.get(item["url"], headers=RAW)
                if f.status_code == 200:
                    docs.append((item["path"], f.text))
    return docs


def import_github(
    session: Session, embedder: Embedder, repo: str, client: httpx.Client | None = None
) -> ImportStats:
    chunks: list[Chunk] = []
    for path, text in fetch_repo_docs(repo, client):
        chunks.extend(chunk_markdown(text, source_prefix=f"{repo}/{path}"))
    return sync_chunks(session, embedder, chunks, source="github_repo", verified=False, ref_prefix=f"{repo}/")
