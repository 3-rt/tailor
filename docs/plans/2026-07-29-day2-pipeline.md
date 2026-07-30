# Day 2: LangGraph Pipeline v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Implementation record:** The task snippets preserve the approved starting point. Current runtime contracts are owned by the implementation and its tests, including review fixes made after each task commit.

**Goal:** A job posting pasted as a URL or raw text runs through a checkpointed two-stage agent pipeline (ingest -> research) on a background worker, streaming live progress to a bare web page.

**Architecture:** A LangGraph `StateGraph` holds two nodes. Each node is deterministic Python with focused Claude calls: `ingest` uses one structured-output call to extract JD fields, while `research` uses a bounded server-side web search call followed by a structured-output call that shapes the company brief. A typed `JobState` (Pydantic) flows through the graph and is written to `jobs.state` as JSONB after every node, so a crashed run resumes at the failed node rather than restarting. Every node boundary appends a row to an append-only `events` table carrying token counts and duration; that table is both the SSE replay log and the source the Day 7 cost/latency numbers are derived from. The API enqueues job IDs onto Redis and returns immediately; a separate worker process claims them and executes the graph.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, LangGraph, Redis, the Anthropic SDK (`claude-opus-5`), pytest, Next.js 16 (App Router).

## Global Constraints

- Model ID is exactly `claude-opus-5`. Never append a date suffix.
- `temperature`, `top_p`, `top_k`, and `thinking: {type: "enabled", budget_tokens: N}` all return 400 on `claude-opus-5`. Never send them.
- Thinking is ON by default on `claude-opus-5`, and `max_tokens` caps thinking plus response text together. Size `max_tokens` with headroom.
- Check `response.stop_reason == "refusal"` before reading `response.content` on every Claude call. Reading `content[0]` unconditionally crashes on a refusal.
- Web search tool type is `web_search_20260209` with name `web_search`. Do not also declare a `code_execution` tool alongside it; dynamic filtering is built in.
- A `web_search_tool_result` block's `.content` is a **list** on success and a **dict/object** on error (HTTP is still 200). Branch on the type before iterating.
- Server-side tool loops can return `stop_reason == "pause_turn"`. Resume by re-sending with the assistant turn appended; cap resumes.
- No em dashes anywhere, in code comments, docstrings, or prose. Use a plain dash.
- Markdown prose paragraphs stay on one physical line.
- Tests must not make real network calls. Every Claude call in tests goes through an injected fake.
- `ruff check .` must pass. Do not run `ruff format` (the repo has not adopted it; see docs/notes/backlog.md).

---

## Execution protocol

Basil's instruction, 2026-07-29: execute this plan **inline in a single session, with no subagents**. He is leaving it running unattended. He does not care how long it takes; he does care about token cost. **Optimize for tokens, not speed.**

**Never call the Agent tool for any task in this plan.** A subagent starts cold and re-derives context that is already written down here, which is the expensive path. Type the code that is already in this document.

### Working rules

1. **One task at a time, top to bottom.** Do not read ahead to later tasks. Do not batch tasks.
2. **This plan is the source of truth for the code.** Write what is written here rather than re-deriving or improving it mid-flight. If a piece of it is genuinely wrong, fix it, note the fix in one line of the commit body, and keep going.
3. **Read narrowly.** Open only the file you are about to edit, and use `offset`/`limit` when you need one region of a long file. Never re-read a file you just edited; `Edit` fails loudly if it did not apply.
4. **Do not re-read the background docs.** `docs/CONTEXT.md`, `docs/specs/`, and the `claude-api` skill have already been distilled into Global Constraints above and into each task. Re-reading them buys nothing and costs a lot.
5. **Run the narrowest check that proves the step**: `cd api && uv run pytest tests/test_<name>.py -q`. Run the full suite and `ruff check .` only at a task's final step.
6. **Keep command output small.** Pipe noisy commands through `tail`. Never `cat` a file to read it; use the Read tool.
7. **Batch independent tool calls** into one message.
8. **Keep prose short.** At most two sentences to the user per completed task. No narration between steps, no restating the plan back.
9. **Tick the checkbox** (`- [ ]` to `- [x]`) as you finish each step, and include the plan file in that task's commit. This is the resume mechanism, so do not skip it.
10. **Commit at every task boundary**, using the commit command written in the task. Never leave a task half-committed.
11. **Do not push to origin.** One gated push at the end of the day (see Day 2 close-out).

### If you are resuming a compacted or fresh session

Read `docs/notes/day2-startup.md`, then this file. The first unticked `- [ ]` is the next step; everything above it is committed and working. Run `cd api && uv run pytest -q` once to confirm the baseline is green, then continue from that step. Do not restart from Task 1 and do not re-verify completed tasks.

### If you get blocked

Stop. Write what you tried and what failed into `docs/notes/day2-blockers.md`, commit it, and say so in one sentence. Do not retry the same failing approach more than twice, and do not go exploring for a workaround. Basil will read the blocker file when he is back.

---

### Task 1: jobs and events tables

**Files:**
- Create: `api/alembic/versions/0002_jobs_and_events.py`
- Modify: `api/app/models.py` (append after `LibraryEntry`)
- Modify: `api/tests/conftest.py:37` (truncate the new tables between tests)
- Test: `api/tests/test_models.py` (append)

**Interfaces:**
- Consumes: `Base` from `app.models`.
- Produces: `Job` (columns `id: uuid`, `status: str`, `source_kind: str`, `source_value: str`, `company: str | None`, `role: str | None`, `state: dict`, `created_at`, `updated_at`) and `Event` (columns `id: int` bigserial, `job_id: uuid`, `type: str`, `node: str | None`, `data: dict`, `input_tokens: int | None`, `output_tokens: int | None`, `cache_read_tokens: int | None`, `cache_write_tokens: int | None`, `web_searches: int | None`, `duration_ms: int | None`, `created_at`).

`Event.id` is a monotonic bigserial rather than a UUID on purpose: it is the SSE replay cursor, and clients resume with `after_id`. Token columns are nullable because only node-completion events carry usage.

- [x] **Step 1: Write the failing test**

Append to `api/tests/test_models.py`:

```python
def test_job_and_event_round_trip(session):
    job = Job(status="saved", source_kind="text", source_value="Senior Engineer at Acme")
    session.add(job)
    session.flush()

    session.add(Event(job_id=job.id, type="run.started", data={"note": "hello"}))
    session.add(
        Event(
            job_id=job.id,
            type="node.finished",
            node="ingest",
            data={},
            input_tokens=120,
            output_tokens=40,
            duration_ms=1500,
        )
    )
    session.commit()

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [e.type for e in events] == ["run.started", "node.finished"]
    assert events[1].id > events[0].id, "event ids must be monotonic to act as an SSE cursor"
    assert events[1].input_tokens == 120
    assert job.status == "saved"
    assert job.state == {}


def test_job_state_stores_nested_json(session):
    job = Job(
        status="researched",
        source_kind="url",
        source_value="https://example.com/jobs/1",
        state={"parsed": {"company": "Acme", "questions": [{"text": "Why us?", "word_limit": 200}]}},
    )
    session.add(job)
    session.commit()
    session.expire(job)

    assert job.state["parsed"]["questions"][0]["word_limit"] == 200
```

Add the imports the file needs at its top: `from sqlalchemy import select` and extend the existing `app.models` import to include `Event` and `Job`.

- [x] **Step 2: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_models.py -v`
Expected: FAIL with `ImportError: cannot import name 'Job' from 'app.models'`

- [x] **Step 3: Add the models**

Append to `api/app/models.py`:

```python
class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(Text, default="saved", server_default="saved")
    source_kind: Mapped[str] = mapped_column(Text)
    source_value: Mapped[str] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Event(Base):
    """Append-only run log. Powers SSE replay, and is the source the cost and latency numbers are derived from."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(Text)
    node: Mapped[str | None] = mapped_column(Text, nullable=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cache_read_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cache_write_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    web_searches: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

Extend the SQLAlchemy imports at the top of the file to `from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Text, func` and add `from sqlalchemy.dialects.postgresql import JSONB, UUID`.

- [x] **Step 4: Write the migration**

Create `api/alembic/versions/0002_jobs_and_events.py`:

```python
"""jobs and events"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="saved"),
        sa.Column("source_kind", sa.Text(), nullable=False),
        sa.Column("source_value", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=True),
        sa.Column("state", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_jobs_status", "jobs", ["status"])
    # Duplicate detection at ingest keys on company + role (spec section 2.1).
    op.create_index("ix_jobs_company_role", "jobs", ["company", "role"])

    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("node", sa.Text(), nullable=True),
        sa.Column("data", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=True),
        sa.Column("web_searches", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    # SSE replay reads events for one job after a cursor id.
    op.create_index("ix_events_job_id_id", "events", ["job_id", "id"])


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("jobs")
```

- [x] **Step 5: Truncate the new tables between tests**

In `api/tests/conftest.py`, replace the truncate line inside the `session` fixture:

```python
        s.execute(text("TRUNCATE library_entries, events, jobs RESTART IDENTITY CASCADE"))
```

`RESTART IDENTITY` resets the `events.id` sequence so cursor assertions are stable across tests.

- [x] **Step 6: Run the tests**

Run: `cd api && uv run pytest tests/test_models.py -v`
Expected: PASS. The `test_engine` fixture runs `alembic upgrade head`, which picks up `0002`.

- [x] **Step 7: Apply the migration to the dev database and commit**

```bash
cd api && uv run alembic upgrade head
uv run pytest -q && uv run ruff check .
git add api/alembic/versions/0002_jobs_and_events.py api/app/models.py api/tests/conftest.py api/tests/test_models.py
git commit -m "feat: jobs and events tables with monotonic event cursor"
```

---

### Task 2: typed JobState

**Files:**
- Create: `api/app/pipeline/__init__.py` (empty)
- Create: `api/app/pipeline/state.py`
- Test: `api/tests/test_state.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `Question(text: str, word_limit: int | None, char_limit: int | None)`, `ParsedJD(company: str, role: str, location: str | None, requirements: list[str], questions: list[Question])`, `ResearchBrief(summary: str, product: str | None, funding: str | None, stack: list[str], recent_news: list[str], sources: list[str])`, `JobState(job_id: str, source_kind: str, source_value: str, parsed: ParsedJD | None, brief: ResearchBrief | None, failed_node: str | None, error: str | None)`. `JobState.model_dump(mode="json")` produces the dict written to `jobs.state`; `JobState.model_validate(dict)` reads it back.

- [x] **Step 1: Write the failing test**

Create `api/tests/test_state.py`:

```python
import pytest
from pydantic import ValidationError

from app.pipeline.state import JobState, ParsedJD, Question, ResearchBrief


def test_state_round_trips_through_json():
    """jobs.state is JSONB, so the checkpoint has to survive a dump and load unchanged."""
    state = JobState(
        job_id="11111111-1111-1111-1111-111111111111",
        source_kind="text",
        source_value="Senior Engineer at Acme",
        parsed=ParsedJD(
            company="Acme",
            role="Senior Engineer",
            location="Remote",
            requirements=["Python", "Postgres"],
            questions=[Question(text="Why us?", word_limit=200)],
        ),
        brief=ResearchBrief(
            summary="Acme builds widgets.",
            product="Widgets",
            funding="Series B",
            stack=["Python"],
            recent_news=["Raised $50M"],
            sources=["https://example.com"],
        ),
    )

    restored = JobState.model_validate(state.model_dump(mode="json"))
    assert restored == state
    assert restored.parsed.questions[0].word_limit == 200


def test_state_starts_empty():
    state = JobState(job_id="x", source_kind="url", source_value="https://example.com/j/1")
    assert state.parsed is None
    assert state.brief is None
    assert state.failed_node is None


def test_question_limits_are_optional():
    q = Question(text="Tell us about yourself")
    assert q.word_limit is None and q.char_limit is None


def test_parsed_jd_requires_company_and_role():
    with pytest.raises(ValidationError):
        ParsedJD(role="Engineer", requirements=[], questions=[])


def test_source_kind_is_constrained():
    with pytest.raises(ValidationError):
        JobState(job_id="x", source_kind="carrier_pigeon", source_value="v")
```

- [x] **Step 2: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_state.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline'`

- [x] **Step 3: Write the state module**

Create `api/app/pipeline/__init__.py` as an empty file, then `api/app/pipeline/state.py`:

```python
from typing import Literal

from pydantic import BaseModel, Field

SourceKind = Literal["url", "text"]


class Question(BaseModel):
    """An application question. Limits are what the posting states; drafts must respect them (spec section 2.4)."""

    text: str
    word_limit: int | None = None
    char_limit: int | None = None


class ParsedJD(BaseModel):
    company: str
    role: str
    location: str | None = None
    requirements: list[str] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)


class ResearchBrief(BaseModel):
    summary: str
    product: str | None = None
    funding: str | None = None
    stack: list[str] = Field(default_factory=list)
    recent_news: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class JobState(BaseModel):
    """Flows through the graph and is checkpointed to jobs.state after every node.

    Later stages (tailor, draft) add fields here; nothing outside the pipeline should mutate it.
    """

    job_id: str
    source_kind: SourceKind
    source_value: str
    parsed: ParsedJD | None = None
    brief: ResearchBrief | None = None
    failed_node: str | None = None
    error: str | None = None
```

- [x] **Step 4: Run the tests**

Run: `cd api && uv run pytest tests/test_state.py -v`
Expected: PASS, 5 tests.

- [x] **Step 5: Commit**

```bash
git add api/app/pipeline api/tests/test_state.py
git commit -m "feat: typed JobState that round-trips through JSONB"
```

---

### Task 3: event recorder

**Files:**
- Create: `api/app/pipeline/events.py`
- Test: `api/tests/test_events.py`

**Interfaces:**
- Consumes: `Event`, `Job` from `app.models`.
- Produces: `Usage(input_tokens: int, output_tokens: int, cache_read_tokens: int, cache_write_tokens: int, web_searches: int)` with `Usage.from_response(resp) -> Usage` and `Usage.zero() -> Usage`; `record_event(session, job_id, type, node=None, data=None, usage=None, duration_ms=None) -> Event`; `save_checkpoint(session, state, status) -> None`.

`save_checkpoint` writes `JobState` into `jobs.state` and updates `jobs.status`, plus `company`/`role` once parsed so the kanban and duplicate check can query columns rather than JSON.

- [x] **Step 1: Write the failing test**

Create `api/tests/test_events.py`:

```python
from types import SimpleNamespace

from sqlalchemy import select

from app.models import Event, Job
from app.pipeline.events import Usage, record_event, save_checkpoint
from app.pipeline.state import JobState, ParsedJD


def _job(session) -> Job:
    job = Job(status="saved", source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def test_record_event_persists_usage_and_duration(session):
    job = _job(session)
    record_event(
        session,
        job.id,
        "node.finished",
        node="ingest",
        usage=Usage(input_tokens=100, output_tokens=25, cache_read_tokens=5, cache_write_tokens=0, web_searches=0),
        duration_ms=900,
    )
    session.commit()

    event = session.scalars(select(Event)).one()
    assert event.type == "node.finished"
    assert event.node == "ingest"
    assert (event.input_tokens, event.output_tokens, event.cache_read_tokens) == (100, 25, 5)
    assert event.duration_ms == 900


def test_record_event_without_usage_leaves_token_columns_null(session):
    job = _job(session)
    record_event(session, job.id, "run.started")
    session.commit()

    event = session.scalars(select(Event)).one()
    assert event.input_tokens is None and event.duration_ms is None
    assert event.data == {}


def test_usage_from_response_reads_anthropic_usage_shape():
    resp = SimpleNamespace(
        usage=SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
            cache_read_input_tokens=30,
            cache_creation_input_tokens=40,
            server_tool_use=SimpleNamespace(web_search_requests=3),
        )
    )
    usage = Usage.from_response(resp)
    assert usage.input_tokens == 10
    assert usage.output_tokens == 20
    assert usage.cache_read_tokens == 30
    assert usage.cache_write_tokens == 40
    assert usage.web_searches == 3


def test_usage_from_response_tolerates_missing_optional_fields():
    """Responses without cache or server-tool activity omit those fields entirely."""
    resp = SimpleNamespace(usage=SimpleNamespace(input_tokens=1, output_tokens=2))
    usage = Usage.from_response(resp)
    assert usage.cache_read_tokens == 0
    assert usage.web_searches == 0


def test_usage_adds():
    a = Usage(input_tokens=1, output_tokens=2, cache_read_tokens=3, cache_write_tokens=4, web_searches=5)
    assert (a + a).input_tokens == 2
    assert (a + a).web_searches == 10


def test_save_checkpoint_writes_state_and_promotes_company_role(session):
    job = _job(session)
    state = JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[]),
    )

    save_checkpoint(session, state, status="researching")
    session.commit()
    session.expire(job)

    assert job.status == "researching"
    assert job.company == "Acme"
    assert job.role == "Engineer"
    assert job.state["parsed"]["company"] == "Acme"
```

- [x] **Step 2: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_events.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.events'`

- [x] **Step 3: Write the events module**

Create `api/app/pipeline/events.py`:

```python
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Event, Job
from app.pipeline.state import JobState


@dataclass(frozen=True)
class Usage:
    """Token and server-tool counts for one Claude call.

    Dollar amounts are deliberately not stored: prices change, and the raw counts let a report recompute
    cost at any price. Web search bills per request rather than per token, so it is counted separately.
    """

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    web_searches: int

    @classmethod
    def zero(cls) -> "Usage":
        return cls(0, 0, 0, 0, 0)

    @classmethod
    def from_response(cls, resp) -> "Usage":
        u = resp.usage
        server_tool_use = getattr(u, "server_tool_use", None)
        return cls(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            web_searches=getattr(server_tool_use, "web_search_requests", 0) or 0,
        )

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            web_searches=self.web_searches + other.web_searches,
        )


def record_event(
    session: Session,
    job_id: uuid.UUID,
    type: str,
    node: str | None = None,
    data: dict | None = None,
    usage: Usage | None = None,
    duration_ms: int | None = None,
) -> Event:
    event = Event(
        job_id=job_id,
        type=type,
        node=node,
        data=data or {},
        duration_ms=duration_ms,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        cache_read_tokens=usage.cache_read_tokens if usage else None,
        cache_write_tokens=usage.cache_write_tokens if usage else None,
        web_searches=usage.web_searches if usage else None,
    )
    session.add(event)
    session.flush()
    return event


def save_checkpoint(session: Session, state: JobState, status: str) -> None:
    """Write the whole state back to jobs.state so a crashed run resumes at the failed node."""
    job = session.get(Job, uuid.UUID(state.job_id))
    if job is None:
        raise ValueError(f"job {state.job_id} not found")
    job.state = state.model_dump(mode="json")
    job.status = status
    if state.parsed is not None:
        job.company = state.parsed.company
        job.role = state.parsed.role
    session.flush()
```

- [x] **Step 4: Run the tests**

Run: `cd api && uv run pytest tests/test_events.py -v`
Expected: PASS, 6 tests.

- [x] **Step 5: Commit**

```bash
git add api/app/pipeline/events.py api/tests/test_events.py
git commit -m "feat: event recorder capturing per-node token usage and latency"
```

---

### Task 4: Claude client wrapper

**Files:**
- Modify: `api/pyproject.toml` (add `anthropic>=0.70` to `dependencies`)
- Modify: `api/app/config.py` (add `anthropic_api_key: str = ""` and `anthropic_model: str = "claude-opus-5"`)
- Create: `api/app/pipeline/llm.py`
- Test: `api/tests/test_llm.py`

**Interfaces:**
- Consumes: `Usage` from `app.pipeline.events`.
- Produces: `LLMError(Exception)`; `LLMRefusal(LLMError)`; `extract(client, prompt, schema, max_tokens=4096, effort="low") -> tuple[BaseModel, Usage]`; `research(client, prompt, max_uses=5, max_tokens=8192) -> tuple[str, list[str], Usage]` returning `(text, source_urls, usage)`; `get_client() -> anthropic.Anthropic`.

Both helpers take the client as an argument so tests inject a fake and never touch the network.

- [x] **Step 1: Add the dependency and settings**

In `api/pyproject.toml`, add `"anthropic>=0.70",` to `dependencies`. In `api/app/config.py`, add these two fields to `Settings`:

```python
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5"
```

Then run `cd api && uv sync`.

- [x] **Step 2: Write the failing test**

Create `api/tests/test_llm.py`:

```python
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.pipeline.llm import LLMRefusal, extract, research


class Person(BaseModel):
    name: str
    age: int


def _usage(**kw):
    defaults = {"input_tokens": 10, "output_tokens": 5}
    return SimpleNamespace(**{**defaults, **kw})


class FakeMessages:
    def __init__(self, response, recorder=None):
        self._response = response
        self._recorder = recorder if recorder is not None else []

    def parse(self, **kwargs):
        self._recorder.append(kwargs)
        return self._response

    def create(self, **kwargs):
        self._recorder.append(kwargs)
        if isinstance(self._response, list):
            return self._response.pop(0)
        return self._response


class FakeClient:
    def __init__(self, response):
        self.calls = []
        self.messages = FakeMessages(response, self.calls)


def test_extract_returns_parsed_model_and_usage():
    client = FakeClient(
        SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=Person(name="Basil", age=22),
            usage=_usage(),
        )
    )
    person, usage = extract(client, "extract the person", Person)

    assert person.name == "Basil"
    assert usage.input_tokens == 10
    sent = client.calls[0]
    assert sent["model"] == "claude-opus-5"
    assert sent["output_format"] is Person
    assert "temperature" not in sent, "temperature returns 400 on claude-opus-5"
    assert "top_p" not in sent and "top_k" not in sent


def test_extract_raises_on_refusal():
    """A refusal is HTTP 200 with empty content; reading it as success would crash later."""
    client = FakeClient(SimpleNamespace(stop_reason="refusal", parsed_output=None, usage=_usage()))
    with pytest.raises(LLMRefusal):
        extract(client, "extract the person", Person)


def test_research_collects_text_and_source_urls():
    resp = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=2)),
        content=[
            SimpleNamespace(
                type="web_search_tool_result",
                content=[
                    SimpleNamespace(type="web_search_result", url="https://a.example"),
                    SimpleNamespace(type="web_search_result", url="https://b.example"),
                ],
            ),
            SimpleNamespace(type="text", text="Acme builds widgets."),
        ],
    )
    client = FakeClient(resp)
    text, sources, usage = research(client, "research Acme")

    assert text == "Acme builds widgets."
    assert sources == ["https://a.example", "https://b.example"]
    assert usage.web_searches == 2
    tool = client.calls[0]["tools"][0]
    assert tool["type"] == "web_search_20260209"
    assert tool["name"] == "web_search"
    assert tool["max_uses"] == 5, "the research loop must be bounded (spec section 3)"


def test_research_survives_a_search_error_block():
    """On a search error the API still returns 200 and content is a dict, not a list."""
    resp = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(),
        content=[
            SimpleNamespace(type="web_search_tool_result", content={"error_code": "max_uses_exceeded"}),
            SimpleNamespace(type="text", text="Could not verify funding."),
        ],
    )
    text, sources, _ = research(FakeClient(resp), "research Acme")
    assert text == "Could not verify funding."
    assert sources == []


def test_research_resumes_on_pause_turn():
    paused = SimpleNamespace(
        stop_reason="pause_turn",
        usage=_usage(),
        content=[SimpleNamespace(type="text", text="partial")],
    )
    done = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(),
        content=[SimpleNamespace(type="text", text="final")],
    )
    client = FakeClient([paused, done])
    text, _, usage = research(client, "research Acme")

    assert text == "final"
    assert len(client.calls) == 2
    assert usage.input_tokens == 20, "usage must accumulate across resumed turns"


def test_research_gives_up_after_max_resumes():
    paused = SimpleNamespace(
        stop_reason="pause_turn", usage=_usage(), content=[SimpleNamespace(type="text", text="partial")]
    )
    client = FakeClient([paused] * 20)
    with pytest.raises(RuntimeError):
        research(client, "research Acme")


def test_research_raises_on_refusal():
    client = FakeClient(SimpleNamespace(stop_reason="refusal", usage=_usage(), content=[]))
    with pytest.raises(LLMRefusal):
        research(client, "research Acme")
```

- [x] **Step 3: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_llm.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.llm'`

- [x] **Step 4: Write the LLM module**

Create `api/app/pipeline/llm.py`:

```python
from functools import lru_cache

import anthropic
from pydantic import BaseModel

from app.config import settings
from app.pipeline.events import Usage

MAX_PAUSE_RESUMES = 5


class LLMError(Exception):
    pass


class LLMRefusal(LLMError):
    """Safety classifiers declined the request. HTTP was 200 and content is empty or partial."""


@lru_cache(maxsize=1)
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def extract(client, prompt: str, schema: type[BaseModel], max_tokens: int = 4096, effort: str = "low"):
    """One structured-output call. Returns the validated model plus its usage.

    Effort defaults to low: extraction is well scoped, and low is unusually strong on this model.
    Sampling parameters are never sent; they return 400.
    """
    resp = client.messages.parse(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        output_format=schema,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise LLMRefusal(f"model declined the extraction request: {getattr(resp, 'stop_details', None)}")
    return resp.parsed_output, Usage.from_response(resp)


def research(client, prompt: str, max_uses: int = 5, max_tokens: int = 8192):
    """Bounded ReAct-style loop over the server-side web search tool (spec section 3).

    max_uses is the iteration cap. Returns (joined text, deduplicated source urls, summed usage).
    """
    messages = [{"role": "user", "content": prompt}]
    total = Usage.zero()

    for _ in range(MAX_PAUSE_RESUMES + 1):
        resp = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=max_tokens,
            tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": max_uses}],
            messages=messages,
        )
        total = total + Usage.from_response(resp)

        if resp.stop_reason == "refusal":
            raise LLMRefusal(f"model declined the research request: {getattr(resp, 'stop_details', None)}")

        if resp.stop_reason != "pause_turn":
            return _text_of(resp), _sources_of(resp), total

        # The server-side loop hit its iteration limit mid-turn. Re-send with the paused turn appended;
        # the API resumes on its own, so no extra user message is added.
        messages = [{"role": "user", "content": prompt}, {"role": "assistant", "content": resp.content}]

    raise RuntimeError(f"research still paused after {MAX_PAUSE_RESUMES} resumes")


def _text_of(resp) -> str:
    return "\n".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()


def _sources_of(resp) -> list[str]:
    urls: list[str] = []
    for block in resp.content:
        if getattr(block, "type", None) != "web_search_tool_result":
            continue
        # On success .content is a list of results; on error it is a single error object.
        if not isinstance(block.content, list):
            continue
        for result in block.content:
            url = getattr(result, "url", None)
            if url and url not in urls:
                urls.append(url)
    return urls
```

- [x] **Step 5: Run the tests**

Run: `cd api && uv run pytest tests/test_llm.py -v`
Expected: PASS, 7 tests.

- [x] **Step 6: Commit**

```bash
cd api && uv run ruff check .
git add api/pyproject.toml api/uv.lock api/app/config.py api/app/pipeline/llm.py api/tests/test_llm.py
git commit -m "feat: claude client wrapper with structured extraction and bounded web search"
```

---

### Task 5: ingest node

**Files:**
- Create: `api/app/pipeline/nodes/__init__.py` (empty)
- Create: `api/app/pipeline/nodes/ingest.py`
- Create: `api/tests/fixtures/jd_with_questions.txt`
- Create: `api/tests/fixtures/jd_no_questions.txt`
- Test: `api/tests/test_ingest.py`

**Interfaces:**
- Consumes: `JobState`, `ParsedJD` from `app.pipeline.state`; `extract`, `LLMError` from `app.pipeline.llm`.
- Produces: `INGEST_PROMPT: str`; `fetch_url(url, client=None) -> str`; `ingest_node(state, llm_client, http_client=None) -> tuple[JobState, Usage]`.

A URL that cannot be fetched falls back to treating `source_value` as the JD text, because paste is first-class and many boards block scrapers (spec section 2.1).

- [x] **Step 1: Create the fixtures**

`api/tests/fixtures/jd_with_questions.txt`:

```
Senior Backend Engineer - Acme Robotics (Remote, US)

About the role:
We are looking for a backend engineer to own our data platform. You will work in Python
and Postgres, design APIs, and partner with our ML team.

Requirements:
- 3+ years building production backend services
- Strong Python and SQL
- Experience with async workers and queues

Application questions:
1. Why do you want to work at Acme Robotics? (200 words max)
2. Describe a system you designed end to end. (1500 characters maximum)
```

`api/tests/fixtures/jd_no_questions.txt`:

```
Platform Engineer - Beta Corp (New York, NY)

Beta Corp is hiring a platform engineer to run our Kubernetes fleet.

Requirements:
- Kubernetes in production
- Terraform
- Go or Python
```

- [x] **Step 2: Write the failing test**

Create `api/tests/test_ingest.py`:

```python
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.pipeline.llm import LLMError
from app.pipeline.nodes.ingest import fetch_url, ingest_node
from app.pipeline.state import JobState, ParsedJD, Question

FIXTURES = Path(__file__).parent / "fixtures"


def _state(**kw) -> JobState:
    defaults = {"job_id": "j1", "source_kind": "text", "source_value": "raw jd text"}
    return JobState(**{**defaults, **kw})


class StubLLM:
    """Stands in for app.pipeline.llm.extract. Records the prompt it was handed."""

    def __init__(self, parsed):
        self.parsed = parsed
        self.prompts: list[str] = []

    def __call__(self, client, prompt, schema, **kw):
        self.prompts.append(prompt)
        from app.pipeline.events import Usage

        return self.parsed, Usage(input_tokens=50, output_tokens=10, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)


def test_ingest_parses_text_into_state(monkeypatch):
    parsed = ParsedJD(
        company="Acme Robotics",
        role="Senior Backend Engineer",
        location="Remote, US",
        requirements=["3+ years backend", "Python and SQL"],
        questions=[Question(text="Why Acme?", word_limit=200)],
    )
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    jd = (FIXTURES / "jd_with_questions.txt").read_text()
    state, usage = ingest_node(_state(source_value=jd), llm_client=object())

    assert state.parsed.company == "Acme Robotics"
    assert state.parsed.questions[0].word_limit == 200
    assert usage.input_tokens == 50
    assert jd in stub.prompts[0], "the JD text must reach the prompt verbatim"


def test_ingest_handles_a_posting_with_no_questions(monkeypatch):
    """No-questions postings are first-class; the draft stage will no-op (spec section 2.4)."""
    parsed = ParsedJD(company="Beta Corp", role="Platform Engineer", requirements=["Kubernetes"], questions=[])
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", StubLLM(parsed))

    jd = (FIXTURES / "jd_no_questions.txt").read_text()
    state, _ = ingest_node(_state(source_value=jd), llm_client=object())

    assert state.parsed.questions == []
    assert state.failed_node is None


def test_ingest_fetches_a_url_before_parsing(monkeypatch):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body><h1>Engineer at Acme</h1></body></html>")

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    ingest_node(state, llm_client=object(), http_client=http)

    assert "Engineer at Acme" in stub.prompts[0]


def test_ingest_falls_back_to_raw_text_when_the_url_is_blocked(monkeypatch):
    """Many boards block scrapers, so a failed fetch must not fail the run (spec section 5)."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    state, _ = ingest_node(state, llm_client=object(), http_client=http)

    assert state.parsed.company == "Acme"
    assert "https://boards.example/jobs/1" in stub.prompts[0]


def test_ingest_records_the_failure_on_state(monkeypatch):
    def boom(*a, **kw):
        raise LLMError("model unavailable")

    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", boom)
    state, usage = ingest_node(_state(), llm_client=object())

    assert state.failed_node == "ingest"
    assert "model unavailable" in state.error
    assert state.parsed is None
    assert usage.input_tokens == 0


def test_fetch_url_strips_html_to_text():
    def handler(request: httpx.Request) -> httpx.Response:
        html = "<html><head><style>p{color:red}</style></head><body><p>Hello</p><script>x=1</script></body></html>"
        return httpx.Response(200, text=html)

    text = fetch_url("https://example.com", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "Hello" in text
    assert "color:red" not in text and "x=1" not in text
```

- [x] **Step 3: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_ingest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.nodes'`

- [x] **Step 4: Write the ingest node**

Create `api/app/pipeline/nodes/__init__.py` empty, then `api/app/pipeline/nodes/ingest.py`:

```python
import re

import httpx

from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, extract
from app.pipeline.state import JobState, ParsedJD

INGEST_PROMPT = """Extract the structured fields from this job posting.

Rules:
- company and role are required. If the posting does not name them, use your best reading of the text rather than inventing a placeholder.
- requirements: the concrete skills and experience the posting asks for, one per item, in the posting's own words.
- questions: only application questions the candidate must answer in the application form. Do not invent questions. If the posting has none, return an empty list.
- For each question, record any stated limit: word_limit for "200 words max", char_limit for "1500 characters maximum". Leave both null when no limit is stated.

Job posting:
---
{source}
---"""

_SCRIPT_STYLE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_BLANK_LINES = re.compile(r"\n{3,}")


def fetch_url(url: str, client: httpx.Client | None = None) -> str:
    """Fetch a posting and reduce it to text. Raises on any transport or status error."""
    owned = client is None
    client = client or httpx.Client(timeout=20, follow_redirects=True)
    try:
        resp = client.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; TailorBot/0.1)"})
        resp.raise_for_status()
        body = _SCRIPT_STYLE.sub(" ", resp.text)
        body = _TAGS.sub("\n", body)
        return _BLANK_LINES.sub("\n\n", body).strip()
    finally:
        if owned:
            client.close()


def ingest_node(state: JobState, llm_client, http_client: httpx.Client | None = None) -> tuple[JobState, Usage]:
    """Turn a URL or pasted text into a ParsedJD. Never raises; failures land on state."""
    source = state.source_value
    if state.source_kind == "url":
        try:
            source = fetch_url(state.source_value, client=http_client)
        except (httpx.HTTPError, httpx.InvalidURL):
            # Paste is first-class and boards block scrapers, so a blocked fetch is not a run failure.
            # Hand the model the URL itself; it usually still carries the company and role.
            source = state.source_value

    try:
        parsed, usage = extract(llm_client, INGEST_PROMPT.format(source=source), ParsedJD)
    except LLMError as exc:
        return state.model_copy(update={"failed_node": "ingest", "error": str(exc)}), Usage.zero()

    return state.model_copy(update={"parsed": parsed, "failed_node": None, "error": None}), usage
```

- [x] **Step 5: Run the tests**

Run: `cd api && uv run pytest tests/test_ingest.py -v`
Expected: PASS, 6 tests.

- [x] **Step 6: Commit**

```bash
git add api/app/pipeline/nodes api/tests/test_ingest.py api/tests/fixtures
git commit -m "feat: ingest node parsing JD fields with structured outputs"
```

---

### Task 6: research node

**Files:**
- Create: `api/app/pipeline/nodes/research.py`
- Test: `api/tests/test_research.py`

**Interfaces:**
- Consumes: `JobState`, `ResearchBrief`, `ParsedJD` from `app.pipeline.state`; `research`, `extract`, `LLMError` from `app.pipeline.llm`.
- Produces: `RESEARCH_PROMPT: str`; `BRIEF_PROMPT: str`; `research_node(state, llm_client) -> tuple[JobState, Usage]`.

Two calls: a bounded web search producing prose, then one structured-output call shaping that prose into `ResearchBrief`. Splitting them keeps the search loop free to reason while still landing typed output.

- [x] **Step 1: Write the failing test**

Create `api/tests/test_research.py`:

```python
import pytest

from app.pipeline.events import Usage
from app.pipeline.llm import LLMError
from app.pipeline.nodes.research import research_node
from app.pipeline.state import JobState, ParsedJD, ResearchBrief


def _usage(n: int = 1) -> Usage:
    return Usage(input_tokens=n, output_tokens=n, cache_read_tokens=0, cache_write_tokens=0, web_searches=n)


def _state() -> JobState:
    return JobState(
        job_id="j1",
        source_kind="text",
        source_value="jd",
        parsed=ParsedJD(company="Acme Robotics", role="Engineer", requirements=[], questions=[]),
    )


def test_research_node_builds_a_brief(monkeypatch):
    prompts = {}

    def fake_research(client, prompt, **kw):
        prompts["research"] = prompt
        return "Acme builds warehouse robots. Raised $50M Series B.", ["https://acme.example"], _usage(2)

    def fake_extract(client, prompt, schema, **kw):
        prompts["extract"] = prompt
        return ResearchBrief(summary="Acme builds warehouse robots.", funding="Series B", stack=["Python"]), _usage(1)

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", fake_extract)

    state, usage = research_node(_state(), llm_client=object())

    assert state.brief.summary == "Acme builds warehouse robots."
    assert state.brief.funding == "Series B"
    assert "Acme Robotics" in prompts["research"], "the company name must reach the search prompt"
    assert "warehouse robots" in prompts["extract"], "the brief is shaped from the search findings"
    assert usage.input_tokens == 3, "usage from both calls must be summed"
    assert usage.web_searches == 3


def test_research_node_keeps_search_urls_as_sources(monkeypatch):
    """The model shapes the brief but must not invent citations, so urls come from the search results."""

    def fake_research(client, prompt, **kw):
        return "findings", ["https://a.example", "https://b.example"], _usage()

    def fake_extract(client, prompt, schema, **kw):
        return ResearchBrief(summary="s", sources=["https://hallucinated.example"]), _usage()

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", fake_extract)

    state, _ = research_node(_state(), llm_client=object())
    assert state.brief.sources == ["https://a.example", "https://b.example"]


def test_research_node_requires_a_parsed_jd():
    with pytest.raises(ValueError):
        research_node(JobState(job_id="j1", source_kind="text", source_value="jd"), llm_client=object())


def test_research_node_records_failure_on_state(monkeypatch):
    def boom(*a, **kw):
        raise LLMError("search unavailable")

    monkeypatch.setattr("app.pipeline.nodes.research.research", boom)
    state, usage = research_node(_state(), llm_client=object())

    assert state.failed_node == "research"
    assert "search unavailable" in state.error
    assert state.brief is None
    assert usage.input_tokens == 0
```

- [x] **Step 2: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_research.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.nodes.research'`

- [x] **Step 3: Write the research node**

Create `api/app/pipeline/nodes/research.py`:

```python
from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, extract, research
from app.pipeline.state import JobState, ResearchBrief

RESEARCH_PROMPT = """Research the company {company} for a candidate applying to the role of {role}.

Find and report:
- what the company actually builds and who its customers are
- funding stage and most recent round, if it is a startup
- the engineering stack they use, where it is publicly stated
- notable news from the last twelve months

Search the web for this. Report only what you find in sources. Where you cannot find something, say so plainly
rather than guessing. Keep the whole report under 400 words."""

BRIEF_PROMPT = """Turn these research findings into a structured brief. Use only what the findings state.
Leave a field null or empty when the findings do not cover it. Do not add facts of your own.

Findings:
---
{findings}
---"""


def research_node(state: JobState, llm_client) -> tuple[JobState, Usage]:
    """Bounded web search, then one structured call to shape the findings. Never raises; failures land on state."""
    if state.parsed is None:
        raise ValueError("research_node requires a parsed JD; run ingest first")

    try:
        findings, sources, search_usage = research(
            llm_client,
            RESEARCH_PROMPT.format(company=state.parsed.company, role=state.parsed.role),
        )
        brief, shape_usage = extract(llm_client, BRIEF_PROMPT.format(findings=findings), ResearchBrief)
    except LLMError as exc:
        return state.model_copy(update={"failed_node": "research", "error": str(exc)}), Usage.zero()

    # Sources come from the search results, never from generation, so a citation always points at a real page.
    brief = brief.model_copy(update={"sources": sources})
    return state.model_copy(update={"brief": brief, "failed_node": None, "error": None}), search_usage + shape_usage
```

- [x] **Step 4: Run the tests**

Run: `cd api && uv run pytest tests/test_research.py -v`
Expected: PASS, 4 tests.

- [x] **Step 5: Commit**

```bash
git add api/app/pipeline/nodes/research.py api/tests/test_research.py
git commit -m "feat: research node with bounded web search and grounded sources"
```

---

### Task 7: the graph

**Files:**
- Modify: `api/pyproject.toml` (add `langgraph>=0.2`)
- Create: `api/app/pipeline/graph.py`
- Test: `api/tests/test_graph.py`

**Interfaces:**
- Consumes: `ingest_node`, `research_node`, `record_event`, `save_checkpoint`, `Usage`, `JobState`.
- Produces: `NODES: dict[str, Callable]`; `run_pipeline(session, job, llm_client) -> JobState`.

**Checkpointing decision:** LangGraph ships a Postgres checkpointer, but it stores opaque serialized state in its own tables, which the kanban and job detail views cannot query. Writing `JobState` to `jobs.state` as JSONB after every node serves checkpointing and the dashboard from one row, so that is what `run_pipeline` does. The `StateGraph` still owns node ordering and is where the tailor and draft nodes attach on Day 3.

- [x] **Step 1: Add the dependency**

Add `"langgraph>=0.2",` to `dependencies` in `api/pyproject.toml`, then `cd api && uv sync`.

- [x] **Step 2: Write the failing test**

Create `api/tests/test_graph.py`:

```python
from sqlalchemy import select

from app.models import Event, Job
from app.pipeline.events import Usage
from app.pipeline.graph import run_pipeline
from app.pipeline.state import ParsedJD, ResearchBrief


def _usage(n=1):
    return Usage(input_tokens=n, output_tokens=n, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)


def _job(session, **kw) -> Job:
    job = Job(**{"status": "saved", "source_kind": "text", "source_value": "raw jd", **kw})
    session.add(job)
    session.flush()
    return job


def _patch_nodes(monkeypatch, ingest=None, research=None):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    brief = ResearchBrief(summary="Acme builds robots.")
    monkeypatch.setattr(
        "app.pipeline.graph.ingest_node",
        ingest or (lambda s, c: (s.model_copy(update={"parsed": parsed}), _usage())),
    )
    monkeypatch.setattr(
        "app.pipeline.graph.research_node",
        research or (lambda s, c: (s.model_copy(update={"brief": brief}), _usage(2))),
    )


def test_run_pipeline_walks_both_nodes_and_lands_researched(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)

    state = run_pipeline(session, job, llm_client=object())
    session.commit()
    session.expire(job)

    assert state.parsed.company == "Acme"
    assert state.brief.summary == "Acme builds robots."
    assert job.status == "researched"
    assert job.company == "Acme"
    assert job.state["brief"]["summary"] == "Acme builds robots."


def test_run_pipeline_emits_an_event_stream(session, monkeypatch):
    _patch_nodes(monkeypatch)
    job = _job(session)
    run_pipeline(session, job, llm_client=object())
    session.commit()

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert [(e.type, e.node) for e in events] == [
        ("run.started", None),
        ("node.started", "ingest"),
        ("node.finished", "ingest"),
        ("node.started", "research"),
        ("node.finished", "research"),
        ("run.finished", None),
    ]

    finished = [e for e in events if e.type == "node.finished"]
    assert all(e.duration_ms is not None for e in finished), "latency per node must be recorded"
    assert finished[1].input_tokens == 2, "token usage must be attributed to the node that spent it"


def test_run_pipeline_checkpoints_after_every_node(session, monkeypatch):
    """A crash after ingest must leave the parsed JD on disk so the rerun resumes at research."""
    seen = {}

    def capture_then_fail(state, client):
        session.expire_all()
        seen["state_at_research"] = session.get(Job, state_uuid).state
        raise RuntimeError("worker died")

    _patch_nodes(monkeypatch, research=capture_then_fail)
    job = _job(session)
    state_uuid = job.id

    try:
        run_pipeline(session, job, llm_client=object())
    except RuntimeError:
        pass

    assert seen["state_at_research"]["parsed"]["company"] == "Acme", "ingest output must be committed before research runs"


def test_run_pipeline_stops_and_marks_failed_when_a_node_reports_an_error(session, monkeypatch):
    _patch_nodes(
        monkeypatch,
        ingest=lambda s, c: (s.model_copy(update={"failed_node": "ingest", "error": "model unavailable"}), Usage.zero()),
    )
    job = _job(session)

    state = run_pipeline(session, job, llm_client=object())
    session.commit()
    session.expire(job)

    assert state.failed_node == "ingest"
    assert job.status == "failed"

    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    types = [e.type for e in events]
    assert "run.failed" in types
    assert "node.started" not in [e.type for e in events if e.node == "research"], "research must not run after ingest fails"


def test_run_pipeline_resumes_from_a_checkpoint(session, monkeypatch):
    """Re-running a job whose state already has a parsed JD skips ingest."""
    ran = []

    def ingest_should_not_run(s, c):
        ran.append("ingest")
        return s, Usage.zero()

    brief = ResearchBrief(summary="Acme builds robots.")
    _patch_nodes(
        monkeypatch,
        ingest=ingest_should_not_run,
        research=lambda s, c: (s.model_copy(update={"brief": brief}), _usage()),
    )

    job = _job(
        session,
        status="failed",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "placeholder",
            "source_kind": "text",
            "source_value": "raw jd",
            "parsed": {"company": "Acme", "role": "Engineer", "requirements": [], "questions": []},
            "brief": None,
            "failed_node": "research",
            "error": "search unavailable",
        },
    )

    state = run_pipeline(session, job, llm_client=object())
    session.commit()

    assert ran == [], "ingest must be skipped when the checkpoint already has a parsed JD"
    assert state.brief is not None
    assert job.status == "researched"
```

- [x] **Step 3: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_graph.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.graph'`

- [x] **Step 4: Write the graph**

Create `api/app/pipeline/graph.py`:

```python
import time

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import Job
from app.pipeline.events import record_event, save_checkpoint
from app.pipeline.nodes.ingest import ingest_node
from app.pipeline.nodes.research import research_node
from app.pipeline.state import JobState

# Ordered because a resume walks this list and skips whatever the checkpoint already satisfies.
NODES = [
    ("ingest", lambda state: state.parsed is not None),
    ("research", lambda state: state.brief is not None),
]

STATUS_AFTER = {"ingest": "researching", "research": "researched"}


def build_graph() -> StateGraph:
    """The fixed four-stage graph from spec section 3. Day 2 wires the first two; tailor and draft attach on Day 3."""
    graph = StateGraph(JobState)
    graph.add_node("ingest", lambda state: state)
    graph.add_node("research", lambda state: state)
    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "research")
    graph.add_edge("research", END)
    return graph


def _load_state(job: Job) -> JobState:
    if job.state:
        # job_id in a stored checkpoint may be stale if the row was copied; the row id always wins.
        return JobState.model_validate({**job.state, "job_id": str(job.id)})
    return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)


def run_pipeline(session: Session, job: Job, llm_client) -> JobState:
    """Execute the pipeline for one job, checkpointing and emitting an event after every node.

    Commits after each node so a crash leaves completed work on disk. Returns the final state; a node that
    reports a failure stops the run and leaves the job in `failed` for a later resume.
    """
    state = _load_state(job)
    record_event(session, job.id, "run.started", data={"source_kind": job.source_kind})
    session.commit()

    runners = {"ingest": ingest_node, "research": research_node}

    for name, already_done in NODES:
        if already_done(state):
            record_event(session, job.id, "node.skipped", node=name, data={"reason": "checkpoint"})
            session.commit()
            continue

        record_event(session, job.id, "node.started", node=name)
        session.commit()

        started = time.monotonic()
        state, usage = runners[name](state, llm_client)
        duration_ms = int((time.monotonic() - started) * 1000)

        if state.failed_node is not None:
            save_checkpoint(session, state, status="failed")
            record_event(
                session, job.id, "run.failed", node=name, data={"error": state.error}, usage=usage, duration_ms=duration_ms
            )
            session.commit()
            return state

        save_checkpoint(session, state, status=STATUS_AFTER[name])
        record_event(session, job.id, "node.finished", node=name, usage=usage, duration_ms=duration_ms)
        session.commit()

    record_event(session, job.id, "run.finished")
    session.commit()
    return state
```

- [x] **Step 5: Run the tests**

Run: `cd api && uv run pytest tests/test_graph.py -v`
Expected: PASS, 5 tests.

- [x] **Step 6: Commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
git add api/pyproject.toml api/uv.lock api/app/pipeline/graph.py api/tests/test_graph.py
git commit -m "feat: checkpointed pipeline graph with resume and per-node events"
```

---

### Task 8: Redis queue and worker

**Files:**
- Modify: `api/pyproject.toml` (add `redis>=5.0`)
- Create: `api/app/queue.py`
- Create: `api/app/worker.py`
- Modify: `docker-compose.yml` (add a `worker` service)
- Test: `api/tests/test_queue.py`

**Interfaces:**
- Consumes: `run_pipeline` from `app.pipeline.graph`; `get_client` from `app.pipeline.llm`.
- Produces: `QUEUE_KEY = "tailor:runs"`; `enqueue(redis_client, job_id) -> None`; `dequeue(redis_client, timeout=5) -> str | None`; `claim(session, job_id) -> Job | None`; `process_one(session, redis_client, llm_client) -> bool`; `main()` for `python -m app.worker`.

`claim` is the idempotency guard: it moves the job out of a runnable status inside the transaction, so a duplicate queue entry finds nothing to do and returns `None`.

- [x] **Step 1: Add the dependency and the compose service**

Add `"redis>=5.0",` to `dependencies` in `api/pyproject.toml` and run `cd api && uv sync`.

In `docker-compose.yml`, add a `worker` service that mirrors the existing `api` service's build, env, and depends_on, but overrides the command:

```yaml
  worker:
    build: ./api
    command: python -m app.worker
    env_file: .env
    environment:
      DATABASE_URL: postgresql+psycopg://tailor:tailor@postgres:5432/tailor
      REDIS_URL: redis://redis:6379/0
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
```

Match the exact key names and indentation already used by the `api` service in that file.

- [x] **Step 2: Write the failing test**

Create `api/tests/test_queue.py`:

```python
import pytest

from app.models import Job
from app.pipeline.state import JobState
from app.queue import QUEUE_KEY, claim, dequeue, enqueue, process_one


class FakeRedis:
    """Minimal list-backed stand-in for the two redis commands the queue uses."""

    def __init__(self):
        self.lists: dict[str, list[str]] = {}

    def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    def brpop(self, key, timeout=0):
        items = self.lists.get(key) or []
        if not items:
            return None
        return (key, items.pop())


def _job(session, status="saved") -> Job:
    job = Job(status=status, source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def test_enqueue_then_dequeue_round_trips():
    redis = FakeRedis()
    enqueue(redis, "job-1")
    enqueue(redis, "job-2")

    assert dequeue(redis) == "job-1", "the queue must be FIFO"
    assert dequeue(redis) == "job-2"
    assert dequeue(redis) is None


def test_enqueue_writes_to_the_shared_key():
    redis = FakeRedis()
    enqueue(redis, "job-1")
    assert redis.lists[QUEUE_KEY] == ["job-1"]


def test_claim_moves_the_job_out_of_a_runnable_status(session):
    job = _job(session)
    claimed = claim(session, str(job.id))
    session.commit()

    assert claimed is not None
    assert claimed.status == "running"


def test_claim_returns_none_for_an_already_running_job(session):
    """A duplicate queue entry must not start a second run of the same job."""
    job = _job(session, status="running")
    assert claim(session, str(job.id)) is None


def test_claim_allows_retrying_a_failed_job(session):
    job = _job(session, status="failed")
    assert claim(session, str(job.id)) is not None


def test_claim_returns_none_for_an_unknown_job(session):
    assert claim(session, "11111111-1111-1111-1111-111111111111") is None


def test_process_one_runs_the_pipeline_for_a_queued_job(session, monkeypatch):
    ran = []

    def fake_run(sess, job, llm_client):
        ran.append(job.id)
        return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)

    monkeypatch.setattr("app.queue.run_pipeline", fake_run)
    job = _job(session)
    redis = FakeRedis()
    enqueue(redis, str(job.id))

    assert process_one(session, redis, llm_client=object()) is True
    assert ran == [job.id]


def test_process_one_returns_false_on_an_empty_queue(session):
    assert process_one(session, FakeRedis(), llm_client=object()) is False


def test_process_one_marks_the_job_failed_when_the_pipeline_raises(session, monkeypatch):
    def boom(sess, job, llm_client):
        raise RuntimeError("worker blew up")

    monkeypatch.setattr("app.queue.run_pipeline", boom)
    job = _job(session)
    redis = FakeRedis()
    enqueue(redis, str(job.id))

    with pytest.raises(RuntimeError):
        process_one(session, redis, llm_client=object())

    session.rollback()
    session.expire_all()
    assert session.get(Job, job.id).status == "failed", "a crashed run must not leave the job stuck in running"
```

- [x] **Step 3: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_queue.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.queue'`

- [x] **Step 4: Write the queue module**

Create `api/app/queue.py`:

```python
import uuid

import redis as redis_lib
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Job
from app.pipeline.graph import run_pipeline

QUEUE_KEY = "tailor:runs"
RUNNABLE = ("saved", "failed", "researched")


def get_redis() -> redis_lib.Redis:
    return redis_lib.Redis.from_url(settings.redis_url, decode_responses=True)


def enqueue(redis_client, job_id: str) -> None:
    redis_client.lpush(QUEUE_KEY, str(job_id))


def dequeue(redis_client, timeout: int = 5) -> str | None:
    item = redis_client.brpop(QUEUE_KEY, timeout=timeout)
    if item is None:
        return None
    _, job_id = item
    return job_id


def claim(session: Session, job_id: str) -> Job | None:
    """Take ownership of a job by moving it to `running`.

    This is the idempotency key for the whole pipeline: a job already running is not claimable, so a
    duplicate queue entry is a no-op rather than a second concurrent run.
    """
    try:
        pk = uuid.UUID(job_id)
    except ValueError:
        return None

    job = session.get(Job, pk, with_for_update=True)
    if job is None or job.status not in RUNNABLE:
        return None
    job.status = "running"
    session.flush()
    return job


def process_one(session: Session, redis_client, llm_client) -> bool:
    """Pop one job and run it. Returns False when the queue was empty."""
    job_id = dequeue(redis_client)
    if job_id is None:
        return False

    job = claim(session, job_id)
    if job is None:
        return False
    session.commit()

    try:
        run_pipeline(session, job, llm_client)
    except Exception:
        # The pipeline handles LLM failures itself, so reaching here means something unexpected broke.
        # Release the claim so the job is retryable instead of stuck in `running` forever.
        session.rollback()
        stuck = session.get(Job, job.id)
        if stuck is not None:
            stuck.status = "failed"
            session.commit()
        raise
    return True
```

- [x] **Step 5: Write the worker entrypoint**

Create `api/app/worker.py`:

```python
import logging
import time

from app.db import SessionLocal
from app.pipeline.llm import get_client
from app.queue import get_redis, process_one

log = logging.getLogger("tailor.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    redis_client = get_redis()
    llm_client = get_client()
    log.info("worker ready, polling %s", "tailor:runs")

    while True:
        try:
            with SessionLocal() as session:
                worked = process_one(session, redis_client, llm_client)
            if not worked:
                continue
        except Exception:
            log.exception("run failed")
            time.sleep(1)


if __name__ == "__main__":
    main()
```

- [x] **Step 6: Run the tests**

Run: `cd api && uv run pytest tests/test_queue.py -v`
Expected: PASS, 9 tests.

- [x] **Step 7: Commit**

```bash
cd api && uv run ruff check .
git add api/pyproject.toml api/uv.lock api/app/queue.py api/app/worker.py api/tests/test_queue.py docker-compose.yml
git commit -m "feat: redis run queue and worker with claim-based idempotency"
```

---

### Task 9: REST endpoints and SSE stream

**Files:**
- Create: `api/app/routes/__init__.py` (empty)
- Create: `api/app/routes/jobs.py`
- Modify: `api/app/db.py` (add `get_session_factory`)
- Modify: `api/app/main.py` (mount the router)
- Test: `api/tests/test_jobs_api.py`

**Interfaces:**
- Consumes: `Job`, `Event` from `app.models`; `enqueue`, `get_redis` from `app.queue`.
- Produces: `get_session_factory() -> sessionmaker` in `app.db`; FastAPI router at `/jobs` with `POST /jobs` (body `{"source": str}`, returns `{"id", "status", "duplicate_of"}`), `GET /jobs` (list), `GET /jobs/{job_id}` (detail with `state`), `POST /jobs/{job_id}/run` (enqueue), `GET /jobs/{job_id}/events?after_id=N` (JSON list), `GET /jobs/{job_id}/events/stream?after_id=N` (SSE).

`source` is classified as a URL when it starts with `http://` or `https://`, otherwise as text. Ingest flags a company+role duplicate at parse time; at create time we can only flag an exact repeat of the same source value.

**Why the stream needs its own sessions:** the SSE generator outlives the request-scoped session and must see rows the worker commits *after* the stream opened. A request-scoped session holds one snapshot and would tail forever without ever seeing new events. So the generator opens a short-lived session per poll, and it gets the factory through a `get_session_factory` dependency rather than importing `SessionLocal` directly, so tests can point it at the test database.

- [x] **Step 1: Write the failing test**

Create `api/tests/test_jobs_api.py`:

```python
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import get_session, get_session_factory
from app.main import app
from app.models import Event, Job
from app.queue import get_redis


class FakeRedis:
    def __init__(self):
        self.pushed = []

    def lpush(self, key, value):
        self.pushed.append((key, value))


@pytest.fixture()
def client(session, test_engine):
    fake_redis = FakeRedis()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_redis] = lambda: fake_redis
    # The SSE generator opens its own sessions; point them at the test database.
    app.dependency_overrides[get_session_factory] = lambda: sessionmaker(bind=test_engine)
    with TestClient(app) as c:
        c.fake_redis = fake_redis
        yield c
    app.dependency_overrides.clear()


def test_create_job_from_pasted_text(client, session):
    resp = client.post("/jobs", json={"source": "Senior Engineer at Acme"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "saved"
    assert body["duplicate_of"] is None

    job = session.get(Job, __import__("uuid").UUID(body["id"]))
    assert job.source_kind == "text"


def test_create_job_from_a_url(client):
    resp = client.post("/jobs", json={"source": "https://boards.example/jobs/1"})
    assert resp.json()["source_kind"] == "url"


def test_create_job_flags_an_exact_duplicate_source(client):
    first = client.post("/jobs", json={"source": "https://boards.example/jobs/1"}).json()
    second = client.post("/jobs", json={"source": "https://boards.example/jobs/1"}).json()
    assert second["duplicate_of"] == first["id"]


def test_create_job_rejects_empty_source(client):
    assert client.post("/jobs", json={"source": "   "}).status_code == 422


def test_run_enqueues_the_job(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    resp = client.post(f"/jobs/{job_id}/run")

    assert resp.status_code == 202
    assert client.fake_redis.pushed == [("tailor:runs", job_id)]


def test_run_404s_for_an_unknown_job(client):
    assert client.post("/jobs/11111111-1111-1111-1111-111111111111/run").status_code == 404


def test_get_job_returns_the_checkpointed_state(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    job = session.get(Job, __import__("uuid").UUID(job_id))
    job.state = {"parsed": {"company": "Acme"}}
    job.company = "Acme"
    session.commit()

    body = client.get(f"/jobs/{job_id}").json()
    assert body["company"] == "Acme"
    assert body["state"]["parsed"]["company"] == "Acme"


def test_list_jobs_is_newest_first(client):
    client.post("/jobs", json={"source": "first"})
    second = client.post("/jobs", json={"source": "second"}).json()["id"]
    assert client.get("/jobs").json()[0]["id"] == second


def test_events_endpoint_supports_a_cursor(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    pk = __import__("uuid").UUID(job_id)
    for name in ("run.started", "node.started", "node.finished"):
        session.add(Event(job_id=pk, type=name, data={}))
    session.commit()

    all_events = client.get(f"/jobs/{job_id}/events").json()
    assert [e["type"] for e in all_events] == ["run.started", "node.started", "node.finished"]

    after = client.get(f"/jobs/{job_id}/events", params={"after_id": all_events[0]["id"]}).json()
    assert [e["type"] for e in after] == ["node.started", "node.finished"]


def test_event_stream_replays_history_then_closes_on_a_terminal_event(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]
    pk = __import__("uuid").UUID(job_id)
    session.add(Event(job_id=pk, type="run.started", data={}))
    session.add(Event(job_id=pk, type="node.finished", node="ingest", data={}, duration_ms=10))
    session.add(Event(job_id=pk, type="run.finished", data={}))
    session.commit()

    with client.stream("GET", f"/jobs/{job_id}/events/stream") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        body = "".join(resp.iter_text())

    payloads = [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]
    assert [p["type"] for p in payloads] == ["run.started", "node.finished", "run.finished"]
    assert "id: " in body, "each frame needs an SSE id so a reconnect can resume"
```

- [x] **Step 2: Run test to verify it fails**

Run: `cd api && uv run pytest tests/test_jobs_api.py -v`
Expected: FAIL with `ImportError: cannot import name 'get_redis'` or a 404 on `/jobs`.

- [x] **Step 3: Add the session-factory dependency**

Append to `api/app/db.py`:

```python
def get_session_factory() -> sessionmaker:
    """Hand out the factory itself, for callers that outlive one request (the SSE stream)."""
    return SessionLocal
```

- [x] **Step 4: Write the router**

Create `api/app/routes/__init__.py` empty, then `api/app/routes/jobs.py`:

```python
import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db import get_session, get_session_factory
from app.models import Event, Job
from app.queue import enqueue, get_redis

router = APIRouter(prefix="/jobs", tags=["jobs"])

TERMINAL_EVENTS = {"run.finished", "run.failed"}
STREAM_POLL_SECONDS = 0.5
STREAM_TIMEOUT_SECONDS = 300


class CreateJob(BaseModel):
    source: str

    @field_validator("source")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source must not be empty")
        return v.strip()


def _classify(source: str) -> str:
    return "url" if source.startswith(("http://", "https://")) else "text"


def _job_dict(job: Job, include_state: bool = False) -> dict:
    body = {
        "id": str(job.id),
        "status": job.status,
        "source_kind": job.source_kind,
        "source_value": job.source_value,
        "company": job.company,
        "role": job.role,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }
    if include_state:
        body["state"] = job.state
    return body


def _event_dict(event: Event) -> dict:
    return {
        "id": event.id,
        "type": event.type,
        "node": event.node,
        "data": event.data,
        "input_tokens": event.input_tokens,
        "output_tokens": event.output_tokens,
        "web_searches": event.web_searches,
        "duration_ms": event.duration_ms,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


@router.post("", status_code=201)
def create_job(body: CreateJob, session: Session = Depends(get_session)) -> dict:
    existing = session.scalars(
        select(Job).where(Job.source_value == body.source).order_by(Job.created_at)
    ).first()

    job = Job(status="saved", source_kind=_classify(body.source), source_value=body.source)
    session.add(job)
    session.commit()

    return {**_job_dict(job), "duplicate_of": str(existing.id) if existing else None}


@router.get("")
def list_jobs(session: Session = Depends(get_session)) -> list[dict]:
    jobs = session.scalars(select(Job).order_by(Job.created_at.desc(), Job.id.desc())).all()
    return [_job_dict(j) for j in jobs]


@router.get("/{job_id}")
def get_job(job_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job_dict(job, include_state=True)


@router.post("/{job_id}/run", status_code=202)
def run_job(job_id: uuid.UUID, session: Session = Depends(get_session), redis_client=Depends(get_redis)) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    enqueue(redis_client, str(job.id))
    return {"id": str(job.id), "queued": True}


@router.get("/{job_id}/events")
def list_events(job_id: uuid.UUID, after_id: int = 0, session: Session = Depends(get_session)) -> list[dict]:
    events = session.scalars(
        select(Event).where(Event.job_id == job_id, Event.id > after_id).order_by(Event.id)
    ).all()
    return [_event_dict(e) for e in events]


@router.get("/{job_id}/events/stream")
def stream_events(
    job_id: uuid.UUID,
    after_id: int = 0,
    session_factory: sessionmaker = Depends(get_session_factory),
) -> StreamingResponse:
    """Replay everything after the cursor, then tail until the run reaches a terminal event.

    Opens a short-lived session per poll rather than using the request-scoped one: this generator
    outlives the request, and a single session would hold one snapshot and never see the rows the
    worker commits while the stream is open.
    """

    def frames():
        cursor = after_id
        deadline = time.monotonic() + STREAM_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            with session_factory() as session:
                events = session.scalars(
                    select(Event).where(Event.job_id == job_id, Event.id > cursor).order_by(Event.id)
                ).all()
                payloads = [_event_dict(e) for e in events]

            for payload in payloads:
                cursor = payload["id"]
                yield f"id: {payload['id']}\ndata: {json.dumps(payload)}\n\n"
                if payload["type"] in TERMINAL_EVENTS:
                    return

            if not payloads:
                # Comment frame keeps proxies from closing an idle connection.
                yield ": keepalive\n\n"
                time.sleep(STREAM_POLL_SECONDS)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

- [x] **Step 5: Mount the router**

In `api/app/main.py`, add `from app.routes.jobs import router as jobs_router` and, after the `app = FastAPI(...)` line, `app.include_router(jobs_router)`.

- [x] **Step 6: Run the tests**

Run: `cd api && uv run pytest tests/test_jobs_api.py -v`
Expected: PASS, 10 tests. The stream test terminates because the seeded history ends in `run.finished`.

- [x] **Step 7: Commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
git add api/app/routes api/app/db.py api/app/main.py api/tests/test_jobs_api.py
git commit -m "feat: jobs REST endpoints and SSE event stream with replay cursor"
```

---

### Task 10: bare run UI

**Files:**
- Create: `web/src/app/runs/page.tsx`
- Modify: `web/next.config.ts` (proxy `/api/*` to the API container)
- Test: manual, per the verification steps below

**Interfaces:**
- Consumes: `POST /jobs`, `POST /jobs/{id}/run`, `GET /jobs/{id}/events/stream`.
- Produces: a client page at `/runs`.

This is deliberately not the dashboard; Day 4 builds that. It exists so a run can be watched executing end to end.

- [x] **Step 1: Proxy the API**

In `web/next.config.ts`, add a `rewrites` entry to the exported config so the browser can call the API on the same origin:

```ts
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN ?? "http://localhost:8000"}/:path*`,
      },
    ];
  },
```

In `docker-compose.yml`, add `API_ORIGIN: http://api:8000` to the `web` service's `environment` block so the proxy resolves inside the network.

- [x] **Step 2: Write the page**

Create `web/src/app/runs/page.tsx`:

```tsx
"use client";

import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";

type RunEvent = {
  id: number;
  type: string;
  node: string | null;
  data: Record<string, unknown>;
  input_tokens: number | null;
  output_tokens: number | null;
  duration_ms: number | null;
};

const TERMINAL = new Set(["run.finished", "run.failed"]);

export default function RunsPage() {
  const [source, setSource] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  async function start() {
    setError(null);
    setEvents([]);
    setRunning(true);
    sourceRef.current?.close();

    try {
      const created = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      });
      if (!created.ok) throw new Error(`create failed: ${created.status}`);
      const job = await created.json();
      setJobId(job.id);

      const queued = await fetch(`/api/jobs/${job.id}/run`, { method: "POST" });
      if (!queued.ok) throw new Error(`run failed: ${queued.status}`);

      const stream = new EventSource(`/api/jobs/${job.id}/events/stream`);
      sourceRef.current = stream;
      stream.onmessage = (message) => {
        const event = JSON.parse(message.data) as RunEvent;
        setEvents((prev) => [...prev, event]);
        if (TERMINAL.has(event.type)) {
          stream.close();
          setRunning(false);
        }
      };
      stream.onerror = () => {
        stream.close();
        setRunning(false);
        setError("stream disconnected");
      };
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Run a job</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          Paste a job URL or the full posting text.
        </p>
      </div>

      <textarea
        value={source}
        onChange={(e) => setSource(e.target.value)}
        rows={8}
        placeholder="https://boards.example/jobs/1 or paste the posting"
        className="border-input bg-background focus-visible:ring-ring w-full resize-y rounded-md border p-3 font-mono text-sm focus-visible:ring-2 focus-visible:outline-none"
      />

      <div className="flex items-center gap-3">
        <Button onClick={start} disabled={running || !source.trim()}>
          {running ? "Running..." : "Run pipeline"}
        </Button>
        {jobId && <span className="text-muted-foreground font-mono text-xs">{jobId}</span>}
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <ol className="flex flex-col gap-2">
        {events.map((event) => (
          <li key={event.id} className="flex items-baseline gap-3 rounded-md border p-3 text-sm">
            <span className="font-mono text-xs tabular-nums opacity-60">{event.id}</span>
            <span className="font-medium">{event.type}</span>
            {event.node && <span className="text-muted-foreground">{event.node}</span>}
            {event.duration_ms !== null && (
              <span className="text-muted-foreground ml-auto tabular-nums">{event.duration_ms} ms</span>
            )}
            {event.input_tokens !== null && (
              <span className="text-muted-foreground tabular-nums">
                {event.input_tokens} in / {event.output_tokens} out
              </span>
            )}
          </li>
        ))}
      </ol>
    </main>
  );
}
```

- [x] **Step 3: Verify the stack builds**

```bash
cd web && npx tsc --noEmit && npx next lint
```
Expected: no type errors, no lint errors.

- [x] **Step 4: Verify end to end against the real API**

This runs unattended, so drive it with curl rather than the browser.

```bash
docker compose up -d --build
sleep 15 && docker compose logs worker --tail 5   # expect "worker ready"

JD=$(python3 -c "import json;print(json.dumps({'source':open('api/tests/fixtures/jd_with_questions.txt').read()}))")
JOB=$(curl -s -X POST localhost:8000/jobs -H 'Content-Type: application/json' -d "$JD" | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -X POST "localhost:8000/jobs/$JOB/run" > /dev/null
curl -sN --max-time 180 "localhost:8000/jobs/$JOB/events/stream" | grep --line-buffered '^data: '
```

Expect the stream to emit, in order: `run.started`, `node.started ingest`, `node.finished ingest` with a duration and token counts, `node.started research`, `node.finished research`, `run.finished`, then close on its own.

Then confirm the checkpoint and the cost log landed:

```bash
docker compose exec -T postgres psql -U tailor -d tailor \
  -c "select status, company, role, jsonb_pretty(state) from jobs order by created_at desc limit 1;"
docker compose exec -T postgres psql -U tailor -d tailor \
  -c "select type, node, input_tokens, output_tokens, web_searches, duration_ms from events order by id;"
```

Expect `status = researched`, a populated `company`/`role`, `state` holding both `parsed` and `brief`, and per-node token and duration rows. **The brief's `sources` must be a non-empty list of real URLs** - an empty list means the web search tool never fired and the research node is not actually doing research.

- [x] **Step 5: One visual check of the page**

House rule: never ship UI without looking at it. Take exactly one screenshot, do not build a browsing session around it.

Load `http://localhost:3000/runs` with the Playwright or Chrome tool, screenshot it, and confirm: the heading and textarea render, the button is visible and disabled while the textarea is empty, and the sans-serif font is Geist rather than a serif fallback. Fix anything obviously broken, then move on. Leave deeper visual polish to Day 4, which builds the real dashboard.

- [x] **Step 6: Commit**

```bash
git add web/src/app/runs/page.tsx web/next.config.ts docker-compose.yml
git commit -m "feat: bare run page streaming live pipeline progress over SSE"
```

---

## Day 2 close-out

Do this once all ten tasks are ticked. It is the last thing you do today.

- [x] **Commit everything outstanding.** `git status --short` must come back empty. Loose work-in-progress never reaches the gate, so if anything is uncommitted, commit it now with a real message describing what it is.

- [x] **Confirm the baseline is green before gating:** `cd api && uv run pytest -q && uv run ruff check .`. Do not start the gate on a red suite; fix it first.

- [x] **Confirm the real end-to-end run happened** (Task 10 step 4) and that the brief carried genuine source URLs rather than an empty list. If it did not, that is a blocker, not a thing to gate around.

- [x] **Run the no-mistakes gate.** Invoke the `no-mistakes` skill via the Skill tool (equivalently `/no-mistakes`). Do not hand-roll this as a bare `git push no-mistakes day2-pipeline` - the skill runs the full pipeline: AI code review, tests, lint, docs, the push, the PR, and CI. Let it finish.

  Rules from AGENTS.md that apply here, and are not negotiable:
  - **Gate exactly once for the day.** One review run covers the whole day's diff. Do not run it per task, and do not re-run it to see if a finding "went away."
  - **Never push straight to origin.** The committed `.githooks/pre-push` hook blocks it for any agent or human.
  - **If the gate reports findings, fix them.** Never bypass the gate to avoid a finding, and never use `--no-verify` to get around one. Commit each fix on `day2-pipeline` with a `no-mistakes(...)` prefix, matching how Day 1's five fix commits were labelled.
  - If a finding is genuinely wrong or genuinely out of scope for Day 2, do not silently ignore it: write it into `docs/notes/day2-blockers.md` with your reasoning so Basil can rule on it.

- [x] **Record the outcome for Basil.** The gate opens a PR. Put its number and URL, plus a one-line summary of any findings and what you did about them, at the top of `docs/notes/day3-startup.md`. He merges it; you do not.

- [x] **Write `docs/notes/day3-startup.md`** in the same shape as `day2-startup.md`: how the day should be run, current branch and commit state, what is already configured, what is explicitly out of scope, and anything Basil must do before Day 3 starts. Append any new deferred findings to `docs/notes/backlog.md` rather than fixing them.

- [x] **Stop.** Do not begin Day 3. Day plans are written just-in-time, one per day, and Day 3's plan does not exist yet.

## Deliberately out of scope today

Tailor and draft nodes (Day 3), the kanban dashboard and review UI (Day 4), memory retrieval and the MCP server (Day 5), evals and Langfuse (Day 6). The `resume_variants`, `profile_facts`, `drafts`, `edits`, and `memories` tables from spec section 4 land with the days that need them. The library chunker fix and GitHub connector filtering are in `docs/notes/backlog.md` and are forced by Day 3.
