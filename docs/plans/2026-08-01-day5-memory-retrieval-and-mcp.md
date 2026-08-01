# Day 5: Memory Retrieval and MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the preference-memory loop by retrieving active memories into the tailor and draft prompts, and expose Tailor to any Claude chat through an MCP server mounted on the existing FastAPI app.

**Architecture:** Memory retrieval is a scope-filtered vector search over `memories`, injected into the tailor and draft prompts as a clearly separated instruction block that can never be cited. The ids of the memories that shaped an artifact are stored on the artifact row itself, so the review UI and the demo can say which learned rules produced a given answer even after those rules are deactivated. The MCP server is an `MCPServer` from the `mcp` SDK whose tools call the same internals the REST routes call, mounted at `/mcp` on the existing FastAPI app behind an optional shared-secret bearer gate.

**Tech Stack:** FastAPI, SQLAlchemy 2 with sync sessions, Postgres with pgvector, Alembic, Pydantic v2, the `mcp` Python SDK 2.0.0, Next.js with TypeScript and Tailwind, pytest, Playwright.

## Global Constraints

Every task's requirements implicitly include this section.

- Never use the em dash. Use a plain dash. This applies to code, comments, prompts, Markdown, and commit messages.
- Keep Markdown prose paragraphs on one physical line. Line breaks only between paragraphs or for structure.
- Never invent facts about Basil. The source of truth is `~/Documents/Resumes/content/master.md`.
- Do not add an agent name as a commit co-author.
- The verified-only grounding boundary holds: every generation path calls `search_library(..., verified_only=True)`. Memories are instructions, never evidence. A memory must never become a citation and must never license a claim the library does not support.
- `jobs.status` is durable application-board state only. Worker ownership lives in `run_status` and `current_stage`. Do not conflate them.
- Generated artifacts are immutable numbered versions. Never mutate a stored `drafts` or `resume_versions` row in place; re-running a stage appends a new version.
- Commit locally as often as you like during the day. Do not push mid-day. Gate once at the end of the day with `git push no-mistakes <branch>`. Never push straight to origin.
- Python must stay Ruff clean: `cd api && uv run ruff check`.
- Web must stay clean: `cd web && npx eslint . && npx tsc --noEmit && npm run build`.
- Baseline at the start of this plan: 290 backend tests pass, 12 Playwright cases pass, migrations at `0007`.

## Decisions taken while writing this plan

These were judgement calls, not spec text. Confirm or change them before execution starts; each is cheap to reverse at this point and expensive later.

1. **Memories are instructions, never evidence.** A retrieved memory is injected in a labelled block that says it governs how to write, never what is true. This is already enforced structurally rather than by prompt wording: memories are never given library entry ids, and `_resolve` in the draft node moves any citation naming an entry that was not retrieved into `unsupported_claims`. A `fact` memory can therefore correct or suppress a claim, but it can never become a citation. Task 3 adds a test that pins this.
2. **Retrieval is scope-prefiltered top-k with no similarity floor.** A memory scoped `company:Acme` must not leak into an application to anyone else, so scope is an allowlist inside the SQL rather than a ranking hint. There is no similarity threshold because there is no labelled data to pick one from; Day 6's retrieval eval is where a cut-off earns its place.
3. **Attribution lives on the artifact row, not in `JobState`.** `build_review` already reads `drafts` and `resume_versions` rows rather than the checkpoint, so a column on each is sufficient and adding the same list to the Pydantic state models would only duplicate it.
4. **The MCP server is remote streamable HTTP mounted on the existing API, not a stdio binary.** The spec requires the tools be "callable from any Claude chat including phone", which a stdio server cannot satisfy. Mounting on the existing app is also what makes "same FastAPI internals" literally true. A shared-secret bearer token guards it, enforced only when `MCP_TOKEN` is set, so local dev stays frictionless and the Day 7 deploy is not an open write endpoint on the internet.
5. **`resume_variants` is deferred, `profile_facts` is in as the cut line.** Day 5 cannot hold both and still close the memory loop and ship MCP. `profile_facts` (spec sections 2.4 and 4) is small, closes a named spec gap, and gives the MCP server a genuinely useful fifth tool. `resume_variants` (spec sections 2.3 and 4) needs an import path, a run-mode selector, and a graph branch that skips the tailor stage, which is most of a day on its own. Tasks 8 and 9 are the profile-facts work and are ordered last deliberately: if the day runs short, cut there and move `profile_facts` to `docs/notes/backlog.md` alongside `resume_variants`.

## Verified before writing this plan

Do not re-derive these; they were checked against the real SDK and the real database.

- `mcp` 2.0.0 is the current SDK. It renamed everything to snake_case: `tool.input_schema`, `tool.output_schema`, `result.structured_content`, `result.is_error`. `mcp.server.fastmcp` no longer exists; the class is `mcp.server.MCPServer`.
- A sync function registered with `@server.tool()` runs on an AnyIO worker thread, not the event loop, so sync SQLAlchemy sessions inside a tool are safe.
- A Pydantic return annotation produces a tool output schema and populates `structured_content` automatically. A bare `dict` return does not.
- A raised exception surfaces as `is_error=True` with the message in the text content, so tools can just raise.
- `Client(server_instance)` connects in-memory with no HTTP, which is how the tool tests should run.
- Mounting works: `server.streamable_http_app(streamable_http_path="/", stateless_http=True)` mounted at `/mcp`, with `server.session_manager.run()` held open by the FastAPI lifespan. A POST to `/mcp` answers 307 to `/mcp/`, which clients follow.
- A plain ASGI wrapper around the mounted app rejects a missing or wrong bearer token with 401 and leaves the rest of the API untouched.
- The retrieval SQL below runs against the live database. `scope = ANY(CAST(:scopes AS text[]))` binds a Python list correctly through psycopg3, and the scope allowlist does exclude `global` when `global` is not in the list.

## File structure

**Created**

- `api/app/memory/retrieve.py` - scope-filtered vector search over active memories, plus the prompt formatter. The only place memory retrieval policy lives.
- `api/app/mcp/__init__.py` - package marker.
- `api/app/mcp/tools.py` - the MCP tool surface and its compact Pydantic payloads. Depends on app internals, never on the REST layer.
- `api/app/mcp/auth.py` - the shared-secret ASGI wrapper.
- `api/app/mcp/server.py` - builds the `MCPServer` and wires dependencies.
- `api/alembic/versions/0008_applied_memories.py`
- `api/alembic/versions/0009_profile_facts.py`
- `api/tests/test_memory_retrieval.py`
- `api/tests/test_mcp.py`
- `api/tests/test_profile_facts.py`
- `web/src/components/review/applied-memories.tsx` - the "generated under these rules" strip shared by the answer and resume views.
- `web/src/components/review/profile-facts.tsx`

**Modified**

- `api/app/models.py` - `applied_memory_ids` on `Draft` and `ResumeVersion`; the new `ProfileFact`.
- `api/app/pipeline/nodes/draft.py` - retrieve, inject, persist attribution.
- `api/app/pipeline/nodes/tailor.py` - same.
- `api/app/jobs.py` - extract `save_job` so the REST route and the MCP tool share one path.
- `api/app/routes/jobs.py` - call `save_job`.
- `api/app/routes/review.py` - profile-facts endpoints.
- `api/app/review.py` - resolve applied memories into the review payload.
- `api/app/config.py` - `mcp_token`.
- `api/app/main.py` - lifespan and mount.
- `api/pyproject.toml` - the `mcp` dependency.
- `api/tests/conftest.py` - truncate `profile_facts`.
- `web/src/lib/types.ts`, `web/src/components/review/answer-editor.tsx`, `web/src/components/review/resume-review.tsx`, `web/src/components/review/job-review.tsx`, `web/src/components/review/memory-panel.tsx`, `web/src/components/pipeline-board.tsx`, `web/e2e/mock-api.ts`, `web/e2e/review.spec.ts`
- `docker-compose.yml`, `.env.example`, `README.md`, `docs/notes/backlog.md`

---

### Task 1: Memory retrieval module

Retrieval policy in one place, with no dependency on the pipeline, so it can be tested directly and reused by the eval harness on Day 6.

**Files:**
- Create: `api/app/memory/retrieve.py`
- Test: `api/tests/test_memory_retrieval.py`

**Interfaces:**
- Consumes: `app.library.embedder.Embedder` (the `embed(list[str]) -> list[list[float]]` protocol), the existing `memories` table.
- Produces: `RetrievedMemory` (frozen dataclass with `memory_id: str`, `type: str`, `scope: str`, `content: str`, `similarity: float`), `applicable_scopes(company: str | None, role: str | None) -> list[str]`, `retrieve_memories(session, embedder, query, *, company, role, k=DRAFT_K) -> list[RetrievedMemory]`, `format_memories(list[RetrievedMemory]) -> str`, and the constants `DRAFT_K = 6` and `TAILOR_K = 4`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_memory_retrieval.py`:

```python
from app.library.embedder import FakeEmbedder
from app.memory.retrieve import (
    applicable_scopes,
    format_memories,
    retrieve_memories,
)
from app.models import Memory


def _memory(session, content, *, scope="global", type="voice_rule", active=True):
    embedder = FakeEmbedder()
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=embedder.embed([content])[0],
        active=active,
    )
    session.add(memory)
    session.flush()
    return memory


def test_applicable_scopes_lists_global_plus_this_postings_scopes():
    assert applicable_scopes(None, None) == ["global"]
    assert applicable_scopes("Acme", "Engineer") == [
        "global",
        "company:Acme",
        "role:Engineer",
    ]


def test_retrieval_excludes_another_companys_memory(session):
    _memory(session, "Lead with the takeaway.", scope="global")
    _memory(session, "Mention the Acme pilot.", scope="company:Acme")
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")

    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway pilot",
        company="Acme",
        role="Engineer",
    )

    contents = [m.content for m in found]
    assert "Mention the Globex pilot." not in contents
    assert "Mention the Acme pilot." in contents
    assert "Lead with the takeaway." in contents


def test_retrieval_excludes_deactivated_memories(session):
    _memory(session, "Lead with the takeaway.", active=False)

    assert (
        retrieve_memories(
            session,
            FakeEmbedder(),
            "takeaway",
            company=None,
            role=None,
        )
        == []
    )


def test_retrieval_ranks_by_similarity_and_honours_k(session):
    _memory(session, "kubernetes helm cluster operator")
    _memory(session, "takeaway first sentence lesson")

    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway first sentence lesson",
        company=None,
        role=None,
        k=1,
    )

    assert len(found) == 1
    assert found[0].content == "takeaway first sentence lesson"
    assert found[0].similarity > 0.5


def test_format_labels_each_memory_with_its_type(session):
    memory = _memory(session, "Lead with the takeaway.", type="preference")
    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway",
        company=None,
        role=None,
    )

    assert format_memories(found) == "- [preference] Lead with the takeaway."
    assert found[0].memory_id == str(memory.id)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_memory_retrieval.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'app.memory.retrieve'`

- [ ] **Step 3: Write the implementation**

Create `api/app/memory/retrieve.py`:

```python
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

# Small on purpose. This corpus is one person's accumulated preferences, not a document store, so a
# wider k mostly adds older and less relevant rules to every prompt and pays tokens for them on every
# question.
DRAFT_K = 6
TAILOR_K = 4

# Scope is filtered inside the query rather than after it, for the same reason the library search
# filters `verified` inside its CTEs: filtering afterwards lets rows that can never apply consume the
# k slots and silently shrink the pool the ranking actually sees.
SQL = """
SELECT id, type, scope, content,
       1 - (embedding <=> CAST(:qvec AS vector)) AS similarity
FROM memories
WHERE active
  AND scope = ANY(CAST(:scopes AS text[]))
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
"""


@dataclass(frozen=True)
class RetrievedMemory:
    memory_id: str
    type: str
    scope: str
    content: str
    similarity: float


def applicable_scopes(company: str | None, role: str | None) -> list[str]:
    """Global memories plus the two scopes this posting opts into.

    An allowlist rather than a ranking hint: a memory the extractor scoped to one company must not
    leak into an application to anyone else, and ranking alone would eventually let it.
    """
    scopes = ["global"]
    if company:
        scopes.append(f"company:{company}")
    if role:
        scopes.append(f"role:{role}")
    return scopes


def retrieve_memories(
    session: Session,
    embedder: Embedder,
    query: str,
    *,
    company: str | None,
    role: str | None,
    k: int = DRAFT_K,
) -> list[RetrievedMemory]:
    """Active memories that could apply to this job, nearest first.

    Deliberately has no similarity floor. The corpus is tiny and there is no labelled data to pick a
    threshold from, so a number here would be invented rather than measured. Day 6's retrieval eval
    is where a cut-off earns its place.
    """
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL),
        {
            "qvec": str(qvec),
            "scopes": applicable_scopes(company, role),
            "k": k,
        },
    ).all()
    return [
        RetrievedMemory(
            memory_id=str(row.id),
            type=row.type,
            scope=row.scope,
            content=row.content,
            similarity=float(row.similarity),
        )
        for row in rows
    ]


def format_memories(memories: list[RetrievedMemory]) -> str:
    return "\n".join(f"- [{m.type}] {m.content}" for m in memories)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd api && uv run pytest tests/test_memory_retrieval.py -v && uv run ruff check`
Expected: 5 passed, Ruff clean.

- [ ] **Step 5: Commit**

```bash
git add api/app/memory/retrieve.py api/tests/test_memory_retrieval.py
git commit -m "feat: add scope-filtered memory retrieval"
```

---

### Task 2: Persist which memories shaped an artifact

**Files:**
- Create: `api/alembic/versions/0008_applied_memories.py`
- Modify: `api/app/models.py`
- Test: `api/tests/test_models.py`

**Interfaces:**
- Produces: `Draft.applied_memory_ids: list` and `ResumeVersion.applied_memory_ids: list`, both JSONB defaulting to `[]`, holding memory UUIDs as strings in retrieval order.

- [ ] **Step 1: Write the failing test**

Append to `api/tests/test_models.py`:

```python
def test_artifacts_record_the_memories_they_were_generated_under(session):
    from app.models import Draft, Job, ResumeVersion

    job = Job(status="saved", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()

    draft = Draft(job_id=job.id, question="Why us?", answer="Because.")
    resume = ResumeVersion(job_id=job.id, tex="\\documentclass{article}")
    session.add_all([draft, resume])
    session.flush()
    session.expire_all()

    assert session.get(Draft, draft.id).applied_memory_ids == []
    assert session.get(ResumeVersion, resume.id).applied_memory_ids == []

    draft.applied_memory_ids = ["4f1a0e1c-0000-4000-8000-000000000001"]
    session.flush()
    session.expire_all()
    assert session.get(Draft, draft.id).applied_memory_ids == [
        "4f1a0e1c-0000-4000-8000-000000000001"
    ]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_models.py -k applied_memories -v`
Expected: FAIL with `AttributeError: 'Draft' object has no attribute 'applied_memory_ids'`

- [ ] **Step 3: Write the migration**

Create `api/alembic/versions/0008_applied_memories.py`:

```python
"""record which memories generated an artifact

Day 5 retrieves active memories into the tailor and draft prompts. Which memories shaped a given
artifact has to live on the artifact itself: memories can be deactivated later, and both the review
UI and the demo need to say "these are the learned rules that produced this text" long after the
ledger has moved on.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TABLES = ("drafts", "resume_versions")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "applied_memory_ids",
                JSONB(),
                nullable=False,
                server_default="[]",
            ),
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "applied_memory_ids")
```

- [ ] **Step 4: Add the columns to the models**

In `api/app/models.py`, add this line to `ResumeVersion` immediately after `compile_error`, and to `Draft` immediately after `version`:

```python
    applied_memory_ids: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
```

- [ ] **Step 5: Apply the migration and run the tests**

Run:

```bash
cd api && uv run alembic upgrade head && uv run pytest tests/test_models.py -v && uv run ruff check
```

Expected: migration applies to `0008`, tests pass.

- [ ] **Step 6: Commit**

```bash
git add api/alembic/versions/0008_applied_memories.py api/app/models.py api/tests/test_models.py
git commit -m "feat: record applied memories on generated artifacts"
```

---

### Task 3: Retrieve memories into the draft node

The loop closes here. This is the task the whole day exists for, so its tests are the ones that matter most.

**Files:**
- Modify: `api/app/pipeline/nodes/draft.py`
- Test: `api/tests/test_draft.py`

**Interfaces:**
- Consumes: `retrieve_memories`, `format_memories`, `DRAFT_K` from Task 1; `Draft.applied_memory_ids` from Task 2.
- Produces: no new public names. `_draft_one` gains a required `memories: list[RetrievedMemory]` parameter, passed positionally after `results`.

- [ ] **Step 1: Write the failing tests**

Append to `api/tests/test_draft.py`. These use the helpers already in that file: `_seed`, `_job`, `_state`, `_deps`, and the `answers` fixture, which monkeypatches `app.pipeline.nodes.draft.extract`, queues one `DraftedAnswer` per model call in `answers["queue"]`, and records prompts in `answers["prompts"]`.

The only import change needed is adding `Memory` to the existing `from app.models import ...` line. `FakeEmbedder`, `select`, `Draft`, `Citation`, `DraftedAnswer` and `Question` are already imported in this file.

```python
def _memory(session, content, *, type="voice_rule", scope="global", active=True):
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=FakeEmbedder().embed([content])[0],
        active=active,
    )
    session.add(memory)
    session.flush()
    return memory


def test_draft_prompt_carries_memories_as_instructions_not_evidence(
    session,
    tmp_path,
    answers,
):
    """The memory block must be present, labelled, and explicitly not citable."""
    ids = _seed(session)
    _memory(session, "Lead with the takeaway in the first sentence.")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "Lead with the takeaway in the first sentence." in prompt
    assert "[voice_rule]" in prompt
    assert "never be cited" in prompt


def test_a_fact_memory_can_never_become_a_citation(
    session,
    tmp_path,
    answers,
):
    """A memory id offered as a citation resolves to no entry, so the claim is flagged unsupported."""
    _seed(session)
    memory = _memory(
        session,
        "Basil shipped the router in 2025, not 2024.",
        type="fact",
    )
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I shipped the router in 2025.",
            citations=[
                Citation(
                    claim="shipped the router in 2025",
                    entry_id=str(memory.id),
                )
            ],
        )
    ]

    state, _ = draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    assert state.answers[0].citations == []
    assert state.answers[0].unsupported_claims == [
        "shipped the router in 2025"
    ]
    stored = session.scalars(select(Draft)).one()
    assert stored.citations == []


def test_draft_rows_record_the_memories_applied(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    memory = _memory(session, "Lead with the takeaway.")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    stored = session.scalars(select(Draft)).one()
    assert stored.applied_memory_ids == [str(memory.id)]


def test_a_memory_scoped_to_another_company_is_never_retrieved(
    session,
    tmp_path,
    answers,
):
    """_state builds a job at Acme, so a Globex-scoped rule must not reach the prompt."""
    ids = _seed(session)
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "Globex" not in prompt
    assert session.scalars(select(Draft)).one().applied_memory_ids == []


def test_draft_prompt_has_no_memory_block_when_nothing_is_stored(
    session,
    tmp_path,
    answers,
):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice.",
            citations=[
                Citation(
                    claim="built Lattice",
                    entry_id=ids["master.md#projects-lattice"],
                )
            ],
        )
    ]

    draft_node(
        _state(job, [Question(text="Why us?")]),
        _deps(session, tmp_path),
    )

    prompt = answers["prompts"][0]
    assert "never be cited" not in prompt
    assert "[voice_rule]" not in prompt
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_draft.py -v`
Expected: the four new tests FAIL, the existing ones still pass.

- [ ] **Step 3: Add the memory block to the prompt**

In `api/app/pipeline/nodes/draft.py`, add the import and the block constant:

```python
from app.memory.retrieve import (
    DRAFT_K,
    RetrievedMemory,
    format_memories,
    retrieve_memories,
)
```

Add after `RETRY_SUFFIX`:

```python
# Deliberately separated from the library entries and labelled as instruction rather than source.
# Memories carry no entry id, so a model that tries to cite one produces an id `_resolve` cannot
# match and the claim lands in unsupported_claims. The wording states the rule the structure already
# enforces.
MEMORY_BLOCK = """
What Basil has taught you by editing past answers. These are instructions about how to write, not evidence:
---
{memories}
---
Apply the ones that fit this question. A memory is never a source: it can never be cited, and it can never license a claim the library above does not support.
"""
```

Change the `DRAFT_PROMPT` body so the entries fence is followed by `{memories}` and then the existing `Produce:` section:

```python
Library entries you may cite. Each starts with the id to cite it by:
---
{entries}
---
{memories}
Produce:
```

- [ ] **Step 4: Thread memories through `_draft_one`**

Change the signature and the `prompt` assignment in `_draft_one`:

```python
def _draft_one(
    deps: NodeDeps,
    question: Question,
    results: list[SearchResult],
    memories: list[RetrievedMemory],
    parsed,
    brief,
) -> tuple[Answer, Usage]:
    limits = _limits(question)
    prompt = DRAFT_PROMPT.format(
        role=parsed.role,
        company=parsed.company,
        brief=brief.summary if brief else "no research available",
        question=question.text,
        limit=(
            "\nStated limits:\n"
            + "\n".join(
                f"- {cap} {unit} maximum."
                for cap, unit in limits
            )
        )
        if limits
        else "",
        limit_rule="".join(
            f"\n- The answer must be at most {cap} {unit}."
            for cap, unit in limits
        )
        if limits
        else "",
        entries=format_search_results(results),
        memories=MEMORY_BLOCK.format(memories=format_memories(memories))
        if memories
        else "",
    )
```

The rest of `_draft_one` is unchanged.

- [ ] **Step 5: Retrieve per question and persist the attribution**

In `draft_node`, replace the retrieval loop body and the write loop. The `try` block becomes:

```python
    total = Usage.zero()
    answers: list[Answer] = []
    applied: list[list[str]] = []
    try:
        for question in state.parsed.questions:
            results = search_library(
                session,
                embedder,
                f"{state.parsed.role} {question.text}",
                k=RETRIEVAL_K,
                verified_only=True,
            )
            memories = retrieve_memories(
                session,
                embedder,
                f"{state.parsed.role} {question.text}",
                company=state.parsed.company,
                role=state.parsed.role,
                k=DRAFT_K,
            )
            answer, usage = _draft_one(
                deps,
                question,
                results,
                memories,
                state.parsed,
                state.brief,
            )
            total = total + usage
            answers.append(answer)
            applied.append([m.memory_id for m in memories])
```

The `except` clause is unchanged. The write loop becomes:

```python
    for answer, memory_ids in zip(answers, applied, strict=True):
        # Each question carries its own lineage, so re-running the draft stage appends a new version
        # per question rather than replacing what the reviewer already read.
        version = next_version(
            session,
            Draft,
            Draft.job_id == uuid.UUID(state.job_id),
            Draft.question == answer.question,
        )
        session.add(
            Draft(
                job_id=uuid.UUID(state.job_id),
                question=answer.question,
                version=version,
                word_limit=answer.word_limit,
                char_limit=answer.char_limit,
                answer=answer.answer,
                citations=[
                    c.model_dump(mode="json") for c in answer.citations
                ],
                unsupported_claims=answer.unsupported_claims,
                over_limit=answer.over_limit,
                applied_memory_ids=memory_ids,
            )
        )
    session.flush()
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_draft.py -v && uv run ruff check`
Expected: all pass, Ruff clean.

- [ ] **Step 7: Commit**

```bash
git add api/app/pipeline/nodes/draft.py api/tests/test_draft.py
git commit -m "feat: apply learned memories when drafting answers"
```

---

### Task 4: Retrieve memories into the tailor node

**Files:**
- Modify: `api/app/pipeline/nodes/tailor.py`
- Test: `api/tests/test_tailor.py`

**Interfaces:**
- Consumes: `retrieve_memories`, `format_memories`, `TAILOR_K`; `ResumeVersion.applied_memory_ids`.
- Produces: no new public names.

- [ ] **Step 1: Write the failing tests**

Append to `api/tests/test_tailor.py`. These use that file's existing helpers: `_seed`, `_job`, `_state` (which builds a job at company "Acme", role "Agent Infrastructure Engineer"), `_deps`, `_plan`, and the `patched` fixture, which records the prompt in `patched["prompt"]` and takes a plan through `patched["set_plan"](...)`.

Add `Memory` to the existing `from app.models import ...` line.

```python
def _memory(session, content, *, type="voice_rule", scope="global"):
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=FakeEmbedder().embed([content])[0],
    )
    session.add(memory)
    session.flush()
    return memory


def test_tailor_prompt_carries_memories_and_records_them(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    memory = _memory(
        session,
        "Put infrastructure work before frontend work.",
        type="preference",
    )
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert "Put infrastructure work before frontend work." in patched["prompt"]
    assert "[preference]" in patched["prompt"]
    assert "never be cited" in patched["prompt"]

    stored = session.scalars(select(ResumeVersion)).one()
    assert stored.applied_memory_ids == [str(memory.id)]


def test_a_memory_cannot_license_a_number_the_entry_lacks(
    session,
    tmp_path,
    patched,
):
    """The numeric guard is unchanged by memory retrieval: an invented metric is still dropped."""
    ids = _seed(session)
    _memory(
        session,
        "The router served 900 requests per second.",
        type="fact",
    )
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            project_bullet="Shipped a router that served 900 requests per second",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.plan is not None
    assert state.plan.projects == []
    assert any("900" in reason for reason in state.plan.dropped)


def test_a_memory_scoped_to_another_company_never_reaches_the_tailor_prompt(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert "Globex" not in patched["prompt"]
    assert session.scalars(select(ResumeVersion)).one().applied_memory_ids == []
```

The second test depends on the seeded Lattice entry not containing the number 900, which is what makes an invented metric detectable. Confirm that before running it.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_tailor.py -v`
Expected: the two new tests FAIL.

- [ ] **Step 3: Add the memory block to the tailor prompt**

In `api/app/pipeline/nodes/tailor.py`, add the import:

```python
from app.memory.retrieve import (
    TAILOR_K,
    format_memories,
    retrieve_memories,
)
```

Add after `TAILOR_PROMPT`:

```python
# Same boundary as the draft node. A memory may reorder or reword what the library already supports.
# It may not introduce a role, a project, or a number, which is what _validate goes on enforcing
# against the retrieved entries regardless of what any memory says.
MEMORY_BLOCK = """
What Basil has taught you by editing past answers. These are instructions about what to emphasise and how to word it, not evidence:
---
{memories}
---
Apply the ones that fit this posting. A memory is never a source: it can never be cited, and it can never justify a bullet, a number, or a date the library entries above do not already state.
"""
```

Insert `{memories}` into `TAILOR_PROMPT` immediately after the entries fence and before `Produce:`:

```python
Basil's verified experience library. Each entry starts with the id you must cite for it:
---
{entries}
---
{memories}
Produce:
```

- [ ] **Step 4: Retrieve and persist**

In `tailor_node`, inside the `try` block, retrieve after `_retrieve` and before the `extract` call, then pass it into the format call:

```python
        results = _retrieve(session, embedder, state.parsed)
        if not results:
            raise ValueError("no verified library entries matched this posting")
        memories = retrieve_memories(
            session,
            embedder,
            _query(state.parsed),
            company=state.parsed.company,
            role=state.parsed.role,
            k=TAILOR_K,
        )
        drafted, usage = extract(
            deps.llm,
            TAILOR_PROMPT.format(
                company=state.parsed.company,
                role=state.parsed.role,
                requirements="\n".join(
                    f"- {r}" for r in state.parsed.requirements
                )
                or "- not stated",
                brief=state.brief.summary
                if state.brief
                else "no research available",
                entries=format_search_results(results),
                memories=MEMORY_BLOCK.format(
                    memories=format_memories(memories)
                )
                if memories
                else "",
            ),
            BulletPlan,
            max_tokens=8192,
            effort="high",
        )
```

`memories` is bound inside the `try`, so bind it before the `try` alongside `plan` for the failure path:

```python
    plan: BulletPlan | None = None
    memories: list = []
    usage = Usage.zero()
```

Add the column to the row write:

```python
    session.add(
        ResumeVersion(
            job_id=uuid.UUID(state.job_id),
            version=version,
            plan=plan.model_dump(mode="json"),
            tex=tex,
            pdf_path=pdf_path,
            compile_error=compile_error,
            applied_memory_ids=[m.memory_id for m in memories],
        )
    )
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_tailor.py tests/test_graph.py -v && uv run ruff check`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add api/app/pipeline/nodes/tailor.py api/tests/test_tailor.py
git commit -m "feat: apply learned memories when tailoring a resume"
```

---

### Task 5: Show which memories produced each artifact

**Files:**
- Modify: `api/app/review.py`, `web/src/lib/types.ts`, `web/src/components/review/answer-editor.tsx`, `web/src/components/review/resume-review.tsx`, `web/src/components/review/memory-panel.tsx`
- Create: `web/src/components/review/applied-memories.tsx`
- Test: `api/tests/test_review_api.py`, `web/e2e/review.spec.ts`, `web/e2e/mock-api.ts`

**Interfaces:**
- Consumes: `Draft.applied_memory_ids`, `ResumeVersion.applied_memory_ids`.
- Produces: `applied_memories(session, raw_ids) -> list[dict]` in `app/review.py`; an `applied_memories: Memory[]` field on both the review payload's `resume` object and each entry of `drafts`; the `AppliedMemories` React component.

- [ ] **Step 1: Write the failing backend test**

Append to `api/tests/test_review_api.py`:

```python
def test_review_reports_the_memories_each_artifact_was_generated_under(client, session):
    from app.library.embedder import FakeEmbedder
    from app.models import Draft, Job, Memory

    memory = Memory(
        type="voice_rule",
        scope="global",
        content="Lead with the takeaway.",
        embedding=FakeEmbedder().embed(["Lead with the takeaway."])[0],
        active=False,
    )
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add_all([memory, job])
    session.flush()
    session.add(
        Draft(
            job_id=job.id,
            question="Why us?",
            answer="Because.",
            applied_memory_ids=[str(memory.id), "not-a-uuid"],
        )
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/review").json()

    applied = body["drafts"][0]["applied_memories"]
    assert [m["content"] for m in applied] == ["Lead with the takeaway."]
    # Deactivated memories still resolve: attribution is history, not current policy.
    assert applied[0]["active"] is False
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd api && uv run pytest tests/test_review_api.py -k generated_under -v`
Expected: FAIL with `KeyError: 'applied_memories'`

- [ ] **Step 3: Resolve applied memories in the read model**

In `api/app/review.py`, add after `memory_dict`:

```python
def applied_memories(session: Session, raw_ids: list | None) -> list[dict]:
    """Resolve the memories an artifact was generated under, deactivated ones included.

    Attribution is history rather than current policy: a rule that shaped this answer stays on the
    record after Basil turns it off, so the artifact and the ledger never disagree about what
    produced the text. Unparseable ids are skipped rather than raising, because a bad id in a jsonb
    column must not take down the whole review page.
    """
    ids: list[uuid.UUID] = []
    for raw in raw_ids or []:
        try:
            ids.append(uuid.UUID(str(raw)))
        except (TypeError, ValueError):
            continue
    if not ids:
        return []
    rows = session.scalars(select(Memory).where(Memory.id.in_(ids))).all()
    by_id = {row.id: row for row in rows}
    # Retrieval order is the order they were ranked in, which is worth preserving in the UI.
    return [memory_dict(by_id[i]) for i in ids if i in by_id]
```

In `build_review`, add `"applied_memories": applied_memories(session, resume.applied_memory_ids),` to the `resume` dict, and `"applied_memories": applied_memories(session, draft.applied_memory_ids),` to each drafts entry.

- [ ] **Step 4: Run the backend test**

Run: `cd api && uv run pytest tests/test_review_api.py -v && uv run ruff check`
Expected: pass.

- [ ] **Step 5: Add the shared React component**

Create `web/src/components/review/applied-memories.tsx`:

```tsx
import { Sparkles } from "lucide-react";
import type { Memory } from "@/lib/types";

export function AppliedMemories({ memories }: { memories: Memory[] }) {
  if (memories.length === 0) return null;
  return (
    <aside
      aria-label="Memories applied to this draft"
      className="border-rust/40 bg-rust/5 grid gap-2 border-l-2 py-2 pl-4"
    >
      <p className="eyebrow flex items-center gap-2">
        <Sparkles className="size-3.5 shrink-0" aria-hidden="true" />
        Written under {memories.length}{" "}
        {memories.length === 1 ? "learned rule" : "learned rules"}
      </p>
      <ul className="grid gap-1">
        {memories.map((memory) => (
          <li key={memory.id} className="text-xs leading-5">
            {memory.content}
            {!memory.active && (
              <span className="text-muted-ink"> (since deactivated)</span>
            )}
          </li>
        ))}
      </ul>
    </aside>
  );
}
```

- [ ] **Step 6: Extend the types and render it**

In `web/src/lib/types.ts`, add `applied_memories: Memory[];` to `ReviewDraft`, and add the same field to the inline `resume` object type inside `ReviewPayload`.

In `answer-editor.tsx`, import `AppliedMemories` and render it directly beneath the citations `aside`, still inside the left "Generated and grounded" column:

```tsx
          <AppliedMemories memories={draft.applied_memories} />
```

In `resume-review.tsx`, render the same component beneath the plan rationale. Match the surrounding prop-passing style in that file.

In `memory-panel.tsx`, replace the now-stale sentence

```tsx
          These memories are visible and reversible. Day 5 will retrieve active
          items into future drafts.
```

with

```tsx
          Active memories are retrieved into every future resume and answer.
          Deactivate one and the next run stops seeing it.
```

- [ ] **Step 7: Update the Playwright mock and add a case**

In `web/e2e/mock-api.ts`, add `applied_memories: []` to every mocked draft and to the mocked resume so the fixtures match the new payload shape, then give one draft a single applied memory.

In `web/e2e/review.spec.ts`, add the case below. That file already has a `beforeEach` that calls `mockApi(page)` and navigates to `/jobs/${JOB_ID}`, so the test must not repeat either.

```ts
test("shows which learned rules produced an answer", async ({ page }) => {
  await expect(
    page.getByLabel("Memories applied to this draft").first(),
  ).toContainText("Written under 1 learned rule");
});
```

- [ ] **Step 8: Verify the whole front end**

Run: `cd web && npx tsc --noEmit && npx eslint . && npm run test:e2e`
Expected: clean, 13 Playwright cases pass.

- [ ] **Step 9: Commit**

```bash
git add api/app/review.py api/tests/test_review_api.py web/src
git add web/e2e
git commit -m "feat: surface the memories behind each generated artifact"
```

---

### Task 6: MCP tool surface

Tools call app internals directly. They must not import from `app.routes`, so the REST layer and the MCP layer stay independent consumers of the same core.

**Files:**
- Create: `api/app/mcp/__init__.py`, `api/app/mcp/tools.py`, `api/app/mcp/server.py`
- Modify: `api/app/jobs.py`, `api/app/routes/jobs.py`, `api/pyproject.toml`
- Test: `api/tests/test_mcp.py`

**Interfaces:**
- Consumes: `SessionLocal`, `get_redis`, `get_embedder`, `queue_job`, `latest_drafts`, `BOARD_STATUSES`.
- Produces: `save_job(session, source) -> tuple[Job, Job | None]` in `app/jobs.py`; `build_mcp_server(*, sessions=SessionLocal, redis_factory=get_redis, embedder_factory=get_embedder) -> MCPServer` in `app/mcp/server.py`; the tools `ingest_job`, `get_pipeline`, `get_drafts`, `add_memory`.

- [ ] **Step 1: Add the dependency**

In `api/pyproject.toml`, add `"mcp>=2.0",` to `dependencies`, then run `cd api && uv sync`.

- [ ] **Step 2: Write the failing tests**

Create `api/tests/test_mcp.py`:

```python
import json

import pytest
from mcp import Client
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.library.embedder import FakeEmbedder
from app.mcp.server import build_mcp_server
from app.models import Draft, Job, Memory
from tests.conftest import FakeRedis


@pytest.fixture()
def mcp_server(test_engine):
    """Tools open their own sessions, so they get a factory bound to the test database."""
    return build_mcp_server(
        sessions=sessionmaker(bind=test_engine),
        redis_factory=FakeRedis,
        embedder_factory=FakeEmbedder,
    )


def _structured(result):
    assert result.is_error is False, result.content[0].text
    return result.structured_content


@pytest.mark.anyio
async def test_the_four_spec_tools_are_exposed(mcp_server):
    async with Client(mcp_server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert {"ingest_job", "get_pipeline", "get_drafts", "add_memory"} <= names


@pytest.mark.anyio
async def test_ingest_job_saves_without_running_and_flags_a_duplicate(
    mcp_server, session
):
    async with Client(mcp_server) as client:
        first = _structured(
            await client.call_tool("ingest_job", {"source": "https://jobs.example/1"})
        )
        second = _structured(
            await client.call_tool("ingest_job", {"source": "https://jobs.example/1"})
        )

    assert first["status"] == "saved"
    assert first["source_kind"] == "url"
    assert first["queued"] is False
    assert first["duplicate_of"] is None
    assert second["duplicate_of"] == first["job_id"]

    session.expire_all()
    assert len(session.scalars(select(Job)).all()) == 2


@pytest.mark.anyio
async def test_ingest_job_queues_a_run_when_asked(mcp_server, session):
    async with Client(mcp_server) as client:
        saved = _structured(
            await client.call_tool(
                "ingest_job", {"source": "paste of a posting", "run": True}
            )
        )

    assert saved["queued"] is True
    assert saved["source_kind"] == "text"
    session.expire_all()
    job = session.get(Job, __import__("uuid").UUID(saved["job_id"]))
    assert job.run_status == "queued"


@pytest.mark.anyio
async def test_get_pipeline_groups_the_board(mcp_server, session):
    session.add_all(
        [
            Job(status="saved", source_kind="text", source_value="a"),
            Job(status="in_review", source_kind="text", source_value="b", company="Acme"),
        ]
    )
    session.commit()

    async with Client(mcp_server) as client:
        board = _structured(await client.call_tool("get_pipeline", {}))

    assert board["counts"]["saved"] == 1
    assert board["counts"]["in_review"] == 1
    assert board["counts"]["ready"] == 0
    assert {job["company"] for job in board["jobs"]} == {None, "Acme"}


@pytest.mark.anyio
async def test_get_drafts_returns_the_current_answer_and_its_citations(
    mcp_server, session
):
    job = Job(
        status="in_review",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    session.add(
        Draft(
            job_id=job.id,
            question="Why us?",
            answer="Because I build agents.",
            citations=[
                {
                    "claim": "build agents",
                    "entry_id": "x",
                    "source_ref": "master.md#agents",
                }
            ],
            unsupported_claims=["invented thing"],
        )
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(
            await client.call_tool("get_drafts", {"job_id": str(job.id)})
        )

    assert body["role"] == "Engineer"
    answer = body["answers"][0]
    assert answer["answer"] == "Because I build agents."
    assert answer["citations"] == ["build agents [master.md#agents]"]
    assert answer["unsupported_claims"] == ["invented thing"]


@pytest.mark.anyio
async def test_get_drafts_reports_an_unknown_job_as_a_tool_error(mcp_server):
    async with Client(mcp_server) as client:
        result = await client.call_tool(
            "get_drafts", {"job_id": "4f1a0e1c-0000-4000-8000-000000000009"}
        )

    assert result.is_error is True
    assert "no job" in result.content[0].text


@pytest.mark.anyio
async def test_add_memory_embeds_and_stores_one_memory(mcp_server, session):
    async with Client(mcp_server) as client:
        stored = _structured(
            await client.call_tool(
                "add_memory",
                {"text": "Lead with the takeaway.", "type": "voice_rule"},
            )
        )

    assert stored["type"] == "voice_rule"
    assert stored["scope"] == "global"
    session.expire_all()
    memory = session.scalars(select(Memory)).one()
    assert memory.content == "Lead with the takeaway."
    assert len(memory.embedding) > 0
    assert memory.active is True
```

Add to `api/tests/conftest.py` so the async tests have a backend:

```python
@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"
```

and add `"anyio"` plus `"pytest-anyio"` handling by installing `anyio` (already an indirect dependency of FastAPI) and registering the marker. If `pytest.mark.anyio` is unavailable, add `anyio` to the dev dependency group in `api/pyproject.toml`: `dev = ["pytest>=8", "ruff>=0.8", "anyio>=4"]`.

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_mcp.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'app.mcp'`

- [ ] **Step 4: Extract shared job creation**

In `api/app/jobs.py`, add:

```python
def save_job(session: Session, source: str) -> tuple[Job, Job | None]:
    """Save one posting and report the earliest existing job with the identical source.

    Duplicate detection is a flag rather than a block: the same posting legitimately gets saved
    twice, and only Basil can say whether it is the same application. Shared so the REST route and
    the MCP tool cannot drift apart on what saving a job means.
    """
    existing = session.scalars(
        select(Job).where(Job.source_value == source).order_by(Job.created_at)
    ).first()
    job = Job(
        status="saved",
        source_kind="url" if source.startswith(("http://", "https://")) else "text",
        source_value=source,
    )
    session.add(job)
    session.commit()
    return job, existing
```

Add `from sqlalchemy import select` to that file's imports.

In `api/app/routes/jobs.py`, delete `_classify` and rewrite the route:

```python
@router.post("", status_code=201)
def create_job(body: CreateJob, session: Session = Depends(get_session)) -> dict:
    job, existing = save_job(session, body.source)
    return {**_job_dict(job), "duplicate_of": str(existing.id) if existing else None}
```

Update the import line to `from app.jobs import ACTIVE_RUN_STATUSES, move_job, queue_job, save_job`. Run `cd api && uv run ruff check` to catch the now-unused `select` import if nothing else in the routes file uses it.

- [ ] **Step 5: Write the tool surface**

Create `api/app/mcp/__init__.py` (empty file).

Create `api/app/mcp/tools.py`:

```python
import uuid
from collections.abc import Callable
from typing import Literal

from mcp.server import MCPServer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import BOARD_STATUSES, queue_job, save_job
from app.library.embedder import Embedder
from app.models import Job, Memory
from app.review import latest_drafts

MemoryType = Literal["voice_rule", "fact", "preference"]


class SavedJob(BaseModel):
    job_id: str
    status: str
    source_kind: str
    queued: bool
    duplicate_of: str | None = None


class PipelineCard(BaseModel):
    job_id: str
    status: str
    run_status: str
    company: str | None = None
    role: str | None = None
    question_count: int


class Pipeline(BaseModel):
    counts: dict[str, int]
    jobs: list[PipelineCard]


class DraftAnswer(BaseModel):
    question: str
    answer: str
    version: int
    word_limit: int | None = None
    char_limit: int | None = None
    over_limit: bool
    citations: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)


class JobDrafts(BaseModel):
    job_id: str
    company: str | None = None
    role: str | None = None
    status: str
    answers: list[DraftAnswer] = Field(default_factory=list)


class StoredMemory(BaseModel):
    memory_id: str
    type: str
    scope: str
    content: str


def _job_or_raise(session: Session, job_id: str) -> Job:
    try:
        pk = uuid.UUID(job_id)
    except ValueError as exc:
        raise ValueError(f"no job with id {job_id}") from exc
    job = session.get(Job, pk)
    if job is None:
        raise ValueError(f"no job with id {job_id}")
    return job


def register_tools(
    server: MCPServer,
    *,
    sessions: Callable[[], Session],
    redis_factory: Callable[[], object],
    embedder_factory: Callable[[], Embedder],
) -> None:
    """Register every tool against injected dependencies.

    The dependencies are parameters rather than module-level singletons for the same reason the
    pipeline nodes take NodeDeps: it is what lets the tools be tested against the test database
    without a running server or a live Redis.
    """

    @server.tool()
    def ingest_job(source: str, run: bool = False) -> SavedJob:
        """Save a job posting from a URL or pasted text.

        Saves into the Saved column without starting work. Pass run=true to also queue the
        four-stage pipeline. Reports duplicate_of when the identical source was saved before.
        """
        cleaned = source.strip()
        if not cleaned:
            raise ValueError("source must not be empty")
        with sessions() as session:
            job, existing = save_job(session, cleaned)
            queued = False
            if run:
                queue_job(session, redis_factory(), job)
                queued = True
            return SavedJob(
                job_id=str(job.id),
                status=job.status,
                source_kind=job.source_kind,
                queued=queued,
                duplicate_of=str(existing.id) if existing else None,
            )

    @server.tool()
    def get_pipeline() -> Pipeline:
        """List every application on the board with a count per column."""
        with sessions() as session:
            jobs = session.scalars(
                select(Job).order_by(Job.created_at.desc(), Job.id.desc())
            ).all()
            counts = {status: 0 for status in BOARD_STATUSES}
            cards: list[PipelineCard] = []
            for job in jobs:
                counts[job.status] = counts.get(job.status, 0) + 1
                parsed = job.state.get("parsed") or {}
                cards.append(
                    PipelineCard(
                        job_id=str(job.id),
                        status=job.status,
                        run_status=job.run_status,
                        company=job.company,
                        role=job.role,
                        question_count=len(parsed.get("questions", [])),
                    )
                )
            return Pipeline(counts=counts, jobs=cards)

    @server.tool()
    def get_drafts(job_id: str) -> JobDrafts:
        """Read the current answer to every application question for one job.

        Returns the accepted text when Basil has edited an answer, otherwise the generated draft.
        Each citation reads "claim [source_ref]"; unsupported_claims are claims no verified library
        entry backs.
        """
        with sessions() as session:
            job = _job_or_raise(session, job_id)
            return JobDrafts(
                job_id=str(job.id),
                company=job.company,
                role=job.role,
                status=job.status,
                answers=[
                    DraftAnswer(
                        question=draft.question,
                        answer=draft.answer,
                        version=draft.version,
                        word_limit=draft.word_limit,
                        char_limit=draft.char_limit,
                        over_limit=draft.over_limit,
                        citations=[
                            f"{c.get('claim')} [{c.get('source_ref')}]"
                            for c in draft.citations
                        ],
                        unsupported_claims=list(draft.unsupported_claims),
                    )
                    for draft in latest_drafts(session, job)
                ],
            )

    @server.tool()
    def add_memory(
        text: str,
        type: MemoryType = "preference",
        scope: str = "global",
    ) -> StoredMemory:
        """Teach Tailor one reusable rule about how to write for Basil.

        Use voice_rule for style, fact for a correction about Basil, preference for emphasis. Keep
        scope global unless the rule is genuinely specific, in which case use company:<name> or
        role:<name>. The rule is retrieved into future resumes and answers as an instruction; it can
        never become a citation.
        """
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("memory text must not be blank")
        with sessions() as session:
            memory = Memory(
                type=type,
                scope=scope,
                content=cleaned,
                embedding=embedder_factory().embed([cleaned])[0],
            )
            session.add(memory)
            session.commit()
            return StoredMemory(
                memory_id=str(memory.id),
                type=memory.type,
                scope=memory.scope,
                content=memory.content,
            )
```

Create `api/app/mcp/server.py`:

```python
from collections.abc import Callable

from mcp.server import MCPServer
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.library.embedder import Embedder, get_embedder
from app.mcp.tools import register_tools
from app.queue import get_redis

INSTRUCTIONS = """Tailor is Basil's job-application copilot.

Send it a posting with ingest_job, watch the board with get_pipeline, read grounded answers with
get_drafts, and teach it a writing rule with add_memory. Nothing here submits an application: every
answer is drafted for Basil to review and approve.

Every factual claim in a generated answer is cited to an entry in Basil's verified experience
library. Claims listed in unsupported_claims are flagged rather than trusted. Never present an
answer as final without saying which claims were flagged."""


def build_mcp_server(
    *,
    sessions: Callable[[], Session] = SessionLocal,
    redis_factory: Callable[[], object] = get_redis,
    embedder_factory: Callable[[], Embedder] = get_embedder,
) -> MCPServer:
    server = MCPServer(
        name="tailor",
        version="0.1.0",
        instructions=INSTRUCTIONS,
    )
    register_tools(
        server,
        sessions=sessions,
        redis_factory=redis_factory,
        embedder_factory=embedder_factory,
    )
    return server
```

- [ ] **Step 6: Run the tests**

Run: `cd api && uv run pytest tests/test_mcp.py tests/test_jobs_api.py -v && uv run ruff check`
Expected: all pass. `test_jobs_api.py` is included because Step 4 refactored the route it covers.

- [ ] **Step 7: Commit**

```bash
git add api/app/mcp api/app/jobs.py api/app/routes/jobs.py api/pyproject.toml api/uv.lock api/tests
git commit -m "feat: add the MCP tool surface over app internals"
```

---

### Task 7: Mount the MCP server behind a shared-secret gate

**Files:**
- Create: `api/app/mcp/auth.py`
- Modify: `api/app/main.py`, `api/app/config.py`, `docker-compose.yml`, `.env.example`
- Test: `api/tests/test_mcp.py`

**Interfaces:**
- Consumes: `build_mcp_server` from Task 6.
- Produces: `BearerToken(app, token)` ASGI wrapper in `app/mcp/auth.py`; the mounted route `/mcp` on the FastAPI app; `settings.mcp_token`.

- [ ] **Step 1: Write the failing tests**

Append to `api/tests/test_mcp.py`:

```python
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def test_mcp_is_mounted_and_open_when_no_token_is_configured(client):
    response = client.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS)
    assert response.status_code == 200


def test_mcp_rejects_a_missing_or_wrong_token_when_one_is_configured(
    client, monkeypatch
):
    from app.mcp import auth

    monkeypatch.setattr(auth, "_configured_token", lambda: "s3cret")

    assert client.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS).status_code == 401
    assert (
        client.post(
            "/mcp/",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Authorization": "Bearer wrong"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/mcp/",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Authorization": "Bearer s3cret"},
        ).status_code
        == 200
    )


def test_the_rest_api_is_not_behind_the_mcp_gate(client, monkeypatch):
    from app.mcp import auth

    monkeypatch.setattr(auth, "_configured_token", lambda: "s3cret")
    assert client.get("/health").status_code == 200
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd api && uv run pytest tests/test_mcp.py -k mcp_is_mounted -v`
Expected: FAIL with 404.

- [ ] **Step 3: Add the setting**

In `api/app/config.py`, add after `anthropic_model`:

```python
    # Shared secret for the MCP endpoint. Empty leaves /mcp open, which is correct on a laptop and
    # wrong the moment the API has a public address, so the deploy sets it.
    mcp_token: str = ""
```

- [ ] **Step 4: Write the gate**

Create `api/app/mcp/auth.py`:

```python
import hmac

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings


def _configured_token() -> str:
    """Read through a function so a test can substitute a token without touching global settings."""
    return settings.mcp_token


class BearerToken:
    """Guard the mounted MCP app with a shared secret.

    Wraps the sub-app rather than adding middleware to the whole API: the REST routes are reached
    from the browser on the same origin and must not start demanding this header. An empty token
    leaves the endpoint open, which is the right local default and why the deploy has to set one.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        token = _configured_token()
        if scope["type"] != "http" or not token:
            await self.app(scope, receive, send)
            return
        presented = Headers(scope=scope).get("authorization", "")
        # Constant time, so a wrong token cannot be discovered a character at a time.
        if not hmac.compare_digest(presented, f"Bearer {token}"):
            await JSONResponse(
                {"detail": "unauthorized"},
                status_code=401,
            )(scope, receive, send)
            return
        await self.app(scope, receive, send)
```

- [ ] **Step 5: Mount it**

Rewrite the top of `api/app/main.py`:

```python
import contextlib
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library
from app.mcp.auth import BearerToken
from app.mcp.server import build_mcp_server
from app.routes.jobs import router as jobs_router
from app.routes.review import router as review_router

mcp_server = build_mcp_server()
# stateless_http because a single-user server gains nothing from server-side session affinity and
# loses the ability to run behind more than one task on Day 7.
mcp_app = mcp_server.streamable_http_app(
    streamable_http_path="/",
    stateless_http=True,
)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The session manager owns the task group every MCP connection runs in, so it has to stay open
    # for the life of the process rather than per request.
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Tailor API", lifespan=lifespan)
app.include_router(jobs_router)
app.include_router(review_router)
app.mount("/mcp", BearerToken(mcp_app))
```

The `health` and `library_search` routes below are unchanged.

- [ ] **Step 6: Run the full backend suite**

Run: `cd api && uv run pytest -q && uv run ruff check`
Expected: everything passes. The `client` fixture already wraps `TestClient(app)` in a `with` block, so the new lifespan runs in tests.

- [ ] **Step 7: Wire the environment**

In `docker-compose.yml`, add `MCP_TOKEN: ${MCP_TOKEN:-}` to the `environment` block of the `api` service only. The worker does not serve MCP.

In `.env.example`, add:

```
# Leave empty for local development. Set before the API has a public address.
MCP_TOKEN=
```

- [ ] **Step 8: Commit**

```bash
git add api/app/mcp/auth.py api/app/main.py api/app/config.py api/tests/test_mcp.py docker-compose.yml .env.example
git commit -m "feat: mount the MCP server behind a shared-secret gate"
```

---

### Task 8: Profile facts store

Standard form fields come from a store, never from generation. This is the first task of the cut line described in decision 5.

**Files:**
- Create: `api/alembic/versions/0009_profile_facts.py`, `api/tests/test_profile_facts.py`
- Modify: `api/app/models.py`, `api/app/routes/review.py`, `api/tests/conftest.py`

**Interfaces:**
- Produces: `ProfileFact` model with `key` (unique), `label`, `value`, `updated_at`; the endpoints `GET /profile-facts`, `PUT /profile-facts/{key}`, `DELETE /profile-facts/{key}`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_profile_facts.py`:

```python
def test_profile_facts_round_trip_and_upsert(client):
    assert client.get("/profile-facts").json() == []

    created = client.put(
        "/profile-facts/work_authorization",
        json={"label": "Work authorization", "value": "US citizen"},
    )
    assert created.status_code == 200
    assert created.json()["value"] == "US citizen"

    updated = client.put(
        "/profile-facts/work_authorization",
        json={"label": "Work authorization", "value": "US citizen, no sponsorship needed"},
    )
    assert updated.json()["value"] == "US citizen, no sponsorship needed"

    listed = client.get("/profile-facts").json()
    assert len(listed) == 1
    assert listed[0]["key"] == "work_authorization"

    assert client.delete("/profile-facts/work_authorization").status_code == 204
    assert client.get("/profile-facts").json() == []


def test_a_blank_profile_value_is_rejected(client):
    response = client.put(
        "/profile-facts/salary", json={"label": "Salary", "value": "   "}
    )
    assert response.status_code == 422


def test_deleting_an_unknown_key_is_a_404(client):
    assert client.delete("/profile-facts/nope").status_code == 404
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd api && uv run pytest tests/test_profile_facts.py -v`
Expected: FAIL with 404 on `/profile-facts`.

- [ ] **Step 3: Write the migration**

Create `api/alembic/versions/0009_profile_facts.py`:

```python
"""standard application form fields

Spec section 2.4: work authorization, sponsorship, salary expectation, links and EEO answers come
from a store Basil curates, never from generation. Keeping them out of the drafting path is the
point: these are the answers where an invented value is a lie on an application rather than a weak
sentence.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile_facts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_facts")
```

- [ ] **Step 4: Add the model**

Append to `api/app/models.py`:

```python
class ProfileFact(Base):
    """One canned answer to a standard application form field.

    Deliberately outside the generation path. These answers are legal and compensation facts where an
    invented value is a lie on a real application, so they are curated rather than drafted.
    """

    __tablename__ = "profile_facts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(Text, unique=True)
    label: Mapped[str] = mapped_column(Text)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
```

- [ ] **Step 5: Add the endpoints**

In `api/app/routes/review.py`, add `ProfileFact` to the `app.models` import, then append:

```python
class SaveProfileFact(BaseModel):
    label: str
    value: str

    @field_validator("label", "value")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("profile facts must not be blank")
        return value.strip()


def _profile_dict(fact: ProfileFact) -> dict:
    return {
        "key": fact.key,
        "label": fact.label,
        "value": fact.value,
        "updated_at": (
            fact.updated_at.isoformat() if fact.updated_at else None
        ),
    }


@router.get("/profile-facts")
def list_profile_facts(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.scalars(
        select(ProfileFact).order_by(ProfileFact.label)
    ).all()
    return [_profile_dict(row) for row in rows]


@router.put("/profile-facts/{key}")
def save_profile_fact(
    key: str,
    body: SaveProfileFact,
    session: Session = Depends(get_session),
) -> dict:
    """Upsert by key so the caller never has to know whether the field exists yet."""
    fact = session.scalars(
        select(ProfileFact).where(ProfileFact.key == key)
    ).first()
    if fact is None:
        fact = ProfileFact(key=key, label=body.label, value=body.value)
        session.add(fact)
    else:
        fact.label = body.label
        fact.value = body.value
    session.commit()
    return _profile_dict(fact)


@router.delete("/profile-facts/{key}", status_code=204)
def delete_profile_fact(
    key: str,
    session: Session = Depends(get_session),
) -> None:
    fact = session.scalars(
        select(ProfileFact).where(ProfileFact.key == key)
    ).first()
    if fact is None:
        raise HTTPException(status_code=404, detail="profile fact not found")
    session.delete(fact)
    session.commit()
```

- [ ] **Step 6: Truncate the new table between tests**

In `api/tests/conftest.py`, add `profile_facts` to the TRUNCATE statement:

```python
                "TRUNCATE edits, memories, library_entries, drafts, resume_versions, events, "
                "profile_facts, jobs RESTART IDENTITY CASCADE"
```

- [ ] **Step 7: Migrate and test**

Run: `cd api && uv run alembic upgrade head && uv run pytest -q && uv run ruff check`
Expected: migration reaches `0009`, all tests pass.

- [ ] **Step 8: Commit**

```bash
git add api/alembic/versions/0009_profile_facts.py api/app/models.py api/app/routes/review.py api/tests
git commit -m "feat: add the profile facts store for standard form fields"
```

---

### Task 9: Profile facts over MCP and in the review UI

**Files:**
- Modify: `api/app/mcp/tools.py`, `api/tests/test_mcp.py`, `web/src/lib/types.ts`, `web/src/components/review/job-review.tsx`
- Create: `web/src/components/review/profile-facts.tsx`

**Interfaces:**
- Consumes: `ProfileFact` from Task 8.
- Produces: the `get_profile_facts` MCP tool; the `ProfileFacts` React component.

- [ ] **Step 1: Write the failing test**

Append to `api/tests/test_mcp.py`:

```python
@pytest.mark.anyio
async def test_get_profile_facts_returns_curated_answers(mcp_server, session):
    from app.models import ProfileFact

    session.add(
        ProfileFact(
            key="work_authorization",
            label="Work authorization",
            value="US citizen",
        )
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(await client.call_tool("get_profile_facts", {}))

    assert body["facts"] == [
        {
            "key": "work_authorization",
            "label": "Work authorization",
            "value": "US citizen",
        }
    ]
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd api && uv run pytest tests/test_mcp.py -k profile_facts -v`
Expected: FAIL, unknown tool.

- [ ] **Step 3: Add the tool**

In `api/app/mcp/tools.py`, add `ProfileFact` to the `app.models` import, add the payload models near the others:

```python
class ProfileFactOut(BaseModel):
    key: str
    label: str
    value: str


class ProfileFacts(BaseModel):
    facts: list[ProfileFactOut] = Field(default_factory=list)
```

and register the tool inside `register_tools`:

```python
    @server.tool()
    def get_profile_facts() -> ProfileFacts:
        """Read Basil's curated answers to standard application form fields.

        Work authorization, sponsorship, salary expectation, links and EEO answers. These are stored
        facts, never generated. Use them verbatim and never guess a value that is not listed.
        """
        with sessions() as session:
            rows = session.scalars(
                select(ProfileFact).order_by(ProfileFact.label)
            ).all()
            return ProfileFacts(
                facts=[
                    ProfileFactOut(key=row.key, label=row.label, value=row.value)
                    for row in rows
                ]
            )
```

- [ ] **Step 4: Add the UI panel**

Create `web/src/components/review/profile-facts.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ProfileFact } from "@/lib/types";

export function ProfileFacts() {
  const [facts, setFacts] = useState<ProfileFact[] | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void api<ProfileFact[]>("/profile-facts")
      .then(setFacts)
      .catch(() => setFacts([]));
  }, []);

  if (facts === null || facts.length === 0) return null;
  return (
    <section aria-label="Standard form answers" className="grid gap-3">
      <header>
        <p className="eyebrow">Never generated</p>
        <h2 className="font-heading mt-2 text-3xl">Standard form answers</h2>
      </header>
      <dl className="grid gap-2">
        {facts.map((fact) => (
          <div key={fact.key} className="border-ink/15 grid gap-1 border-l pl-4">
            <dt className="text-xs font-bold">{fact.label}</dt>
            <dd className="text-muted-ink text-sm leading-6">{fact.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
```

Add to `web/src/lib/types.ts`:

```ts
export type ProfileFact = {
  key: string;
  label: string;
  value: string;
  updated_at: string;
};
```

In `job-review.tsx`, import `ProfileFacts` and render `<ProfileFacts />` directly beneath `<MemoryPanel ... />` inside the sticky right-hand column, wrapping both in a `grid gap-10` div.

- [ ] **Step 5: Verify**

Run: `cd api && uv run pytest tests/test_mcp.py -v && uv run ruff check`
Run: `cd web && npx tsc --noEmit && npx eslint . && npm run test:e2e`
Expected: all clean.

- [ ] **Step 6: Commit**

```bash
git add api/app/mcp/tools.py api/tests/test_mcp.py web/src
git commit -m "feat: expose profile facts over MCP and in review"
```

---

### Task 10: Give the board a visible horizontal-scroll affordance

Clears the backlog item "Board columns overflow with no visible affordance". Seven 17rem columns need roughly 1900px, so at 1440px the Submitted and Replied columns sit outside the container with nothing to suggest they exist, and macOS hides overlay scrollbars until use.

**Files:**
- Modify: `web/src/components/pipeline-board.tsx`, `web/e2e/pipeline.spec.ts`, `docs/notes/backlog.md`

**Interfaces:**
- Produces: no exported names. A local `useOverflow` hook inside `pipeline-board.tsx`.

- [ ] **Step 1: Write the failing Playwright case**

Append to `web/e2e/pipeline.spec.ts`:

That file already has a `beforeEach` calling `mockApi(page)` and navigating to `/`, so the test only resizes.

```ts
test("tells the reader the board scrolls when columns overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await expect(page.getByTestId("board-scroll-hint")).toBeVisible();

  await page.setViewportSize({ width: 2400, height: 900 });
  await expect(page.getByTestId("board-scroll-hint")).toBeHidden();
});
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd web && npx playwright test pipeline.spec.ts`
Expected: FAIL, no element with that test id.

- [ ] **Step 3: Implement the affordance**

In `web/src/components/pipeline-board.tsx`, add the hook above `PipelineBoard`:

```tsx
function useOverflow() {
  const ref = useRef<HTMLDivElement>(null);
  const [overflowing, setOverflowing] = useState(false);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const measure = () =>
      setOverflowing(node.scrollWidth - node.clientWidth > 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return { ref, overflowing };
}
```

Add `useRef` to the React import. Inside `PipelineBoard`, call `const board = useOverflow();` and replace the desktop board block:

```tsx
          <div className="relative hidden md:block">
            <div
              ref={board.ref}
              className="grid gap-3 overflow-x-auto pb-5 md:grid-cols-[repeat(7,minmax(17rem,1fr))]"
            >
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
            {board.overflowing && (
              <>
                <div
                  aria-hidden="true"
                  className="from-paper pointer-events-none absolute inset-y-0 right-0 w-16 bg-gradient-to-l to-transparent"
                />
                <p
                  data-testid="board-scroll-hint"
                  className="text-muted-ink mt-1 text-right text-xs"
                >
                  Scroll sideways for Submitted and Replied
                </p>
              </>
            )}
          </div>
```

`from-paper` resolves: `globals.css` defines `--color-paper`, so the gradient fades the overflowing columns into the page background.

- [ ] **Step 4: Verify**

Run: `cd web && npx tsc --noEmit && npx eslint . && npm run test:e2e`
Expected: 14 cases pass.

- [ ] **Step 5: Remove the backlog entry**

Delete the "Board columns overflow with no visible affordance" section from `docs/notes/backlog.md`.

- [ ] **Step 6: Commit**

```bash
git add web/src/components/pipeline-board.tsx web/e2e/pipeline.spec.ts docs/notes/backlog.md
git commit -m "fix: show that the application board scrolls sideways"
```

---

### Task 11: Full-stack verification, documentation, and the daily gate

Nothing in this task is optional. The loop is only closed once a real memory demonstrably changes a real generated answer.

**Files:**
- Modify: `README.md`, `docs/notes/backlog.md`, `docs/notes/day6-startup.md` (create)

- [ ] **Step 1: Rebuild and restart the stack**

```bash
docker compose up -d --build
docker compose exec api python -c "print('api up')"
```

Confirm the worker applied migrations through `0009`:

```bash
docker compose exec postgres psql -U tailor -d tailor -c "select version_num from alembic_version"
```

- [ ] **Step 2: Prove the memory loop end to end against the real job**

Use the live job `f4e453ba-8e2c-4495-965b-3a48af982a2c` (Cortex Labs, Agent Infrastructure Engineer), which already holds one active `voice_rule` memory from Day 4.

1. Open `http://localhost:3000/jobs/f4e453ba-8e2c-4495-965b-3a48af982a2c`.
2. Re-run the draft stage from the stage rail.
3. When the run completes, confirm the answers now carry an "Written under 1 learned rule" strip naming the Day 4 memory.
4. Read the new answer against the old one and confirm it actually leads with the takeaway. If it does not, that is a real finding: record it rather than explaining it away.
5. Deactivate the memory in the ledger, re-run the draft stage again, and confirm the new version carries no applied memories.

Record the resulting draft versions, the applied memory ids, and a one-line before-and-after comparison. These numbers go into the Day 6 startup note.

- [ ] **Step 3: Prove the MCP server from a real client**

With `MCP_TOKEN` unset, add to `~/.claude.json` or run:

```bash
claude mcp add --transport http tailor http://localhost:8000/mcp
```

In a Claude session, confirm all five tools list, then exercise `get_pipeline`, `get_drafts` against the live job, and `add_memory` with a rule Basil actually wants. Confirm the new memory appears in the review ledger.

Then set `MCP_TOKEN` in `.env`, `docker compose up -d api`, and confirm an unauthenticated call now fails and that adding the header makes it work again. Leave `MCP_TOKEN` set to whatever Basil prefers for the Day 7 deploy.

- [ ] **Step 4: Run every suite**

```bash
cd api && uv run pytest -q && uv run ruff check
cd ../web && npx tsc --noEmit && npx eslint . && npm run build && npm run test:e2e
```

Record the final counts. Do not claim completion without pasting the real output.

- [ ] **Step 5: Update the documentation**

In `README.md`, document the MCP endpoint, its five tools, the `MCP_TOKEN` variable, and the `claude mcp add` command. Add a short "How the memory loop works" section stating the boundary: memories are retrieved as instructions and can never become citations.

In `docs/notes/backlog.md`, add an entry for `resume_variants` explaining that it is spec sections 2.3 and 4, was deliberately deferred from Day 5, and is forced by any day that wants to skip the tailor stage for speed.

Create `docs/notes/day6-startup.md` following the shape of `day5-startup.md`: what merged, where things stand, real verification numbers from Step 2 and Step 4, what is configured, Day 6 scope from the spec (eval harness, judge plus calibration against hand labels, retrieval eval, CI gate, Langfuse tracing, test hardening), what stays out of scope, and Basil's action items.

- [ ] **Step 6: Commit and run the daily gate**

```bash
git add README.md docs/notes
git commit -m "docs: record the Day 5 verification and Day 6 handoff"
git push no-mistakes day5-memory-retrieval-and-mcp
```

One gated push covers the whole day's diff. If the gate reports findings, fix them or surface them to Basil. Do not bypass the gate to avoid a finding.

- [ ] **Step 7: Open the pull request**

```bash
gh pr create --draft --title "Day 5: memory retrieval and MCP server" --body "..."
```

Summarise the closed loop, the MCP surface, the profile facts store, and the verification numbers from Step 2 and Step 4.

---

## Self-review against the spec

**Spec coverage.** Section 2.5, "memories are embedded, stored, and retrieved into future drafts", is Tasks 1, 3 and 4; the visible memory panel already existed and Task 5 adds the attribution it was missing. Section 2.7, the MCP server with `ingest_job`, `get_pipeline`, `get_drafts`, `add_memory`, and `get_profile_facts`, is Tasks 6, 7, 8, and 9, all five tools present and named as the spec names them. Section 2.4, standard form fields from a profile-facts store, is Tasks 8 and 9. Section 4's `memories` and `edits` tables were built on Day 4; `profile_facts` lands in Task 8; `resume_variants` is the one section 4 table this plan does not build, deferred explicitly in decision 5 and recorded in the backlog in Task 11. The section 8 requirement to log edit distance and cost per application was satisfied on Day 3 and Day 4 and is untouched here.

**Day 5 scope from the startup note.** "Retrieve active memories into the tailor and draft prompts" is Tasks 3 and 4. "Build the MCP server and its tools" is Tasks 6 and 7. "Finish flow polish left open by Day 4" is Tasks 5, 9 and 10. "Revisit resume variants only if the plan identifies them as required for the run-start flow" resolved to no, with the reasoning written down rather than left implicit.

**Constraints preserved.** The verified-only boundary is unchanged and now has two tests pinning it against memories specifically. `jobs.status` is untouched by every task here. Both new artifact columns are additive and both stages keep appending versions rather than mutating rows.

**Type consistency.** `RetrievedMemory.memory_id` is a `str` everywhere it is used, including the list stored in `applied_memory_ids` and the ids `applied_memories` parses back into UUIDs. `applied_memories` is the Python function in `app/review.py` and `applied_memories` is the JSON field name on both the resume object and each draft; `AppliedMemories` is the React component. `save_job` is the shared function and `create_job` remains the route function, which is why Step 4 of Task 6 changes the import line rather than shadowing the name.

**Checked against the real files rather than assumed.** The Task 3 and Task 4 tests call the helpers that already exist in `test_draft.py` (`_seed`, `_job`, `_state`, `_deps`, and the `answers` fixture) and `test_tailor.py` (`_seed`, `_job`, `_state`, `_deps`, `_plan`, and the `patched` fixture); no new fixture scaffolding is introduced. Both `pipeline.spec.ts` and `review.spec.ts` already have a `beforeEach` that mocks the API and navigates, so the two new Playwright cases do neither. `--color-paper` exists in `globals.css`, so `from-paper` in Task 10 is a real token. Migration `0009` imports `UUID` explicitly the way `0005` imports `Vector`.

**The one soft spot left.** Task 6's async tests need an anyio backend fixture. If `pytest.mark.anyio` does not resolve, add `anyio` to the dev dependency group rather than rewriting the tests around `asyncio.run`, which would lose the client's context-manager cleanup.

## Rough shape of the day

Tasks 1 and 2 are quick, roughly an hour together. Tasks 3, 4 and 5 are the memory loop and are the substance of the morning, roughly three hours. Tasks 6 and 7 are the MCP server, roughly two and a half hours, most of it in the tool tests. Tasks 8 and 9 are the profile-facts store, roughly an hour and a half, and are the cut line: if the day is running long, stop after Task 7, move `profile_facts` into the backlog next to `resume_variants`, and go straight to Task 10 and Task 11. Task 11 is not cuttable; a day that ends without the end-to-end verification and the Day 6 handoff note is not finished.
