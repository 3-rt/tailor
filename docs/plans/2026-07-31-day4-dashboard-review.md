# Day 4: Dashboard, Review, and Memory Capture Implementation Plan

**Status: DRAFT for Basil's approval, 2026-07-31. Do not execute until Basil approves it.**

## Start here

This is a plan, not authorization to implement. Once Basil approves it, create `day4-dashboard-review` from `main` at `86aed3c` or the approved newer `main`, then use the execution workflow named below. Do not create the branch, modify application code, run a real model call, or change live job data before approval.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Before any workflow that would spawn a large swarm, explain the token and coordination tradeoffs and get Basil's explicit approval.

> **Implementation record:** The task snippets describe the approved starting point. During execution, tick each completed step and commit the plan file with every task so a compacted or fresh session can resume at the first unticked checkbox.

**Goal:** Replace the bare run page with a seven-column application board and a polished job review workbench where Basil can inspect grounded artifacts, edit research and answers, re-run any pipeline stage without losing history, and see typed memories extracted from his edits.

**Architecture:** `jobs.status` becomes the durable kanban state while new `run_status` and `current_stage` columns own worker lifecycle, removing the current conflict between application tracking and execution state. Generated resumes and answers remain immutable, numbered versions; edits are separate immutable before/after records with measured character edit distance. Saving an edit enqueues a tagged memory-extraction item on the existing reliable Redis queue, and the worker writes an embedded typed memory without feeding it back into generation until Day 5. The Next.js App Router renders a warm editorial application workbench over focused board and review APIs, with Playwright covering the same board, review, edit, and memory interactions a user performs.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Postgres 16 plus pgvector, Redis, Anthropic structured output with `claude-opus-5`, Voyage `voyage-4` embeddings, pytest, Next.js 16.2.12 App Router, React 19.2.4, TypeScript 5, Tailwind CSS 4, shadcn/base-ui primitives, Playwright.

## Global Constraints

- Preserve the verified-only grounding boundary. No Day 4 path may make an unverified library entry citable, and memories are display-only until Day 5 retrieval work explicitly consumes active memories.
- Lattice and SolPredict are entirely Basil's work. GitHub ownership verification is not a Day 4 blocker and this plan does not verify, reject, reimport, or otherwise mutate library entries.
- `master.md` is temporary and will be heavily revised. The UI may display current source references, but no schema, copy, grouping, or memory rule may depend on its current headings or contents.
- The fixed four-stage graph remains `ingest -> research -> tailor -> draft`. A stage re-run invalidates that stage and every dependent checkpoint, then the normal graph skips preserved prerequisites and rebuilds only the invalidated suffix.
- A stage re-run keeps old `resume_versions`, `drafts`, `edits`, and `memories`. History is immutable; the review read model selects the newest generated version for each current artifact.
- Nothing submits an application. `Submitted` and `Replied` are manual kanban states in Day 4, with append-only status-change events so a future Gmail watcher can use the same transition service.
- A saved answer edit is authoritative user input, but memory extraction is advisory. The edit survives extraction failure, the UI shows the failure, and Basil can retry or deactivate an extracted memory.
- Every real model and embedding call happens in the worker, never in an API request. API mutations commit quickly and enqueue reliable background work.
- Memory extraction uses only the before text, after text, question, role, and company. It must not consult the experience library or infer a fact that the revised answer does not explicitly establish.
- The current Anthropic model ID remains exactly `claude-opus-5`; do not add sampling parameters. Use `output_config={"effort": "low"}` through the existing `extract()` wrapper and check refusals through that wrapper.
- The current embedding model remains `voyage-4` with `settings.embed_dim == 1024`. Tests inject `FakeEmbedder` and never call Anthropic or Voyage.
- No em dash characters in source, comments, docstrings, UI copy, commit messages, or Markdown prose. User-authored and model-authored stored data is displayed verbatim rather than silently rewritten.
- Markdown prose paragraphs stay on one physical line.
- Read `web/AGENTS.md` and the relevant local Next.js 16 guides under `web/node_modules/next/dist/docs/` before editing web code. Dynamic route `params` are promises in Next.js 16.
- Accessibility bar: semantic headings and landmarks, keyboard-operable controls, visible focus, status changes announced through `aria-live`, no color-only meaning, minimum 44px touch targets on narrow screens, and `prefers-reduced-motion` respected.
- Visual direction proposed for Basil's approval with this plan: a warm editorial workbench, not a generic SaaS dashboard. Use paper-tinted neutrals, ink text, a restrained rust accent, fine rules, asymmetric page rhythm, Newsreader display type with Geist body/mono, and citation or memory evidence presented as margin-note-like annotations. No gradients, glassmorphism, glow, decorative metric cards, or nested card stacks.
- Responsive behavior is adaptive: seven columns scroll horizontally on wide screens; under 768px the same data becomes a status filter plus one vertical card list. The job review changes from a two-column document/editor layout to stacked sections without hiding actions.
- Keep dependencies narrow. Day 4 adds `@playwright/test` only; status movement uses an accessible native select rather than a drag-and-drop library.
- Run the narrowest pytest or Playwright case after each red/green step. At every task boundary run `cd api && uv run pytest -q && uv run ruff check .` and `cd web && npm run lint && npx tsc --noEmit`.
- Do not run `ruff format`; the repository has not adopted it.
- Do not manually edit `CHANGELOG.md` or any generated file.
- Commit after every task. Do not add an agent co-author.
- Do not push mid-day. Run the no-mistakes gate once after every Day 4 task and real end-to-end check passes; never push directly to origin.

## File map

Backend responsibilities:

- `api/alembic/versions/0005_review_and_memories.py`: add backward-compatible run lifecycle columns and generation version constraints, and create memories and edits.
- `api/alembic/versions/0006_board_run_status.py`: atomically normalize old mixed statuses and enforce board, run, and stage values when Task 2 switches the runtime.
- `api/app/models.py`: SQLAlchemy definitions for the new lifecycle fields, numbered resume versions, memories, and edits.
- `api/app/pipeline/events.py`: checkpoint persistence that updates board milestones separately from run lifecycle.
- `api/app/pipeline/graph.py`: current-stage tracking and terminal run-state updates around the unchanged four-stage graph.
- `api/app/pipeline/rerun.py`: one dependency-aware invalidation table for stage re-runs.
- `api/app/queue.py`: tagged `pipeline` and `memory` work items on the existing reliable Redis list.
- `api/app/memory/distance.py`: exact, dependency-free Levenshtein character distance.
- `api/app/memory/extract.py`: structured memory-decision schema and prompt.
- `api/app/memory/worker.py`: idempotent background extraction, embedding, event logging, and failure recording.
- `api/app/review.py`: read-model helpers that select current versions and resolve resume evidence.
- `api/app/routes/jobs.py`: job creation/list/detail, enqueue, status transition, re-run, and existing event endpoints.
- `api/app/routes/review.py`: review payload, brief editing, `.tex` fallback, answer edits, memory polling/retry, memory list, and soft deactivation.

Frontend responsibilities:

- `web/src/lib/types.ts`: exact API response and mutation types.
- `web/src/lib/api.ts`: same-origin JSON helper with typed `ApiError`.
- `web/src/lib/status.ts`: board order, labels, run labels, and presentation metadata.
- `web/src/components/app-shell.tsx`: restrained global masthead and navigation.
- `web/src/components/status-chip.tsx`: shared accessible status treatment.
- `web/src/components/pipeline-board.tsx`: loading, polling, grouping, optimistic status movement, and responsive board/list switch.
- `web/src/components/job-intake.tsx`: inline paste-or-URL intake and explicit run action.
- `web/src/components/job-card.tsx`: compact application summary and manual status control.
- `web/src/components/review/job-review.tsx`: detail orchestration, polling, status and re-run mutations.
- `web/src/components/review/stage-rail.tsx`: four-stage execution state and retry affordances.
- `web/src/components/review/research-brief.tsx`: editable structured brief with source links.
- `web/src/components/review/resume-review.tsx`: PDF or `.tex` fallback, full bullet plan, and verified evidence annotations.
- `web/src/components/review/answer-editor.tsx`: side-by-side generated/current text, limit counters, citations, unsupported claims, and edit save.
- `web/src/components/review/memory-panel.tsx`: pending, failed, skipped, active, retry, and deactivate states.
- `web/src/app/page.tsx`: board route.
- `web/src/app/jobs/[id]/page.tsx`: Next.js 16 dynamic route wrapper.
- `web/src/app/runs/page.tsx`: redirect from the obsolete bare run page to the board.
- `web/e2e/mock-api.ts`: deterministic API interception shared by UI tests.
- `web/e2e/pipeline.spec.ts`: board and intake behavior.
- `web/e2e/review.spec.ts`: review, edit, memory, and re-run behavior.

---

### Task 1: Persist board state, generation history, edits, and memories

**Files:**
- Create: `api/alembic/versions/0005_review_and_memories.py`
- Modify: `api/app/models.py`
- Modify: `api/tests/conftest.py`
- Test: `api/tests/test_models.py`

**Interfaces:**
- Consumes: existing `Job`, `ResumeVersion`, `Draft`, `Event`, `settings.embed_dim`, and migration revision `0004`.
- Produces: backward-compatible `Job.run_status: str`, `Job.current_stage: str | None`, `ResumeVersion.version: int`, `Memory`, and `Edit`; database constraints pin generation lineages, memory type, and memory work states. Board/run constraints land with the runtime switch in Task 2 so every task boundary stays green.

- [x] **Step 1: Write the failing model tests**

Append these imports and tests to `api/tests/test_models.py`:

```python
from app.models import Draft, Edit, Event, Job, LibraryEntry, Memory, ResumeVersion


def test_job_tracks_board_state_separately_from_worker_state(session):
    job = Job(
        status="in_review",
        run_status="running",
        current_stage="draft",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()
    session.expire(job)

    assert job.status == "in_review"
    assert job.run_status == "running"
    assert job.current_stage == "draft"


def test_resume_and_draft_versions_are_unique_within_their_lineage(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(job_id=job.id, version=1, plan={}, tex="v1"),
            ResumeVersion(job_id=job.id, version=2, plan={}, tex="v2"),
            Draft(job_id=job.id, question="Why us?", version=1, answer="v1"),
            Draft(job_id=job.id, question="Why us?", version=2, answer="v2"),
        ]
    )
    session.commit()

    resumes = session.scalars(
        select(ResumeVersion).where(ResumeVersion.job_id == job.id).order_by(ResumeVersion.version)
    ).all()
    drafts = session.scalars(
        select(Draft).where(Draft.job_id == job.id).order_by(Draft.version)
    ).all()
    assert [row.version for row in resumes] == [1, 2]
    assert [row.version for row in drafts] == [1, 2]


def test_edit_links_an_immutable_diff_to_one_extracted_memory(session):
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    draft = Draft(job_id=job.id, question="Why us?", answer="I build agents.")
    session.add(draft)
    session.flush()
    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Prefer direct openings.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(memory)
    session.flush()
    edit = Edit(
        draft_id=draft.id,
        before_text="I build agents.",
        after_text="I build reliable agents.",
        edit_distance=9,
        memory_id=memory.id,
        memory_status="complete",
    )
    session.add(edit)
    session.commit()
    session.expire(edit)

    assert edit.before_text == "I build agents."
    assert edit.after_text == "I build reliable agents."
    assert edit.edit_distance == 9
    assert edit.memory_id == memory.id
    assert memory.active is True
```

Add a constraint test:

```python
import pytest
from sqlalchemy.exc import IntegrityError


def test_duplicate_draft_version_is_rejected(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            Draft(job_id=job.id, question="Why us?", version=1, answer="first"),
            Draft(job_id=job.id, question="Why us?", version=1, answer="second"),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()
```

- [x] **Step 2: Run the model tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_models.py -q
```

Expected: collection fails because `Edit` and `Memory` do not exist, followed by missing `Job.run_status` once the imports are introduced.

- [x] **Step 3: Create migration `0005`**

Create `api/alembic/versions/0005_review_and_memories.py`:

```python
"""review workflow and memories"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from app.config import settings

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

MEMORY_TYPES = ("voice_rule", "fact", "preference")
MEMORY_STATES = ("pending", "processing", "complete", "skipped", "failed")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("run_status", sa.Text(), nullable=False, server_default="idle"),
    )
    op.add_column("jobs", sa.Column("current_stage", sa.Text(), nullable=True))

    # Keep the old status untouched until Task 2 changes every runtime writer and test in one green
    # boundary. Backfill the new lifecycle for visibility without enforcing its final values yet.
    op.execute(
        """
        UPDATE jobs
        SET run_status = CASE
            WHEN status = 'drafted' THEN 'completed'
            WHEN status IN ('failed', 'running', 'researching', 'tailoring', 'drafting') THEN 'failed'
            ELSE 'idle'
        END
        """
    )

    op.add_column(
        "resume_versions",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (
                PARTITION BY job_id ORDER BY created_at, id
            ) AS n
            FROM resume_versions
        )
        UPDATE resume_versions
        SET version = ranked.n
        FROM ranked
        WHERE resume_versions.id = ranked.id
        """
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (
                PARTITION BY job_id, question ORDER BY created_at, id
            ) AS n
            FROM drafts
        )
        UPDATE drafts
        SET version = ranked.n
        FROM ranked
        WHERE drafts.id = ranked.id
        """
    )
    op.create_unique_constraint(
        "uq_resume_versions_job_version",
        "resume_versions",
        ["job_id", "version"],
    )
    op.create_unique_constraint(
        "uq_drafts_job_question_version",
        "drafts",
        ["job_id", "question", "version"],
    )

    op.create_table(
        "memories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False, server_default="global"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(settings.embed_dim), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            f"type IN ({_quoted(MEMORY_TYPES)})",
            name="ck_memories_type",
        ),
    )
    op.create_index(
        "ix_memories_active_created_at",
        "memories",
        ["active", "created_at"],
    )

    op.create_table(
        "edits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "draft_id",
            sa.Uuid(),
            sa.ForeignKey("drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("before_text", sa.Text(), nullable=False),
        sa.Column("after_text", sa.Text(), nullable=False),
        sa.Column("edit_distance", sa.Integer(), nullable=False),
        sa.Column(
            "memory_id",
            sa.Uuid(),
            sa.ForeignKey("memories.id", ondelete="SET NULL"),
            nullable=True,
            unique=True,
        ),
        sa.Column(
            "memory_status",
            sa.Text(),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("memory_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            f"memory_status IN ({_quoted(MEMORY_STATES)})",
            name="ck_edits_memory_status",
        ),
    )
    op.create_index("ix_edits_draft_created_at", "edits", ["draft_id", "created_at"])


def downgrade() -> None:
    op.drop_table("edits")
    op.drop_table("memories")
    op.drop_constraint(
        "uq_drafts_job_question_version",
        "drafts",
        type_="unique",
    )
    op.drop_constraint(
        "uq_resume_versions_job_version",
        "resume_versions",
        type_="unique",
    )
    op.drop_column("resume_versions", "version")
    op.drop_column("jobs", "current_stage")
    op.drop_column("jobs", "run_status")
```

- [x] **Step 4: Add the SQLAlchemy models**

In `api/app/models.py`, add `UniqueConstraint` to the SQLAlchemy imports. Add these fields to `Job` immediately after `status`:

```python
    # `status` is the durable application-board state. Worker ownership belongs to run_status.
    run_status: Mapped[str] = mapped_column(Text, default="idle", server_default="idle")
    current_stage: Mapped[str | None] = mapped_column(Text, nullable=True)
```

Add this field and table constraint to `ResumeVersion`:

```python
    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "version",
            name="uq_resume_versions_job_version",
        ),
    )

    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
```

Add this table constraint to `Draft`:

```python
    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "question",
            "version",
            name="uq_drafts_job_question_version",
        ),
    )
```

Append the new models:

```python
class Memory(Base):
    """One typed, embedded learning extracted from an accepted answer edit."""

    __tablename__ = "memories"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    type: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, default="global", server_default="global")
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embed_dim))
    active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class Edit(Base):
    """An immutable accepted before/after pair and the memory learned from it."""

    __tablename__ = "edits"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("drafts.id", ondelete="CASCADE"),
    )
    before_text: Mapped[str] = mapped_column(Text)
    after_text: Mapped[str] = mapped_column(Text)
    edit_distance: Mapped[int] = mapped_column(Integer)
    memory_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("memories.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    memory_status: Mapped[str] = mapped_column(
        Text,
        default="pending",
        server_default="pending",
    )
    memory_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
```

- [x] **Step 5: Truncate the new tables in dependency order**

Replace the truncation string in `api/tests/conftest.py` with:

```python
                "TRUNCATE edits, memories, library_entries, drafts, resume_versions, events, jobs "
                "RESTART IDENTITY CASCADE"
```

- [x] **Step 6: Run the migration and model tests**

Run:

```bash
cd api && uv run alembic upgrade head && uv run pytest tests/test_models.py -q
```

Expected: migration `0005` applies and every model test passes.

- [x] **Step 7: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 8: Commit**

```bash
git add api/alembic/versions/0005_review_and_memories.py api/app/models.py api/tests/conftest.py api/tests/test_models.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: add review workflow and memory persistence"
```

---

### Task 2: Separate run lifecycle and make generated artifacts truly versioned

**Files:**
- Create: `api/alembic/versions/0006_board_run_status.py`
- Create: `api/app/pipeline/rerun.py`
- Create: `api/app/versions.py`
- Modify: `api/app/pipeline/events.py`
- Modify: `api/app/pipeline/graph.py`
- Modify: `api/app/pipeline/nodes/draft.py`
- Modify: `api/app/pipeline/nodes/tailor.py`
- Modify: `api/app/queue.py`
- Modify: `api/tests/test_events.py`
- Modify: `api/tests/test_models.py`
- Test: `api/tests/test_graph.py`
- Test: `api/tests/test_queue.py`
- Test: `api/tests/test_draft.py`
- Test: `api/tests/test_tailor.py`
- Test: `api/tests/test_rerun.py`

**Interfaces:**
- Consumes: `JobState`, ordered `NODES`, `ResumeVersion`, `Draft`, and the single-worker claim invariant.
- Produces: `invalidate_from(job: Job, stage: Stage) -> JobState`, `next_version(session, model, *filters) -> int`, worker claims based on `run_status`, and immutable PDF names `resume-v{version}.pdf`.

- [x] **Step 1: Write the failing invalidation and lifecycle tests**

Create `api/tests/test_rerun.py`:

```python
from app.models import Job
from app.pipeline.rerun import invalidate_from

COMPLETE = {
    "job_id": "00000000-0000-0000-0000-000000000000",
    "source_kind": "text",
    "source_value": "jd",
    "parsed": {
        "company": "Acme",
        "role": "Engineer",
        "requirements": [],
        "questions": [],
    },
    "brief": {"summary": "Acme builds robots."},
    "plan": {
        "rationale": "fit",
        "roles": [],
        "projects": [],
        "skills": [],
        "dropped": [],
    },
    "resume_pdf_path": "job/resume-v1.pdf",
    "resume_compile_error": None,
    "answers": [],
    "failed_node": None,
    "error": None,
}


def _job(session) -> Job:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state=COMPLETE,
    )
    session.add(job)
    session.flush()
    return job


def test_rerun_research_clears_every_dependent_checkpoint(session):
    job = _job(session)

    state = invalidate_from(job, "research")

    assert state.parsed is not None
    assert state.brief is None
    assert state.plan is None
    assert state.answers is None
    assert state.resume_pdf_path is None
    assert job.status == "saved"
    assert job.run_status == "idle"


def test_rerun_tailor_preserves_research_but_clears_resume_and_answers(session):
    job = _job(session)

    state = invalidate_from(job, "tailor")

    assert state.brief is not None
    assert state.plan is None
    assert state.answers is None
    assert job.status == "researched"


def test_rerun_draft_keeps_the_current_resume(session):
    job = _job(session)

    state = invalidate_from(job, "draft")

    assert state.plan is not None
    assert state.resume_pdf_path == "job/resume-v1.pdf"
    assert state.answers is None
    assert job.status == "researched"
```

Update graph and queue assertions so the final board status is `drafted`, `run_status` is `completed`, and `current_stage` is `None`; a failed node leaves the last valid board status unchanged and sets `run_status == "failed"` plus `current_stage == failed_node`. Update claim tests so only `run_status == "queued"` is claimable, and claiming sets `run_status == "running"` without changing `status`.

Add to `api/tests/test_draft.py`:

```python
def test_draft_rerun_increments_each_questions_version(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    generated = DraftedAnswer(
        answer="I built Lattice.",
        citations=[
            Citation(
                claim="built Lattice",
                entry_id=ids["master.md#projects-lattice"],
            )
        ],
    )
    answers["queue"] = [generated, generated]
    state = _state(job, [Question(text="What have you built?")])
    deps = _deps(session, tmp_path)

    first, _ = draft_node(state, deps)
    session.commit()
    rerun = first.model_copy(update={"answers": None})
    draft_node(rerun, deps)
    session.commit()

    rows = session.scalars(
        select(Draft)
        .where(Draft.job_id == job.id)
        .order_by(Draft.version)
    ).all()
    assert [row.version for row in rows] == [1, 2]
```

Add to `api/tests/test_tailor.py`:

```python
def test_tailor_rerun_keeps_numbered_resume_versions(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))
    state = _state(job)

    first, _ = tailor_node(state, _deps(session, tmp_path))
    session.commit()
    patched["set_plan"](_plan(ids))
    rerun = first.model_copy(
        update={
            "plan": None,
            "resume_pdf_path": None,
            "resume_compile_error": None,
            "answers": None,
        }
    )
    tailor_node(rerun, _deps(session, tmp_path))
    session.commit()

    rows = session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job.id)
        .order_by(ResumeVersion.version)
    ).all()
    assert [row.version for row in rows] == [1, 2]
    assert [row.pdf_path for row in rows] == [
        f"{job.id}/resume-v1.pdf",
        f"{job.id}/resume-v2.pdf",
    ]
```

Update the existing tailor success assertion from `resume.pdf` to `resume-v1.pdf`.

- [x] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_rerun.py tests/test_graph.py tests/test_queue.py tests/test_draft.py tests/test_tailor.py -q
```

Expected: import failure for `app.pipeline.rerun`, then lifecycle and version assertions fail against the Day 3 behavior.

- [x] **Step 3: Atomically switch and constrain board and run statuses**

Create `api/alembic/versions/0006_board_run_status.py`:

```python
"""separate board and run status"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

BOARD_STATUSES = (
    "saved",
    "researched",
    "drafted",
    "in_review",
    "ready",
    "submitted",
    "replied",
)
RUN_STATUSES = ("idle", "queued", "running", "completed", "failed")
STAGES = ("ingest", "research", "tailor", "draft")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    # Convert every old mixed status from the last valid checkpoint. An interrupted worker becomes
    # failed and retryable; application progress never advances past the data actually stored.
    op.execute(
        """
        UPDATE jobs
        SET run_status = CASE
            WHEN status = 'drafted' THEN 'completed'
            WHEN status IN (
                'failed',
                'running',
                'researching',
                'tailoring',
                'drafting'
            ) THEN 'failed'
            ELSE run_status
        END
        """
    )
    op.execute(
        """
        UPDATE jobs
        SET status = CASE
            WHEN state ? 'answers'
                AND state->'answers' <> 'null'::jsonb
                THEN 'drafted'
            WHEN state ? 'brief'
                AND state->'brief' <> 'null'::jsonb
                THEN 'researched'
            ELSE 'saved'
        END
        """
    )
    op.create_check_constraint(
        "ck_jobs_status",
        "jobs",
        f"status IN ({_quoted(BOARD_STATUSES)})",
    )
    op.create_check_constraint(
        "ck_jobs_run_status",
        "jobs",
        f"run_status IN ({_quoted(RUN_STATUSES)})",
    )
    op.create_check_constraint(
        "ck_jobs_current_stage",
        "jobs",
        f"current_stage IS NULL OR current_stage IN ({_quoted(STAGES)})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_jobs_current_stage", "jobs", type_="check")
    op.drop_constraint("ck_jobs_run_status", "jobs", type_="check")
    op.drop_constraint("ck_jobs_status", "jobs", type_="check")
```

Update every test fixture that still writes a transient worker value into `Job.status`:

- `test_draft.py`: `_job` uses `status="researched", run_status="running", current_stage="draft"`.
- `test_tailor.py`: `_job` uses `status="researched", run_status="running", current_stage="tailor"`.
- `test_models.py`: resume setup rows use board status `researched`; use `run_status="running"` and the corresponding `current_stage`.
- `test_graph.py`: failed or running execution belongs in `run_status`; the board status is the last checkpoint milestone.
- `test_queue.py`: replace in-flight board statuses with one board status plus `run_status="running"` and the asserted `current_stage`.
- `test_events.py`: update `save_checkpoint` calls to the new `completed_stage` signature from Step 5 below.

Run:

```bash
cd api && uv run alembic upgrade head
```

Expected: migration `0006` applies. The focused tests still fail until the runtime changes below land in this same task.

- [x] **Step 4: Add dependency-aware checkpoint invalidation**

Create `api/app/pipeline/rerun.py`:

```python
from typing import Literal

from app.models import Job
from app.pipeline.state import JobState

Stage = Literal["ingest", "research", "tailor", "draft"]

INVALIDATED_FIELDS: dict[Stage, tuple[str, ...]] = {
    "ingest": (
        "parsed",
        "brief",
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "research": (
        "brief",
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "tailor": (
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "draft": ("answers",),
}

BOARD_BEFORE: dict[Stage, str] = {
    "ingest": "saved",
    "research": "saved",
    "tailor": "researched",
    "draft": "researched",
}

PREREQUISITE: dict[Stage, str | None] = {
    "ingest": None,
    "research": "parsed",
    "tailor": "brief",
    "draft": "plan",
}


def invalidate_from(job: Job, stage: Stage) -> JobState:
    """Clear one stage and every dependent checkpoint without deleting history."""
    state = JobState.model_validate(
        {
            **job.state,
            "job_id": str(job.id),
            "source_kind": job.source_kind,
            "source_value": job.source_value,
            "failed_node": None,
            "error": None,
        }
    )
    prerequisite = PREREQUISITE[stage]
    if prerequisite is not None and getattr(state, prerequisite) is None:
        raise ValueError(
            f"{stage} cannot run before {prerequisite} is available"
        )
    state = state.model_copy(
        update={field: None for field in INVALIDATED_FIELDS[stage]}
    )
    job.state = state.model_dump(mode="json")
    job.status = BOARD_BEFORE[stage]
    job.run_status = "idle"
    job.current_stage = None
    return state
```

- [x] **Step 5: Split checkpoint milestones from run lifecycle**

In `api/app/pipeline/events.py`, replace `save_checkpoint` with:

```python
BOARD_AFTER = {
    "research": "researched",
    "draft": "drafted",
}


def save_checkpoint(
    session: Session,
    state: JobState,
    completed_stage: str,
) -> None:
    """Persist graph state and advance only the durable board milestones."""
    job = session.get(Job, uuid.UUID(state.job_id))
    if job is None:
        raise ValueError(f"job {state.job_id} not found")
    job.state = state.model_dump(mode="json")
    job.current_stage = None
    if completed_stage in BOARD_AFTER:
        job.status = BOARD_AFTER[completed_stage]
    if state.parsed is not None:
        job.company = state.parsed.company
        job.role = state.parsed.role
    session.flush()
```

In `api/app/pipeline/graph.py`, delete `STATUS_AFTER`. At the start of `_execute_node`, before `node.started`, set and flush:

```python
    job.current_stage = name
    session.flush()
```

Replace successful checkpoint calls with:

```python
    save_checkpoint(session, state, completed_stage=name)
```

On the node-reported failure path, replace the old `save_checkpoint(..., status="failed")` call with:

```python
        job.state = state.model_dump(mode="json")
        job.run_status = "failed"
        job.current_stage = name
        session.flush()
```

On the unexpected exception path, set `job.run_status = "failed"` and `job.current_stage = name` before recording and committing `run.failed`.

At the end of `run_pipeline`, replace the terminal checkpoint call with:

```python
    job.run_status = "completed"
    job.current_stage = None
```

Do not change `NODES`, `RUNNERS`, graph edges, node prompts, retrieval, or grounding validation.

- [x] **Step 6: Claim work by run lifecycle rather than board status**

In `api/app/queue.py`, remove `RUNNABLE` and `IN_FLIGHT`. Replace `claim` and `recover_orphans`:

```python
def claim(session: Session, job_id: str) -> Job | None:
    """Claim one queued pipeline run without mutating its board column."""
    try:
        pk = uuid.UUID(job_id)
    except ValueError:
        return None

    job = session.get(Job, pk, with_for_update=True)
    if job is None or job.run_status != "queued":
        return None
    job.run_status = "running"
    job.current_stage = None
    session.flush()
    return job


def recover_orphans(session: Session) -> int:
    """Mark runs owned by a dead worker retryable while preserving board state."""
    orphans = session.scalars(
        select(Job).where(Job.run_status == "running")
    ).all()
    for job in orphans:
        job.run_status = "failed"
        record_event(
            session,
            job.id,
            "run.failed",
            node=job.current_stage,
            data={"error": "worker restarted mid-run"},
        )
    session.commit()
    return len(orphans)
```

In the `process_one` exception fallback, set `stuck.run_status = "failed"` rather than changing its board status.

- [x] **Step 7: Number generated rows and keep every PDF**

Create `api/app/versions.py`:

```python
from sqlalchemy import func, select


def next_version(session, model, *criteria) -> int:
    """Return the next one-based version inside a caller-defined lineage."""
    latest = session.scalar(
        select(func.max(model.version)).where(*criteria)
    )
    return (latest or 0) + 1
```

Import `next_version` into both node modules. Do not duplicate the helper.

In `draft_node`, compute each question's version immediately before adding its row:

```python
        version = next_version(
            session,
            Draft,
            Draft.job_id == uuid.UUID(state.job_id),
            Draft.question == answer.question,
        )
```

Pass `version=version` into `Draft`.

In `tailor_node`, compute the resume version before compilation:

```python
    version = next_version(
        session,
        ResumeVersion,
        ResumeVersion.job_id == uuid.UUID(state.job_id),
    )
```

Compile with:

```python
        pdf = compile_pdf(
            tex,
            artifacts_dir / str(state.job_id),
            name=f"resume-v{version}",
        )
```

Pass `version=version` into `ResumeVersion`. The existing Day 3 `resume.pdf` remains valid for version 1; only newly generated versions use unique filenames.

- [x] **Step 8: Run the lifecycle and version tests**

Run:

```bash
cd api && uv run pytest tests/test_rerun.py tests/test_events.py tests/test_models.py tests/test_graph.py tests/test_queue.py tests/test_draft.py tests/test_tailor.py -q
```

Expected: all focused tests pass.

- [x] **Step 9: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 10: Commit**

```bash
git add api/alembic/versions/0006_board_run_status.py api/app/pipeline/rerun.py api/app/versions.py api/app/pipeline/events.py api/app/pipeline/graph.py api/app/pipeline/nodes/draft.py api/app/pipeline/nodes/tailor.py api/app/queue.py api/tests/test_rerun.py api/tests/test_events.py api/tests/test_models.py api/tests/test_graph.py api/tests/test_queue.py api/tests/test_draft.py api/tests/test_tailor.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: separate run lifecycle and version generated artifacts"
```

---

### Task 3: Build one grounded review read model

**Files:**
- Create: `api/app/review.py`
- Create: `api/app/routes/review.py`
- Modify: `api/app/routes/jobs.py`
- Modify: `api/app/main.py`
- Modify: `api/tests/conftest.py`
- Test: `api/tests/test_review_api.py`
- Test: `api/tests/test_jobs_api.py`

**Interfaces:**
- Consumes: current `Job.state`, versioned `ResumeVersion` and `Draft` rows, `Edit`, `Memory`, and `LibraryEntry`.
- Produces: `build_review(session: Session, job: Job) -> dict`, `GET /jobs/{id}/review`, and `GET /jobs/{id}/resume.tex`; list/detail job JSON gains `run_status`, `current_stage`, `updated_at`, and `question_count`.

- [x] **Step 1: Share the API client fixture across route test modules**

Move the existing `FakeRedis` class and `client` fixture out of `api/tests/test_jobs_api.py` and into `api/tests/conftest.py`. Add these imports to `conftest.py` after `FAKE_EMBEDDINGS` is set:

```python
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import get_session, get_session_factory
from app.main import app
from app.queue import get_redis
```

Append the moved class and fixture:

```python
class FakeRedis:
    def __init__(self):
        self.pushed = []
        self.lists = {}

    def lpush(self, key, value):
        self.pushed.append((key, value))
        self.lists.setdefault(key, []).insert(0, value)

    def blmove(
        self,
        source,
        destination,
        timeout=0,
        src="LEFT",
        dest="RIGHT",
    ):
        items = self.lists.get(source) or []
        if not items:
            return None
        value = items.pop() if src == "RIGHT" else items.pop(0)
        target = self.lists.setdefault(destination, [])
        target.append(value) if dest == "RIGHT" else target.insert(0, value)
        return value

    def lrem(self, key, count, value):
        items = self.lists.get(key) or []
        if value not in items:
            return 0
        items.remove(value)
        return 1


@pytest.fixture()
def client(session, test_engine):
    fake_redis = FakeRedis()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.dependency_overrides[get_session_factory] = lambda: sessionmaker(
        bind=test_engine
    )
    with TestClient(app) as test_client:
        test_client.fake_redis = fake_redis
        yield test_client
    app.dependency_overrides.clear()
```

Remove the now-unused `pytest`, `TestClient`, `sessionmaker`, `get_session`, `get_session_factory`, `app`, and `get_redis` imports from `test_jobs_api.py`. Keep its `process_one` import.

- [x] **Step 2: Write failing review API tests**

Create `api/tests/test_review_api.py`, then add:

```python
import uuid

from app.config import settings
from app.models import Draft, Edit, Job, LibraryEntry, Memory, ResumeVersion


def _entry(session, ref: str, verified: bool = True) -> LibraryEntry:
    entry = LibraryEntry(
        source="master_md",
        source_ref=ref,
        title="Lattice",
        content="Built an agent router.",
        verified=verified,
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.flush()
    return entry


def test_review_returns_only_the_latest_generated_versions(client, session):
    entry = _entry(session, "master.md#projects-lattice")
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": ["Python"],
                "questions": [{"text": "Why us?"}],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {},
            "answers": [],
        },
    )
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(
                job_id=job.id,
                version=1,
                plan={"rationale": "old", "projects": []},
                tex="old",
            ),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={
                    "rationale": "current",
                    "roles": [],
                    "projects": [
                        {
                            "name": "Lattice",
                            "stack": "TypeScript",
                            "dates": "2026",
                            "bullets": [
                                {
                                    "text": "Built an agent router.",
                                    "entry_id": str(entry.id),
                                }
                            ],
                        }
                    ],
                    "skills": [],
                    "dropped": [],
                },
                tex="current",
                pdf_path=f"{job.id}/resume-v2.pdf",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=1,
                answer="Old answer.",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=2,
                answer="Current answer.",
                citations=[
                    {
                        "claim": "Built an agent router.",
                        "entry_id": str(entry.id),
                        "source_ref": entry.source_ref,
                    }
                ],
            ),
        ]
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/review").json()

    assert body["job"]["run_status"] == "completed"
    assert body["brief"]["summary"] == "Acme builds robots."
    assert body["resume"]["version"] == 2
    assert body["resume"]["plan"]["rationale"] == "current"
    assert body["resume"]["sources"][str(entry.id)] == {
        "source_ref": entry.source_ref,
        "title": "Lattice",
        "verified": True,
    }
    assert [(row["version"], row["original_answer"]) for row in body["drafts"]] == [
        (2, "Current answer.")
    ]


def test_review_uses_the_latest_edit_as_current_answer(client, session):
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        version=1,
        answer="Original.",
    )
    session.add(draft)
    session.flush()
    first = Edit(
        draft_id=draft.id,
        before_text="Original.",
        after_text="First edit.",
        edit_distance=10,
        memory_status="skipped",
    )
    second = Edit(
        draft_id=draft.id,
        before_text="First edit.",
        after_text="Current edit.",
        edit_distance=7,
        memory_status="pending",
    )
    session.add_all([first, second])
    session.commit()

    row = client.get(f"/jobs/{job.id}/review").json()["drafts"][0]

    assert row["original_answer"] == "Original."
    assert row["current_answer"] == "Current edit."
    assert row["latest_edit"]["id"] == str(second.id)
    assert row["latest_edit"]["memory_status"] == "pending"


def test_resume_tex_returns_the_latest_fallback(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(job_id=job.id, version=1, plan={}, tex="old"),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={},
                tex="current tex",
                compile_error="compile failed",
            ),
        ]
    )
    session.commit()

    response = client.get(f"/jobs/{job.id}/resume.tex")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "current tex"
```

Add to `api/tests/test_jobs_api.py`:

```python
def test_list_jobs_includes_board_and_run_summary(client, session):
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="jd",
        state={
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "questions": [{"text": "Why us?"}, {"text": "Why you?"}],
            }
        },
    )
    session.add(job)
    session.commit()

    body = client.get("/jobs").json()[0]
    assert body["status"] == "researched"
    assert body["run_status"] == "running"
    assert body["current_stage"] == "tailor"
    assert body["question_count"] == 2
    assert body["updated_at"] is not None
```

- [x] **Step 3: Run the review tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_review_api.py tests/test_jobs_api.py -q
```

Expected: `GET /jobs/{id}/review` and `/resume.tex` return 404, and list output lacks run summary fields.

- [x] **Step 4: Create the review read model**

Create `api/app/review.py`:

```python
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Draft, Edit, Job, LibraryEntry, Memory, ResumeVersion


def latest_resume(
    session: Session,
    job_id: uuid.UUID,
) -> ResumeVersion | None:
    return session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job_id)
        .order_by(
            ResumeVersion.version.desc(),
            ResumeVersion.created_at.desc(),
            ResumeVersion.id.desc(),
        )
    ).first()


def latest_drafts(session: Session, job: Job) -> list[Draft]:
    rows = session.scalars(
        select(Draft)
        .where(Draft.job_id == job.id)
        .order_by(
            Draft.question,
            Draft.version.desc(),
            Draft.created_at.desc(),
            Draft.id.desc(),
        )
    ).all()
    newest: dict[str, Draft] = {}
    for row in rows:
        newest.setdefault(row.question, row)

    parsed = job.state.get("parsed") or {}
    question_order = [
        question.get("text")
        for question in parsed.get("questions", [])
        if question.get("text")
    ]
    ordered = [newest.pop(question) for question in question_order if question in newest]
    ordered.extend(sorted(newest.values(), key=lambda row: row.question))
    return ordered


def latest_edit(
    session: Session,
    draft_id: uuid.UUID,
) -> Edit | None:
    return session.scalars(
        select(Edit)
        .where(Edit.draft_id == draft_id)
        .order_by(Edit.created_at.desc(), Edit.id.desc())
    ).first()


def memory_dict(memory: Memory | None) -> dict | None:
    if memory is None:
        return None
    return {
        "id": str(memory.id),
        "type": memory.type,
        "scope": memory.scope,
        "content": memory.content,
        "active": memory.active,
        "created_at": (
            memory.created_at.isoformat()
            if memory.created_at
            else None
        ),
    }


def edit_dict(
    session: Session,
    edit: Edit | None,
) -> dict | None:
    if edit is None:
        return None
    memory = (
        session.get(Memory, edit.memory_id)
        if edit.memory_id is not None
        else None
    )
    return {
        "id": str(edit.id),
        "before_text": edit.before_text,
        "after_text": edit.after_text,
        "edit_distance": edit.edit_distance,
        "memory_status": edit.memory_status,
        "memory_error": edit.memory_error,
        "memory": memory_dict(memory),
        "created_at": (
            edit.created_at.isoformat()
            if edit.created_at
            else None
        ),
    }


def _entry_ids(plan: dict) -> set[uuid.UUID]:
    found: set[uuid.UUID] = set()
    for group in ("roles", "projects"):
        for item in plan.get(group, []):
            for bullet in item.get("bullets", []):
                try:
                    found.add(uuid.UUID(bullet["entry_id"]))
                except (KeyError, TypeError, ValueError):
                    continue
    return found


def _source_map(
    session: Session,
    plan: dict,
) -> dict[str, dict]:
    ids = _entry_ids(plan)
    if not ids:
        return {}
    rows = session.scalars(
        select(LibraryEntry).where(LibraryEntry.id.in_(ids))
    ).all()
    return {
        str(row.id): {
            "source_ref": row.source_ref,
            "title": row.title,
            "verified": row.verified,
        }
        for row in rows
    }


def build_review(session: Session, job: Job) -> dict:
    resume = latest_resume(session, job.id)
    drafts = latest_drafts(session, job)
    return {
        "job": {
            "id": str(job.id),
            "status": job.status,
            "run_status": job.run_status,
            "current_stage": job.current_stage,
            "source_kind": job.source_kind,
            "source_value": job.source_value,
            "company": job.company,
            "role": job.role,
            "question_count": len(
                (job.state.get("parsed") or {}).get("questions", [])
            ),
            "created_at": (
                job.created_at.isoformat() if job.created_at else None
            ),
            "updated_at": (
                job.updated_at.isoformat() if job.updated_at else None
            ),
        },
        "parsed": job.state.get("parsed"),
        "brief": job.state.get("brief"),
        "resume": (
            None
            if resume is None
            else {
                "id": str(resume.id),
                "version": resume.version,
                "plan": resume.plan,
                "pdf_available": resume.pdf_path is not None,
                "tex_available": bool(resume.tex),
                "compile_error": resume.compile_error,
                "sources": _source_map(session, resume.plan),
            }
        ),
        "drafts": [
            {
                "id": str(draft.id),
                "version": draft.version,
                "question": draft.question,
                "word_limit": draft.word_limit,
                "char_limit": draft.char_limit,
                "original_answer": draft.answer,
                "current_answer": (
                    current.after_text if current is not None else draft.answer
                ),
                "citations": draft.citations,
                "unsupported_claims": draft.unsupported_claims,
                "over_limit": draft.over_limit,
                "latest_edit": edit_dict(session, current),
            }
            for draft in drafts
            for current in [latest_edit(session, draft.id)]
        ],
    }
```

- [x] **Step 5: Add the review routes**

Create `api/app/routes/review.py`:

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Job
from app.review import build_review, latest_resume

router = APIRouter(tags=["review"])


def _job_or_404(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@router.get("/jobs/{job_id}/review")
def get_review(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    return build_review(session, _job_or_404(session, job_id))


@router.get("/jobs/{job_id}/resume.tex")
def get_resume_tex(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> PlainTextResponse:
    _job_or_404(session, job_id)
    resume = latest_resume(session, job_id)
    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="no tailored resume for this job",
        )
    return PlainTextResponse(
        resume.tex,
        headers={
            "Content-Disposition": (
                f'attachment; filename="resume-{job_id}-v{resume.version}.tex"'
            )
        },
    )
```

Register it in `api/app/main.py`:

```python
from app.routes.review import router as review_router

app.include_router(review_router)
```

- [x] **Step 6: Enrich job summaries and reuse the latest-resume helper**

In `api/app/routes/jobs.py`, import `latest_resume` from `app.review`, delete the local `_latest_resume`, and replace its callers. Extend `_job_dict`:

```python
    parsed = job.state.get("parsed") or {}
    body = {
        "id": str(job.id),
        "status": job.status,
        "run_status": job.run_status,
        "current_stage": job.current_stage,
        "source_kind": job.source_kind,
        "source_value": job.source_value,
        "company": job.company,
        "role": job.role,
        "question_count": len(parsed.get("questions", [])),
        "created_at": (
            job.created_at.isoformat() if job.created_at else None
        ),
        "updated_at": (
            job.updated_at.isoformat() if job.updated_at else None
        ),
    }
```

Keep `GET /jobs/{id}/artifacts` backward compatible for the old `/runs` page until Task 8 redirects it, but make its draft selection call `latest_drafts(session, job)` so it never returns superseded versions.

- [x] **Step 7: Run the focused API tests**

Run:

```bash
cd api && uv run pytest tests/test_review_api.py tests/test_jobs_api.py -q
```

Expected: all focused tests pass.

- [x] **Step 8: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 9: Commit**

```bash
git add api/app/review.py api/app/routes/review.py api/app/routes/jobs.py api/app/main.py api/tests/conftest.py api/tests/test_review_api.py api/tests/test_jobs_api.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: expose current grounded review state"
```

---

### Task 4: Add explicit board transitions, run enqueueing, and stage re-runs

**Files:**
- Create: `api/app/jobs.py`
- Modify: `api/app/routes/jobs.py`
- Modify: `api/app/queue.py`
- Test: `api/tests/test_jobs_api.py`

**Interfaces:**
- Consumes: `invalidate_from(job, stage)`, Redis enqueue, and the board/run constraints from Task 1.
- Produces: `BOARD_STATUSES`, `ACTIVE_RUN_STATUSES`, `queue_job(session, redis, job)`, `PATCH /jobs/{id}/status`, and `POST /jobs/{id}/rerun`.

- [x] **Step 1: Write failing mutation tests**

Add `import uuid` to `api/tests/test_jobs_api.py`. Add this helper above the tests:

```python
def _complete_job(session) -> Job:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": [],
                "questions": [],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {
                "rationale": "fit",
                "roles": [],
                "projects": [],
                "skills": [],
                "dropped": [],
            },
            "resume_pdf_path": "job/resume-v1.pdf",
            "resume_compile_error": None,
            "answers": [],
            "failed_node": None,
            "error": None,
        },
    )
    session.add(job)
    session.flush()
    return job
```

Append:

```python
def test_status_change_moves_the_board_card_and_records_an_event(
    client,
    session,
):
    job = Job(
        status="drafted",
        run_status="completed",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/status",
        json={"status": "in_review"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "in_review"
    event = session.scalars(
        select(Event)
        .where(Event.job_id == job.id)
        .order_by(Event.id.desc())
    ).first()
    assert event.type == "job.status_changed"
    assert event.data == {
        "from": "drafted",
        "to": "in_review",
        "actor": "human",
    }


def test_status_change_is_blocked_while_a_run_is_active(client, session):
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.commit()

    response = client.patch(
        f"/jobs/{job.id}/status",
        json={"status": "ready"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "wait for the active run to finish before moving this job"
    )


def test_run_marks_the_job_queued_before_enqueueing(client, session):
    job_id = client.post("/jobs", json={"source": "raw jd"}).json()["id"]

    response = client.post(f"/jobs/{job_id}/run")

    assert response.status_code == 202
    job = session.get(Job, uuid.UUID(job_id))
    assert job.run_status == "queued"
    assert client.fake_redis.pushed == [
        ("tailor:runs", f'{{"id":"{job_id}","kind":"pipeline"}}')
    ]


def test_finished_job_requires_an_explicit_rerun_stage(client, session):
    job = Job(
        status="drafted",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state={"answers": []},
    )
    session.add(job)
    session.commit()

    response = client.post(f"/jobs/{job.id}/run")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "finished jobs require an explicit rerun stage"
    )


def test_rerun_draft_invalidates_answers_and_queues_the_suffix(
    client,
    session,
):
    job = _complete_job(session)

    response = client.post(
        f"/jobs/{job.id}/rerun",
        json={"stage": "draft"},
    )

    assert response.status_code == 202
    session.refresh(job)
    assert job.state["plan"] is not None
    assert job.state["answers"] is None
    assert job.status == "researched"
    assert job.run_status == "queued"
    assert response.json()["invalidated"] == ["draft"]
```

Add validation tests for an unknown board status, unknown stage, missing stage prerequisite, unknown job, and any mutation while `run_status` is `queued` or `running`.

- [x] **Step 2: Run the mutation tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_jobs_api.py -q
```

Expected: status and rerun endpoints return 405 or 404, and `/run` does not persist `run_status`.

- [x] **Step 3: Create the job transition service**

Create `api/app/jobs.py`:

```python
import json

from sqlalchemy.orm import Session

from app.models import Job
from app.pipeline.events import record_event

BOARD_STATUSES = (
    "saved",
    "researched",
    "drafted",
    "in_review",
    "ready",
    "submitted",
    "replied",
)
ACTIVE_RUN_STATUSES = {"queued", "running"}


def work_payload(kind: str, id: str) -> str:
    return json.dumps(
        {"kind": kind, "id": id},
        separators=(",", ":"),
        sort_keys=True,
    )


def queue_job(session: Session, redis_client, job: Job) -> None:
    """Persist queue ownership before publishing one idempotent work item."""
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise ValueError("job already queued or running")
    job.run_status = "queued"
    job.current_stage = None
    session.commit()
    try:
        redis_client.lpush(
            "tailor:runs",
            work_payload("pipeline", str(job.id)),
        )
    except Exception:
        job.run_status = "failed"
        session.commit()
        raise


def move_job(
    session: Session,
    job: Job,
    target: str,
    actor: str = "human",
) -> None:
    if target not in BOARD_STATUSES:
        raise ValueError(f"unknown board status: {target}")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise RuntimeError(
            "wait for the active run to finish before moving this job"
        )
    if target == job.status:
        return
    previous = job.status
    job.status = target
    record_event(
        session,
        job.id,
        "job.status_changed",
        data={"from": previous, "to": target, "actor": actor},
    )
    session.commit()
```

- [x] **Step 4: Encode and decode tagged work items**

In `api/app/queue.py`, add:

```python
import json
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class WorkItem:
    kind: Literal["pipeline", "memory"]
    id: str
    raw: str


def decode_work(raw: str) -> WorkItem:
    """Accept current tagged items and pre-Day-4 raw job UUIDs."""
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return WorkItem(kind="pipeline", id=raw, raw=raw)
    if not isinstance(body, dict):
        raise ValueError("work item must be an object")
    kind = body.get("kind")
    id = body.get("id")
    if kind not in {"pipeline", "memory"} or not isinstance(id, str):
        raise ValueError("invalid work item")
    return WorkItem(kind=kind, id=id, raw=raw)
```

Rename the low-level `enqueue` to `enqueue_raw(redis_client, raw)` and keep a compatibility alias until all current tests and callers are moved:

```python
def enqueue_raw(redis_client, raw: str) -> None:
    redis_client.lpush(QUEUE_KEY, raw)
```

`dequeue` continues returning the raw string because acknowledgement must remove the byte-identical item from the processing list. Task 5 will dispatch `decode_work(raw).kind`.

- [x] **Step 5: Add request models and routes**

In `api/app/routes/jobs.py`, add:

```python
from typing import Literal

from app.jobs import ACTIVE_RUN_STATUSES, move_job, queue_job
from app.pipeline.rerun import (
    INVALIDATED_FIELDS,
    invalidate_from,
)


class MoveJob(BaseModel):
    status: Literal[
        "saved",
        "researched",
        "drafted",
        "in_review",
        "ready",
        "submitted",
        "replied",
    ]


class RerunJob(BaseModel):
    stage: Literal["ingest", "research", "tailor", "draft"]
```

Replace `run_job`:

```python
@router.post("/{job_id}/run", status_code=202)
def run_job(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="job is already queued or running",
        )
    if job.run_status == "completed" and job.state.get("answers") is not None:
        raise HTTPException(
            status_code=409,
            detail="finished jobs require an explicit rerun stage",
        )
    queue_job(session, redis_client, job)
    return {"id": str(job.id), "queued": True}
```

Add:

```python
@router.patch("/{job_id}/status")
def update_status(
    job_id: uuid.UUID,
    body: MoveJob,
    session: Session = Depends(get_session),
) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    try:
        move_job(session, job, body.status)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _job_dict(job)


@router.post("/{job_id}/rerun", status_code=202)
def rerun_job(
    job_id: uuid.UUID,
    body: RerunJob,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="job is already queued or running",
        )
    try:
        invalidate_from(job, body.stage)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.commit()
    queue_job(session, redis_client, job)
    record_event(
        session,
        job.id,
        "run.rerun_requested",
        node=body.stage,
        data={"invalidated": list(INVALIDATED_FIELDS[body.stage])},
    )
    session.commit()
    return {
        "id": str(job.id),
        "queued": True,
        "stage": body.stage,
        "invalidated": [
            name
            for name in ("ingest", "research", "tailor", "draft")
            if name == body.stage
            or (
                body.stage == "ingest"
                or body.stage == "research" and name in {"tailor", "draft"}
                or body.stage == "tailor" and name == "draft"
            )
        ],
    }
```

If the final `invalidated` expression is hard to read during implementation, replace it with an explicit constant:

```python
INVALIDATED_STAGES = {
    "ingest": ["ingest", "research", "tailor", "draft"],
    "research": ["research", "tailor", "draft"],
    "tailor": ["tailor", "draft"],
    "draft": ["draft"],
}
```

Define that constant in `pipeline/rerun.py` and return `INVALIDATED_STAGES[body.stage]`. Do not keep both forms.

- [x] **Step 6: Run the focused mutation tests**

Run:

```bash
cd api && uv run pytest tests/test_jobs_api.py tests/test_queue.py tests/test_rerun.py -q
```

Expected: all focused tests pass.

- [x] **Step 7: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 8: Commit**

```bash
git add api/app/jobs.py api/app/routes/jobs.py api/app/queue.py api/tests/test_jobs_api.py api/tests/test_queue.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: add board transitions and stage reruns"
```

---

### Task 5: Extract typed memories asynchronously on the existing worker

**Files:**
- Create: `api/app/memory/__init__.py`
- Create: `api/app/memory/distance.py`
- Create: `api/app/memory/extract.py`
- Create: `api/app/memory/worker.py`
- Modify: `api/app/queue.py`
- Modify: `api/app/worker.py`
- Test: `api/tests/test_memory.py`
- Test: `api/tests/test_queue.py`

**Interfaces:**
- Consumes: tagged `WorkItem`, existing `extract()`, `Usage`, `Embedder`, `Edit -> Draft -> Job`, and append-only events.
- Produces: `edit_distance(before: str, after: str) -> int`, `MemoryDecision`, `extract_memory(llm, *, before, after, question, company, role)`, `process_memory(session, edit_id, llm, embedder) -> bool`, and queue dispatch for both `pipeline` and `memory`.

- [x] **Step 1: Write failing distance and extraction tests**

Create `api/tests/test_memory.py`:

```python
from types import SimpleNamespace

from sqlalchemy import select

from app.library.embedder import FakeEmbedder
from app.memory.distance import edit_distance
from app.memory.extract import MemoryDecision, extract_memory
from app.memory.worker import process_memory
from app.models import Draft, Edit, Event, Job, Memory


def test_character_edit_distance_handles_insert_delete_and_replace():
    assert edit_distance("", "") == 0
    assert edit_distance("agent", "agents") == 1
    assert edit_distance("direct", "concise") == 6
    assert edit_distance("abc", "ac") == 1


class FakeMessages:
    def __init__(self, decision):
        self.decision = decision
        self.prompts = []

    def parse(self, **kwargs):
        self.prompts.append(kwargs["messages"][0]["content"])
        return SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=self.decision,
            usage=SimpleNamespace(input_tokens=20, output_tokens=8),
        )


def _pending_edit(session):
    job = Job(
        status="in_review",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.flush()
    edit = Edit(
        draft_id=draft.id,
        before_text="I enjoy building systems.",
        after_text="I build systems end to end.",
        edit_distance=17,
    )
    session.add(edit)
    session.commit()
    return job, edit


def test_memory_prompt_is_grounded_only_in_the_edit():
    messages = FakeMessages(
        MemoryDecision(
            store=True,
            type="voice_rule",
            scope="global",
            content="Prefer direct openings.",
        )
    )

    decision, usage = extract_memory(
        SimpleNamespace(messages=messages),
        before="I enjoy building systems.",
        after="I build systems end to end.",
        question="Why us?",
        company="Acme",
        role="Engineer",
    )

    assert decision.content == "Prefer direct openings."
    assert usage.input_tokens == 20
    prompt = messages.prompts[0]
    assert "I enjoy building systems." in prompt
    assert "I build systems end to end." in prompt
    assert "master.md" not in prompt
    assert "library" not in prompt.lower()


def test_worker_embeds_and_links_one_memory_idempotently(session):
    job, edit = _pending_edit(session)
    llm = SimpleNamespace(
        messages=FakeMessages(
            MemoryDecision(
                store=True,
                type="preference",
                scope="global",
                content="Emphasize end-to-end ownership.",
            )
        )
    )

    assert process_memory(
        session,
        str(edit.id),
        llm,
        FakeEmbedder(),
    ) is True
    assert process_memory(
        session,
        str(edit.id),
        llm,
        FakeEmbedder(),
    ) is False

    session.expire_all()
    saved = session.get(Edit, edit.id)
    memory = session.get(Memory, saved.memory_id)
    assert saved.memory_status == "complete"
    assert memory.type == "preference"
    assert memory.content == "Emphasize end-to-end ownership."
    assert len(memory.embedding) > 0
    events = session.scalars(
        select(Event).where(Event.job_id == job.id).order_by(Event.id)
    ).all()
    assert [(event.type, event.node) for event in events] == [
        ("memory.extracted", "memory")
    ]
    assert events[0].input_tokens == 20


def test_worker_marks_a_non_reusable_edit_skipped(session):
    _, edit = _pending_edit(session)
    llm = SimpleNamespace(
        messages=FakeMessages(
            MemoryDecision(
                store=False,
                type=None,
                scope=None,
                content=None,
            )
        )
    )

    process_memory(session, str(edit.id), llm, FakeEmbedder())

    session.refresh(edit)
    assert edit.memory_status == "skipped"
    assert edit.memory_id is None


def test_worker_keeps_the_edit_when_extraction_fails(session):
    _, edit = _pending_edit(session)

    class BrokenMessages:
        def parse(self, **kwargs):
            raise RuntimeError("model unavailable")

    process_memory(
        session,
        str(edit.id),
        SimpleNamespace(messages=BrokenMessages()),
        FakeEmbedder(),
    )

    session.refresh(edit)
    assert edit.memory_status == "failed"
    assert edit.memory_error == "model unavailable"
    assert edit.after_text == "I build systems end to end."
```

Add `from app.jobs import work_payload` to `api/tests/test_queue.py`, then append:

```python
def test_process_one_dispatches_a_memory_work_item(
    session,
    monkeypatch,
):
    seen = []

    def fake_process_memory(
        worker_session,
        edit_id,
        llm_client,
        embedder,
    ):
        seen.append((worker_session, edit_id, llm_client, embedder))
        return True

    monkeypatch.setattr(
        queue_module,
        "process_memory",
        fake_process_memory,
    )
    redis = FakeRedis()
    llm_client = object()
    embedder = FakeEmbedder()
    queue_module.enqueue_raw(
        redis,
        work_payload("memory", "edit-1"),
    )

    assert process_one(
        session,
        redis,
        llm_client,
        embedder,
    ) is True
    assert seen == [(session, "edit-1", llm_client, embedder)]
    assert redis.lists[queue_module.PROCESSING_KEY] == []
```

- [x] **Step 2: Run the memory tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_memory.py -q
```

Expected: imports from `app.memory` fail.

- [x] **Step 3: Implement exact character edit distance**

Create empty `api/app/memory/__init__.py`. Create `api/app/memory/distance.py`:

```python
def edit_distance(before: str, after: str) -> int:
    """Levenshtein character distance using O(min(n, m)) memory."""
    if before == after:
        return 0
    if len(before) > len(after):
        before, after = after, before
    previous = list(range(len(before) + 1))
    for row, right in enumerate(after, start=1):
        current = [row]
        for column, left in enumerate(before, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left != right),
                )
            )
        previous = current
    return previous[-1]
```

- [x] **Step 4: Implement the typed extraction decision**

Create `api/app/memory/extract.py`:

```python
from typing import Literal

from pydantic import BaseModel, model_validator

from app.pipeline.events import Usage
from app.pipeline.llm import extract

MAX_TOKENS = 1024

MEMORY_PROMPT = """Decide whether one accepted answer edit contains a reusable learning about Basil.

Context:
- Company: {company}
- Role: {role}
- Application question: {question}

Generated answer before the edit:
<before>
{before}
</before>

Basil's accepted answer after the edit:
<after>
{after}
</after>

Return one decision:
- store=false when the change only fixes spelling, punctuation, length, or job-specific wording that should not transfer.
- store=true with type=voice_rule for reusable writing style, type=fact for an explicit correction to a fact about Basil, or type=preference for a reusable content or emphasis choice.
- scope is global unless the revised text explicitly makes the rule company-specific or role-specific; then use company:{company} or role:{role}.
- content is one concise standalone instruction that future drafting can apply.

Use only the before and after text. Do not infer an unstated fact. Do not turn removed text into a fact. Do not use an em dash."""


class MemoryDecision(BaseModel):
    store: bool
    type: Literal["voice_rule", "fact", "preference"] | None = None
    scope: str | None = None
    content: str | None = None

    @model_validator(mode="after")
    def complete_when_stored(self):
        fields = (self.type, self.scope, self.content)
        if self.store and any(value is None for value in fields):
            raise ValueError(
                "stored memories require type, scope, and content"
            )
        if not self.store and any(value is not None for value in fields):
            raise ValueError(
                "skipped memories must not carry memory fields"
            )
        if self.content is not None:
            cleaned = self.content.strip()
            if not cleaned:
                raise ValueError("memory content must not be blank")
            if "\u2014" in cleaned:
                raise ValueError("memory content must use a plain hyphen")
            self.content = cleaned
        return self


def extract_memory(
    llm,
    *,
    before: str,
    after: str,
    question: str,
    company: str,
    role: str,
) -> tuple[MemoryDecision, Usage]:
    return extract(
        llm,
        MEMORY_PROMPT.format(
            before=before,
            after=after,
            question=question,
            company=company,
            role=role,
        ),
        MemoryDecision,
        max_tokens=MAX_TOKENS,
        effort="low",
    )
```

The Unicode escape in the validator detects disallowed model output without placing that character in the repository.

- [x] **Step 5: Implement idempotent memory work**

Create `api/app/memory/worker.py`:

```python
import time
import uuid

from sqlalchemy.orm import Session

from app.library.embedder import Embedder
from app.memory.extract import extract_memory
from app.models import Draft, Edit, Job, Memory
from app.pipeline.events import Usage, record_event
from app.pipeline.llm import usage_of


def process_memory(
    session: Session,
    edit_id: str,
    llm,
    embedder: Embedder,
) -> bool:
    """Process one edit once. Failure is visible and retryable, not destructive."""
    try:
        pk = uuid.UUID(edit_id)
    except ValueError:
        return False
    edit = session.get(Edit, pk, with_for_update=True)
    if edit is None or edit.memory_status in {
        "complete",
        "skipped",
        "failed",
    }:
        return False
    draft = session.get(Draft, edit.draft_id)
    if draft is None:
        return False
    job = session.get(Job, draft.job_id)
    if job is None:
        return False

    edit.memory_status = "processing"
    edit.memory_error = None
    session.commit()
    started = time.monotonic()
    usage = Usage.zero()
    try:
        decision, usage = extract_memory(
            llm,
            before=edit.before_text,
            after=edit.after_text,
            question=draft.question,
            company=job.company or "unknown company",
            role=job.role or "unknown role",
        )
        if not decision.store:
            edit.memory_status = "skipped"
            record_event(
                session,
                job.id,
                "memory.skipped",
                node="memory",
                usage=usage,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            session.commit()
            return True

        assert decision.type is not None
        assert decision.scope is not None
        assert decision.content is not None
        vector = embedder.embed([decision.content])[0]
        memory = Memory(
            type=decision.type,
            scope=decision.scope,
            content=decision.content,
            embedding=vector,
        )
        session.add(memory)
        session.flush()
        edit.memory_id = memory.id
        edit.memory_status = "complete"
        record_event(
            session,
            job.id,
            "memory.extracted",
            node="memory",
            usage=usage,
            duration_ms=int((time.monotonic() - started) * 1000),
            data={
                "edit_id": str(edit.id),
                "memory_id": str(memory.id),
                "memory_type": memory.type,
            },
        )
        session.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        edit = session.get(Edit, pk)
        if edit is None:
            return False
        edit.memory_status = "failed"
        edit.memory_error = str(exc)
        record_event(
            session,
            job.id,
            "memory.failed",
            node="memory",
            usage=usage + usage_of(exc),
            duration_ms=int((time.monotonic() - started) * 1000),
            data={"edit_id": str(edit.id), "error": str(exc)},
        )
        session.commit()
        return True
```

- [x] **Step 6: Dispatch both work kinds**

In `api/app/queue.py`, import `process_memory`. Split the current pipeline body into `_process_pipeline`, preserving its claim, dependency construction, exception fallback, and acknowledgement behavior. Replace `process_one` with:

```python
def process_one(
    session: Session,
    redis_client,
    llm_client,
    embedder,
) -> bool:
    raw = dequeue(redis_client)
    if raw is None:
        return False
    try:
        item = decode_work(raw)
    except ValueError:
        acknowledge(redis_client, raw)
        return False

    try:
        if item.kind == "memory":
            process_memory(
                session,
                item.id,
                llm_client,
                embedder,
            )
            return True
        return _process_pipeline(
            session,
            item.id,
            llm_client,
            embedder,
        )
    finally:
        acknowledge(redis_client, item.raw)
```

`_process_pipeline` must no longer acknowledge internally because the shared `finally` owns that exactly once. Raw pre-Day-4 UUID items still decode as pipeline work.

Update the worker ready log in `api/app/worker.py` from "job(s)" to "work item(s)" where appropriate. Do not add a second worker, queue, scheduler, or polling loop.

- [x] **Step 7: Run memory and queue tests**

Run:

```bash
cd api && uv run pytest tests/test_memory.py tests/test_queue.py -q
```

Expected: all focused tests pass, including one pipeline work item and one memory work item through `process_one`.

- [x] **Step 8: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 9: Commit**

```bash
git add api/app/memory api/app/queue.py api/app/worker.py api/tests/test_memory.py api/tests/test_queue.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: extract typed memories in the worker"
```

---

### Task 6: Save authoritative edits and expose memory controls

**Files:**
- Modify: `api/app/routes/review.py`
- Modify: `api/app/review.py`
- Test: `api/tests/test_review_api.py`

**Interfaces:**
- Consumes: `edit_distance`, tagged memory work payloads, `edit_dict`, and immutable draft versions.
- Produces: `PATCH /jobs/{id}/brief`, `POST /drafts/{id}/edits`, `GET /edits/{id}`, `POST /edits/{id}/retry-memory`, `GET /memories`, and `DELETE /memories/{id}` as soft deactivation.

- [x] **Step 1: Write failing edit and memory route tests**

Add these helpers to `api/tests/test_review_api.py`:

```python
def _job_and_draft(session) -> tuple[Job, Draft]:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.flush()
    return job, draft


def _complete_job(session) -> Job:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": [],
                "questions": [],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {
                "rationale": "fit",
                "roles": [],
                "projects": [],
                "skills": [],
                "dropped": [],
            },
            "resume_pdf_path": "job/resume-v1.pdf",
            "resume_compile_error": None,
            "answers": [],
            "failed_node": None,
            "error": None,
        },
    )
    session.add(job)
    session.flush()
    return job
```

Append:

```python
def test_edit_saves_before_after_distance_and_queues_learning(
    client,
    session,
):
    job = Job(
        status="drafted",
        run_status="completed",
        source_kind="text",
        source_value="jd",
    )
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.commit()

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": "I enjoy building systems.",
            "after_text": "I build systems end to end.",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["memory_status"] == "pending"
    assert body["edit_distance"] > 0
    edit = session.get(Edit, uuid.UUID(body["id"]))
    assert edit.before_text == "I enjoy building systems."
    assert edit.after_text == "I build systems end to end."
    assert client.fake_redis.pushed == [
        (
            "tailor:runs",
            f'{{"id":"{edit.id}","kind":"memory"}}',
        )
    ]


def test_edit_rejects_a_stale_before_value(client, session):
    _, draft = _job_and_draft(session)
    session.add(
        Edit(
            draft_id=draft.id,
            before_text=draft.answer,
            after_text="Already saved.",
            edit_distance=10,
            memory_status="skipped",
        )
    )
    session.commit()

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": draft.answer,
            "after_text": "Conflicting save.",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "answer changed since this editor loaded; refresh before saving"
    )


def test_no_change_is_not_an_edit(client, session):
    _, draft = _job_and_draft(session)

    response = client.post(
        f"/drafts/{draft.id}/edits",
        json={
            "before_text": draft.answer,
            "after_text": draft.answer,
        },
    )

    assert response.status_code == 422


def test_brief_edit_preserves_generated_artifacts_and_records_review(
    client,
    session,
):
    job = _complete_job(session)
    old_plan = job.state["plan"]

    response = client.patch(
        f"/jobs/{job.id}/brief",
        json={
            "summary": "Corrected summary.",
            "product": "Robots",
            "funding": None,
            "stack": ["Python"],
            "recent_news": [],
            "sources": ["https://example.com/acme"],
        },
    )

    assert response.status_code == 200
    session.refresh(job)
    assert job.state["brief"]["summary"] == "Corrected summary."
    assert job.state["plan"] == old_plan
    event = session.scalars(
        select(Event)
        .where(Event.job_id == job.id)
        .order_by(Event.id.desc())
    ).first()
    assert event.type == "review.brief_updated"


def test_failed_memory_can_be_retried(client, session):
    _, draft = _job_and_draft(session)
    edit = Edit(
        draft_id=draft.id,
        before_text=draft.answer,
        after_text="Edited.",
        edit_distance=8,
        memory_status="failed",
        memory_error="model unavailable",
    )
    session.add(edit)
    session.commit()

    response = client.post(f"/edits/{edit.id}/retry-memory")

    assert response.status_code == 202
    session.refresh(edit)
    assert edit.memory_status == "pending"
    assert edit.memory_error is None


def test_memory_list_and_deactivate_are_human_controllable(
    client,
    session,
):
    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Prefer direct openings.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(memory)
    session.commit()

    listed = client.get("/memories").json()
    assert [row["id"] for row in listed] == [str(memory.id)]

    response = client.delete(f"/memories/{memory.id}")
    assert response.status_code == 204
    session.refresh(memory)
    assert memory.active is False
    assert client.get("/memories").json() == []
```

- [x] **Step 2: Run the route tests to verify they fail**

Run:

```bash
cd api && uv run pytest tests/test_review_api.py -q
```

Expected: new mutation routes return 404 or 405.

- [x] **Step 3: Add request schemas and serializers**

In `api/app/routes/review.py`, add:

```python
from pydantic import BaseModel, field_validator
from sqlalchemy import select

from app.jobs import work_payload
from app.memory.distance import edit_distance
from app.models import Draft, Edit, Event, Memory
from app.pipeline.events import record_event
from app.pipeline.state import ResearchBrief
from app.queue import QUEUE_KEY, get_redis
from app.review import edit_dict, latest_edit, memory_dict


class SaveEdit(BaseModel):
    before_text: str
    after_text: str

    @field_validator("after_text")
    @classmethod
    def after_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("accepted answer must not be blank")
        return value.strip()
```

Add:

```python
def _draft_or_404(session: Session, draft_id: uuid.UUID) -> Draft:
    draft = session.get(Draft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="draft not found")
    return draft


def _edit_or_404(session: Session, edit_id: uuid.UUID) -> Edit:
    edit = session.get(Edit, edit_id)
    if edit is None:
        raise HTTPException(status_code=404, detail="edit not found")
    return edit
```

- [x] **Step 4: Add brief editing and edit persistence**

Add to `api/app/routes/review.py`:

```python
@router.patch("/jobs/{job_id}/brief")
def update_brief(
    job_id: uuid.UUID,
    body: ResearchBrief,
    session: Session = Depends(get_session),
) -> dict:
    job = _job_or_404(session, job_id)
    if not job.state.get("parsed"):
        raise HTTPException(
            status_code=409,
            detail="run ingest before editing the research brief",
        )
    state = {
        **job.state,
        "brief": body.model_dump(mode="json"),
    }
    job.state = state
    if job.status == "saved":
        job.status = "researched"
    record_event(
        session,
        job.id,
        "review.brief_updated",
        node="research",
        data={"actor": "human"},
    )
    session.commit()
    return body.model_dump(mode="json")


@router.post("/drafts/{draft_id}/edits", status_code=201)
def save_edit(
    draft_id: uuid.UUID,
    body: SaveEdit,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    draft = _draft_or_404(session, draft_id)
    current = latest_edit(session, draft.id)
    current_text = (
        current.after_text if current is not None else draft.answer
    )
    if body.before_text != current_text:
        raise HTTPException(
            status_code=409,
            detail=(
                "answer changed since this editor loaded; "
                "refresh before saving"
            ),
        )
    if body.after_text == current_text:
        raise HTTPException(
            status_code=422,
            detail="accepted answer is unchanged",
        )
    edit = Edit(
        draft_id=draft.id,
        before_text=current_text,
        after_text=body.after_text,
        edit_distance=edit_distance(current_text, body.after_text),
    )
    session.add(edit)
    session.flush()
    record_event(
        session,
        draft.job_id,
        "review.answer_edited",
        node="draft",
        data={
            "draft_id": str(draft.id),
            "edit_id": str(edit.id),
            "edit_distance": edit.edit_distance,
            "before_length": len(edit.before_text),
            "after_length": len(edit.after_text),
        },
    )
    session.commit()
    try:
        redis_client.lpush(
            QUEUE_KEY,
            work_payload("memory", str(edit.id)),
        )
    except Exception:
        edit.memory_status = "failed"
        edit.memory_error = "memory queue unavailable"
        session.commit()
    return edit_dict(session, edit)
```

Do not auto-move the job to `in_review` from a hidden side effect. The UI exposes a clear board-status action and Basil remains in control of application state.

- [x] **Step 5: Add memory polling, retry, list, and soft deactivation**

Add:

```python
@router.get("/edits/{edit_id}")
def get_edit(
    edit_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    return edit_dict(session, _edit_or_404(session, edit_id))


@router.post("/edits/{edit_id}/retry-memory", status_code=202)
def retry_memory(
    edit_id: uuid.UUID,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    edit = _edit_or_404(session, edit_id)
    if edit.memory_status != "failed":
        raise HTTPException(
            status_code=409,
            detail="only failed memory extraction can be retried",
        )
    edit.memory_status = "pending"
    edit.memory_error = None
    session.commit()
    try:
        redis_client.lpush(
            QUEUE_KEY,
            work_payload("memory", str(edit.id)),
        )
    except Exception as exc:
        edit.memory_status = "failed"
        edit.memory_error = "memory queue unavailable"
        session.commit()
        raise HTTPException(
            status_code=503,
            detail="memory queue unavailable",
        ) from exc
    return {"id": str(edit.id), "memory_status": "pending"}


@router.get("/memories")
def list_memories(
    active: bool = True,
    session: Session = Depends(get_session),
) -> list[dict]:
    rows = session.scalars(
        select(Memory)
        .where(Memory.active.is_(active))
        .order_by(Memory.created_at.desc(), Memory.id.desc())
    ).all()
    return [memory_dict(row) for row in rows]


@router.delete("/memories/{memory_id}", status_code=204)
def deactivate_memory(
    memory_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> None:
    memory = session.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="memory not found")
    memory.active = False
    session.commit()
```

- [x] **Step 6: Run the focused review tests**

Run:

```bash
cd api && uv run pytest tests/test_review_api.py -q
```

Expected: all focused tests pass.

- [x] **Step 7: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 8: Commit**

```bash
git add api/app/routes/review.py api/app/review.py api/tests/test_review_api.py docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: persist answer edits and expose learned memories"
```

---

### Task 7: Establish the editorial app shell, API contract, and Playwright harness

**Files:**
- Create: `web/src/lib/types.ts`
- Create: `web/src/lib/api.ts`
- Create: `web/src/lib/status.ts`
- Create: `web/src/components/app-shell.tsx`
- Create: `web/src/components/status-chip.tsx`
- Create: `web/playwright.config.ts`
- Create: `web/e2e/mock-api.ts`
- Create: `web/e2e/shell.spec.ts`
- Modify: `web/src/app/layout.tsx`
- Modify: `web/src/app/globals.css`
- Modify: `web/package.json`
- Modify: `web/package-lock.json`

**Interfaces:**
- Consumes: Task 3 and Task 6 JSON contracts and existing same-origin `/api/:path*` rewrite.
- Produces: shared TypeScript types, `api<T>()`, status metadata, global shell, design tokens, and a Chromium Playwright project with deterministic API mocks.

- [x] **Step 1: Install Playwright and add scripts**

Run:

```bash
cd web && npm install --save-dev @playwright/test
```

Add these scripts to `web/package.json`:

```json
{
  "test:e2e": "playwright test",
  "test:e2e:ui": "playwright test --ui"
}
```

Run:

```bash
npx playwright install chromium
```

Expected: Chromium installs successfully. This is local test tooling, not an application runtime dependency.

- [x] **Step 2: Define the API types**

Create `web/src/lib/types.ts`:

```ts
export const BOARD_STATUSES = [
  "saved",
  "researched",
  "drafted",
  "in_review",
  "ready",
  "submitted",
  "replied",
] as const;

export type BoardStatus = (typeof BOARD_STATUSES)[number];
export type RunStatus = "idle" | "queued" | "running" | "completed" | "failed";
export type Stage = "ingest" | "research" | "tailor" | "draft";
export type MemoryType = "voice_rule" | "fact" | "preference";
export type MemoryStatus = "pending" | "processing" | "complete" | "skipped" | "failed";

export type JobSummary = {
  id: string;
  status: BoardStatus;
  run_status: RunStatus;
  current_stage: Stage | null;
  source_kind: "url" | "text";
  source_value: string;
  company: string | null;
  role: string | null;
  question_count: number;
  created_at: string;
  updated_at: string;
};

export type Citation = {
  claim: string;
  entry_id: string;
  source_ref: string;
};

export type SourceEvidence = {
  source_ref: string;
  title: string;
  verified: boolean;
};

export type Memory = {
  id: string;
  type: MemoryType;
  scope: string;
  content: string;
  active: boolean;
  created_at: string;
};

export type Edit = {
  id: string;
  before_text: string;
  after_text: string;
  edit_distance: number;
  memory_status: MemoryStatus;
  memory_error: string | null;
  memory: Memory | null;
  created_at: string;
};

export type ResearchBrief = {
  summary: string;
  product: string | null;
  funding: string | null;
  stack: string[];
  recent_news: string[];
  sources: string[];
};

export type PlannedBullet = {
  text: string;
  entry_id: string;
};

export type PlannedRole = {
  title: string;
  org: string;
  location: string;
  dates: string;
  bullets: PlannedBullet[];
};

export type PlannedProject = {
  name: string;
  stack: string;
  dates: string;
  link: string | null;
  bullets: PlannedBullet[];
};

export type BulletPlan = {
  rationale: string;
  roles: PlannedRole[];
  projects: PlannedProject[];
  skills: string[];
  dropped: string[];
};

export type ReviewDraft = {
  id: string;
  version: number;
  question: string;
  word_limit: number | null;
  char_limit: number | null;
  original_answer: string;
  current_answer: string;
  citations: Citation[];
  unsupported_claims: string[];
  over_limit: boolean;
  latest_edit: Edit | null;
};

export type ReviewPayload = {
  job: JobSummary;
  parsed: {
    company: string;
    role: string;
    location: string | null;
    requirements: string[];
    questions: Array<{
      text: string;
      word_limit: number | null;
      char_limit: number | null;
    }>;
  } | null;
  brief: ResearchBrief | null;
  resume: {
    id: string;
    version: number;
    plan: BulletPlan;
    pdf_available: boolean;
    tex_available: boolean;
    compile_error: string | null;
    sources: Record<string, SourceEvidence>;
  } | null;
  drafts: ReviewDraft[];
};
```

- [x] **Step 3: Create the API helper and status metadata**

Create `web/src/lib/api.ts`:

```ts
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      body && typeof body.detail === "string"
        ? body.detail
        : `Request failed with status ${response.status}`;
    throw new ApiError(message, response.status);
  }
  return body as T;
}
```

Create `web/src/lib/status.ts`:

```ts
import type { BoardStatus, RunStatus, Stage } from "@/lib/types";

export const STATUS_META: Record<
  BoardStatus,
  { label: string; index: string; tone: string }
> = {
  saved: { label: "Saved", index: "01", tone: "var(--status-saved)" },
  researched: {
    label: "Researched",
    index: "02",
    tone: "var(--status-researched)",
  },
  drafted: { label: "Drafted", index: "03", tone: "var(--status-drafted)" },
  in_review: {
    label: "In review",
    index: "04",
    tone: "var(--status-review)",
  },
  ready: { label: "Ready", index: "05", tone: "var(--status-ready)" },
  submitted: {
    label: "Submitted",
    index: "06",
    tone: "var(--status-submitted)",
  },
  replied: { label: "Replied", index: "07", tone: "var(--status-replied)" },
};

export const STAGE_LABELS: Record<Stage, string> = {
  ingest: "Parsing posting",
  research: "Researching company",
  tailor: "Tailoring resume",
  draft: "Drafting answers",
};

export function runLabel(
  status: RunStatus,
  stage: Stage | null,
): string | null {
  if (status === "queued") return "Queued";
  if (status === "running" && stage) return STAGE_LABELS[stage];
  if (status === "running") return "Starting";
  if (status === "failed") return stage ? `Failed in ${stage}` : "Run failed";
  return null;
}
```

- [x] **Step 4: Write the failing shell E2E test and mock helper**

Create `web/e2e/mock-api.ts`:

```ts
import type { Page, Route } from "@playwright/test";
import type { JobSummary, Memory, ReviewPayload } from "../src/lib/types";

export const JOB_ID = "11111111-1111-1111-1111-111111111111";

export const JOBS: JobSummary[] = [
  {
    id: JOB_ID,
    status: "drafted",
    run_status: "completed",
    current_stage: null,
    source_kind: "text",
    source_value: "Senior Agent Engineer at Acme",
    company: "Acme",
    role: "Senior Agent Engineer",
    question_count: 2,
    created_at: "2026-07-31T12:00:00Z",
    updated_at: "2026-07-31T12:15:00Z",
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    status: "researched",
    run_status: "running",
    current_stage: "tailor",
    source_kind: "url",
    source_value: "https://example.com/job",
    company: "Northstar",
    role: "Platform Engineer",
    question_count: 0,
    created_at: "2026-07-31T11:00:00Z",
    updated_at: "2026-07-31T12:10:00Z",
  },
];

export const MEMORIES: Memory[] = [
  {
    id: "33333333-3333-3333-3333-333333333333",
    type: "voice_rule",
    scope: "global",
    content: "Prefer direct openings.",
    active: true,
    created_at: "2026-07-31T12:20:00Z",
  },
];

export const REVIEW: ReviewPayload = {
  job: JOBS[0],
  parsed: {
    company: "Acme",
    role: "Senior Agent Engineer",
    location: "Toronto",
    requirements: ["Python", "LangGraph"],
    questions: [
      { text: "Why us?", word_limit: 100, char_limit: null },
      { text: "What did you build?", word_limit: null, char_limit: 600 },
    ],
  },
  brief: {
    summary: "Acme builds reliable agent infrastructure.",
    product: "A recoverable agent runtime.",
    funding: null,
    stack: ["Python", "Postgres"],
    recent_news: [],
    sources: ["https://example.com/acme"],
  },
  resume: {
    id: "44444444-4444-4444-4444-444444444444",
    version: 2,
    plan: {
      rationale: "Lattice is the closest systems match.",
      roles: [],
      projects: [
        {
          name: "Lattice",
          stack: "TypeScript, Node.js",
          dates: "2026",
          link: null,
          bullets: [
            {
              text: "Built an agent orchestration runtime.",
              entry_id: "55555555-5555-5555-5555-555555555555",
            },
          ],
        },
      ],
      skills: ["Languages: Python, TypeScript"],
      dropped: [],
    },
    pdf_available: true,
    tex_available: true,
    compile_error: null,
    sources: {
      "55555555-5555-5555-5555-555555555555": {
        source_ref: "master.md#projects-lattice",
        title: "Lattice",
        verified: true,
      },
    },
  },
  drafts: [
    {
      id: "66666666-6666-6666-6666-666666666666",
      version: 2,
      question: "Why us?",
      word_limit: 100,
      char_limit: null,
      original_answer: "I enjoy building agent systems.",
      current_answer: "I enjoy building agent systems.",
      citations: [
        {
          claim: "building agent systems",
          entry_id: "55555555-5555-5555-5555-555555555555",
          source_ref: "master.md#projects-lattice",
        },
      ],
      unsupported_claims: [],
      over_limit: false,
      latest_edit: null,
    },
  ],
};

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

export async function mockApi(page: Page) {
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api/, "");
    if (path === "/jobs" && request.method() === "GET") {
      return json(route, JOBS);
    }
    if (path === `/jobs/${JOB_ID}/review`) {
      return json(route, REVIEW);
    }
    if (path === "/memories") return json(route, MEMORIES);
    return json(route, { detail: `unmocked ${request.method()} ${path}` }, 500);
  });
}
```

Create `web/e2e/shell.spec.ts`:

```ts
import { expect, test } from "@playwright/test";
import { mockApi } from "./mock-api";

test("renders the application workbench shell", async ({ page }) => {
  await mockApi(page);
  await page.goto("/");

  await expect(page.getByRole("banner")).toContainText("Tailor");
  await expect(page.getByRole("navigation")).toContainText("Pipeline");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Application pipeline",
  );
  const paper = await page.evaluate(() =>
    getComputedStyle(document.documentElement)
      .getPropertyValue("--paper")
      .trim(),
  );
  expect(paper).toBe("oklch(0.958 0.014 82)");
});
```

- [x] **Step 5: Add Playwright configuration and verify the test fails**

Create `web/playwright.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "npm run dev",
    url: "http://127.0.0.1:3000",
    reuseExistingServer: true,
    timeout: 120_000,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
```

Run:

```bash
cd web && npx playwright test e2e/shell.spec.ts
```

Expected: FAIL because the current home page has no banner, navigation, or pipeline heading.

- [x] **Step 6: Implement the app shell and status chip**

Create `web/src/components/app-shell.tsx`:

```tsx
import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="border-ink/15 bg-paper/90 sticky top-0 z-40 border-b backdrop-blur-sm">
        <div className="flex h-16 items-center justify-between px-[clamp(1rem,3vw,2.75rem)]">
          <Link
            href="/"
            className="focus-visible:ring-rust flex items-baseline gap-3 rounded-sm focus-visible:ring-2 focus-visible:outline-none"
          >
            <span className="font-heading text-[1.65rem] leading-none">Tailor</span>
            <span className="text-muted-ink hidden text-[0.68rem] font-semibold tracking-[0.18em] uppercase sm:inline">
              Application workbench
            </span>
          </Link>
          <nav aria-label="Primary" className="flex items-center gap-6 text-sm">
            <Link className="nav-link" href="/">
              Pipeline
            </Link>
          </nav>
        </div>
      </header>
      {children}
    </div>
  );
}
```

Create `web/src/components/status-chip.tsx`:

```tsx
import { STATUS_META } from "@/lib/status";
import type { BoardStatus } from "@/lib/types";

export function StatusChip({ status }: { status: BoardStatus }) {
  const meta = STATUS_META[status];
  return (
    <span className="inline-flex items-center gap-2 text-xs font-semibold">
      <span
        aria-hidden="true"
        className="size-2 rounded-full"
        style={{ backgroundColor: meta.tone }}
      />
      {meta.label}
    </span>
  );
}
```

- [x] **Step 7: Apply the approved visual tokens and fonts**

In `web/src/app/layout.tsx`, keep Geist and Geist Mono, add Newsreader, wrap children in `AppShell`, and use these variables:

```tsx
import { Geist, Geist_Mono, Newsreader } from "next/font/google";
import { AppShell } from "@/components/app-shell";

const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin"],
});
```

Set the HTML class to:

```tsx
className={`${geistSans.variable} ${geistMono.variable} ${newsreader.variable} antialiased`}
```

Set body to:

```tsx
<body className="bg-paper text-ink min-h-full">
  <AppShell>{children}</AppShell>
</body>
```

In `web/src/app/globals.css`, point `--font-heading` to `var(--font-newsreader)` and replace the neutral root values with:

```css
:root {
  --paper: oklch(0.958 0.014 82);
  --paper-deep: oklch(0.925 0.02 79);
  --ink: oklch(0.25 0.025 252);
  --muted-ink: oklch(0.48 0.026 252);
  --rust: oklch(0.57 0.15 39);
  --rust-soft: oklch(0.9 0.055 47);
  --rule: oklch(0.79 0.022 75);
  --status-saved: oklch(0.57 0.02 252);
  --status-researched: oklch(0.59 0.09 235);
  --status-drafted: oklch(0.62 0.11 185);
  --status-review: oklch(0.64 0.15 73);
  --status-ready: oklch(0.57 0.13 145);
  --status-submitted: oklch(0.56 0.14 39);
  --status-replied: oklch(0.46 0.13 310);
  --background: var(--paper);
  --foreground: var(--ink);
  --card: oklch(0.985 0.008 82);
  --card-foreground: var(--ink);
  --popover: oklch(0.985 0.008 82);
  --popover-foreground: var(--ink);
  --primary: var(--ink);
  --primary-foreground: var(--paper);
  --secondary: var(--paper-deep);
  --secondary-foreground: var(--ink);
  --muted: var(--paper-deep);
  --muted-foreground: var(--muted-ink);
  --accent: var(--rust-soft);
  --accent-foreground: var(--ink);
  --destructive: oklch(0.54 0.2 28);
  --border: var(--rule);
  --input: var(--rule);
  --ring: var(--rust);
  --radius: 0.35rem;
}
```

Add these mappings inside `@theme inline`:

```css
  --color-paper: var(--paper);
  --color-paper-deep: var(--paper-deep);
  --color-ink: var(--ink);
  --color-muted-ink: var(--muted-ink);
  --color-rust: var(--rust);
  --color-rule: var(--rule);
```

Remove the unused `.dark` palette. Add:

```css
@layer base {
  * {
    @apply border-border outline-ring/60;
  }
  html {
    @apply font-sans;
  }
  body {
    @apply bg-paper text-ink;
    background-image:
      linear-gradient(to right, color-mix(in oklch, var(--rule) 20%, transparent) 1px, transparent 1px),
      linear-gradient(to bottom, color-mix(in oklch, var(--rule) 12%, transparent) 1px, transparent 1px);
    background-size: 4rem 4rem;
  }
  button,
  a,
  select,
  textarea,
  input {
    @apply focus-visible:ring-rust focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-paper focus-visible:outline-none;
  }
}

@layer components {
  .nav-link {
    @apply text-muted-ink hover:text-ink rounded-sm font-semibold underline-offset-8 hover:underline;
  }
  .eyebrow {
    @apply text-muted-ink text-[0.68rem] font-bold tracking-[0.18em] uppercase;
  }
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    scroll-behavior: auto !important;
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
  }
}
```

- [x] **Step 8: Give the home route the expected shell heading**

Replace `web/src/app/page.tsx` temporarily with:

```tsx
export default function Home() {
  return (
    <main className="px-[clamp(1rem,3vw,2.75rem)] py-[clamp(2rem,6vw,5rem)]">
      <p className="eyebrow">Seven-stage application ledger</p>
      <h1 className="font-heading mt-3 text-[clamp(2.6rem,6vw,5.5rem)] leading-[0.92] tracking-[-0.035em]">
        Application pipeline
      </h1>
    </main>
  );
}
```

- [x] **Step 9: Run the shell test and static checks**

Run:

```bash
cd web && npx playwright test e2e/shell.spec.ts
npm run lint
npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 10: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 11: Commit**

```bash
git add web/package.json web/package-lock.json web/playwright.config.ts web/e2e web/src/lib web/src/components/app-shell.tsx web/src/components/status-chip.tsx web/src/app/layout.tsx web/src/app/globals.css web/src/app/page.tsx docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: establish the application workbench shell"
```

---

### Task 8: Build the responsive kanban and explicit intake flow

**Files:**
- Create: `web/src/components/job-intake.tsx`
- Create: `web/src/components/job-card.tsx`
- Create: `web/src/components/pipeline-board.tsx`
- Create: `web/e2e/pipeline.spec.ts`
- Modify: `web/e2e/mock-api.ts`
- Modify: `web/src/app/page.tsx`
- Modify: `web/src/app/runs/page.tsx`

**Interfaces:**
- Consumes: `GET/POST /jobs`, `POST /jobs/{id}/run`, `PATCH /jobs/{id}/status`, `JobSummary`, and `BOARD_STATUSES`.
- Produces: an explicit create-then-run intake, seven grouped columns, optimistic manual status movement, active-run polling, mobile status filtering, and `/runs -> /`.

- [x] **Step 1: Write failing board and intake E2E tests**

Create `web/e2e/pipeline.spec.ts`:

```ts
import { expect, test } from "@playwright/test";
import { JOB_ID, mockApi } from "./mock-api";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
});

test("groups jobs into all seven board stages", async ({ page }) => {
  for (const label of [
    "Saved",
    "Researched",
    "Drafted",
    "In review",
    "Ready",
    "Submitted",
    "Replied",
  ]) {
    await expect(page.getByRole("heading", { name: label })).toBeVisible();
  }
  await expect(page.getByRole("link", { name: /Acme/ })).toBeVisible();
  await expect(page.getByText("Tailoring resume")).toBeVisible();
});

test("creates a saved application and explicitly starts it", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Add application" }).click();
  await page
    .getByLabel("Job URL or posting text")
    .fill("Staff Engineer at Cedar");
  await page.getByRole("button", { name: "Save application" }).click();

  const card = page.getByRole("article", { name: /Cedar/ });
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Run pipeline" }).click();
  await expect(card).toContainText("Queued");
});

test("moves a card with the accessible status control", async ({ page }) => {
  const card = page.getByRole("article", { name: /Acme/ });
  await card.getByLabel("Move Acme").selectOption("in_review");

  await expect(
    page.getByRole("region", { name: "In review applications" }),
  ).toContainText("Acme");
});

test("mobile uses one status filter instead of seven squeezed columns", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();

  await expect(page.getByLabel("Filter applications by status")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Drafted" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Replied applications" }),
  ).toBeHidden();
});
```

Extend the route function in `web/e2e/mock-api.ts` with mutable jobs and these handlers:

```ts
let jobs = structuredClone(JOBS);

if (path === "/jobs" && request.method() === "POST") {
  const source = JSON.parse(request.postData() ?? "{}").source as string;
  const created: JobSummary = {
    ...JOBS[0],
    id: "77777777-7777-7777-7777-777777777777",
    status: "saved",
    run_status: "idle",
    source_value: source,
    company: "Cedar",
    role: "Staff Engineer",
    question_count: 0,
  };
  jobs = [created, ...jobs];
  return json(route, { ...created, duplicate_of: null }, 201);
}
if (path.endsWith("/run") && request.method() === "POST") {
  const id = path.split("/")[2];
  jobs = jobs.map((job) =>
    job.id === id ? { ...job, run_status: "queued" } : job,
  );
  return json(route, { id, queued: true }, 202);
}
if (path.endsWith("/status") && request.method() === "PATCH") {
  const id = path.split("/")[2];
  const status = JSON.parse(request.postData() ?? "{}").status;
  jobs = jobs.map((job) => (job.id === id ? { ...job, status } : job));
  return json(route, jobs.find((job) => job.id === id));
}
```

Reset `jobs = structuredClone(JOBS)` inside each `mockApi` call, and return `jobs` from the GET handler.

- [x] **Step 2: Run the board tests to verify they fail**

Run:

```bash
cd web && npx playwright test e2e/pipeline.spec.ts
```

Expected: all tests fail because only the temporary heading exists.

- [x] **Step 3: Build the inline intake**

Create `web/src/components/job-intake.tsx`:

```tsx
"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import type { JobSummary } from "@/lib/types";

export function JobIntake({
  onCreated,
}: {
  onCreated: (job: JobSummary) => void;
}) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const job = await api<JobSummary & { duplicate_of: string | null }>(
        "/jobs",
        {
          method: "POST",
          body: JSON.stringify({ source }),
        },
      );
      onCreated(job);
      setSource("");
      setOpen(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="border-ink/20 border-y py-4">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="hover:text-rust flex min-h-11 items-center gap-2 text-sm font-bold"
        >
          <Plus className="size-4" aria-hidden="true" />
          Add application
        </button>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <label className="grid gap-2">
            <span className="eyebrow">Job URL or posting text</span>
            <textarea
              aria-label="Job URL or posting text"
              value={source}
              onChange={(event) => setSource(event.target.value)}
              rows={5}
              autoFocus
              placeholder="Paste a URL or the full posting"
              className="bg-card border-rule min-h-32 w-full resize-y border p-3 text-sm"
            />
          </label>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={save}
              disabled={saving || !source.trim()}
              className="bg-ink text-paper hover:bg-rust min-h-11 px-5 text-sm font-bold disabled:opacity-40"
            >
              {saving ? "Saving" : "Save application"}
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-muted-ink hover:text-ink flex min-h-11 items-center gap-2 text-sm"
            >
              <X className="size-4" aria-hidden="true" />
              Cancel
            </button>
          </div>
          {error && (
            <p role="alert" className="text-destructive text-sm lg:col-span-2">
              {error}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
```

- [x] **Step 4: Build the application card**

Create `web/src/components/job-card.tsx`:

```tsx
"use client";

import Link from "next/link";
import { ArrowUpRight, Play } from "lucide-react";
import { runLabel } from "@/lib/status";
import { BOARD_STATUSES, type BoardStatus, type JobSummary } from "@/lib/types";
import { STATUS_META } from "@/lib/status";

export function JobCard({
  job,
  onMove,
  onRun,
}: {
  job: JobSummary;
  onMove: (id: string, status: BoardStatus) => void;
  onRun: (id: string) => void;
}) {
  const active = runLabel(job.run_status, job.current_stage);
  const company = job.company ?? "Unparsed posting";
  return (
    <article
      aria-label={`${company} ${job.role ?? "application"}`}
      className="bg-card border-ink/20 group grid gap-4 border p-4 transition-transform duration-200 ease-out hover:-translate-y-0.5"
    >
      <div>
        <p className="eyebrow">{company}</p>
        <h3 className="mt-2 text-base font-bold leading-tight">
          {job.role ?? "Role pending parse"}
        </h3>
      </div>
      <div className="text-muted-ink flex items-center justify-between gap-3 text-xs">
        <span>
          {job.question_count}{" "}
          {job.question_count === 1 ? "question" : "questions"}
        </span>
        {active && (
          <span className="text-rust font-semibold" aria-live="polite">
            {active}
          </span>
        )}
      </div>
      <div className="border-ink/15 flex items-end justify-between gap-3 border-t pt-3">
        <label className="grid gap-1">
          <span className="sr-only">Move {company}</span>
          <select
            aria-label={`Move ${company}`}
            value={job.status}
            disabled={job.run_status === "queued" || job.run_status === "running"}
            onChange={(event) =>
              onMove(job.id, event.target.value as BoardStatus)
            }
            className="bg-transparent text-xs font-semibold"
          >
            {BOARD_STATUSES.map((status) => (
              <option key={status} value={status}>
                {STATUS_META[status].label}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-2">
          {job.status === "saved" && job.run_status === "idle" && (
            <button
              type="button"
              onClick={() => onRun(job.id)}
              className="hover:text-rust flex min-h-11 items-center gap-1 text-xs font-bold"
            >
              <Play className="size-3.5" aria-hidden="true" />
              Run pipeline
            </button>
          )}
          <Link
            href={`/jobs/${job.id}`}
            aria-label={`Open ${company} review`}
            className="hover:text-rust grid size-11 place-items-center"
          >
            <ArrowUpRight className="size-4" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </article>
  );
}
```

- [x] **Step 5: Build the adaptive board**

Create `web/src/components/pipeline-board.tsx`:

```tsx
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { STATUS_META } from "@/lib/status";
import {
  BOARD_STATUSES,
  type BoardStatus,
  type JobSummary,
} from "@/lib/types";
import { JobCard } from "@/components/job-card";
import { JobIntake } from "@/components/job-intake";

export function PipelineBoard() {
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [filter, setFilter] = useState<BoardStatus>("drafted");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      setJobs(await api<JobSummary[]>("/jobs"));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const hasActive = jobs.some(
    (job) => job.run_status === "queued" || job.run_status === "running",
  );
  useEffect(() => {
    if (!hasActive) return;
    const timer = window.setInterval(() => void load(true), 2_000);
    return () => window.clearInterval(timer);
  }, [hasActive, load]);

  const grouped = useMemo(
    () =>
      Object.fromEntries(
        BOARD_STATUSES.map((status) => [
          status,
          jobs.filter((job) => job.status === status),
        ]),
      ) as Record<BoardStatus, JobSummary[]>,
    [jobs],
  );

  async function move(id: string, status: BoardStatus) {
    const before = jobs;
    setJobs((current) =>
      current.map((job) => (job.id === id ? { ...job, status } : job)),
    );
    try {
      const updated = await api<JobSummary>(`/jobs/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setJobs((current) =>
        current.map((job) => (job.id === id ? updated : job)),
      );
    } catch (caught) {
      setJobs(before);
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }

  async function run(id: string) {
    setJobs((current) =>
      current.map((job) =>
        job.id === id ? { ...job, run_status: "queued" } : job,
      ),
    );
    try {
      await api(`/jobs/${id}/run`, { method: "POST" });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      await load(true);
    }
  }

  return (
    <main className="grid gap-8 px-[clamp(1rem,3vw,2.75rem)] py-[clamp(2rem,6vw,5rem)]">
      <header className="max-w-4xl">
        <p className="eyebrow">Seven-stage application ledger</p>
        <h1 className="font-heading mt-3 text-[clamp(2.6rem,6vw,5.5rem)] leading-[0.92] tracking-[-0.035em]">
          Application pipeline
        </h1>
        <p className="text-muted-ink mt-5 max-w-2xl text-sm leading-6">
          Research, tailor, review, and track every application without giving up the final decision.
        </p>
      </header>

      <JobIntake onCreated={(job) => setJobs((current) => [job, ...current])} />

      {error && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
      {loading ? (
        <p aria-live="polite" className="text-muted-ink py-16 text-sm">
          Loading applications
        </p>
      ) : jobs.length === 0 ? (
        <section className="border-ink/20 max-w-xl border-l pl-5">
          <h2 className="font-heading text-3xl">Start with one real posting.</h2>
          <p className="text-muted-ink mt-3 text-sm leading-6">
            Save a URL or paste the posting, then explicitly run the four-stage pipeline.
          </p>
        </section>
      ) : (
        <>
          <label className="grid gap-2 md:hidden">
            <span className="eyebrow">Board stage</span>
            <select
              aria-label="Filter applications by status"
              value={filter}
              onChange={(event) => setFilter(event.target.value as BoardStatus)}
              className="bg-card border-rule min-h-11 border px-3 text-sm font-semibold"
            >
              {BOARD_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label} ({grouped[status].length})
                </option>
              ))}
            </select>
          </label>
          <div className="hidden gap-3 overflow-x-auto pb-5 md:grid md:grid-cols-[repeat(7,minmax(17rem,1fr))]">
            {BOARD_STATUSES.map((status) => (
              <BoardColumn
                key={status}
                status={status}
                jobs={grouped[status]}
                onMove={move}
                onRun={run}
              />
            ))}
          </div>
          <div className="md:hidden">
            <BoardColumn
              status={filter}
              jobs={grouped[filter]}
              onMove={move}
              onRun={run}
            />
          </div>
        </>
      )}
    </main>
  );
}

function BoardColumn({
  status,
  jobs,
  onMove,
  onRun,
}: {
  status: BoardStatus;
  jobs: JobSummary[];
  onMove: (id: string, status: BoardStatus) => void;
  onRun: (id: string) => void;
}) {
  const meta = STATUS_META[status];
  return (
    <section
      aria-label={`${meta.label} applications`}
      className="min-w-0"
    >
      <header className="border-ink/30 mb-3 flex items-baseline justify-between border-t-2 pt-3">
        <div className="flex items-baseline gap-2">
          <span className="text-muted-ink font-mono text-[0.65rem]">
            {meta.index}
          </span>
          <h2 className="text-sm font-bold">{meta.label}</h2>
        </div>
        <span className="text-muted-ink text-xs tabular-nums">{jobs.length}</span>
      </header>
      <div className="grid gap-3">
        {jobs.length === 0 ? (
          <p className="border-ink/15 text-muted-ink border border-dashed p-4 text-xs">
            No applications here.
          </p>
        ) : (
          jobs.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              onMove={onMove}
              onRun={onRun}
            />
          ))
        )}
      </div>
    </section>
  );
}
```

- [x] **Step 6: Wire routes**

Replace `web/src/app/page.tsx`:

```tsx
import { PipelineBoard } from "@/components/pipeline-board";

export default function Home() {
  return <PipelineBoard />;
}
```

Replace `web/src/app/runs/page.tsx`:

```tsx
import { redirect } from "next/navigation";

export default function RunsPage() {
  redirect("/");
}
```

- [x] **Step 7: Run the board E2E and static checks**

Run:

```bash
cd web && npx playwright test e2e/pipeline.spec.ts
npm run lint
npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 8: Inspect desktop and mobile screenshots**

Run:

```bash
cd web && npx playwright test e2e/pipeline.spec.ts --headed
```

At 1440x1000 confirm the seven columns are readable with intentional horizontal overflow, cards align to column rules without equal-height filler, the intake expands in document flow, and no copy clips. At 390x844 confirm there is one status filter, one full-width card list, 44px controls, no horizontal page scroll, and the header remains compact. Fix any visible defect before proceeding.

- [x] **Step 9: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 10: Commit**

```bash
git add web/src/components/job-intake.tsx web/src/components/job-card.tsx web/src/components/pipeline-board.tsx web/src/app/page.tsx web/src/app/runs/page.tsx web/e2e/mock-api.ts web/e2e/pipeline.spec.ts docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: add responsive application kanban"
```

---

### Task 9: Build the job dossier and grounded artifact review

**Files:**
- Create: `web/src/app/jobs/[id]/page.tsx`
- Create: `web/src/components/review/job-review.tsx`
- Create: `web/src/components/review/stage-rail.tsx`
- Create: `web/src/components/review/research-brief.tsx`
- Create: `web/src/components/review/resume-review.tsx`
- Create: `web/e2e/review.spec.ts`
- Modify: `web/e2e/mock-api.ts`

**Interfaces:**
- Consumes: `GET /jobs/{id}/review`, `PATCH /jobs/{id}/status`, `PATCH /jobs/{id}/brief`, `POST /jobs/{id}/rerun`, PDF and `.tex` endpoints.
- Produces: a responsive job dossier with four-stage run state, explicit dependency-aware re-run confirmation, editable research, full resume plan, PDF/fallback access, and verified evidence annotations.

- [x] **Step 1: Write failing read-only review tests**

Create `web/e2e/review.spec.ts`:

```ts
import { expect, test } from "@playwright/test";
import { JOB_ID, mockApi } from "./mock-api";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto(`/jobs/${JOB_ID}`);
});

test("reviews the brief, resume plan, and evidence in one dossier", async ({
  page,
}) => {
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Senior Agent Engineer",
  );
  await expect(page.getByText("Acme builds reliable agent infrastructure.")).toBeVisible();
  await expect(page.getByRole("link", { name: "example.com" })).toHaveAttribute(
    "href",
    "https://example.com/acme",
  );
  await expect(page.getByText("Lattice is the closest systems match.")).toBeVisible();
  await expect(page.getByText("master.md#projects-lattice")).toBeVisible();
  await expect(page.getByText("Verified source")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open PDF" })).toHaveAttribute(
    "href",
    `/api/jobs/${JOB_ID}/resume.pdf`,
  );
});

test("edits the structured research brief without hiding its sources", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Edit research" }).click();
  await page
    .getByLabel("Research summary")
    .fill("Acme builds recoverable agent infrastructure.");
  await page.getByRole("button", { name: "Save research" }).click();

  await expect(
    page.getByText("Acme builds recoverable agent infrastructure."),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "example.com" })).toBeVisible();
});

test("requires an inline confirmation before a dependent rerun", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Rerun research" }).click();
  await expect(page.getByText(/replaces the research, resume, and answers/i)).toBeVisible();
  await page.getByRole("button", { name: "Confirm research rerun" }).click();

  await expect(page.getByText("Queued")).toBeVisible();
});

test("detail layout remains usable on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "Pipeline stages" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Tailored resume" })).toBeVisible();
  await expect(page.locator("body")).not.toHaveCSS("overflow-x", "scroll");
});
```

In `mockApi`, initialize `let review = structuredClone(REVIEW)` on every `mockApi(page)` call. Return `review` for `GET /jobs/{JOB_ID}/review`. Add:

```ts
if (
  path === `/jobs/${JOB_ID}/brief` &&
  request.method() === "PATCH"
) {
  const brief = JSON.parse(request.postData() ?? "{}");
  review = { ...review, brief };
  return json(route, brief);
}
if (
  path === `/jobs/${JOB_ID}/rerun` &&
  request.method() === "POST"
) {
  const stage = JSON.parse(request.postData() ?? "{}").stage;
  review = {
    ...review,
    job: {
      ...review.job,
      run_status: "queued",
      current_stage: null,
    },
  };
  return json(
    route,
    { id: JOB_ID, queued: true, stage, invalidated: [stage] },
    202,
  );
}
if (
  path === `/jobs/${JOB_ID}/status` &&
  request.method() === "PATCH"
) {
  const status = JSON.parse(request.postData() ?? "{}").status;
  review = {
    ...review,
    job: { ...review.job, status },
  };
  return json(route, review.job);
}
```

- [x] **Step 2: Run the review tests to verify they fail**

Run:

```bash
cd web && npx playwright test e2e/review.spec.ts
```

Expected: navigation returns 404 because the dynamic job route does not exist.

- [x] **Step 3: Add the Next.js 16 dynamic route**

Create `web/src/app/jobs/[id]/page.tsx`:

```tsx
import { JobReview } from "@/components/review/job-review";

export default async function JobPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <JobReview jobId={id} />;
}
```

- [x] **Step 4: Build the stage rail with inline rerun confirmation**

Create `web/src/components/review/stage-rail.tsx`:

```tsx
"use client";

import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { STAGE_LABELS } from "@/lib/status";
import type { RunStatus, Stage } from "@/lib/types";

const STAGES: Stage[] = ["ingest", "research", "tailor", "draft"];
const IMPACT: Record<Stage, string> = {
  ingest: "replaces the parsed posting, research, resume, and answers",
  research: "replaces the research, resume, and answers",
  tailor: "replaces the resume and answers",
  draft: "replaces the answers",
};

export function StageRail({
  runStatus,
  currentStage,
  onRerun,
}: {
  runStatus: RunStatus;
  currentStage: Stage | null;
  onRerun: (stage: Stage) => Promise<void>;
}) {
  const [confirming, setConfirming] = useState<Stage | null>(null);
  const [busy, setBusy] = useState(false);
  const active = runStatus === "queued" || runStatus === "running";

  async function confirm(stage: Stage) {
    setBusy(true);
    try {
      await onRerun(stage);
      setConfirming(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label="Pipeline stages"
      className="border-ink/20 border-y py-5"
    >
      <div className="grid gap-3 md:grid-cols-4">
        {STAGES.map((stage, index) => {
          const isCurrent = runStatus === "running" && currentStage === stage;
          return (
            <div key={stage} className="border-ink/15 grid gap-3 border-l pl-3">
              <div>
                <span className="text-muted-ink font-mono text-[0.65rem]">
                  0{index + 1}
                </span>
                <p className="mt-1 text-sm font-bold">{STAGE_LABELS[stage]}</p>
                {isCurrent && (
                  <p className="text-rust mt-1 text-xs font-semibold" aria-live="polite">
                    Running now
                  </p>
                )}
              </div>
              {confirming === stage ? (
                <div className="grid gap-2">
                  <p className="text-muted-ink text-xs leading-5">
                    This {IMPACT[stage]}. Earlier versions stay in history.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void confirm(stage)}
                      className="bg-ink text-paper min-h-11 px-3 text-xs font-bold"
                    >
                      Confirm {stage} rerun
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirming(null)}
                      className="min-h-11 px-2 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={active}
                  onClick={() => setConfirming(stage)}
                  className="text-muted-ink hover:text-rust flex min-h-11 w-fit items-center gap-2 text-xs font-bold disabled:opacity-40"
                >
                  <RotateCcw className="size-3.5" aria-hidden="true" />
                  Rerun {stage}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
```

- [x] **Step 5: Build the editable research brief**

Create `web/src/components/review/research-brief.tsx`:

```tsx
"use client";

import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { ResearchBrief } from "@/lib/types";

function host(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function ResearchBriefView({
  brief,
  onSave,
}: {
  brief: ResearchBrief;
  onSave: (brief: ResearchBrief) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(brief);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await onSave(draft);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-labelledby="research-title" className="grid gap-5">
      <header className="flex items-baseline justify-between gap-4">
        <div>
          <p className="eyebrow">Company file</p>
          <h2 id="research-title" className="font-heading mt-2 text-4xl">
            Research brief
          </h2>
        </div>
        <button
          type="button"
          onClick={() => setEditing((value) => !value)}
          className="hover:text-rust min-h-11 text-sm font-bold"
        >
          {editing ? "Cancel edit" : "Edit research"}
        </button>
      </header>

      {editing ? (
        <div className="grid gap-4">
          <label className="grid gap-2">
            <span className="eyebrow">Summary</span>
            <textarea
              aria-label="Research summary"
              rows={7}
              value={draft.summary}
              onChange={(event) =>
                setDraft({ ...draft, summary: event.target.value })
              }
              className="bg-card border-rule w-full border p-3 text-sm leading-6"
            />
          </label>
          {(["product", "funding"] as const).map((field) => (
            <label key={field} className="grid gap-2">
              <span className="eyebrow">{field}</span>
              <textarea
                aria-label={field === "product" ? "Product research" : "Funding research"}
                rows={3}
                value={draft[field] ?? ""}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    [field]: event.target.value || null,
                  })
                }
                className="bg-card border-rule w-full border p-3 text-sm leading-6"
              />
            </label>
          ))}
          <label className="grid gap-2">
            <span className="eyebrow">Stack, one item per line</span>
            <textarea
              aria-label="Company stack"
              rows={4}
              value={draft.stack.join("\n")}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  stack: event.target.value
                    .split("\n")
                    .map((item) => item.trim())
                    .filter(Boolean),
                })
              }
              className="bg-card border-rule w-full border p-3 text-sm"
            />
          </label>
          <button
            type="button"
            disabled={saving || !draft.summary.trim()}
            onClick={() => void save()}
            className="bg-ink text-paper hover:bg-rust min-h-11 w-fit px-5 text-sm font-bold"
          >
            {saving ? "Saving" : "Save research"}
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(16rem,0.5fr)]">
          <div className="grid gap-5 text-sm leading-7">
            <p>{brief.summary}</p>
            {brief.product && (
              <div>
                <p className="eyebrow mb-2">Product</p>
                <p>{brief.product}</p>
              </div>
            )}
            {brief.funding && (
              <div>
                <p className="eyebrow mb-2">Funding</p>
                <p>{brief.funding}</p>
              </div>
            )}
          </div>
          <aside className="border-ink/20 grid content-start gap-5 border-l pl-4">
            <div>
              <p className="eyebrow mb-2">Observed stack</p>
              <p className="text-sm">{brief.stack.join(", ") || "Not found"}</p>
            </div>
            <div>
              <p className="eyebrow mb-2">Sources</p>
              <ul className="grid gap-2 text-xs">
                {brief.sources.map((source) => (
                  <li key={source}>
                    <a
                      href={source}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:text-rust flex min-h-11 items-center gap-2 underline underline-offset-4"
                    >
                      {host(source)}
                      <ExternalLink className="size-3" aria-hidden="true" />
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          </aside>
        </div>
      )}
    </section>
  );
}
```

- [x] **Step 6: Build the resume and source review**

Create `web/src/components/review/resume-review.tsx`:

```tsx
import { CheckCircle2, ExternalLink, FileCode2 } from "lucide-react";
import type { ReviewPayload, SourceEvidence } from "@/lib/types";

type Resume = NonNullable<ReviewPayload["resume"]>;

export function ResumeReview({
  jobId,
  resume,
}: {
  jobId: string;
  resume: Resume;
}) {
  return (
    <section aria-label="Tailored resume" className="grid gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Version {resume.version}</p>
          <h2 className="font-heading mt-2 text-4xl">Tailored resume</h2>
        </div>
        <div className="flex gap-4 text-sm font-bold">
          {resume.pdf_available && (
            <a
              href={`/api/jobs/${jobId}/resume.pdf`}
              target="_blank"
              rel="noreferrer"
              className="hover:text-rust flex min-h-11 items-center gap-2"
            >
              Open PDF
              <ExternalLink className="size-4" aria-hidden="true" />
            </a>
          )}
          {resume.tex_available && (
            <a
              href={`/api/jobs/${jobId}/resume.tex`}
              className="hover:text-rust flex min-h-11 items-center gap-2"
            >
              Download .tex
              <FileCode2 className="size-4" aria-hidden="true" />
            </a>
          )}
        </div>
      </header>

      {resume.compile_error && (
        <p role="alert" className="border-destructive text-destructive border-l-2 pl-4 text-sm">
          PDF compilation failed. The bullet plan and .tex are still available:{" "}
          {resume.compile_error}
        </p>
      )}

      <p className="border-ink/20 max-w-4xl border-l pl-4 text-sm leading-7">
        {resume.plan.rationale}
      </p>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(22rem,0.55fr)]">
        <div className="grid gap-8">
          {resume.plan.roles.map((role) => (
            <PlanSection
              key={`${role.org}-${role.title}`}
              title={`${role.title}, ${role.org}`}
              meta={`${role.location} | ${role.dates}`}
              bullets={role.bullets}
              sources={resume.sources}
            />
          ))}
          {resume.plan.projects.map((project) => (
            <PlanSection
              key={project.name}
              title={project.name}
              meta={`${project.stack} | ${project.dates}`}
              bullets={project.bullets}
              sources={resume.sources}
            />
          ))}
          <div>
            <p className="eyebrow mb-3">Skills</p>
            <ul className="grid gap-2 text-sm">
              {resume.plan.skills.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>
        </div>
        <aside className="border-ink/20 grid content-start gap-3 border-l pl-4">
          <p className="eyebrow">Grounding notes</p>
          {Object.entries(resume.sources).map(([id, source]) => (
            <Evidence key={id} source={source} />
          ))}
          {resume.plan.dropped.map((reason) => (
            <p key={reason} className="text-destructive text-xs leading-5">
              Dropped by validator: {reason}
            </p>
          ))}
        </aside>
      </div>
    </section>
  );
}

function PlanSection({
  title,
  meta,
  bullets,
  sources,
}: {
  title: string;
  meta: string;
  bullets: Array<{ text: string; entry_id: string }>;
  sources: Record<string, SourceEvidence>;
}) {
  return (
    <section>
      <h3 className="text-base font-bold">{title}</h3>
      <p className="text-muted-ink mt-1 text-xs">{meta}</p>
      <ul className="mt-4 grid gap-4">
        {bullets.map((bullet) => {
          const source = sources[bullet.entry_id];
          return (
            <li key={`${bullet.entry_id}-${bullet.text}`} className="grid gap-2 text-sm leading-6">
              <span>{bullet.text}</span>
              <span className="text-muted-ink font-mono text-[0.68rem]">
                {source?.source_ref ?? `Missing source ${bullet.entry_id}`}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Evidence({ source }: { source: SourceEvidence }) {
  return (
    <div className="border-ink/15 border-t pt-3 text-xs">
      <p className="flex items-center gap-2 font-bold">
        <CheckCircle2
          className={source.verified ? "size-3.5 text-emerald-700" : "size-3.5 text-destructive"}
          aria-hidden="true"
        />
        {source.verified ? "Verified source" : "Unverified source"}
      </p>
      <p className="text-muted-ink mt-1 font-mono leading-5">{source.source_ref}</p>
    </div>
  );
}
```

- [x] **Step 7: Compose the job dossier**

Create `web/src/components/review/job-review.tsx`:

```tsx
"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { runLabel, STATUS_META } from "@/lib/status";
import {
  BOARD_STATUSES,
  type BoardStatus,
  type JobSummary,
  type ResearchBrief,
  type ReviewPayload,
  type Stage,
} from "@/lib/types";
import { StageRail } from "@/components/review/stage-rail";
import { ResearchBriefView } from "@/components/review/research-brief";
import { ResumeReview } from "@/components/review/resume-review";

export function JobReview({ jobId }: { jobId: string }) {
  const [review, setReview] = useState<ReviewPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setReview(await api<ReviewPayload>(`/jobs/${jobId}/review`));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  const active =
    review?.job.run_status === "queued" ||
    review?.job.run_status === "running";
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => void load(), 2_000);
    return () => window.clearInterval(timer);
  }, [active, load]);

  async function move(status: BoardStatus) {
    if (!review) return;
    const updated = await api<JobSummary>(`/jobs/${jobId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    setReview({ ...review, job: updated });
  }

  async function rerun(stage: Stage) {
    await api(`/jobs/${jobId}/rerun`, {
      method: "POST",
      body: JSON.stringify({ stage }),
    });
    await load();
  }

  async function saveBrief(brief: ResearchBrief) {
    const saved = await api<ResearchBrief>(`/jobs/${jobId}/brief`, {
      method: "PATCH",
      body: JSON.stringify(brief),
    });
    if (review) setReview({ ...review, brief: saved });
  }

  if (error) {
    return (
      <main className="px-[clamp(1rem,3vw,2.75rem)] py-12">
        <p role="alert" className="text-destructive">{error}</p>
      </main>
    );
  }
  if (!review) {
    return (
      <main className="text-muted-ink px-[clamp(1rem,3vw,2.75rem)] py-12 text-sm" aria-live="polite">
        Loading review
      </main>
    );
  }

  const progress = runLabel(review.job.run_status, review.job.current_stage);
  return (
    <main className="grid gap-12 px-[clamp(1rem,3vw,2.75rem)] py-[clamp(2rem,5vw,4.5rem)]">
      <header className="grid gap-6">
        <Link href="/" className="hover:text-rust flex min-h-11 w-fit items-center gap-2 text-sm font-bold">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Pipeline
        </Link>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <div>
            <p className="eyebrow">{review.job.company ?? "Unparsed posting"}</p>
            <h1 className="font-heading mt-3 max-w-5xl text-[clamp(2.7rem,6vw,5.8rem)] leading-[0.9] tracking-[-0.04em]">
              {review.job.role ?? "Role pending parse"}
            </h1>
            {progress && (
              <p className="text-rust mt-4 text-sm font-bold" aria-live="polite">
                {progress}
              </p>
            )}
          </div>
          <label className="grid gap-2">
            <span className="eyebrow">Application stage</span>
            <select
              aria-label="Application stage"
              value={review.job.status}
              disabled={Boolean(active)}
              onChange={(event) => void move(event.target.value as BoardStatus)}
              className="bg-card border-rule min-h-11 border px-3 text-sm font-bold"
            >
              {BOARD_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </header>

      <StageRail
        runStatus={review.job.run_status}
        currentStage={review.job.current_stage}
        onRerun={rerun}
      />

      {review.brief ? (
        <ResearchBriefView brief={review.brief} onSave={saveBrief} />
      ) : (
        <p className="text-muted-ink text-sm">Research has not run yet.</p>
      )}

      {review.resume ? (
        <ResumeReview jobId={jobId} resume={review.resume} />
      ) : (
        <p className="text-muted-ink text-sm">A tailored resume is not available yet.</p>
      )}

      <section className="grid gap-5">
        <p className="eyebrow">Application answers</p>
        {review.drafts.length === 0 ? (
          <p className="text-muted-ink text-sm">This posting has no application questions.</p>
        ) : (
          review.drafts.map((draft) => (
            <article key={draft.id} className="border-ink/20 grid gap-3 border-t pt-5">
              <h2 className="font-heading text-3xl">{draft.question}</h2>
              <p className="max-w-4xl whitespace-pre-wrap text-sm leading-7">
                {draft.current_answer}
              </p>
            </article>
          ))
        )}
      </section>
    </main>
  );
}
```

- [x] **Step 8: Run the review tests and static checks**

Run:

```bash
cd web && npx playwright test e2e/review.spec.ts
npm run lint
npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 9: Visually inspect the evidence layout**

Run the review spec headed at 1440x1000 and 390x844. Confirm the dossier reads top to bottom as job, pipeline, research, resume, answers; verified evidence is adjacent to the content it supports; long source refs wrap rather than overflow; the rerun warning is unmissable; and mobile preserves every action. Fix visible defects before proceeding.

- [x] **Step 10: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit
```

Expected: all commands pass.

- [x] **Step 11: Commit**

```bash
git add web/src/app/jobs web/src/components/review web/e2e/review.spec.ts web/e2e/mock-api.ts docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: add the grounded job review dossier"
```

---

### Task 10: Add side-by-side answer editing and the visible memory ledger

**Files:**
- Create: `web/src/components/review/answer-editor.tsx`
- Create: `web/src/components/review/memory-panel.tsx`
- Modify: `web/src/components/review/job-review.tsx`
- Modify: `web/e2e/mock-api.ts`
- Modify: `web/e2e/review.spec.ts`

**Interfaces:**
- Consumes: edit, memory polling/retry/list/deactivate endpoints and `ReviewDraft`.
- Produces: authoritative current-answer saves with stale-write protection, live limit counts, evidence marginalia, asynchronous learning states, retry, and global active-memory visibility.

- [ ] **Step 1: Add failing edit and memory E2E tests**

Append to `web/e2e/review.spec.ts`:

```ts
test("saves an answer edit and shows the extracted memory", async ({ page }) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });
  await editor.getByLabel("Accepted answer").fill(
    "I build reliable agent systems end to end.",
  );
  await expect(editor).toContainText("8 words");
  await editor.getByRole("button", { name: "Save accepted answer" }).click();

  await expect(editor).toContainText("Learning from this edit");
  await expect(page.getByText("Emphasize end-to-end ownership.")).toBeVisible();
  await expect(editor).toContainText("Edit distance");
});

test("shows citations and unsupported claims beside the generated answer", async ({
  page,
}) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });
  await expect(editor).toContainText("master.md#projects-lattice");
  await expect(editor).toContainText("Verified claim");
});

test("deactivates a learned memory without deleting the accepted edit", async ({
  page,
}) => {
  const memory = page.getByRole("article", { name: "Memory: Prefer direct openings." });
  await memory.getByRole("button", { name: "Deactivate memory" }).click();

  await expect(memory).toBeHidden();
  await expect(
    page.getByLabel("Accepted answer"),
  ).toHaveValue("I enjoy building agent systems.");
});
```

Extend `mockApi` with one pending edit and one completed polling response:

```ts
const PENDING_EDIT: Edit = {
  id: "88888888-8888-8888-8888-888888888888",
  before_text: "I enjoy building agent systems.",
  after_text: "I build reliable agent systems end to end.",
  edit_distance: 23,
  memory_status: "pending",
  memory_error: null,
  memory: null,
  created_at: "2026-07-31T12:30:00Z",
};

const LEARNED_MEMORY: Memory = {
  id: "99999999-9999-9999-9999-999999999999",
  type: "preference",
  scope: "global",
  content: "Emphasize end-to-end ownership.",
  active: true,
  created_at: "2026-07-31T12:30:05Z",
};
```

Inside `mockApi`, use `let memories = structuredClone(MEMORIES)`, delete the earlier unconditional `if (path === "/memories") return json(route, MEMORIES);` handler, and add:

```ts
if (
  path === "/drafts/66666666-6666-6666-6666-666666666666/edits" &&
  request.method() === "POST"
) {
  return json(route, PENDING_EDIT, 201);
}
if (path === `/edits/${PENDING_EDIT.id}` && request.method() === "GET") {
  if (!memories.some((memory) => memory.id === LEARNED_MEMORY.id)) {
    memories = [LEARNED_MEMORY, ...memories];
  }
  return json(route, {
    ...PENDING_EDIT,
    memory_status: "complete",
    memory: LEARNED_MEMORY,
  });
}
if (path === "/memories" && request.method() === "GET") {
  return json(route, memories);
}
if (path.startsWith("/memories/") && request.method() === "DELETE") {
  const id = path.split("/")[2];
  memories = memories.filter((memory) => memory.id !== id);
  return route.fulfill({ status: 204, body: "" });
}
```

- [ ] **Step 2: Run the new E2E cases to verify they fail**

Run:

```bash
cd web && npx playwright test e2e/review.spec.ts
```

Expected: new tests fail because there is no editor or memory panel.

- [ ] **Step 3: Build the answer editor**

Create `web/src/components/review/answer-editor.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, RotateCcw } from "lucide-react";
import { api } from "@/lib/api";
import type { Edit, Memory, ReviewDraft } from "@/lib/types";

function counts(text: string) {
  return {
    words: text.trim() ? text.trim().split(/\s+/).length : 0,
    characters: text.length,
  };
}

export function AnswerEditor({
  draft,
  onMemory,
}: {
  draft: ReviewDraft;
  onMemory: (memory: Memory) => void;
}) {
  const [before, setBefore] = useState(draft.current_answer);
  const [answer, setAnswer] = useState(draft.current_answer);
  const [edit, setEdit] = useState<Edit | null>(draft.latest_edit);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const measured = counts(answer);
  const overWords =
    draft.word_limit !== null && measured.words > draft.word_limit;
  const overChars =
    draft.char_limit !== null && measured.characters > draft.char_limit;

  useEffect(() => {
    if (!edit || !["pending", "processing"].includes(edit.memory_status)) return;
    const timer = window.setInterval(async () => {
      try {
        const current = await api<Edit>(`/edits/${edit.id}`);
        setEdit(current);
        if (current.memory) onMemory(current.memory);
      } catch {
        return;
      }
    }, 1_000);
    return () => window.clearInterval(timer);
  }, [edit, onMemory]);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const saved = await api<Edit>(`/drafts/${draft.id}/edits`, {
        method: "POST",
        body: JSON.stringify({
          before_text: before,
          after_text: answer,
        }),
      });
      setEdit(saved);
      setBefore(saved.after_text);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  async function retry() {
    if (!edit) return;
    await api(`/edits/${edit.id}/retry-memory`, { method: "POST" });
    setEdit({ ...edit, memory_status: "pending", memory_error: null });
  }

  return (
    <section
      aria-label={`Answer: ${draft.question}`}
      className="border-ink/25 grid gap-6 border-t-2 pt-6"
    >
      <header className="grid gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="font-heading text-[clamp(2rem,4vw,3.4rem)] leading-tight">
            {draft.question}
          </h2>
          <span className="text-muted-ink font-mono text-[0.68rem]">
            Draft v{draft.version}
          </span>
        </div>
        <p
          className={`text-xs font-semibold ${
            overWords || overChars ? "text-destructive" : "text-muted-ink"
          }`}
          aria-live="polite"
        >
          {measured.words} words
          {draft.word_limit !== null ? ` / ${draft.word_limit} max` : ""}
          {" | "}
          {measured.characters} characters
          {draft.char_limit !== null ? ` / ${draft.char_limit} max` : ""}
        </p>
      </header>

      <div className="grid gap-6 xl:grid-cols-2">
        <div className="grid content-start gap-4">
          <p className="eyebrow">Generated and grounded</p>
          <p className="whitespace-pre-wrap text-sm leading-7">
            {draft.original_answer}
          </p>
          <aside className="border-ink/20 grid gap-3 border-l pl-4">
            {draft.citations.map((citation) => (
              <div key={`${citation.entry_id}-${citation.claim}`} className="text-xs leading-5">
                <p className="flex items-center gap-2 font-bold">
                  <CheckCircle2 className="size-3.5 text-emerald-700" aria-hidden="true" />
                  Verified claim
                </p>
                <p className="mt-1">{citation.claim}</p>
                <p className="text-muted-ink mt-1 font-mono">{citation.source_ref}</p>
              </div>
            ))}
            {draft.unsupported_claims.map((claim) => (
              <p key={claim} className="text-destructive text-xs leading-5">
                Unsupported claim: {claim}
              </p>
            ))}
          </aside>
        </div>

        <div className="grid content-start gap-4">
          <label className="grid gap-2">
            <span className="eyebrow">Accepted answer</span>
            <textarea
              aria-label="Accepted answer"
              rows={14}
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
              className="bg-card border-rule w-full resize-y border p-4 text-sm leading-7"
            />
          </label>
          <div className="flex flex-wrap items-center gap-4">
            <button
              type="button"
              disabled={saving || answer === before || !answer.trim()}
              onClick={() => void save()}
              className="bg-ink text-paper hover:bg-rust min-h-11 px-5 text-sm font-bold disabled:opacity-40"
            >
              {saving ? "Saving" : "Save accepted answer"}
            </button>
            {edit && (
              <span className="text-muted-ink text-xs">
                Edit distance {edit.edit_distance} characters
              </span>
            )}
          </div>
          {error && <p role="alert" className="text-destructive text-sm">{error}</p>}
          {edit?.memory_status === "pending" || edit?.memory_status === "processing" ? (
            <p className="text-rust text-xs font-bold" aria-live="polite">
              Learning from this edit
            </p>
          ) : null}
          {edit?.memory_status === "skipped" && (
            <p className="text-muted-ink text-xs">
              This edit was specific to this answer, so no reusable memory was stored.
            </p>
          )}
          {edit?.memory_status === "failed" && (
            <div className="grid gap-2">
              <p role="alert" className="text-destructive text-xs">
                Learning failed: {edit.memory_error}
              </p>
              <button
                type="button"
                onClick={() => void retry()}
                className="hover:text-rust flex min-h-11 w-fit items-center gap-2 text-xs font-bold"
              >
                <RotateCcw className="size-3.5" aria-hidden="true" />
                Retry learning
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
```

- [ ] **Step 4: Build the memory ledger**

Create `web/src/components/review/memory-panel.tsx`:

```tsx
"use client";

import { X } from "lucide-react";
import type { Memory } from "@/lib/types";

const TYPE_LABEL = {
  voice_rule: "Voice rule",
  fact: "Fact correction",
  preference: "Preference",
};

export function MemoryPanel({
  memories,
  onDeactivate,
}: {
  memories: Memory[];
  onDeactivate: (id: string) => Promise<void>;
}) {
  return (
    <aside aria-labelledby="memory-title" className="grid content-start gap-5">
      <header>
        <p className="eyebrow">Learning ledger</p>
        <h2 id="memory-title" className="font-heading mt-2 text-4xl">
          What Tailor remembers
        </h2>
        <p className="text-muted-ink mt-3 text-sm leading-6">
          These memories are visible and reversible. Day 5 will retrieve active items into future drafts.
        </p>
      </header>
      {memories.length === 0 ? (
        <p className="border-ink/20 text-muted-ink border-l pl-4 text-sm leading-6">
          Save an answer edit to teach the first reusable preference.
        </p>
      ) : (
        <div className="grid gap-3">
          {memories.map((memory) => (
            <article
              key={memory.id}
              aria-label={`Memory: ${memory.content}`}
              className="bg-card border-ink/20 grid gap-3 border p-4"
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="eyebrow">{TYPE_LABEL[memory.type]}</p>
                  <p className="mt-2 text-sm leading-6">{memory.content}</p>
                </div>
                <button
                  type="button"
                  aria-label="Deactivate memory"
                  onClick={() => void onDeactivate(memory.id)}
                  className="text-muted-ink hover:text-destructive grid size-11 shrink-0 place-items-center"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              </div>
              <p className="text-muted-ink font-mono text-[0.68rem]">
                Scope: {memory.scope}
              </p>
            </article>
          ))}
        </div>
      )}
    </aside>
  );
}
```

- [ ] **Step 5: Wire editors and memories into the dossier**

In `job-review.tsx`, import `useMemo`, `AnswerEditor`, `MemoryPanel`, and `Memory`. Add:

```tsx
  const [memories, setMemories] = useState<Memory[]>([]);

  const addMemory = useCallback((memory: Memory) => {
    setMemories((current) => [
      memory,
      ...current.filter((item) => item.id !== memory.id),
    ]);
  }, []);
```

On initial load, request review and memories together:

```tsx
      const [nextReview, nextMemories] = await Promise.all([
        api<ReviewPayload>(`/jobs/${jobId}/review`),
        api<Memory[]>("/memories"),
      ]);
      setReview(nextReview);
      setMemories(nextMemories);
```

Add:

```tsx
  async function deactivateMemory(id: string) {
    await api(`/memories/${id}`, { method: "DELETE" });
    setMemories((current) => current.filter((memory) => memory.id !== id));
  }
```

Replace the read-only application answers section with:

```tsx
      <section className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid gap-10">
          <header>
            <p className="eyebrow">Human review gate</p>
            <h2 className="font-heading mt-2 text-4xl">Application answers</h2>
          </header>
          {review.drafts.length === 0 ? (
            <p className="text-muted-ink text-sm">
              This posting has no application questions.
            </p>
          ) : (
            review.drafts.map((draft) => (
              <AnswerEditor
                key={draft.id}
                draft={draft}
                onMemory={addMemory}
              />
            ))
          )}
        </div>
        <div className="xl:sticky xl:top-24 xl:self-start">
          <MemoryPanel
            memories={memories}
            onDeactivate={deactivateMemory}
          />
        </div>
      </section>
```

Do not import or call a memory search endpoint. Day 4 only captures and displays.

- [ ] **Step 6: Run the full review E2E and static checks**

Run:

```bash
cd web && npx playwright test e2e/review.spec.ts
npm run lint
npx tsc --noEmit
```

Expected: all cases pass.

- [ ] **Step 7: Check keyboard, limits, overflow, and reduced motion**

Use Playwright headed mode and keyboard-only navigation. Confirm focus order follows generated answer, citations, accepted textarea, save, retry/deactivate; the save button remains disabled until text changes; stale or network errors use `role=alert`; long answers and source refs wrap; counters turn destructive only after a stated limit is exceeded; and reduced motion removes card lift/transition duration. Fix every visible or accessibility defect found.

- [ ] **Step 8: Run the task boundary checks**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit && npm run test:e2e
```

Expected: all commands pass.

- [ ] **Step 9: Commit**

```bash
git add web/src/components/review/answer-editor.tsx web/src/components/review/memory-panel.tsx web/src/components/review/job-review.tsx web/e2e/mock-api.ts web/e2e/review.spec.ts docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "feat: add answer review and visible memory capture"
```

---

### Task 11: Prove the real human review loop, document Day 4, and gate once

**Files:**
- Modify: `README.md`
- Modify: `docs/plans/2026-07-31-day4-dashboard-review.md`
- Create: `docs/notes/day5-startup.md`
- Modify only if a new deferred issue is found: `docs/notes/backlog.md`

**Interfaces:**
- Consumes: the complete Day 4 implementation, the existing live job `f4e453ba-8e2c-4495-965b-3a48af982a2c`, Compose, Playwright, and no-mistakes.
- Produces: one real accepted answer edit, one real embedded memory or an explicit visible skip/failure diagnosis, desktop and mobile visual evidence, updated delivery documentation, one gated push, and the Day 5 handoff.

- [ ] **Step 1: Run every automated quality check before rebuilding**

Run:

```bash
cd api && uv run pytest -q && uv run ruff check .
cd ../web && npm run lint && npx tsc --noEmit && npm run test:e2e && npm run build
```

Expected: every command exits 0. Do not rebuild or touch live data on a red suite.

- [ ] **Step 2: Rebuild the complete local stack and confirm migration `0006`**

Run:

```bash
docker compose up -d --build
docker compose ps
docker compose logs worker --tail 20
docker compose exec -T postgres psql -U tailor -d tailor \
  -c "select version_num from alembic_version;"
```

Expected: postgres is healthy; Redis, API, worker, and web are up; worker logs `worker ready`; migration version is `0006`.

- [ ] **Step 3: Verify the existing live job survived the status migration**

Run:

```bash
curl -fsS http://localhost:8000/jobs/f4e453ba-8e2c-4495-965b-3a48af982a2c \
  | python3 -m json.tool
curl -fsS http://localhost:8000/jobs/f4e453ba-8e2c-4495-965b-3a48af982a2c/review \
  | python3 -m json.tool
```

Expected: board `status` is `drafted`, `run_status` is `completed`, `current_stage` is null, the latest resume is version 1 with a working PDF, both current draft answers are version 1, all 13 citations remain present, and every resume evidence entry returned by the review endpoint has `verified: true`.

- [ ] **Step 4: Exercise the board like a user**

Open `http://localhost:3000` in a real browser at 1440x1000. Confirm the three existing jobs render in the correct board columns, the live Cortex Labs card opens the job dossier, and changing its application stage from `Drafted` to `In review` moves it without a refresh. Do not create or run a new application because the current `master.md` is temporary and another real pipeline call would spend credit without testing a Day 4-specific boundary.

- [ ] **Step 5: Save one substantive, truthful answer edit through the UI**

In the second live answer, replace the accepted answer with exactly:

```text
The old-school gym I joined this summer taught me how much faster I learn around other people. It is tucked inside an MMA/boxing place - simple machines, very high intensity, no fluff, and regulars who push each other. At school I used to put my headphones on, lift alone, and leave. A few months training with longtime regulars taught me more than years of YouTube videos. The lesson was not a specific lift; it was to choose environments where people challenge me and share what they know.
```

Before saving, confirm the UI reports fewer than 600 characters. Save once. Expected: the accepted editor keeps the new text, edit distance is nonzero, the request returns immediately with `Learning from this edit`, and the worker eventually resolves it to `complete`, `skipped`, or `failed` without losing the edit.

If extraction returns `complete`, confirm the visible memory accurately captures the reusable change, such as leading with the lesson or ending the anecdote with a broader takeaway. If it returns `skipped`, inspect the worker event and prompt response because this edit is deliberately substantive and should normally be reusable. If it returns `failed`, use the visible retry once; a repeated failure is a blocker to record rather than hide.

- [ ] **Step 6: Verify the real edit, memory, vector, and cost event in Postgres**

Run:

```bash
docker compose exec -T postgres psql -U tailor -d tailor -P pager=off -c "
select
  e.edit_distance,
  e.memory_status,
  e.memory_error,
  m.type,
  m.scope,
  m.content,
  vector_dims(m.embedding) as embedding_dims
from edits e
join drafts d on d.id = e.draft_id
left join memories m on m.id = e.memory_id
where d.job_id = 'f4e453ba-8e2c-4495-965b-3a48af982a2c'
order by e.created_at desc
limit 1;
"
docker compose exec -T postgres psql -U tailor -d tailor -P pager=off -c "
select type, node, input_tokens, output_tokens, duration_ms, data
from events
where job_id = 'f4e453ba-8e2c-4495-965b-3a48af982a2c'
  and type like 'memory.%'
order by id desc
limit 1;
"
```

Expected for a completed extraction: positive edit distance, `memory_status = complete`, one of the three approved memory types, a useful standalone content string, `embedding_dims = 1024`, and one `memory.extracted` event with token counts and duration. A skipped extraction has `memory_status = skipped`, no memory row, and a `memory.skipped` event. The accepted edit must exist in every outcome.

- [ ] **Step 7: Take and inspect final desktop and mobile screenshots**

Use Playwright or the browser tool to capture `/` and `/jobs/f4e453ba-8e2c-4495-965b-3a48af982a2c` at 1440x1000 and 390x844. Store temporary screenshots outside the repository, for example under `/tmp/tailor-day4-visuals/`.

Be strict:

- Board: column rules align; status labels and counts are readable; cards do not clip; active controls have clear hierarchy; horizontal board scrolling does not become page-level overflow.
- Review: company and role dominate the page; pipeline, research, resume, answers, and memories have distinct rhythm without nested-card noise; the PDF and `.tex` actions are visible; citations and source refs wrap; unsupported and compile failures would be unmissable.
- Editor: generated and accepted text align side by side on desktop and stack on mobile; counters and save state are obvious; the memory ledger is visible but does not crowd the answer.
- Mobile: all functionality remains, touch targets are at least 44px, sticky content does not cover controls, no horizontal overflow exists, and long user or source text wraps.

Fix every obvious visual defect, rerun `npm run lint`, `npx tsc --noEmit`, and the affected Playwright spec, then retake the screenshot. Do not defer a clearly broken UI to polish day.

- [ ] **Step 8: Update README and write the Day 5 startup note**

Update `README.md` status to Day 4 of 7 and state, in one physical paragraph, that Tailor now has a responsive seven-stage pipeline, separates application status from worker lifecycle, preserves generated versions, exposes grounded review artifacts, saves accepted answer edits, measures edit distance, and extracts visible typed memories asynchronously. State clearly that memory retrieval into future drafts and MCP remain Day 5.

Create `docs/notes/day5-startup.md` in the same structure as the Day 4 note:

- How Basil wants Day 5 run: merge the Day 4 PR, start from merged `main`, write and approve the Day 5 plan just in time, do not rerun Day 4.
- Current delivery state: include the actual automated test counts, Playwright count, live job ID, saved edit outcome, extracted memory type/content or explicit skipped state, and the fact that all grounding evidence remains verified.
- Already configured: credentials, Compose services, migration `0006`, hooks, no-mistakes remote.
- Out of scope: Day 6 evals/Langfuse and Day 7 deployment/demo work.
- Day 5 scope from the approved spec: retrieve active memories into future drafting, close the preference loop, build MCP tools, and finish flow polish. Revisit resume variants only if the Day 5 plan identifies them as required for the run-start flow; do not silently pull them into Day 4 close-out.
- Basil action items: review and merge the actual Day 4 PR. Do not list GitHub ownership verification or `master.md` content revision as blockers.

Append only genuinely deferred, non-blocking findings to `docs/notes/backlog.md`. Do not action existing backlog entries out of turn and do not modify a generated changelog.

- [ ] **Step 9: Commit all close-out documentation and confirm a clean tree**

Run:

```bash
git add README.md docs/notes/day5-startup.md docs/notes/backlog.md docs/plans/2026-07-31-day4-dashboard-review.md
git commit -m "docs: record the Day 4 review and memory workflow"
git status --short
```

If `docs/notes/backlog.md` did not change, omit it from `git add`. Expected: `git status --short` is empty.

- [ ] **Step 10: Run the once-daily no-mistakes gate**

Invoke the `no-mistakes` skill once for `day4-dashboard-review`. It must perform review, tests, lint, documentation checks, gated push, PR creation, and CI. Do not hand-roll `git push no-mistakes`, do not run the gate a second time, and never push directly to origin.

If the gate reports a real issue, fix it on the Day 4 branch, rerun the narrow check plus the full relevant suite, commit with a `no-mistakes(...)` prefix, and continue the same gate workflow. If a finding is genuinely wrong or out of scope, record the exact finding and reasoning in `docs/notes/day4-blockers.md` for Basil rather than bypassing it.

- [ ] **Step 11: Record the PR and stop**

Put the actual Day 4 PR number and URL, plus one sentence summarizing no-mistakes findings and their resolution, at the top of `docs/notes/day5-startup.md`. Commit that documentation update using the direct docs-only exception if the gate has already completed:

```bash
git add docs/notes/day5-startup.md
git commit -m "docs: record Day 4 pull request"
git push --no-verify origin day4-dashboard-review
```

Stop. Basil reviews and merges the PR. Do not begin Day 5.

---

## Deliberately out of scope for Day 4

- Memory retrieval in tailor or draft prompts. Day 4 writes and displays active embeddings; Day 5 closes the loop.
- MCP tools and MCP server.
- Resume variants and attach-a-saved-resume mode. The Day 4 intake remains tailor-fresh; revisit variants in the Day 5 flow plan if required.
- Profile facts, standard form fields, and past-answer voice corpus.
- Cover-letter-specific authoring beyond the current question/draft representation.
- Library reimport, `master.md` pruning, or GitHub verification. The current corpus is temporary, and Lattice/SolPredict ownership is already established by Basil.
- Evals, judge calibration, retrieval evals, Langfuse, CI eval gates, edit-distance trend graphs, and cost dashboards.
- AWS or Railway deployment, Gmail, scheduling, auto-apply, portal autofill, email watching, and application submission.
- Drag-and-drop card movement, card ordering within a column, decorative charts, dark mode, and theme controls.

## Day 4 done means

- The application board displays Saved, Researched, Drafted, In Review, Ready, Submitted, and Replied without conflating those states with queue ownership or the active graph stage.
- A user can save a posting, explicitly start its run, move an idle card, open a dossier, and re-run any stage with dependent checkpoint invalidation and immutable artifact history.
- The review dossier exposes the structured research brief, source links, full resume bullet plan, PDF or `.tex` fallback, generated answers, citations, unsupported claims, and limit state.
- Brief edits and answer edits persist. Answer saves reject stale browser state and log exact character edit distance.
- A saved edit survives model failure. The worker extracts at most one typed memory, embeds it, logs its usage/latency, and makes complete, skipped, or failed state visible and retryable.
- Active memories are visible and can be softly deactivated. They do not affect generation until Day 5.
- Backend tests, Ruff, TypeScript, ESLint, production build, Playwright, Compose migration, live user-flow verification, desktop/mobile visual inspection, no-mistakes, and CI all pass.
- The Day 5 startup note contains the actual resume point and Day 4 PR. No Day 5 implementation has begun.
