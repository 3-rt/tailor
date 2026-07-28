# Tailor Day 1: Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. In a harness without those skills, execute tasks in order, one at a time, with the same test-first discipline.

**Goal:** A running scaffold (FastAPI + Next.js + Postgres/pgvector + Redis via Docker Compose) with the experience library imported from master.md and one GitHub repo, embedded, and searchable through hybrid retrieval.

**Architecture:** Python API package `api/` owns all backend logic; the library subsystem (chunker, embedder, importers, search) is pure functions plus a thin SQLAlchemy layer so every piece unit-tests without the network. Embeddings hide behind an `Embedder` protocol with a deterministic `FakeEmbedder` for tests and a `VoyageEmbedder` for real runs. Hybrid search is one SQL query: pgvector cosine top-N and Postgres full-text top-N fused with Reciprocal Rank Fusion.

**Tech Stack:** Python 3.12, uv, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, pgvector, httpx, Typer, pytest; Next.js + TypeScript + Tailwind + shadcn; Docker Compose (pgvector/pgvector:pg16, redis:7).

This is plan 1 of 7. Days 2-7 get their own plans, each written after the previous day's code lands. Later tables (jobs, drafts, memories, edits, events) arrive with their features via new Alembic migrations; Day 1 creates only library_entries.

## Global Constraints

- Never use the em dash in any authored file; use a plain dash. Keep Markdown prose paragraphs on one physical line.
- Never invent facts about Basil's experience; source of truth is ~/Documents/Resumes/content/master.md.
- Commit locally after every task; NEVER `git push` to origin (a pre-push hook blocks it). The once-daily gated push (`git push no-mistakes main`) happens only when Basil says the day is done.
- No commit co-author lines.
- Single user, no auth, one Postgres database for app data and vectors (pgvector). Stack is fixed by the spec: FastAPI backend, Next.js + TS + Tailwind + shadcn frontend.
- Auto-ingested GitHub entries are verified=false and must never be citable until Basil verifies them; master.md entries are verified=true by definition.
- Agent-agnostic rule: instructions live in AGENTS.md files; enforcement in git hooks/CI, not harness config.
- All commands below run from the repo root unless a `cd` is shown. Python commands run inside `api/` with `uv run`.

---

### Task 1: API scaffold, health endpoint, Docker Compose

**Files:**
- Create: `api/pyproject.toml`, `api/app/__init__.py`, `api/app/main.py`, `api/app/config.py`, `api/tests/__init__.py`, `api/tests/test_health.py`, `api/Dockerfile`, `docker-compose.yml`, `.env.example`

**Interfaces:**
- Produces: `app.config.settings` (pydantic-settings singleton with `database_url`, `test_database_url`, `redis_url`, `voyage_api_key`, `embedding_model`, `embed_dim`, `fake_embeddings`, `github_library_repo`, `github_token`), FastAPI `app` in `app.main`, compose services `postgres`, `redis`, `api`.

- [ ] **Step 1: Write the failing test**

`api/tests/test_health.py`:

```python
from fastapi.testclient import TestClient

from app.main import app


def test_health():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

- [ ] **Step 2: Create the package and run the test to verify it fails**

`api/pyproject.toml`:

```toml
[project]
name = "tailor-api"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "sqlalchemy>=2.0",
  "psycopg[binary]>=3.2",
  "alembic>=1.13",
  "pgvector>=0.3",
  "pydantic-settings>=2.4",
  "httpx>=0.27",
  "typer>=0.12",
]

[dependency-groups]
dev = ["pytest>=8"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

Run: `cd api && uv sync && uv run pytest tests/test_health.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.main'` (create empty `app/__init__.py` and `tests/__init__.py` first).

- [ ] **Step 3: Write the minimal implementation**

`api/app/config.py`:

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor"
    test_database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor_test"
    redis_url: str = "redis://localhost:6379/0"
    voyage_api_key: str = ""
    embedding_model: str = "voyage-3.5"
    embed_dim: int = 1024
    fake_embeddings: bool = False
    github_library_repo: str = ""
    github_token: str = ""

    model_config = {"env_file": "../.env", "extra": "ignore"}


settings = Settings()
```

`api/app/main.py`:

```python
from fastapi import FastAPI

app = FastAPI(title="Tailor API")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd api && uv run pytest tests/test_health.py -v`
Expected: PASS

- [ ] **Step 5: Write the container and compose files**

`api/Dockerfile`:

```dockerfile
FROM python:3.12-slim
WORKDIR /srv/api
RUN pip install --no-cache-dir uv
COPY pyproject.toml ./
RUN uv pip install --system -r pyproject.toml
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`docker-compose.yml`:

```yaml
services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: tailor
      POSTGRES_PASSWORD: tailor
      POSTGRES_DB: tailor
    ports: ["5432:5432"]
    volumes: ["pgdata:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U tailor"]
      interval: 5s
      timeout: 3s
      retries: 10
  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
  api:
    build: ./api
    environment:
      DATABASE_URL: postgresql+psycopg://tailor:tailor@postgres:5432/tailor
      REDIS_URL: redis://redis:6379/0
    env_file: [".env"]
    ports: ["8000:8000"]
    depends_on:
      postgres: { condition: service_healthy }

volumes:
  pgdata:
```

`.env.example`:

```
VOYAGE_API_KEY=
EMBEDDING_MODEL=voyage-3.5
EMBED_DIM=1024
FAKE_EMBEDDINGS=0
GITHUB_LIBRARY_REPO=
GITHUB_TOKEN=
```

Note for the implementer: verify the embedding model name against docs.voyageai.com when the real key is first used; the code takes it from env so no code change is needed if the current model differs. Copy `.env.example` to `.env` (gitignored in Step 6).

- [ ] **Step 6: Verify the infrastructure comes up**

Run: `cp .env.example .env && docker compose up -d postgres redis && docker compose ps`
Expected: postgres healthy, redis running.

- [ ] **Step 7: Commit**

```bash
printf '%s\n' '.env' '__pycache__/' '.venv/' 'node_modules/' >> .gitignore
git add -A
git commit -m "feat: scaffold FastAPI service with health endpoint and Docker Compose infra"
```

---

### Task 2: Database layer, Alembic, library_entries migration

**Files:**
- Create: `api/app/db.py`, `api/app/models.py`, `api/alembic.ini`, `api/alembic/env.py`, `api/alembic/script.py.mako` (generated), `api/alembic/versions/0001_library_entries.py`, `api/tests/conftest.py`, `api/tests/test_models.py`

**Interfaces:**
- Consumes: `app.config.settings` from Task 1.
- Produces: `app.db.SessionLocal` (sessionmaker) and `app.db.get_session` (FastAPI dependency yielding `sqlalchemy.orm.Session`); `app.models.LibraryEntry` with columns `id: uuid`, `source: str`, `source_ref: str (unique)`, `title: str`, `content: str`, `verified: bool`, `embedding: Vector`, `created_at: datetime`; pytest fixtures `test_engine` and `session` (function-scoped, truncates library_entries).

- [ ] **Step 1: Write conftest and the failing round-trip test**

`api/tests/conftest.py`:

```python
import os

os.environ.setdefault("FAKE_EMBEDDINGS", "1")

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings


@pytest.fixture(scope="session")
def test_engine():
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    dbname = settings.test_database_url.rsplit("/", 1)[-1]
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": dbname}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    admin.dispose()
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(settings.test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(test_engine):
    maker = sessionmaker(bind=test_engine)
    with maker() as s:
        s.execute(text("TRUNCATE library_entries"))
        s.commit()
        yield s
        s.rollback()
```

`api/tests/test_models.py`:

```python
from sqlalchemy import select

from app.config import settings
from app.models import LibraryEntry


def test_library_entry_round_trip(session):
    entry = LibraryEntry(
        source="master_md",
        source_ref="master.md#lattice",
        title="Lattice",
        content="Multi-agent orchestration project.",
        verified=True,
        embedding=[0.1] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    row = session.execute(select(LibraryEntry)).scalar_one()
    assert row.verified is True
    assert len(row.embedding) == settings.embed_dim


def test_verified_defaults_to_false(session):
    entry = LibraryEntry(
        source="github_repo",
        source_ref="o/r/README.md#intro",
        title="intro",
        content="Repo readme.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    assert entry.verified is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_models.py -v` (postgres must be up from Task 1)
Expected: FAIL - no `app.models`, then after models exist, alembic has no migration yet.

- [ ] **Step 3: Write models, db, and the migration**

`api/app/models.py`:

```python
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import settings


class Base(DeclarativeBase):
    pass


class LibraryEntry(Base):
    __tablename__ = "library_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(Text)
    source_ref: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embed_dim))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

`api/app/db.py`:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)


def get_session():
    with SessionLocal() as session:
        yield session
```

Initialize alembic: `cd api && uv run alembic init alembic`, then replace the `run_migrations_online` engine wiring in `api/alembic/env.py` so it reads our settings:

```python
from sqlalchemy import create_engine

from app.config import settings

config = context.config


def run_migrations_offline() -> None:
    context.configure(url=settings.database_url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url") or settings.database_url
    connectable = create_engine(url)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
```

(Keep the file's existing imports of `context`; leave `alembic.ini` `sqlalchemy.url` blank so conftest can inject the test URL.)

`api/alembic/versions/0001_library_entries.py`:

```python
"""library entries"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "library_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute(
        "ALTER TABLE library_entries ADD COLUMN tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || content)) STORED"
    )
    op.execute("CREATE INDEX ix_library_entries_tsv ON library_entries USING gin (tsv)")


def downgrade() -> None:
    op.drop_table("library_entries")
```

No ANN index on the vector column on purpose: the corpus is a few hundred rows, exact scan is correct and simpler. Revisit only if the library grows past tens of thousands of chunks.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_models.py -v`
Expected: PASS (2 tests). Also apply to the dev database: `uv run alembic upgrade head`.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: library_entries schema with pgvector embedding and generated tsvector"
```

---

### Task 3: Markdown chunker

**Files:**
- Create: `api/app/library/__init__.py`, `api/app/library/chunker.py`
- Test: `api/tests/test_chunker.py`

**Interfaces:**
- Produces: `Chunk(title: str, content: str, source_ref: str)` frozen dataclass and `chunk_markdown(text: str, source_prefix: str) -> list[Chunk]`. Splits on `## ` headings; preamble before the first heading becomes an `intro` chunk; chunks shorter than 40 chars are dropped; source_ref is `{source_prefix}#{slug}` with `-2`, `-3` suffixes on duplicate slugs.

- [ ] **Step 1: Write the failing tests**

`api/tests/test_chunker.py`:

```python
from app.library.chunker import chunk_markdown

DOC = """Some intro text that is long enough to keep as its own chunk here.

## Lattice
- Built multi-agent orchestration with Thompson Sampling router
- Shipped DAG workflows

## SolPredict
Solubility prediction for chemistry with classical ML models trained on lab data.

## Tiny
x
"""


def test_chunks_by_heading():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    titles = [c.title for c in chunks]
    assert titles == ["intro", "Lattice", "SolPredict"]


def test_drops_tiny_sections():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    assert all(c.title != "Tiny" for c in chunks)


def test_source_refs_stable_and_unique():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    refs = [c.source_ref for c in chunks]
    assert refs == ["master.md#intro", "master.md#lattice", "master.md#solpredict"]
    assert len(set(refs)) == len(refs)


def test_duplicate_titles_get_suffixes():
    doc = "## Role\n" + ("a" * 50) + "\n## Role\n" + ("b" * 50)
    refs = [c.source_ref for c in chunk_markdown(doc, source_prefix="x.md")]
    assert refs == ["x.md#role", "x.md#role-2"]


def test_content_keeps_heading_and_bullets():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    lattice = next(c for c in chunks if c.title == "Lattice")
    assert lattice.content.startswith("## Lattice")
    assert "Thompson Sampling" in lattice.content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_chunker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.library'`

- [ ] **Step 3: Write the implementation**

`api/app/library/chunker.py`:

```python
import re
from dataclasses import dataclass

MIN_CHUNK_CHARS = 40


@dataclass(frozen=True)
class Chunk:
    title: str
    content: str
    source_ref: str


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def chunk_markdown(text: str, source_prefix: str) -> list[Chunk]:
    """One chunk per ## section; preamble becomes an intro chunk; short sections are dropped."""
    chunks: list[Chunk] = []
    seen: dict[str, int] = {}

    def add(title: str, content: str) -> None:
        slug = _slug(title)
        seen[slug] = seen.get(slug, 0) + 1
        ref = f"{source_prefix}#{slug}" if seen[slug] == 1 else f"{source_prefix}#{slug}-{seen[slug]}"
        chunks.append(Chunk(title=title, content=content, source_ref=ref))

    parts = re.split(r"^## +", text, flags=re.MULTILINE)
    intro = parts[0].strip()
    if len(intro) >= MIN_CHUNK_CHARS:
        add("intro", intro)
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        title, body = title.strip(), body.strip()
        if len(body) >= MIN_CHUNK_CHARS:
            add(title, f"## {title}\n{body}")
    return chunks
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_chunker.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add api/app/library api/tests/test_chunker.py
git commit -m "feat: markdown section chunker with stable unique source refs"
```

---

### Task 4: Embedder protocol, FakeEmbedder, VoyageEmbedder

**Files:**
- Create: `api/app/library/embedder.py`
- Test: `api/tests/test_embedder.py`

**Interfaces:**
- Consumes: `settings` from Task 1.
- Produces: `Embedder` protocol with `embed(texts: list[str]) -> list[list[float]]`; `FakeEmbedder(dim: int | None = None)` deterministic bag-of-words vectors (word overlap yields cosine similarity, so retrieval tests are meaningful offline); `VoyageEmbedder(client: httpx.Client | None = None)`; `get_embedder() -> Embedder` returning Fake when `settings.fake_embeddings` is true or the API key is empty.

- [ ] **Step 1: Write the failing tests**

`api/tests/test_embedder.py`:

```python
import math

import httpx

from app.config import settings
from app.library.embedder import FakeEmbedder, VoyageEmbedder, get_embedder


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def test_fake_is_deterministic_and_normalized():
    e = FakeEmbedder()
    v1, v2 = e.embed(["multi agent orchestration"] * 2)
    assert v1 == v2
    assert len(v1) == settings.embed_dim
    assert math.isclose(sum(x * x for x in v1), 1.0, rel_tol=1e-6)


def test_fake_overlap_beats_disjoint():
    e = FakeEmbedder()
    q, near, far = e.embed(
        ["agent orchestration router", "multi agent orchestration project", "chemistry solubility lab"]
    )
    assert cosine(q, near) > cosine(q, far)


def test_voyage_request_shape():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured.update(json.loads(request.content))
        return httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [0.5] * settings.embed_dim}]}
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = VoyageEmbedder(client=client).embed(["hello"])
    assert captured["model"] == settings.embedding_model
    assert captured["input"] == ["hello"]
    assert len(out[0]) == settings.embed_dim


def test_get_embedder_defaults_to_fake_without_key():
    assert isinstance(get_embedder(), FakeEmbedder)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_embedder.py -v`
Expected: FAIL with `ModuleNotFoundError` on `app.library.embedder`

- [ ] **Step 3: Write the implementation**

`api/app/library/embedder.py`:

```python
import hashlib
import math
import re
from typing import Protocol

import httpx

from app.config import settings


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbedder:
    """Deterministic bag-of-words embedding: each word hashes to a dimension. Word overlap produces cosine similarity, so retrieval logic is testable offline."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or settings.embed_dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            idx = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class VoyageEmbedder:
    """Voyage AI embeddings. Model name comes from EMBEDDING_MODEL; verify it against docs.voyageai.com on first real use."""

    URL = "https://api.voyageai.com/v1/embeddings"
    BATCH = 128

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=30)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.BATCH):
            resp = self.client.post(
                self.URL,
                headers={"Authorization": f"Bearer {settings.voyage_api_key}"},
                json={"model": settings.embedding_model, "input": texts[i : i + self.BATCH]},
            )
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return out


def get_embedder() -> Embedder:
    if settings.fake_embeddings or not settings.voyage_api_key:
        return FakeEmbedder()
    return VoyageEmbedder()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_embedder.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add api/app/library/embedder.py api/tests/test_embedder.py
git commit -m "feat: embedder protocol with deterministic fake and Voyage client"
```

---

### Task 5: master.md importer with idempotent sync

**Files:**
- Create: `api/app/library/importer.py`, `api/tests/fixtures/master_sample.md`
- Test: `api/tests/test_importer.py`

**Interfaces:**
- Consumes: `chunk_markdown`, `Chunk` (Task 3); `Embedder` (Task 4); `LibraryEntry`, `session` fixture (Task 2).
- Produces: `ImportStats(imported: int, deleted: int)` frozen dataclass; `sync_chunks(session, embedder, chunks: list[Chunk], source: str, verified: bool, ref_prefix: str) -> ImportStats` (upsert by source_ref preserving the existing verified flag, delete stale refs under the prefix); `import_master(session, embedder, path: Path) -> ImportStats`.

- [ ] **Step 1: Write the fixture and failing tests**

`api/tests/fixtures/master_sample.md`:

```markdown
## Lattice
- Built multi-agent orchestration with a Thompson Sampling router across DAG workflows
- Persisted run state and streamed progress events to a dashboard

## SolPredict
Solubility prediction for chemistry using classical ML models trained on laboratory data.
```

`api/tests/test_importer.py`:

```python
from pathlib import Path

from sqlalchemy import select

from app.library.embedder import FakeEmbedder
from app.library.importer import import_master
from app.models import LibraryEntry

FIXTURE = Path(__file__).parent / "fixtures" / "master_sample.md"


def test_import_master_marks_verified(session):
    stats = import_master(session, FakeEmbedder(), FIXTURE)
    assert stats.imported == 2
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert {r.source for r in rows} == {"master_md"}
    assert all(r.verified for r in rows)


def test_reimport_is_idempotent(session):
    import_master(session, FakeEmbedder(), FIXTURE)
    stats = import_master(session, FakeEmbedder(), FIXTURE)
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert len(rows) == 2
    assert stats.deleted == 0


def test_removed_sections_are_deleted(session, tmp_path):
    import_master(session, FakeEmbedder(), FIXTURE)
    smaller = tmp_path / "master.md"
    smaller.write_text(FIXTURE.read_text().split("## SolPredict")[0])
    stats = import_master(session, FakeEmbedder(), smaller)
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert [r.title for r in rows] == ["Lattice"]
    assert stats.deleted == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_importer.py -v`
Expected: FAIL with `ModuleNotFoundError` on `app.library.importer`

- [ ] **Step 3: Write the implementation**

`api/app/library/importer.py`:

```python
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.library.chunker import Chunk, chunk_markdown
from app.library.embedder import Embedder
from app.models import LibraryEntry


@dataclass(frozen=True)
class ImportStats:
    imported: int
    deleted: int


def sync_chunks(
    session: Session,
    embedder: Embedder,
    chunks: list[Chunk],
    source: str,
    verified: bool,
    ref_prefix: str,
) -> ImportStats:
    """Upsert by source_ref (existing verified flags survive re-import) and delete stale refs under ref_prefix."""
    if chunks:
        embeddings = embedder.embed([c.content for c in chunks])
        for chunk, emb in zip(chunks, embeddings):
            stmt = (
                insert(LibraryEntry)
                .values(
                    source=source,
                    source_ref=chunk.source_ref,
                    title=chunk.title,
                    content=chunk.content,
                    verified=verified,
                    embedding=emb,
                )
                .on_conflict_do_update(
                    index_elements=["source_ref"],
                    set_={"title": chunk.title, "content": chunk.content, "embedding": emb},
                )
            )
            session.execute(stmt)
    refs = [c.source_ref for c in chunks]
    result = session.execute(
        delete(LibraryEntry).where(
            LibraryEntry.source_ref.like(f"{ref_prefix}%"),
            LibraryEntry.source_ref.notin_(refs) if refs else true(),
        )
    )
    session.commit()
    return ImportStats(imported=len(chunks), deleted=result.rowcount)


def import_master(session: Session, embedder: Embedder, path: Path) -> ImportStats:
    chunks = chunk_markdown(path.read_text(), source_prefix="master.md")
    return sync_chunks(session, embedder, chunks, source="master_md", verified=True, ref_prefix="master.md#")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_importer.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add api/app/library/importer.py api/tests/test_importer.py api/tests/fixtures
git commit -m "feat: idempotent master.md library import with verified entries"
```

---

### Task 6: GitHub repo connector

**Files:**
- Create: `api/app/library/github.py`
- Test: `api/tests/test_github.py`

**Interfaces:**
- Consumes: `chunk_markdown` (Task 3), `sync_chunks`, `ImportStats` (Task 5), `Embedder` (Task 4), `settings` (Task 1).
- Produces: `fetch_repo_docs(repo: str, client: httpx.Client | None = None) -> list[tuple[str, str]]` returning (path, markdown) for README plus every .md directly under docs/; `import_github(session, embedder, repo: str, client=None) -> ImportStats` storing entries as source `github_repo`, verified=False, ref prefix `{repo}/`.

- [ ] **Step 1: Write the failing tests**

`api/tests/test_github.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_github.py -v`
Expected: FAIL with `ModuleNotFoundError` on `app.library.github`

- [ ] **Step 3: Write the implementation**

`api/app/library/github.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_github.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add api/app/library/github.py api/tests/test_github.py
git commit -m "feat: GitHub repo connector importing unverified library entries"
```

---

### Task 7: Hybrid search (vector + full-text, RRF fusion) and API endpoint

**Files:**
- Create: `api/app/library/search.py`
- Modify: `api/app/main.py` (add the search route)
- Test: `api/tests/test_search.py`

**Interfaces:**
- Consumes: `Embedder`/`get_embedder` (Task 4), `get_session` (Task 2), seeded entries via `sync_chunks` (Task 5).
- Produces: `SearchResult(entry_id: str, title: str, snippet: str, source: str, verified: bool, score: float)` frozen dataclass; `search_library(session, embedder, query: str, k: int = 8) -> list[SearchResult]`; `GET /library/search?q=...&k=8` returning the list as JSON.

- [ ] **Step 1: Write the failing tests**

`api/tests/test_search.py`:

```python
from fastapi.testclient import TestClient

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.library.search import search_library
from app.main import app


def seed(session):
    chunks = [
        Chunk("Lattice", "## Lattice\nMulti agent orchestration with a Thompson Sampling router and DAG workflows.", "master.md#lattice"),
        Chunk("SolPredict", "## SolPredict\nSolubility prediction for chemistry with classical machine learning models.", "master.md#solpredict"),
        Chunk("Hermes", "## Hermes\nBrowser automation project using Stagehand for form filling tasks.", "master.md#hermes"),
    ]
    sync_chunks(session, FakeEmbedder(), chunks, source="master_md", verified=True, ref_prefix="master.md#")


def test_vector_overlap_ranks_first(session):
    seed(session)
    results = search_library(session, FakeEmbedder(), "multi agent orchestration router")
    assert results[0].title == "Lattice"
    assert results[0].verified is True


def test_full_text_finds_exact_term(session):
    seed(session)
    results = search_library(session, FakeEmbedder(), "Stagehand")
    assert results[0].title == "Hermes"


def test_k_limits_results(session):
    seed(session)
    assert len(search_library(session, FakeEmbedder(), "project", k=2)) <= 2


def test_search_endpoint_shape(session):
    seed(session)
    client = TestClient(app)
    resp = client.get("/library/search", params={"q": "orchestration"})
    assert resp.status_code == 200
    body = resp.json()
    assert body and {"entry_id", "title", "snippet", "source", "verified", "score"} <= set(body[0])
```

Note: the endpoint test hits the dev database through `get_session`, while `session` seeds the test database. Override the dependency inside the test file so both use the test engine:

```python
import pytest
from sqlalchemy.orm import sessionmaker

from app.db import get_session


@pytest.fixture(autouse=True)
def _override_session(test_engine, session):
    def use_test_session():
        yield session

    app.dependency_overrides[get_session] = use_test_session
    yield
    app.dependency_overrides.clear()
```

(Place the fixture above the tests in the same file.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_search.py -v`
Expected: FAIL with `ModuleNotFoundError` on `app.library.search`

- [ ] **Step 3: Write the implementation**

`api/app/library/search.py`:

```python
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

RRF_K = 60
CANDIDATES = 20

SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
    FROM library_entries
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :cand
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, plainto_tsquery('english', :q)) DESC) AS r
    FROM library_entries
    WHERE tsv @@ plainto_tsquery('english', :q)
    LIMIT :cand
)
SELECT e.id, e.title, e.content, e.source, e.verified,
       COALESCE(1.0 / (:rrf + vec.r), 0) + COALESCE(1.0 / (:rrf + fts.r), 0) AS score
FROM library_entries e
LEFT JOIN vec ON vec.id = e.id
LEFT JOIN fts ON fts.id = e.id
WHERE vec.id IS NOT NULL OR fts.id IS NOT NULL
ORDER BY score DESC
LIMIT :k
"""


@dataclass(frozen=True)
class SearchResult:
    entry_id: str
    title: str
    snippet: str
    source: str
    verified: bool
    score: float


def search_library(session: Session, embedder: Embedder, query: str, k: int = 8) -> list[SearchResult]:
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL), {"qvec": str(qvec), "q": query, "cand": CANDIDATES, "rrf": RRF_K, "k": k}
    ).all()
    return [
        SearchResult(str(r.id), r.title, r.content[:300], r.source, r.verified, float(r.score))
        for r in rows
    ]
```

Add to `api/app/main.py`:

```python
from dataclasses import asdict

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library


@app.get("/library/search")
def library_search(q: str, k: int = 8, session: Session = Depends(get_session)) -> list[dict]:
    return [asdict(r) for r in search_library(session, get_embedder(), q, k)]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest -v`
Expected: PASS (full suite, all tasks so far)

- [ ] **Step 5: Commit**

```bash
git add api/app/library/search.py api/app/main.py api/tests/test_search.py
git commit -m "feat: hybrid RRF search over pgvector and full-text with API endpoint"
```

---

### Task 8: CLI, verification command, web scaffold, end-to-end smoke

**Files:**
- Create: `api/app/cli.py`, `web/` (via create-next-app), replace `web/src/app/page.tsx`
- Modify: `docker-compose.yml` (add web service)
- Test: `api/tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `python -m app.cli` Typer app with commands `import-master --path`, `import-github [--repo]`, `list-unverified`, `verify --source SOURCE | --id ID`, `search QUERY`; compose service `web` on port 3000 showing API health.

- [ ] **Step 1: Write the failing CLI tests**

`api/tests/test_cli.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd api && uv run pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError` on `app.cli`

- [ ] **Step 3: Write the CLI**

`api/app/cli.py`:

```python
from pathlib import Path

import typer
from sqlalchemy import select, update

from app.config import settings
from app.db import SessionLocal
from app.library.embedder import get_embedder
from app.library.github import import_github as import_github_fn
from app.library.importer import import_master as import_master_fn
from app.library.search import search_library
from app.models import LibraryEntry

cli = typer.Typer(help="Tailor library management")


@cli.command("import-master")
def import_master(path: Path = typer.Option(..., "--path")):
    """Import the verified experience library from master.md."""
    with SessionLocal() as session:
        stats = import_master_fn(session, get_embedder(), path)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")


@cli.command("import-github")
def import_github(repo: str = typer.Option("", "--repo")):
    """Import README and docs/*.md from a GitHub repo as unverified entries."""
    repo = repo or settings.github_library_repo
    if not repo:
        typer.echo("pass --repo or set GITHUB_LIBRARY_REPO")
        raise typer.Exit(1)
    with SessionLocal() as session:
        stats = import_github_fn(session, get_embedder(), repo)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")


@cli.command("list-unverified")
def list_unverified():
    """Show entries awaiting Basil's verification."""
    with SessionLocal() as session:
        rows = session.execute(
            select(LibraryEntry).where(LibraryEntry.verified.is_(False))
        ).scalars().all()
        for r in rows:
            typer.echo(f"{r.id}  {r.source_ref}")
    typer.echo(f"{len(rows)} unverified")


@cli.command("verify")
def verify(source: str = typer.Option("", "--source"), entry_id: str = typer.Option("", "--id")):
    """Mark entries citable after reviewing them. Requires --source or --id."""
    if not source and not entry_id:
        typer.echo("pass --source or --id")
        raise typer.Exit(1)
    with SessionLocal() as session:
        stmt = update(LibraryEntry).values(verified=True)
        stmt = stmt.where(LibraryEntry.id == entry_id) if entry_id else stmt.where(LibraryEntry.source == source)
        n = session.execute(stmt).rowcount
        session.commit()
    typer.echo(f"verified {n}")


@cli.command("search")
def search(query: str):
    """Hybrid search over the library."""
    with SessionLocal() as session:
        for r in search_library(session, get_embedder(), query):
            flag = "" if r.verified else "  [UNVERIFIED]"
            typer.echo(f"{r.score:.4f}  {r.title}{flag}")


if __name__ == "__main__":
    cli()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd api && uv run pytest tests/test_cli.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Scaffold the web app**

Run from repo root:

```bash
npx create-next-app@latest web --typescript --tailwind --eslint --app --src-dir --no-import-alias --use-npm
cd web && npx shadcn@latest init -d && cd ..
```

Replace `web/src/app/page.tsx`:

```tsx
export default async function Home() {
  const base = process.env.API_URL ?? "http://localhost:8000";
  let status = "unreachable";
  try {
    const res = await fetch(`${base}/health`, { cache: "no-store" });
    status = (await res.json()).status;
  } catch {}
  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-3xl font-semibold">Tailor</h1>
        <p className="mt-2 text-sm text-neutral-500">API: {status}</p>
      </div>
    </main>
  );
}
```

Add to `docker-compose.yml` under `services:`:

```yaml
  web:
    image: node:22-slim
    working_dir: /srv/web
    volumes: ["./web:/srv/web"]
    command: sh -c "npm install && npm run dev"
    environment:
      API_URL: http://api:8000
    ports: ["3000:3000"]
```

- [ ] **Step 6: End-to-end smoke test**

```bash
docker compose up -d --build
cd api
uv run alembic upgrade head
uv run python -m app.cli import-master --path ~/Documents/Resumes/content/master.md
uv run python -m app.cli import-github --repo <the repo Basil picked, e.g. from GITHUB_LIBRARY_REPO>
uv run python -m app.cli list-unverified
uv run python -m app.cli search "multi agent orchestration"
curl "http://localhost:8000/library/search?q=orchestration"
```

Expected: imports report nonzero counts, search returns ranked titles with the most relevant first, curl returns JSON, and http://localhost:3000 shows "Tailor / API: ok". If FAKE_EMBEDDINGS=0 and VOYAGE_API_KEY is set, this exercises real embeddings; otherwise the fake keeps everything working offline.

- [ ] **Step 7: Run the full test suite, then commit**

Run: `cd api && uv run pytest -v`
Expected: PASS (all tests)

```bash
git add -A
git commit -m "feat: library CLI with verification gate, web scaffold, compose web service"
```

---

## Done means

All tasks committed locally; `docker compose up` brings up postgres, redis, api, web; master.md and one GitHub repo are imported; `GET /library/search` returns sensible hybrid results; unverified GitHub entries are visible and verifiable via CLI. Day 1 of the spec (section 7) is complete. Do not push; Basil triggers the once-daily `git push no-mistakes main` when he calls the day done.
