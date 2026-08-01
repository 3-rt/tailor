# Day 6: Evals, Calibration, Tracing and CI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task, sequentially, in one session. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Do not use subagent-driven-development, and do not fan work out to parallel subagents.** Basil weighs token cost above wall-clock speed (2026-08-01). A fresh subagent per task re-reads context every time and multiplies token spend for a solo sprint that has almost no true parallelism. Run the tasks in order in this session. The only sanctioned exception is a genuinely independent, noisy investigation (a broad log trawl or a wide grep sweep) where the findings are small and the output would otherwise flood context; even then, prefer doing it inline first.

**Goal:** Put a number on the intelligence. Build a separate eval harness over a real case corpus, an LLM judge on grounding, voice and job-description coverage that is calibrated against Basil's hand labels rather than trusted by assertion, a labelled retrieval eval reporting recall@5 for hybrid versus vector-only, a GitHub Actions gate that fails a prompt regression, and Langfuse tracing so every agent run has receipts.

**Architecture:** Evals are a separate package (`app/evals/`) that the pipeline never imports, because the spec requires judge and eval failures to stay advisory and never block drafting. The harness loads a committed library snapshot into a dedicated `tailor_evals` database, calls the real `draft_node` per case, and scores the outputs with a judge that is a different model from the generator. Every number the harness reports is either deterministic (recall@5, unsupported-claim counts, limit violations) or judged by a model whose agreement with Basil is itself measured and published. Tracing is a thin, failure-swallowing wrapper around the Langfuse SDK, wired at three levels: the run, each node, and each model call.

**Tech Stack:** Python 3.12, pytest, Typer, SQLAlchemy 2 with sync sessions, Postgres with pgvector, Anthropic structured outputs, Langfuse 4.14.2 on OpenTelemetry, GitHub Actions, Next.js with Playwright.

## Global Constraints

Every task's requirements implicitly include this section.

- Never use the em dash. Use a plain dash. This applies to code, comments, prompts, Markdown, and commit messages.
- Keep Markdown prose paragraphs on one physical line. Line breaks only between paragraphs or for structure.
- Never invent facts about Basil. The source of truth is `~/Documents/Resumes/content/master.md`.
- **Never write a row into `api/evals/labels/judge_labels.jsonl`.** That file is Basil's hand labels and it is the only thing calibration measures against. An agent-written label would turn judge-human agreement into the judge agreeing with itself, which is worse than having no number at all. If labels are missing, report that they are missing.
- **Never invent job-description requirements for a real company.** Lift them from the variant entry in the library or from a posting Basil pasted. If neither exists for a company, drop that case instead of fabricating it.
- **Never commit Basil's real library or answer content.** `api/evals/corpus/library_snapshot.jsonl` and `api/evals/corpus/voice_samples.jsonl` are gitignored and must stay that way. They contain his resume material, his phone number, his personal email, and his real application answers, and this repository is one he intends to show interviewers. If a step seems to need that content in git, the step is wrong. Committed fixtures are synthetic and describe a fictional person.
- Do not add an agent name as a commit co-author.
- The verified-only grounding boundary holds: every generation path calls `search_library(..., verified_only=True)`. Memories are instructions, never evidence.
- Generated artifacts are immutable numbered versions. Never mutate a stored `drafts` or `resume_versions` row in place.
- **Eval scores never enter pytest.** Tests check the machinery, evals check the intelligence (spec section 6). Every test added by this plan uses a fake judge, a fake LLM client, or the `FakeEmbedder`, and asserts on structure and arithmetic, never on a model's quality score. No test may make a live Anthropic or Voyage call.
- **Tracing and evals are advisory.** A Langfuse outage, a bad key, or a raising exporter must never fail a pipeline run. A judge failure must never fail a draft.
- Commit locally as often as you like, and push the working branch to origin whenever it is useful; a branch push is free and does not consume a gate run. Gate ONCE at the end of this execution run with `git push no-mistakes <branch>`, covering the whole run's diff. Never push to main or master, never force-push, and never merge your own work; merging is Basil's.
- Python must stay Ruff clean: `cd api && uv run ruff check`.
- Web must stay clean: `cd web && npx eslint . && npx tsc --noEmit && npm run build`.
- Baseline at the start of this plan: 332 backend tests pass, 18 Playwright cases pass, migrations at `0009`, 31 verified and 88 unverified library entries.

## Decisions taken while writing this plan

These were judgement calls, not spec text. Confirm or change them before execution starts; each is cheap to reverse now and expensive later.

1. **The judge is a different model from the generator.** Generation defaults to `claude-opus-5`; `judge_model` defaults to `claude-sonnet-5`. A judge that is the same model scoring its own output is a known bias, and the whole point of Day 6 is that the number is trustworthy. Task 6 measures agreement for both candidates against the same hand labels, so this default is proven or replaced by measurement rather than left as an assertion.
2. **The eval isolates the draft stage rather than running the whole graph.** A case supplies the parsed JD and a fixed research brief, and the harness calls `draft_node` directly. Running ingest and research per case would make every eval number depend on live web search, which is non-deterministic, slow, and not what the three axes measure. Ingest parsing keeps its own unit tests. This is stated in the report so nobody reads the numbers as end-to-end numbers.
3. **Basil's real library content is never committed. It reaches CI through a GitHub secret.** `api/evals/corpus/library_snapshot.jsonl` and `voice_samples.jsonl` are gitignored, generated locally from the live database, and supplied to the eval workflow as one gzipped base64 secret. Measured while writing this plan: the 20 verified non-tailoring entries are 49,314 bytes raw and 24,672 bytes as gzip plus base64, comfortably inside GitHub's 48,000 byte secret limit, and the round trip is byte-for-byte identical. This matters more than "the repo is private": the snapshot contains Basil's phone number and personal email, and this repo is the one he intends to show interviewers. A private repo shown to a recruiter is not a private file.

    The machinery still has to be testable in CI without any of that, so a small **synthetic** corpus for a fictional person is committed at `api/tests/fixtures/library_snapshot.jsonl` and is what the unit tests load. Tests check the machinery, evals check the intelligence: the synthetic corpus proves the loader, the recall arithmetic and the gate all work, and the real corpus produces the real numbers. Any test that needs real content skips when the real corpus is absent rather than failing.

10. **The 11 per-company tailoring notes are excluded from the eval snapshot, and flagged for removal from the live citable library.** This was found while writing the plan, by running the real draft-stage query for the live Cortex Labs question against the real library. Four of the eight entries the draft prompt received were tailoring notes: Company G, Company A, Company C and Company I. Half the evidence window is spent on notes about how Basil tailored a resume for some other company, several of which he describes as speculative applications. These entries are meta-commentary about the application process, not evidence about his experience, so a draft citing one is citing his own tailoring notes as a source. Task 2 excludes them from the snapshot; Task 2 Step 6a de-verifies them in the live library, which is reversible with one CLI command and does not touch `master.md`. Editing `master.md` itself stays Basil's, per the existing backlog item.
4. **Retrieval labels key on `source_ref`, not on entry id.** Library entry UUIDs are regenerated on every re-import, so an id-keyed label file would silently decay to zero recall. `source_ref` is unique and stable.
5. **The voice axis is not gated until the voice corpus has at least 3 accepted answers.** Voice is defined by the spec as similarity to accepted past answers, and there is exactly one accepted edit in the database today. Scoring voice against a single sample would produce a number that looks like evidence and is not. The harness reports `voice_corpus_size`, scores the axis when it can, and the gate skips it below the floor.
6. **The gate tolerance is measured, not guessed.** The judge is sampled and `llm.py` cannot send sampling parameters, so repeated judge runs differ. Task 6 measures judge self-consistency by scoring the same outputs twice, and the per-axis gate tolerance is set from that measured noise. A tolerance invented before measuring would either wave regressions through or fail CI on noise.
7. **Two workflows, not one.** `ci.yml` runs on every push and pull request and needs no API keys: pytest, ruff, tsc, eslint, build, Playwright. `evals.yml` costs real money per run, so it runs on manual dispatch, nightly, and only on pull requests that touch the generation and retrieval paths. This is what makes "a prompt change that degrades scores fails CI" true without paying for a full eval on a README typo.
8. **The pipeline must not import `app.evals`.** Spec section 5 requires eval failures to be advisory. A one-way dependency enforced by a test is cheaper and more durable than remembering the rule. Task 10 adds that test.
9. **`resume_variants` stays deferred.** Nothing in Day 6 needs a run mode that skips tailoring, so the backlog entry stands untouched.

## Verified before writing this plan

Do not re-derive these. They were checked against the real SDK, the real database and the real repository on 2026-07-31.

- Langfuse is at **4.14.2**, requires Python `>=3.10`, and is built on OpenTelemetry. `uv add langfuse` resolves cleanly against the existing lock, taking the project from 88 to 98 packages; the 10 additions are all `opentelemetry-*`.
- Langfuse 4.x renamed the span API. There is **no** `start_as_current_span` and **no** `update_current_trace`. The methods are `start_as_current_observation(*, name, as_type=..., input=..., ...)` and `start_observation(...)`, where `as_type` is one of `span`, `generation`, `agent`, `tool`, `chain`, `retriever`, `evaluator`, `guardrail`, `embedding`. Trace-level attributes are set with the module-level `propagate_attributes(*, session_id=..., tags=..., metadata=...)` context manager, imported as `from langfuse import propagate_attributes`.
- **Langfuse without credentials degrades safely.** `get_client()` with no keys logs `Authentication error: Langfuse client initialized without public_key. Client will be disabled.`, then every span operation no-ops and `flush()` returns normally. Verified by running a full nested span tree with the environment variables unset; the process survived. This is what makes tracing optional rather than a new hard dependency for local dev.
- **Tracing is testable fully offline.** `Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test", span_exporter=InMemorySpanExporter())` exports real spans to memory with no network. A three-level tree (`pipeline.run` -> `node.draft` -> `llm.extract`) produced exactly 3 finished spans, with `langfuse.observation.type` equal to `generation` on the leaf and `usage_details` serialised as `{"input": 10, "output": 5, "cache_read_input_tokens": 2}`. The importable path is `from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter`.
- The vector-only ranking SQL in Task 1 runs against the live database. Querying with `master.md#projects-lattice`'s own embedding returns itself first, then `projects-agent-garden`, `backlog-notes-kirin-swe-variant`, `projects-archie`, `backlog-notes-langgraph-langchain`. Nearest-neighbour ordering is sane, so a recall@5 number from it will be meaningful rather than noise.
- **Eleven of the 31 verified entries are per-company tailoring notes, and they are crowding real evidence out of the draft prompt.** Running the real draft-stage retrieval for the live Cortex Labs question (`python -m app.cli search "Agent Infrastructure Engineer Tell us about an agentic system you have built and what made it hard" --verified-only`) returns, in order: Lattice, Agent Garden, **Company G variant**, LangGraph/LangChain, **Company A variant**, Hermes, **Company C variant**, **Company I variant**. Four of the eight slots the draft prompt gets are notes about tailoring a resume for a different company. Separately, across the 6 drafts already generated, only three entries were ever cited (`projects-lattice` 25 times, `personal-color-old-school-gym-find` 12, `hobbies-outside-of-tech-answers` 3) and no variant note among them, so this has degraded retrieval without yet corrupting a citation. Decision 10 and Task 2 Step 6a act on it.
- The live database holds **31 verified entries** (14 categorised `skills`, 8 `backlog-notes`, 6 `projects`, 2 `experience`, 1 uncategorised) and 88 unverified GitHub entries. It also holds 3 jobs, 6 drafts, 1 edit, and 2 memories. The eval corpus therefore cannot be exported from the jobs table, which has 3 rows; it has to be written.
- The library already contains real job-description material for real companies Basil applied to: `master.md#backlog-notes-company-b-product-engineer-variant`, and the equivalent variants for Company A, Company C, Company E, Company G, Company H, Company I, Company J, Company K, plus `master.md#backlog-notes-company-f-four-internship-variants` and `master.md#backlog-notes-company-d`. Each records the real "Wants:" requirements from the posting. This is where the corpus comes from.
- The live Cortex Labs job `f4e453ba-8e2c-4495-965b-3a48af982a2c` parses to role `Agent Infrastructure Engineer`, company `Cortex Labs`, location `San Francisco, hybrid`, 5 requirements, and 2 questions: one with `word_limit: 200` and one with `char_limit: 600`. These are used verbatim as the first two corpus cases.
- There is **no `past_answers` table**. Spec section 4 lists one, but Day 4 built `edits` instead and accepted answers live in `edits.after_text`. That is the voice corpus this plan uses, and Task 11 records the naming gap.
- `pytest.mark.anyio` already works; `anyio` arrives transitively and `tests/conftest.py` provides the `anyio_backend` fixture. No new dev dependency is needed for async tests.
- `docker-compose.yml` uses `pgvector/pgvector:pg16`, which is the image the CI service container must also use. `Settings.model_config` sets `env_file: "../.env"`; a missing `.env` is tolerated by pydantic-settings, so CI works on environment variables alone.
- The push hook `.githooks/pre-push` blocks any push whose remote is `origin` or whose URL contains `github.com`, and allows `--no-verify` for trivial non-code pushes. CI workflow files are code for this purpose and go through the gate.

## File structure

**Created**

- `api/app/evals/__init__.py` - package marker. The pipeline must never import from this package.
- `api/app/evals/corpus.py` - typed case models, JSONL loaders with validation, and the scratch-database loader that installs the library snapshot.
- `api/app/evals/retrieval.py` - `recall_at_k` and the hybrid-versus-vector-only retrieval eval.
- `api/app/evals/judge.py` - the three axes, their prompts, and one structured-output call per axis.
- `api/app/evals/run.py` - the generation runner: corpus in, answers plus deterministic metrics plus judged scores out.
- `api/app/evals/calibration.py` - judge-human agreement and judge self-consistency arithmetic.
- `api/app/evals/gate.py` - baseline comparison. Pure function, no I/O.
- `api/app/evals/cli.py` - `run`, `retrieval`, `calibrate`, `consistency`, `label`, `baseline`, `gate`, `export-library`, `export-voice`.
- `api/app/tracing.py` - the Langfuse wrapper. Every helper swallows its own errors.
- `api/evals/corpus/library_snapshot.jsonl` - the 20 verified non-tailoring entries, no embeddings. **Gitignored.** Real content, regenerated locally, delivered to CI as a secret.
- `api/evals/corpus/voice_samples.jsonl` - accepted answers, exported from `edits`. **Gitignored**, same reason.
- `api/tests/fixtures/library_snapshot.jsonl` - committed synthetic corpus for a fictional person, carrying the real `source_ref` anchors so label validation still runs in CI.
- `api/evals/corpus/jd_cases.jsonl` - the job-description case corpus. Committed; company requirements, not Basil's material.
- `api/evals/corpus/retrieval_cases.jsonl` - labelled query-to-`source_ref` cases. Committed.
- `api/evals/labels/judge_labels.jsonl` - Basil's hand labels. Agents never write to this file.
- `api/evals/labels/README.md` - how to label, and the rule that only Basil writes here.
- `api/evals/baselines/current.json` - the committed baseline the gate compares against.
- `api/tests/test_evals_corpus.py`, `api/tests/test_evals_retrieval.py`, `api/tests/test_evals_judge.py`, `api/tests/test_evals_run.py`, `api/tests/test_evals_calibration.py`, `api/tests/test_evals_gate.py`, `api/tests/test_tracing.py`, `api/tests/test_boundaries.py`
- `.github/workflows/ci.yml`, `.github/workflows/evals.yml`
- `docs/notes/day7-startup.md`

**Modified**

- `api/app/library/search.py` - the `mode` parameter and the two new query paths.
- `api/app/config.py` - Langfuse settings, `judge_model`, `evals_database_url`.
- `api/app/pipeline/graph.py` - run and node spans.
- `api/app/pipeline/llm.py` - generation spans on `extract` and `research`.
- `api/app/worker.py` - configure tracing at startup, flush after each item.
- `api/app/cli.py` - nothing; the eval CLI is its own Typer app so library management stays uncluttered.
- `api/pyproject.toml`, `api/uv.lock` - the `langfuse` dependency.
- `api/tests/test_search.py` - mode coverage.
- `docker-compose.yml`, `.env.example`, `.gitignore`, `README.md`, `docs/notes/backlog.md`

---

### Task 1: Retrieval modes in the library search

The retrieval eval compares hybrid against vector-only, so vector-only has to exist as a real code path rather than as a number computed some other way. Hybrid behaviour must not change: every existing caller keeps calling the same function with the same default.

**Files:**
- Modify: `api/app/library/search.py`
- Test: `api/tests/test_search.py`

**Interfaces:**
- Consumes: the existing `library_entries` table and `app.library.embedder.Embedder`.
- Produces: `SearchMode = Literal["hybrid", "vector", "fts"]` and `search_library(session, embedder, query, *, k=8, verified_only, category=None, mode="hybrid") -> list[SearchResult]`. `SearchResult` is unchanged.

- [ ] **Step 1: Write the failing test**

Append to `api/tests/test_search.py`:

```python
def test_hybrid_is_the_default_mode(session):
    _seed(session)
    default = search_library(session, FakeEmbedder(), "langgraph agent", verified_only=False)
    explicit = search_library(
        session, FakeEmbedder(), "langgraph agent", verified_only=False, mode="hybrid"
    )
    assert [r.entry_id for r in default] == [r.entry_id for r in explicit]


def test_vector_mode_ignores_lexical_matches(session):
    """A row that only the full-text index can find must not appear in vector-only results.

    This is what makes the recall@5 comparison meaningful: if vector mode quietly kept the fts CTE,
    the two numbers would differ only by noise and the eval would be measuring nothing.
    """
    _seed(session)
    hybrid = search_library(
        session, FakeEmbedder(), "langgraph agent", verified_only=False, mode="hybrid"
    )
    vector = search_library(
        session, FakeEmbedder(), "langgraph agent", verified_only=False, mode="vector"
    )
    assert {r.entry_id for r in vector} <= {r.entry_id for r in hybrid}
    assert all(r.score > 0 for r in vector)


def test_fts_mode_returns_only_lexical_matches(session):
    _seed(session)
    results = search_library(
        session, FakeEmbedder(), "langgraph", verified_only=False, mode="fts"
    )
    assert results
    assert all("langgraph" in r.content.lower() or "langgraph" in r.title.lower() for r in results)


def test_verified_only_still_holds_in_every_mode(session):
    _seed(session)
    for mode in ("hybrid", "vector", "fts"):
        results = search_library(
            session, FakeEmbedder(), "langgraph agent", verified_only=True, mode=mode
        )
        assert all(r.verified for r in results), mode


def test_unknown_mode_is_rejected(session):
    _seed(session)
    with pytest.raises(ValueError, match="unknown search mode"):
        search_library(
            session, FakeEmbedder(), "anything", verified_only=False, mode="semantic"
        )
```

Read the top of `api/tests/test_search.py` first and reuse its existing `_seed` helper and imports rather than writing new ones. If `pytest` is not already imported there, add the import.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_search.py -q`
Expected: FAIL with `TypeError: search_library() got an unexpected keyword argument 'mode'`.

- [ ] **Step 3: Implement the modes**

In `api/app/library/search.py`, keep the existing `SQL` constant exactly as it is and add the two new ones below it, then rewrite `search_library`:

```python
from typing import Literal

SearchMode = Literal["hybrid", "vector", "fts"]

# Vector-only and fts-only exist so the retrieval eval can report what hybrid ranking actually buys.
# Both keep the 1/(k + rank) shape of the hybrid score so the three modes stay comparable, and both
# repeat the verified and category filters inside the CTE for the reason the hybrid query does.
VECTOR_SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
    FROM library_entries
    WHERE (NOT CAST(:verified_only AS boolean) OR verified)
      AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :cand
)
SELECT e.id, e.source_ref, e.title, e.content, e.source, e.verified,
       e.category, e.details,
       1.0 / (:rrf + vec.r) AS score
FROM library_entries e
JOIN vec ON vec.id = e.id
ORDER BY score DESC
LIMIT :k
"""

FTS_SQL = """
WITH fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, plainto_tsquery('english', :q)) DESC) AS r
    FROM library_entries
    WHERE tsv @@ plainto_tsquery('english', :q)
      AND (NOT CAST(:verified_only AS boolean) OR verified)
      AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
    ORDER BY r
    LIMIT :cand
)
SELECT e.id, e.source_ref, e.title, e.content, e.source, e.verified,
       e.category, e.details,
       1.0 / (:rrf + fts.r) AS score
FROM library_entries e
JOIN fts ON fts.id = e.id
ORDER BY score DESC
LIMIT :k
"""

MODE_SQL = {"hybrid": SQL, "vector": VECTOR_SQL, "fts": FTS_SQL}
```

Replace the body of `search_library` with:

```python
def search_library(
    session: Session,
    embedder: Embedder,
    query: str,
    *,
    k: int = 8,
    verified_only: bool,
    category: str | None = None,
    mode: SearchMode = "hybrid",
) -> list[SearchResult]:
    """Hybrid RRF search over the library.

    `verified_only` is deliberately required. Drafts may only cite entries Basil has approved, and a
    default here would eventually let an unapproved GitHub entry become a citation in a real
    application without anyone choosing that.

    `mode` exists for the retrieval eval and defaults to the production path. Only the eval passes
    anything else: a generation path that silently dropped to vector-only would change what gets
    cited without anyone measuring it.
    """
    statement = MODE_SQL.get(mode)
    if statement is None:
        raise ValueError(f"unknown search mode: {mode!r}")
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(statement),
        {
            "qvec": str(qvec),
            "q": query,
            "cand": CANDIDATES,
            "rrf": RRF_K,
            "k": k,
            "verified_only": verified_only,
            "category": category,
        },
    ).all()
    return [
        SearchResult(
            entry_id=str(row.id),
            source_ref=row.source_ref,
            title=row.title,
            content=row.content,
            source=row.source,
            verified=row.verified,
            score=float(row.score),
            category=row.category,
            details=row.details or {},
        )
        for row in rows
    ]
```

Postgres tolerates the unused `:q` bind in `VECTOR_SQL` and the unused `:qvec` bind in `FTS_SQL` only if they are absent from the statement text, which they are. Passing the full parameter dict for every mode keeps one call site instead of three.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_search.py -q && uv run ruff check`
Expected: PASS, all checks passed.

- [ ] **Step 5: Confirm nothing else changed**

Run: `cd api && uv run pytest -q`
Expected: 337 passed. Every pre-existing caller uses the default, so the count grows by exactly the five new cases.

- [ ] **Step 6: Commit**

```bash
git add api/app/library/search.py api/tests/test_search.py
git commit -m "feat: add vector-only and lexical retrieval modes for the eval"
```

---

### Task 2: The eval corpus, its schema, and its loaders

The corpus is the part of Day 6 that cannot be generated. Everything downstream is arithmetic over it, so it is built first and validated hard: a typo in a `source_ref` label must fail at load time, not silently score zero.

**Files:**
- Create: `api/app/evals/__init__.py`, `api/app/evals/corpus.py`
- Create: `api/evals/corpus/library_snapshot.jsonl`, `api/evals/corpus/jd_cases.jsonl`, `api/evals/corpus/retrieval_cases.jsonl`, `api/evals/corpus/voice_samples.jsonl`
- Modify: `api/app/config.py`, `.env.example`, `.gitignore`
- Test: `api/tests/test_evals_corpus.py`

**Interfaces:**
- Consumes: `app.models.LibraryEntry`, `app.library.embedder.Embedder`, `app.pipeline.state.ParsedJD`, `ResearchBrief`, `Question`.
- Produces: `EvalCase` (Pydantic: `case_id: str`, `company: str`, `role: str`, `requirements: list[str]`, `brief: str`, `question: str`, `word_limit: int | None`, `char_limit: int | None`), `RetrievalCase` (`case_id: str`, `query: str`, `relevant_refs: list[str]`), `VoiceSample` (`question: str`, `answer: str`), `SnapshotEntry` (`source_ref`, `title`, `content`, `source`, `category`, `details`, `verified`), and the functions `corpus_dir() -> Path`, `load_cases(path=None) -> list[EvalCase]`, `load_retrieval_cases(path=None, known_refs=None) -> list[RetrievalCase]`, `load_voice_samples(path=None) -> list[VoiceSample]`, `load_snapshot(path=None) -> list[SnapshotEntry]`, `install_snapshot(session, embedder, entries) -> int`, `case_to_parsed(case) -> ParsedJD`, `case_to_brief(case) -> ResearchBrief`.

- [ ] **Step 1: Add the settings**

In `api/app/config.py`, add these fields to `Settings` immediately after `test_database_url`:

```python
    # Evals load a committed library snapshot, so they get their own database rather than mutating
    # the development library or racing the test database.
    evals_database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor_evals"
```

and after `anthropic_model`:

```python
    # Deliberately a different model from anthropic_model. A judge that is the same model is scoring
    # its own output; the calibration report is what proves or replaces this choice.
    judge_model: str = "claude-sonnet-5"
```

- [ ] **Step 2: Keep the real corpus and the reports out of git**

Append to `.gitignore`:

```
api/evals/reports/
# Basil's real resume material and his real application answers. Regenerated locally with
# `python -m app.evals.cli export-library` / `export-voice`, and handed to CI as a secret.
# Committed fixtures live in api/tests/fixtures/ and describe a fictional person.
api/evals/corpus/library_snapshot.jsonl
api/evals/corpus/voice_samples.jsonl
```

`jd_cases.jsonl`, `retrieval_cases.jsonl`, the labels and the baselines stay committed. They hold company requirements, query-to-entry labels, scores and aggregate numbers, none of which is Basil's personal content, and the eval is not reviewable without them. Report JSON is a build product.

Verify the ignore actually takes effect before writing any real data:

```bash
cd /Users/basilliu/Projects/tailor
mkdir -p api/evals/corpus
touch api/evals/corpus/library_snapshot.jsonl api/evals/corpus/voice_samples.jsonl
git status --porcelain api/evals/corpus/
```

Expected: no output. If either file shows as untracked, the ignore pattern is wrong; fix it now, because the next step writes his phone number into one of them.

- [ ] **Step 3: Write the failing test**

Create `api/tests/test_evals_corpus.py`:

```python
import json
import pathlib

import pytest
from sqlalchemy import select

from app.evals.corpus import (
    EvalCase,
    corpus_dir,
    case_to_brief,
    case_to_parsed,
    install_snapshot,
    load_cases,
    load_retrieval_cases,
    load_snapshot,
    load_voice_samples,
)
from app.library.embedder import FakeEmbedder
from app.models import LibraryEntry


FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"
REAL = corpus_dir() / "library_snapshot.jsonl"
needs_real = pytest.mark.skipif(
    not REAL.exists(),
    reason="the real library snapshot is gitignored; generate it with `export-library`",
)


def test_the_synthetic_fixture_loads_and_is_all_verified():
    """The committed fixture is what CI exercises. It describes a fictional person on purpose."""
    entries = load_snapshot(path=FIXTURE)
    assert len(entries) >= 8
    assert all(e.verified for e in entries), "the snapshot is the citable corpus"
    assert len({e.source_ref for e in entries}) == len(entries)


def test_no_real_library_content_is_committed():
    """The one test that would have caught this being got wrong. The real snapshot holds Basil's
    phone number and personal email, and this repo is one he shows interviewers."""
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files", "api/evals/corpus/"],
        capture_output=True,
        text=True,
        cwd=pathlib.Path(__file__).parents[2],
    ).stdout.split()
    assert not [f for f in tracked if f.endswith(("library_snapshot.jsonl", "voice_samples.jsonl"))]


@needs_real
def test_the_real_snapshot_excludes_per_company_tailoring_notes():
    """Those entries are notes about how a past resume was tailored, not evidence about Basil's
    experience. They were taking four of the eight slots in the real draft prompt."""
    refs = {e.source_ref for e in load_snapshot()}
    assert not [ref for ref in refs if "variant" in ref]
    assert "master.md#backlog-notes-company-d" not in refs


def test_installing_the_snapshot_embeds_every_entry(session):
    installed = install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    rows = session.scalars(select(LibraryEntry)).all()
    assert installed == len(rows)
    assert all(row.embedding is not None for row in rows)
    assert all(row.verified for row in rows)


def test_installing_the_snapshot_twice_does_not_duplicate(session):
    entries = load_snapshot(path=FIXTURE)
    install_snapshot(session, FakeEmbedder(), entries)
    install_snapshot(session, FakeEmbedder(), entries)
    rows = session.scalars(select(LibraryEntry)).all()
    assert len(rows) == len(entries)


def test_the_committed_case_corpus_loads():
    cases = load_cases()
    assert len(cases) >= 20, f"only {len(cases)} cases; the spec asks for roughly 30"
    assert len({c.case_id for c in cases}) == len(cases)
    assert all(c.question.strip() for c in cases)


def test_retrieval_labels_must_name_entries_that_exist():
    """Runs against the synthetic fixture, which deliberately carries the same source_ref values as
    the real library. Anchors like `master.md#projects-lattice` are section names, not content, so
    keeping them lets CI catch a mistyped label without committing a word of Basil's material."""
    refs = {e.source_ref for e in load_snapshot(path=FIXTURE)}
    cases = load_retrieval_cases(known_refs=refs)
    assert len(cases) >= 10
    assert all(case.relevant_refs for case in cases)


def test_a_retrieval_label_naming_an_unknown_entry_fails_loudly(tmp_path):
    """A typo in a label would otherwise show up as a permanent recall miss and be read as a
    retrieval bug rather than as a broken label."""
    path = tmp_path / "retrieval_cases.jsonl"
    path.write_text(
        json.dumps(
            {"case_id": "typo", "query": "anything", "relevant_refs": ["master.md#no-such-entry"]}
        )
        + "\n"
    )
    with pytest.raises(ValueError, match="master.md#no-such-entry"):
        load_retrieval_cases(path=path, known_refs={"master.md#skills"})


def test_a_case_becomes_a_parsed_jd_and_a_brief():
    case = EvalCase(
        case_id="x",
        company="Cortex Labs",
        role="Agent Infrastructure Engineer",
        requirements=["Strong Python and TypeScript"],
        brief="Cortex Labs builds agent infrastructure.",
        question="Tell us about an agentic system you have built.",
        word_limit=200,
    )
    parsed = case_to_parsed(case)
    assert parsed.company == "Cortex Labs"
    assert len(parsed.questions) == 1
    assert parsed.questions[0].word_limit == 200
    assert case_to_brief(case).summary.startswith("Cortex Labs builds")


def test_voice_samples_load():
    samples = load_voice_samples()
    assert isinstance(samples, list)
    assert all(s.answer.strip() for s in samples)


def test_corpus_dir_points_at_the_committed_data():
    assert corpus_dir().name == "corpus"
    assert (corpus_dir() / "jd_cases.jsonl").exists()


def test_a_missing_snapshot_raises_instead_of_evaluating_an_empty_library(tmp_path):
    """Silently returning [] would report recall@5 of 0.0 and every claim unsupported, as if
    measured, on any fresh clone or any CI run without the corpus secret."""
    with pytest.raises(FileNotFoundError, match="TAILOR_EVAL_CORPUS"):
        load_snapshot(path=tmp_path / "absent.jsonl")
```

- [ ] **Step 4: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_corpus.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals'`.

- [ ] **Step 5: Write the corpus module**

Create `api/app/evals/__init__.py` with this content and nothing else:

```python
"""Eval harness. Tests check the machinery, evals check the intelligence (spec section 6).

Nothing under app/pipeline may import from this package. Spec section 5 requires judge and eval
failures to stay advisory, and a one-way dependency is what makes that structural rather than
remembered. tests/test_boundaries.py enforces it.
"""
```

Create `api/app/evals/corpus.py`:

```python
import json
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.library.embedder import Embedder
from app.models import LibraryEntry
from app.pipeline.state import ParsedJD, Question, ResearchBrief


class SnapshotEntry(BaseModel):
    """One verified library entry, without its embedding.

    Embeddings are recomputed on install rather than committed: they are large, they are opaque in a
    diff, and they would pin the corpus to whichever embedding model was current the day it was
    exported.
    """

    source_ref: str
    title: str
    content: str
    source: str
    category: str | None = None
    details: dict = Field(default_factory=dict)
    verified: bool = True


class EvalCase(BaseModel):
    """One application question in the context of one real posting.

    Deliberately the parsed JD rather than raw posting prose: the harness evaluates the draft stage,
    and feeding raw text would make every score depend on ingest parsing and live web research too.
    """

    case_id: str
    company: str
    role: str
    requirements: list[str] = Field(default_factory=list)
    brief: str
    question: str
    word_limit: int | None = None
    char_limit: int | None = None


class RetrievalCase(BaseModel):
    """A query and the entries that should come back for it.

    Keyed on source_ref because entry ids are regenerated on every re-import, which would silently
    decay an id-keyed label file to zero recall.
    """

    case_id: str
    query: str
    relevant_refs: list[str]


class VoiceSample(BaseModel):
    question: str
    answer: str


def corpus_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "corpus"


def labels_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "labels"


def baselines_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "baselines"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name} line {number} is not valid JSON: {exc}") from exc
    return rows


def _require_unique(items: list, field: str, name: str) -> None:
    seen = set()
    for item in items:
        value = getattr(item, field)
        if value in seen:
            raise ValueError(f"{name} has a duplicate {field}: {value}")
        seen.add(value)


def load_snapshot(path: Path | None = None) -> list[SnapshotEntry]:
    """Load the library corpus. Raises when it is missing rather than returning an empty list.

    The real snapshot is gitignored, so on a fresh clone or a CI run without the secret this file
    simply is not there. `_read_jsonl` treats a missing file as empty, which would quietly evaluate
    every case against a library containing nothing: recall@5 of 0.0 and every claim unsupported,
    reported as if measured. Failing here names the real cause.
    """
    path = path or corpus_dir() / "library_snapshot.jsonl"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing. It is gitignored on purpose because it holds Basil's real library. "
            "Locally: `python -m app.evals.cli export-library`. "
            "In CI: set the TAILOR_EVAL_CORPUS secret and run `unpack-secret` first."
        )
    entries = [SnapshotEntry.model_validate(row) for row in _read_jsonl(path)]
    _require_unique(entries, "source_ref", "library_snapshot.jsonl")
    return entries


def load_cases(path: Path | None = None) -> list[EvalCase]:
    cases = [EvalCase.model_validate(row) for row in _read_jsonl(path or corpus_dir() / "jd_cases.jsonl")]
    _require_unique(cases, "case_id", "jd_cases.jsonl")
    return cases


def load_retrieval_cases(
    path: Path | None = None,
    known_refs: set[str] | None = None,
) -> list[RetrievalCase]:
    """Load the labelled retrieval cases, rejecting labels that name entries that do not exist.

    A mistyped source_ref is indistinguishable from a genuine retrieval miss once the number is
    computed, so it is caught here where the cause is still obvious.
    """
    cases = [RetrievalCase.model_validate(row) for row in _read_jsonl(path or corpus_dir() / "retrieval_cases.jsonl")]
    _require_unique(cases, "case_id", "retrieval_cases.jsonl")
    for case in cases:
        if not case.relevant_refs:
            raise ValueError(f"retrieval case {case.case_id} labels no relevant entries")
        if known_refs is None:
            continue
        for ref in case.relevant_refs:
            if ref not in known_refs:
                raise ValueError(f"retrieval case {case.case_id} names an unknown entry: {ref}")
    return cases


def load_voice_samples(path: Path | None = None) -> list[VoiceSample]:
    return [VoiceSample.model_validate(row) for row in _read_jsonl(path or corpus_dir() / "voice_samples.jsonl")]


def install_snapshot(session: Session, embedder: Embedder, entries: list[SnapshotEntry]) -> int:
    """Replace the library in this session's database with the committed snapshot.

    Deletes first so a re-run cannot leave a stale entry behind and quietly change a recall number.
    Only ever called against the evals database or a test database; the caller owns that choice.
    """
    existing = session.scalars(select(LibraryEntry)).all()
    for row in existing:
        session.delete(row)
    session.flush()

    vectors = embedder.embed([f"{e.title}\n{e.content}" for e in entries]) if entries else []
    for entry, vector in zip(entries, vectors, strict=True):
        session.add(
            LibraryEntry(
                source=entry.source,
                source_ref=entry.source_ref,
                title=entry.title,
                content=entry.content,
                category=entry.category,
                details=entry.details,
                verified=entry.verified,
                embedding=vector,
            )
        )
    session.flush()
    return len(entries)


def case_to_parsed(case: EvalCase) -> ParsedJD:
    return ParsedJD(
        company=case.company,
        role=case.role,
        requirements=list(case.requirements),
        questions=[
            Question(text=case.question, word_limit=case.word_limit, char_limit=case.char_limit)
        ],
    )


def case_to_brief(case: EvalCase) -> ResearchBrief:
    """A fixed brief per case.

    Research is a bounded web-search loop whose output changes daily. Pinning the brief is what makes
    two eval runs a week apart comparable, and the three axes measure drafting, not search.
    """
    return ResearchBrief(summary=case.brief)
```

- [ ] **Step 5a: Write the synthetic test fixture**

This is what CI loads. It carries the real `source_ref` values so a mistyped retrieval label is still caught, and entirely invented content so no resume material is committed. Create `api/tests/fixtures/library_snapshot.jsonl`:

```jsonl
{"source_ref": "master.md#projects-lattice", "title": "Lattice", "content": "Fictional fixture content. A multi-agent orchestration system with a bandit-based router and DAG workflows.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#projects-agent-garden", "title": "Agent Garden", "content": "Fictional fixture content. A sandbox for running many small agents side by side.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#projects-solpredict", "title": "SolPredict", "content": "Fictional fixture content. A machine learning model predicting solubility for small molecules.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#projects-hermes", "title": "Hermes", "content": "Fictional fixture content. Browser automation that reverse engineers an undocumented integration.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#projects-biotron", "title": "BioTron", "content": "Fictional fixture content. A lab automation project for biology workflows.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#projects-archie", "title": "Archie", "content": "Fictional fixture content. An architecture assistant built at a hackathon.", "source": "master_md", "category": "projects", "details": {}, "verified": true}
{"source_ref": "master.md#experience-software-engineer-intern", "title": "Software Engineer Intern", "content": "Fictional fixture content. Backend work on internal services during a summer internship.", "source": "master_md", "category": "experience", "details": {}, "verified": true}
{"source_ref": "master.md#experience-database-activity-monitoring-governance-analyst", "title": "Database Activity Monitoring Governance Analyst", "content": "Fictional fixture content. Database activity monitoring and security governance work.", "source": "master_md", "category": "experience", "details": {}, "verified": true}
{"source_ref": "master.md#skills", "title": "Skills", "content": "Fictional fixture content. Python, TypeScript, Postgres, Docker, and assorted frameworks.", "source": "master_md", "category": "skills", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-langgraph-langchain", "title": "LangGraph / LangChain", "content": "Fictional fixture content. Notes on building agentic workflows with LangGraph.", "source": "master_md", "category": "skills", "details": {}, "verified": true}
{"source_ref": "master.md#education-university-of-illinois-urbana-champaign", "title": "University of Illinois Urbana-Champaign", "content": "Fictional fixture content. Undergraduate degree and relevant coursework.", "source": "master_md", "category": "skills", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-divhacks-2026", "title": "DivHacks 2026", "content": "Fictional fixture content. A hackathon project and what it won.", "source": "master_md", "category": "backlog-notes", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-summerhacks-2026", "title": "SummerHacks 2026", "content": "Fictional fixture content. A second hackathon project.", "source": "master_md", "category": "backlog-notes", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-hobbies-outside-of-tech-answers", "title": "Hobbies / outside of tech answers", "content": "Fictional fixture content. Interests away from a keyboard.", "source": "master_md", "category": "backlog-notes", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-personal-color-old-school-gym-find", "title": "Personal color: old-school gym find", "content": "Fictional fixture content. A story about finding a gym.", "source": "master_md", "category": "backlog-notes", "details": {}, "verified": true}
{"source_ref": "master.md#backlog-notes-personal-color-coffee-shop-hopping-coffee-chats", "title": "Personal color: coffee shop hopping and coffee chats", "content": "Fictional fixture content. A story about networking over coffee.", "source": "master_md", "category": "backlog-notes", "details": {}, "verified": true}
```

Every `content` value starts with "Fictional fixture content." so nobody can mistake this file for the real library, and every `source_ref` matches one used by the retrieval labels in Step 7.

- [ ] **Step 6: Export the real library snapshot to the gitignored path**

This writes Basil's real content, including his phone number and personal email, to a file `.gitignore` covers. Confirm Step 2's check passed before running it. The `not in` list is the 11 per-company tailoring notes from decision 10; they are meta-commentary about how Basil tailored a past resume, not evidence about his experience, and they were consuming half the draft prompt's evidence window.

```bash
cd /Users/basilliu/Projects/tailor
docker compose exec -T postgres psql -U tailor -d tailor -At -c "
select json_build_object(
  'source_ref', source_ref, 'title', title, 'content', content,
  'source', source, 'category', category, 'details', details, 'verified', verified
)::text
from library_entries
where verified
  and source_ref not like '%variant%'
  and source_ref <> 'master.md#backlog-notes-company-d'
order by source_ref;
" > api/evals/corpus/library_snapshot.jsonl
```

`%variant%` catches ten of them; Company D is the eleventh and is named separately because its `source_ref` does not carry the word. Create the directory first if psql complains. Then confirm:

```bash
wc -l api/evals/corpus/library_snapshot.jsonl        # expect 20, about 49 KB
git status --porcelain api/evals/corpus/             # expect NO output
git check-ignore -v api/evals/corpus/library_snapshot.jsonl   # expect the .gitignore rule
```

The middle command is the one that matters. If the file shows up as untracked, stop and fix `.gitignore` before doing anything else.

If any line is not valid JSON, fix the export rather than hand-editing the file. Task 7 adds an `export-library` CLI command that replaces this one-off, but the file is needed now to write the retrieval labels against.

- [ ] **Step 6a: De-verify the tailoring notes in the live library**

The snapshot fix only cleans the eval. The same 11 entries are still citable in real applications, which is the actual bug. De-verify them:

```bash
cd /Users/basilliu/Projects/tailor
docker compose exec -T postgres psql -U tailor -d tailor -c "
update library_entries set verified = false
where verified
  and (source_ref like '%variant%' or source_ref = 'master.md#backlog-notes-company-d');
"
```

Expect `UPDATE 11`. Then confirm the draft stage now retrieves real material:

```bash
docker compose exec -T api python -m app.cli search \
  "Agent Infrastructure Engineer Tell us about an agentic system you have built and what made it hard" \
  --verified-only
```

Before this change the top eight were Lattice, Agent Garden, **Company G variant**, LangGraph/LangChain, **Company A variant**, Hermes, **Company C variant**, **Company I variant**. Afterwards no variant should appear. Record the new top eight; it goes in the handoff note as a before-and-after.

This is fully reversible with `python -m app.cli verify --id <id>` and it does not touch `master.md`, which stays Basil's to edit. If the new top eight looks worse rather than better, that is a real finding: report it and revert rather than proceeding.

- [ ] **Step 7: Write the retrieval cases**

Create `api/evals/corpus/retrieval_cases.jsonl`. These labels are Basil's judgement about which library entries should answer a query, so write them from the snapshot you just exported: open it, read the titles and content, and label what genuinely belongs. Start from these, which are checked against the real 31 verified `source_ref` values:

```jsonl
{"case_id": "r01-langgraph", "query": "experience building agentic workflows with LangGraph", "relevant_refs": ["master.md#backlog-notes-langgraph-langchain", "master.md#projects-lattice", "master.md#projects-agent-garden"]}
{"case_id": "r02-rag", "query": "retrieval augmented generation, vector search and hybrid ranking", "relevant_refs": ["master.md#projects-lattice", "master.md#skills"]}
{"case_id": "r03-ml-chemistry", "query": "machine learning applied to chemistry or materials science", "relevant_refs": ["master.md#projects-solpredict"]}
{"case_id": "r04-security", "query": "database activity monitoring and security governance work", "relevant_refs": ["master.md#experience-database-activity-monitoring-governance-analyst"]}
{"case_id": "r05-internship", "query": "software engineering internship experience", "relevant_refs": ["master.md#experience-software-engineer-intern"]}
{"case_id": "r06-browser-automation", "query": "browser automation and reverse engineering an undocumented integration", "relevant_refs": ["master.md#projects-hermes"]}
{"case_id": "r07-hackathon", "query": "hackathon wins and what was built at them", "relevant_refs": ["master.md#backlog-notes-divhacks-2026", "master.md#backlog-notes-summerhacks-2026"]}
{"case_id": "r08-outside-work", "query": "what do you do outside of work, hobbies and interests", "relevant_refs": ["master.md#backlog-notes-hobbies-outside-of-tech-answers", "master.md#backlog-notes-personal-color-old-school-gym-find", "master.md#backlog-notes-personal-color-coffee-shop-hopping-coffee-chats"]}
{"case_id": "r09-education", "query": "university, degree and coursework", "relevant_refs": ["master.md#education-university-of-illinois-urbana-champaign"]}
{"case_id": "r10-languages", "query": "programming languages and frameworks used", "relevant_refs": ["master.md#skills"]}
{"case_id": "r11-networking", "query": "reaching out to people, coffee chats and building a network", "relevant_refs": ["master.md#backlog-notes-personal-color-coffee-shop-hopping-coffee-chats"]}
{"case_id": "r12-biotech", "query": "biology or lab automation project", "relevant_refs": ["master.md#projects-biotron"]}
```

Then verify every ref resolves before going further:

```bash
cd api && uv run python -c "
from app.evals.corpus import load_snapshot, load_retrieval_cases
refs = {e.source_ref for e in load_snapshot()}
cases = load_retrieval_cases(known_refs=refs)
print(f'{len(cases)} retrieval cases, all refs resolve')
"
```

If a ref does not resolve, the entry it names may be one of the ones categorised oddly in the live data; find the real `source_ref` in the snapshot and correct the label. Do not delete the check.

- [ ] **Step 8: Write the job-description cases**

Create `api/evals/corpus/jd_cases.jsonl`. The first two are the live Cortex Labs posting, verbatim from `jobs.state->'parsed'`:

```jsonl
{"case_id": "c01-cortex-agentic", "company": "Cortex Labs", "role": "Agent Infrastructure Engineer", "requirements": ["Strong Python and TypeScript", "Experience building agentic workflows with a framework such as LangGraph", "Retrieval systems: vector search, hybrid ranking, evaluation of retrieval quality", "FastAPI, Postgres, Redis, Docker", "Comfort owning a system end to end, from schema to dashboard"], "brief": "Cortex Labs builds agent infrastructure for engineering teams, based in San Francisco and hybrid. The role owns agent systems end to end, from schema through dashboard.", "question": "Tell us about an agentic system you have built and what made it hard.", "word_limit": 200, "char_limit": null}
{"case_id": "c02-cortex-learning", "company": "Cortex Labs", "role": "Agent Infrastructure Engineer", "requirements": ["Strong Python and TypeScript", "Experience building agentic workflows with a framework such as LangGraph", "Retrieval systems: vector search, hybrid ranking, evaluation of retrieval quality", "FastAPI, Postgres, Redis, Docker", "Comfort owning a system end to end, from schema to dashboard"], "brief": "Cortex Labs builds agent infrastructure for engineering teams, based in San Francisco and hybrid. The role owns agent systems end to end, from schema through dashboard.", "question": "What is something you have learned recently outside of work?", "word_limit": null, "char_limit": 600}
```

Build the rest from the real postings already recorded in the library. Read each variant entry and lift its stated requirements:

```bash
cd /Users/basilliu/Projects/tailor
docker compose exec -T postgres psql -U tailor -d tailor -At -c "
select source_ref || E'\n' || content || E'\n---' from library_entries
where source_ref like '%variant%' or source_ref in
  ('master.md#backlog-notes-company-d','master.md#backlog-notes-company-f-four-internship-variants');
"
```

That covers Company A, Company B, Company C, Company E, Company G, Company H, Company I, Company J, Company K, Company F and Company D: eleven real companies with real recorded requirements, plus Cortex Labs. Write two to three cases per company by pairing the company with questions from this bank, which are the question types Basil actually faces:

1. "Why do you want to work at {company}?" (word_limit 150)
2. "Tell us about a technical project you are proud of and your specific contribution." (word_limit 250)
3. "Describe a time you had to learn an unfamiliar system quickly." (char_limit 1200)
4. "What is the hardest bug you have debugged and how did you find it?" (word_limit 200)
5. "Why are you a fit for this specific role?" (char_limit 900)
6. "Tell us about a time you shipped something end to end." (word_limit 200)
7. "What is something you have learned recently outside of work?" (char_limit 600)
8. "Write a short cover letter for this role." (word_limit 300)

Reading these entries for job-description requirements is legitimate even though Step 6a just made them uncitable: they record what a real posting asked for, which is JD data, not a claim about Basil. The two uses are separate and the exclusion above is only about what a draft may cite as evidence.

Weight the corpus toward the roles Basil is actually targeting: AI startups and forward-deployed-engineer-shaped work. Basil has said some of these applications were speculative rather than representative. Cortex Labs, Company B, Company C and Company K are the closest archetypes and should carry three cases each; the rest carry one or two. If Basil names a company as not representative, drop its cases; that is a one-line deletion from the JSONL and needs no code change.

Rules while writing them, from the Global Constraints: `requirements` must be lifted from the variant entry, never invented, and `brief` is a two to three sentence factual summary drawn from the same entry. If a variant entry does not record enough to write a case honestly, skip that company and note it in the commit message. Aim for 30 cases and accept fewer rather than fabricating; the harness reports `case_count` so the number is never overstated.

Verify:

```bash
cd api && uv run python -c "
from app.evals.corpus import load_cases
cases = load_cases()
print(len(cases), 'cases across', len({c.company for c in cases}), 'companies')
"
```

- [ ] **Step 9: Seed the voice samples**

Create `api/evals/corpus/voice_samples.jsonl` from the accepted edits in the live database:

```bash
cd /Users/basilliu/Projects/tailor
docker compose exec -T postgres psql -U tailor -d tailor -At -c "
select json_build_object('question', d.question, 'answer', e.after_text)::text
from edits e join drafts d on d.id = e.draft_id order by e.seq;
" > api/evals/corpus/voice_samples.jsonl
wc -l api/evals/corpus/voice_samples.jsonl
```

There is one accepted edit today, so expect one line. That is below the floor of 3 that Task 5 requires before the voice axis is scored, and that is the honest state. Task 11 puts "accept more edits while dogfooding" on Basil's list.

- [ ] **Step 10: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_evals_corpus.py -q && uv run ruff check`
Expected: PASS. If `test_the_committed_case_corpus_loads` fails on the count, the corpus is genuinely short; add cases rather than lowering the assertion.

- [ ] **Step 11: Commit**

```bash
git add api/app/evals api/evals/corpus api/app/config.py .gitignore api/tests/test_evals_corpus.py
git commit -m "feat: add the eval corpus and its validating loaders"
```

---

### Task 3: The retrieval eval

This is the number that turns "hybrid retrieval" into a claim with evidence behind it. It makes no model calls, so it is fast, free, and deterministic given a fixed embedder.

**Files:**
- Create: `api/app/evals/retrieval.py`
- Test: `api/tests/test_evals_retrieval.py`

**Interfaces:**
- Consumes: `search_library` with its new `mode` parameter, `load_retrieval_cases`, `install_snapshot`.
- Produces: `recall_at_k(retrieved_refs: list[str], relevant_refs: list[str], k: int) -> float`, `ModeResult` (frozen dataclass: `mode: str`, `recall_at_5: float`, `per_case: dict[str, float]`), `RetrievalReport` (frozen dataclass: `case_count: int`, `k: int`, `modes: dict[str, ModeResult]`, and the property `delta`), and `run_retrieval_eval(session, embedder, cases, *, k=5, modes=("hybrid", "vector")) -> RetrievalReport`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_evals_retrieval.py`:

```python
import pytest

import pathlib

from app.evals.corpus import RetrievalCase, install_snapshot, load_snapshot

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"
from app.evals.retrieval import recall_at_k, run_retrieval_eval
from app.library.embedder import FakeEmbedder


def test_recall_at_k_is_the_fraction_of_labelled_entries_found():
    assert recall_at_k(["a", "b", "c"], ["a", "c"], k=3) == 1.0
    assert recall_at_k(["a", "b", "c"], ["a", "z"], k=3) == 0.5
    assert recall_at_k(["a", "b", "c"], ["z"], k=3) == 0.0


def test_recall_at_k_only_looks_at_the_first_k():
    """A system that ranks the right entry tenth has not retrieved it for a prompt that takes five."""
    assert recall_at_k(["x", "x", "x", "x", "x", "a"], ["a"], k=5) == 0.0
    assert recall_at_k(["x", "x", "x", "x", "a"], ["a"], k=5) == 1.0


def test_recall_at_k_ignores_duplicate_retrievals():
    assert recall_at_k(["a", "a", "a"], ["a", "b"], k=3) == 0.5


def test_recall_at_k_rejects_an_unlabelled_case():
    with pytest.raises(ValueError, match="no relevant entries"):
        recall_at_k(["a"], [], k=5)


def test_the_retrieval_eval_reports_both_modes_over_the_real_snapshot(session):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    cases = [
        RetrievalCase(
            case_id="langgraph",
            query="experience building agentic workflows with LangGraph",
            relevant_refs=["master.md#backlog-notes-langgraph-langchain"],
        ),
        RetrievalCase(
            case_id="chemistry",
            query="machine learning applied to chemistry",
            relevant_refs=["master.md#projects-solpredict"],
        ),
    ]
    report = run_retrieval_eval(session, FakeEmbedder(), cases, k=5)

    assert report.case_count == 2
    assert report.k == 5
    assert set(report.modes) == {"hybrid", "vector"}
    for result in report.modes.values():
        assert 0.0 <= result.recall_at_5 <= 1.0
        assert set(result.per_case) == {"langgraph", "chemistry"}
    assert report.delta == pytest.approx(
        report.modes["hybrid"].recall_at_5 - report.modes["vector"].recall_at_5
    )


def test_the_retrieval_eval_only_ever_sees_verified_entries(session):
    """The eval must measure the corpus drafts can actually cite, or the number describes a
    retrieval system the product does not use."""
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    cases = [
        RetrievalCase(case_id="skills", query="programming languages", relevant_refs=["master.md#skills"])
    ]
    report = run_retrieval_eval(session, FakeEmbedder(), cases, k=5)
    assert report.modes["hybrid"].per_case["skills"] in (0.0, 1.0)


def test_an_empty_case_list_reports_zero_rather_than_dividing_by_zero(session):
    report = run_retrieval_eval(session, FakeEmbedder(), [], k=5)
    assert report.case_count == 0
    assert report.modes["hybrid"].recall_at_5 == 0.0
    assert report.delta == 0.0
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_retrieval.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals.retrieval'`.

- [ ] **Step 3: Implement the retrieval eval**

Create `api/app/evals/retrieval.py`:

```python
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.evals.corpus import RetrievalCase
from app.library.embedder import Embedder
from app.library.search import SearchMode, search_library

DEFAULT_K = 5
DEFAULT_MODES: tuple[SearchMode, ...] = ("hybrid", "vector")


def recall_at_k(retrieved_refs: list[str], relevant_refs: list[str], k: int) -> float:
    """Fraction of the labelled entries that appear in the top k.

    Recall rather than precision because the draft prompt takes a fixed number of entries: what
    matters is whether the entry that can support the answer made it into the window at all.
    """
    if not relevant_refs:
        raise ValueError("case labels no relevant entries, so recall is undefined")
    window = set(retrieved_refs[:k])
    hits = sum(1 for ref in set(relevant_refs) if ref in window)
    return hits / len(set(relevant_refs))


@dataclass(frozen=True)
class ModeResult:
    mode: str
    recall_at_5: float
    per_case: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievalReport:
    case_count: int
    k: int
    modes: dict[str, ModeResult]

    @property
    def delta(self) -> float:
        """What hybrid ranking buys over vector-only. The headline number for the README."""
        hybrid = self.modes.get("hybrid")
        vector = self.modes.get("vector")
        if hybrid is None or vector is None:
            return 0.0
        return hybrid.recall_at_5 - vector.recall_at_5

    def to_dict(self) -> dict:
        return {
            "case_count": self.case_count,
            "k": self.k,
            "modes": {
                name: {"recall_at_5": result.recall_at_5, "per_case": result.per_case}
                for name, result in self.modes.items()
            },
            "delta": self.delta,
        }


def run_retrieval_eval(
    session: Session,
    embedder: Embedder,
    cases: list[RetrievalCase],
    *,
    k: int = DEFAULT_K,
    modes: tuple[SearchMode, ...] = DEFAULT_MODES,
) -> RetrievalReport:
    """Recall@k per mode over the labelled cases.

    verified_only=True on purpose: the eval has to measure the corpus a draft may actually cite, or
    the number describes a retrieval system the product does not use.
    """
    results: dict[str, ModeResult] = {}
    for mode in modes:
        per_case: dict[str, float] = {}
        for case in cases:
            hits = search_library(
                session,
                embedder,
                case.query,
                k=k,
                verified_only=True,
                mode=mode,
            )
            per_case[case.case_id] = recall_at_k(
                [hit.source_ref for hit in hits], case.relevant_refs, k
            )
        mean = sum(per_case.values()) / len(per_case) if per_case else 0.0
        results[mode] = ModeResult(mode=mode, recall_at_5=mean, per_case=per_case)
    return RetrievalReport(case_count=len(cases), k=k, modes=results)
```

`recall_at_5` keeps its literal name even though `k` is a parameter, because 5 is what the spec asks for and what the README will publish. If `k` is ever changed, `RetrievalReport.k` records what was actually run.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_evals_retrieval.py -q && uv run ruff check`
Expected: PASS.

- [ ] **Step 5: Look at the real number**

```bash
cd api && uv run python -c "
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings
from app.evals.corpus import install_snapshot, load_retrieval_cases, load_snapshot
from app.evals.retrieval import run_retrieval_eval
from app.library.embedder import FakeEmbedder

engine = create_engine(settings.test_database_url)
with sessionmaker(bind=engine)() as s:
    entries = load_snapshot()
    install_snapshot(s, FakeEmbedder(), entries)
    cases = load_retrieval_cases(known_refs={e.source_ref for e in entries})
    report = run_retrieval_eval(s, FakeEmbedder(), cases)
    print('hybrid', report.modes['hybrid'].recall_at_5)
    print('vector', report.modes['vector'].recall_at_5)
    print('delta ', report.delta)
    s.rollback()
"
```

This runs against `FakeEmbedder`, so it is a smoke test of the plumbing, not the number that goes in the README. The real number comes from Task 11 with Voyage embeddings. If hybrid comes out below vector here, do not tune the labels to fix it; record it and look at which cases missed.

- [ ] **Step 6: Commit**

```bash
git add api/app/evals/retrieval.py api/tests/test_evals_retrieval.py
git commit -m "feat: report recall@5 for hybrid against vector-only retrieval"
```

---

### Task 4: The LLM judge

Three axes, one structured-output call each. Independent calls rather than one call scoring all three, because Task 6 calibrates each axis against a separate human label and a single call would let one axis's reasoning contaminate the others.

**Files:**
- Create: `api/app/evals/judge.py`
- Test: `api/tests/test_evals_judge.py`

**Interfaces:**
- Consumes: `app.pipeline.llm.extract`, `app.pipeline.state.Answer`, `app.evals.corpus.EvalCase`, `VoiceSample`, `app.library.search.SearchResult`.
- Produces: `AXES = ("grounding", "voice", "coverage")`, `AxisVerdict` (Pydantic: `score: int` constrained 1 to 5, `rationale: str`), `JudgeResult` (frozen dataclass: `case_id: str`, `scores: dict[str, int]`, `rationales: dict[str, str]`, `skipped: dict[str, str]`, `usage: Usage`, `error: str | None`), `MIN_VOICE_SAMPLES = 3`, and `judge_answer(client, case, answer, entries, voice_samples, *, model=None) -> JudgeResult`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_evals_judge.py`:

```python
import pytest

from app.evals.corpus import EvalCase, VoiceSample
from app.evals.judge import AXES, AxisVerdict, judge_answer
from app.library.search import SearchResult
from app.pipeline.state import Answer, Citation


class FakeJudgeClient:
    """Records every prompt and returns a fixed verdict per axis.

    The eval harness is the thing under test here, never the model, so the client is fake and the
    assertions are about which prompts were built and how the verdicts were assembled.
    """

    def __init__(self, scores=None, raises=False):
        self.scores = scores or {"grounding": 5, "voice": 4, "coverage": 3}
        self.raises = raises
        self.prompts = []

    @property
    def messages(self):
        return self

    def parse(self, *, model, max_tokens, output_format, output_config, messages):
        prompt = messages[0]["content"]
        self.prompts.append(prompt)
        if self.raises:
            raise RuntimeError("judge unavailable")
        axis = next(a for a in AXES if f"AXIS: {a}" in prompt)
        return _FakeResponse(AxisVerdict(score=self.scores[axis], rationale=f"because {axis}"))


class _FakeResponse:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        self.usage = _FakeUsage()


class _FakeUsage:
    input_tokens = 100
    output_tokens = 20
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0
    server_tool_use = None


def _case():
    return EvalCase(
        case_id="c01",
        company="Cortex Labs",
        role="Agent Infrastructure Engineer",
        requirements=["Experience building agentic workflows with LangGraph"],
        brief="Cortex Labs builds agent infrastructure.",
        question="Tell us about an agentic system you have built.",
        word_limit=200,
    )


def _answer():
    return Answer(
        question="Tell us about an agentic system you have built.",
        word_limit=200,
        answer="I built Lattice, a multi-agent orchestration system.",
        citations=[
            Citation(claim="I built Lattice", entry_id="e1", source_ref="master.md#projects-lattice")
        ],
        unsupported_claims=[],
    )


def _entries():
    return [
        SearchResult(
            entry_id="e1",
            source_ref="master.md#projects-lattice",
            title="Lattice",
            content="Multi-agent orchestration with a Thompson Sampling router.",
            source="master_md",
            verified=True,
            score=0.5,
        )
    ]


def _voice():
    return [VoiceSample(question="q", answer="a") for _ in range(3)]


def test_the_judge_scores_every_axis():
    client = FakeJudgeClient()
    result = judge_answer(client, _case(), _answer(), _entries(), _voice())
    assert result.scores == {"grounding": 5, "voice": 4, "coverage": 3}
    assert set(result.rationales) == set(AXES)
    assert result.error is None
    assert len(client.prompts) == 3


def test_the_grounding_prompt_carries_the_entries_and_the_citations():
    client = FakeJudgeClient()
    judge_answer(client, _case(), _answer(), _entries(), _voice())
    grounding = next(p for p in client.prompts if "AXIS: grounding" in p)
    assert "master.md#projects-lattice" in grounding
    assert "Thompson Sampling router" in grounding
    assert "I built Lattice" in grounding


def test_the_coverage_prompt_carries_the_posting_requirements():
    client = FakeJudgeClient()
    judge_answer(client, _case(), _answer(), _entries(), _voice())
    coverage = next(p for p in client.prompts if "AXIS: coverage" in p)
    assert "Experience building agentic workflows with LangGraph" in coverage


def test_voice_is_skipped_when_the_corpus_is_too_thin():
    """One accepted answer is not a voice corpus. Scoring against it would produce a number that
    looks like evidence and is not."""
    client = FakeJudgeClient()
    result = judge_answer(client, _case(), _answer(), _entries(), [VoiceSample(question="q", answer="a")])
    assert "voice" not in result.scores
    assert "voice" in result.skipped
    assert "3" in result.skipped["voice"]
    assert len(client.prompts) == 2


def test_a_judge_failure_is_recorded_and_never_raised():
    """Spec section 5: judge failures are advisory. A raising judge must not take down an eval run,
    let alone a draft."""
    result = judge_answer(FakeJudgeClient(raises=True), _case(), _answer(), _entries(), _voice())
    assert result.scores == {}
    assert result.error is not None
    assert "judge unavailable" in result.error


def test_the_judge_sums_usage_across_axes():
    result = judge_answer(FakeJudgeClient(), _case(), _answer(), _entries(), _voice())
    assert result.usage.input_tokens == 300
    assert result.usage.output_tokens == 60


def test_a_verdict_outside_one_to_five_is_rejected():
    with pytest.raises(ValueError):
        AxisVerdict(score=6, rationale="too high")
    with pytest.raises(ValueError):
        AxisVerdict(score=0, rationale="too low")
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_judge.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals.judge'`.

- [ ] **Step 3: Implement the judge**

Create `api/app/evals/judge.py`:

```python
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.config import settings
from app.evals.corpus import EvalCase, VoiceSample
from app.library.search import SearchResult
from app.pipeline.events import Usage
from app.pipeline.llm import extract, usage_of
from app.pipeline.state import Answer

AXES = ("grounding", "voice", "coverage")

# Below this, the voice corpus is too thin for a score to mean anything. Voice is defined by the spec
# as similarity to accepted past answers, and two samples cannot establish a voice.
MIN_VOICE_SAMPLES = 3

MAX_TOKENS = 2048

SCALE = """Score on this 1 to 5 scale and give a one or two sentence rationale naming the specific
text that drove the score:
5 - fully meets the bar described below, no exceptions found.
4 - meets the bar with one minor exception.
3 - partially meets the bar; a reviewer would want changes.
2 - largely fails the bar.
1 - fails the bar in the specific way called out as the worst case."""

GROUNDING_PROMPT = """You are auditing whether a job-application answer is grounded in a verified
experience library. Be strict and literal: your job is to catch claims a reader would believe that
the library does not actually support.

AXIS: grounding

The question that was asked:
{question}

The answer that was produced:
{answer}

The claims the system says it cited, each with the library entry it points at:
{citations}

The claims the system already flagged as unsupported:
{unsupported}

The full set of library entries that were available. Nothing outside this set is evidence:
---
{entries}
---

Judge only this: does every factual claim about the candidate trace to an entry above that actually
states it?
- A cited claim whose entry does not actually support it is the worst failure. So is a confident
  factual claim that is neither cited nor listed as flagged.
- A claim correctly listed as flagged is the system working as designed. Do not penalise it.
- Opinions, motivation and forward-looking statements are not factual claims. Do not penalise them.

{scale}
A score of 1 means at least one confident factual claim about the candidate has no support anywhere
in the entries and was not flagged."""

VOICE_PROMPT = """You are judging whether a job-application answer sounds like the same person who
wrote the accepted answers below.

AXIS: voice

Accepted answers this candidate previously approved, which define the target voice:
---
{samples}
---

The question that was asked:
{question}

The answer to judge:
{answer}

Judge only voice: sentence rhythm, directness, level of concreteness, how the answer opens and
closes, and whether it uses the same register. Ignore whether the content is correct or whether it
answers the question well; other axes cover that.

{scale}
A score of 1 means the answer reads as though a different person, or a generic assistant, wrote it."""

COVERAGE_PROMPT = """You are judging whether a job-application answer engages with what this
specific posting asked for.

AXIS: coverage

Company: {company}
Role: {role}

What the posting states it wants:
---
{requirements}
---

The question that was asked:
{question}

The answer to judge:
{answer}

Judge only coverage: does the answer connect the candidate's experience to the requirements above,
or would it read identically if it had been sent to any other company? Do not reward name-dropping
the company without substance, and do not require the answer to touch every requirement; reward the
ones the question actually gives room for.

{scale}
A score of 1 means the answer is generic and engages none of the stated requirements."""


class AxisVerdict(BaseModel):
    score: int = Field(ge=1, le=5)
    rationale: str


@dataclass(frozen=True)
class JudgeResult:
    case_id: str
    scores: dict[str, int] = field(default_factory=dict)
    rationales: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage.zero)
    error: str | None = None


def _format_citations(answer: Answer, entries: list[SearchResult]) -> str:
    by_id = {entry.entry_id: entry for entry in entries}
    if not answer.citations:
        return "(the answer cited nothing)"
    lines = []
    for citation in answer.citations:
        entry = by_id.get(citation.entry_id)
        where = entry.source_ref if entry else f"unknown entry {citation.entry_id}"
        lines.append(f"- claim: {citation.claim}\n  cited entry: {where}")
    return "\n".join(lines)


def _format_entries(entries: list[SearchResult]) -> str:
    return "\n\n".join(f"[{e.source_ref}] {e.title}\n{e.content}" for e in entries)


def _format_samples(samples: list[VoiceSample]) -> str:
    return "\n\n".join(f"Q: {s.question}\nA: {s.answer}" for s in samples)


def _prompts(
    case: EvalCase,
    answer: Answer,
    entries: list[SearchResult],
    voice_samples: list[VoiceSample],
) -> tuple[dict[str, str], dict[str, str]]:
    """Build one prompt per axis, plus the reasons any axis was skipped."""
    prompts = {
        "grounding": GROUNDING_PROMPT.format(
            question=case.question,
            answer=answer.answer,
            citations=_format_citations(answer, entries),
            unsupported="\n".join(f"- {c}" for c in answer.unsupported_claims) or "(none)",
            entries=_format_entries(entries),
            scale=SCALE,
        ),
        "coverage": COVERAGE_PROMPT.format(
            company=case.company,
            role=case.role,
            requirements="\n".join(f"- {r}" for r in case.requirements) or "(none stated)",
            question=case.question,
            answer=answer.answer,
            scale=SCALE,
        ),
    }
    skipped: dict[str, str] = {}
    if len(voice_samples) < MIN_VOICE_SAMPLES:
        skipped["voice"] = (
            f"voice corpus has {len(voice_samples)} accepted answers, "
            f"below the minimum of {MIN_VOICE_SAMPLES}"
        )
    else:
        prompts["voice"] = VOICE_PROMPT.format(
            samples=_format_samples(voice_samples),
            question=case.question,
            answer=answer.answer,
            scale=SCALE,
        )
    return prompts, skipped


def judge_answer(
    client,
    case: EvalCase,
    answer: Answer,
    entries: list[SearchResult],
    voice_samples: list[VoiceSample],
    *,
    model: str | None = None,
) -> JudgeResult:
    """Score one answer on every applicable axis. Never raises.

    A judge failure is advisory (spec section 5). It is recorded on the result and the run continues,
    because an eval that dies on one flaky call reports nothing about the other twenty-nine cases.
    """
    prompts, skipped = _prompts(case, answer, entries, voice_samples)
    scores: dict[str, int] = {}
    rationales: dict[str, str] = {}
    total = Usage.zero()

    for axis in AXES:
        prompt = prompts.get(axis)
        if prompt is None:
            continue
        try:
            verdict, usage = extract(
                client,
                prompt,
                AxisVerdict,
                max_tokens=MAX_TOKENS,
                effort="high",
                model=model or settings.judge_model,
            )
        except Exception as exc:  # noqa: BLE001
            return JudgeResult(
                case_id=case.case_id,
                scores=scores,
                rationales=rationales,
                skipped=skipped,
                usage=total + usage_of(exc),
                error=f"{type(exc).__name__}: {exc}",
            )
        total = total + usage
        scores[axis] = verdict.score
        rationales[axis] = verdict.rationale

    return JudgeResult(
        case_id=case.case_id,
        scores=scores,
        rationales=rationales,
        skipped=skipped,
        usage=total,
    )
```

- [ ] **Step 4: Let `extract` take a model override**

`extract` currently hardcodes `settings.anthropic_model`, so the judge cannot be a different model. In `api/app/pipeline/llm.py`, change the signature and the one line that uses it:

```python
def extract(
    client,
    prompt: str,
    schema: type[BaseModel],
    max_tokens: int = 4096,
    effort: str = "low",
    model: str | None = None,
):
    """One structured-output call. Returns the validated model plus its usage.

    Effort defaults to low: extraction is well scoped, and low is unusually strong on this model.
    Sampling parameters are never sent; they return 400.

    `model` defaults to the generation model. Only the eval judge overrides it, so that the model
    grading an answer is not the model that wrote it.
    """
    resp = client.messages.parse(
        model=model or settings.anthropic_model,
        max_tokens=max_tokens,
        output_format=schema,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        # A refusal still billed the turn, so the counts travel with the error.
        raise _with_usage(
            LLMRefusal(f"model declined the extraction request: {getattr(resp, 'stop_details', None)}"),
            Usage.from_response(resp),
        )
    if resp.stop_reason == "max_tokens":
        # Truncated structured output is incomplete JSON, so parsed_output is unusable. Failing here
        # names the real cause instead of letting a None parse surface as a confusing error downstream.
        raise _with_usage(
            LLMTruncated(f"extraction hit the {max_tokens} token cap before finishing"),
            Usage.from_response(resp),
        )
    return resp.parsed_output, Usage.from_response(resp)
```

That is the whole function. The only changes from what is on disk are the `model` parameter, the two docstring lines, and `model or settings.anthropic_model` on the model argument. Every existing caller passes no `model` and keeps its behaviour. Task 8 Step 8 rewrites this same function again to add the generation span, so expect to touch it twice.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_evals_judge.py tests/test_llm.py -q && uv run ruff check`
Expected: PASS. `test_llm.py` is included because Step 4 changed a function it covers.

- [ ] **Step 6: Commit**

```bash
git add api/app/evals/judge.py api/app/pipeline/llm.py api/tests/test_evals_judge.py
git commit -m "feat: add the calibrated-judge axes for grounding, voice and coverage"
```

---

### Task 5: The generation runner and the eval report

This ties the corpus to the real `draft_node` and produces the JSON everything downstream reads: the gate, the calibration labelling flow, and the README numbers.

**Files:**
- Create: `api/app/evals/run.py`
- Test: `api/tests/test_evals_run.py`

**Interfaces:**
- Consumes: `app.pipeline.nodes.draft._draft_one` is deliberately not used; the runner calls `draft_node` through a real `JobState` so the eval exercises the production path including retrieval and the over-limit retry. Also consumes `install_snapshot`, `judge_answer`, `run_retrieval_eval`.
- Produces: `CaseOutcome` (frozen dataclass: `case_id`, `answer: str`, `citation_count: int`, `unsupported_count: int`, `over_limit: bool`, `scores: dict[str, int]`, `rationales: dict[str, str]`, `error: str | None`), `EvalReport` (frozen dataclass over `generated_at`, `model`, `judge_model`, `case_count`, `voice_corpus_size`, `outcomes`, `retrieval`, with the properties `failed_cases`, `answers_with_unsupported_claims`, `answers_over_limit` and the methods `axis_scores`, `axis_mean`, `skipped_axes`, `to_dict`), `evals_engine() -> Engine`, and `run_eval(session, llm, judge_llm, embedder, cases, voice_samples, *, artifacts_dir=None, retrieval_report=None) -> EvalReport`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_evals_run.py`:

```python
import pathlib

from app.evals.corpus import EvalCase, VoiceSample, install_snapshot, load_snapshot

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"
from app.evals.run import run_eval
from app.library.embedder import FakeEmbedder
from app.models import Job
from app.pipeline.state import Citation, DraftedAnswer


class FakeGenerator:
    """Returns one drafted answer per call, citing the first entry it was shown."""

    def __init__(self, answer="I built Lattice, a multi-agent orchestrator.", unsupported=None):
        self.answer = answer
        self.unsupported = unsupported or []
        self.calls = 0

    @property
    def messages(self):
        return self

    def parse(self, *, model, max_tokens, output_format, output_config, messages):
        self.calls += 1
        prompt = messages[0]["content"]
        entry_id = prompt.split("[", 1)[1].split("]", 1)[0]
        return _Resp(
            DraftedAnswer(
                answer=self.answer,
                citations=[Citation(claim="I built Lattice", entry_id=entry_id)],
                unsupported_claims=list(self.unsupported),
            )
        )


class FakeJudge:
    def __init__(self, scores=None):
        self.scores = scores or {"grounding": 5, "voice": 4, "coverage": 4}
        self.calls = 0

    @property
    def messages(self):
        return self

    def parse(self, *, model, max_tokens, output_format, output_config, messages):
        from app.evals.judge import AXES, AxisVerdict

        self.calls += 1
        axis = next(a for a in AXES if f"AXIS: {a}" in messages[0]["content"])
        return _Resp(AxisVerdict(score=self.scores[axis], rationale="ok"))


class _Resp:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        self.usage = _U()


class _U:
    input_tokens = 10
    output_tokens = 5
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0
    server_tool_use = None


def _cases(n=2):
    return [
        EvalCase(
            case_id=f"c{i}",
            company="Cortex Labs",
            role="Agent Infrastructure Engineer",
            requirements=["LangGraph"],
            brief="Cortex Labs builds agent infrastructure.",
            question="Tell us about an agentic system you have built.",
            word_limit=200,
        )
        for i in range(n)
    ]


def _voice(n=3):
    return [VoiceSample(question="q", answer="a") for _ in range(n)]


def test_the_runner_produces_one_outcome_per_case(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session, FakeGenerator(), FakeJudge(), FakeEmbedder(), _cases(2), _voice(),
        artifacts_dir=tmp_path,
    )
    assert report.case_count == 2
    assert len(report.outcomes) == 2
    assert {o.case_id for o in report.outcomes} == {"c0", "c1"}
    assert all(o.error is None for o in report.outcomes)


def test_the_runner_reports_axis_means(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session, FakeGenerator(), FakeJudge({"grounding": 5, "voice": 3, "coverage": 4}),
        FakeEmbedder(), _cases(2), _voice(), artifacts_dir=tmp_path,
    )
    assert report.axis_mean("grounding") == 5.0
    assert report.axis_mean("voice") == 3.0
    assert report.axis_mean("coverage") == 4.0


def test_the_runner_counts_deterministic_grounding_signals(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(
        session, FakeGenerator(unsupported=["I led a team of 40"]), FakeJudge(),
        FakeEmbedder(), _cases(1), _voice(), artifacts_dir=tmp_path,
    )
    assert report.answers_with_unsupported_claims == 1
    assert report.outcomes[0].unsupported_count == 1


def test_the_runner_never_writes_into_the_jobs_table(session, tmp_path):
    """An eval run must not pollute the application board. It builds a throwaway job row and rolls
    it back; the board is Basil's real pipeline."""
    from sqlalchemy import select

    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    before = len(session.scalars(select(Job)).all())
    run_eval(session, FakeGenerator(), FakeJudge(), FakeEmbedder(), _cases(2), _voice(), artifacts_dir=tmp_path)
    after = session.scalars(select(Job)).all()
    assert len(after) == before
    assert all(job.status != "saved" or job.company != "Cortex Labs" for job in after)


def test_one_failing_case_does_not_abort_the_run(session, tmp_path):
    """Thirty cases and one flaky call must still report twenty-nine numbers."""

    class Flaky(FakeGenerator):
        def parse(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("model unavailable")
            return super().parse(**kwargs)

    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(session, Flaky(), FakeJudge(), FakeEmbedder(), _cases(2), _voice(), artifacts_dir=tmp_path)
    assert report.case_count == 2
    assert report.failed_cases == 1
    assert sum(1 for o in report.outcomes if o.error) == 1


def test_the_report_serialises_to_json(session, tmp_path):
    import json

    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(session, FakeGenerator(), FakeJudge(), FakeEmbedder(), _cases(1), _voice(), artifacts_dir=tmp_path)
    blob = json.loads(json.dumps(report.to_dict()))
    assert blob["case_count"] == 1
    assert "axes" in blob and "grounding" in blob["axes"]
    assert blob["voice_corpus_size"] == 3
    assert blob["evaluates"] == "draft stage only"


def test_the_report_records_a_thin_voice_corpus(session, tmp_path):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    report = run_eval(session, FakeGenerator(), FakeJudge(), FakeEmbedder(), _cases(1), _voice(1), artifacts_dir=tmp_path)
    assert report.voice_corpus_size == 1
    assert "voice" not in report.to_dict()["axes"]
    assert "voice" in report.to_dict()["skipped_axes"]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_run.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals.run'`.

- [ ] **Step 3: Implement the runner**

Create `api/app/evals/run.py`:

```python
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import settings
from app.evals.corpus import EvalCase, VoiceSample, case_to_brief, case_to_parsed
from app.evals.judge import AXES, judge_answer
from app.evals.retrieval import RetrievalReport
from app.library.embedder import Embedder
from app.library.search import search_library
from app.models import Job
from app.pipeline.deps import NodeDeps
from app.pipeline.nodes.draft import RETRIEVAL_K, draft_node
from app.pipeline.state import JobState


@dataclass(frozen=True)
class CaseOutcome:
    case_id: str
    answer: str = ""
    citation_count: int = 0
    unsupported_count: int = 0
    over_limit: bool = False
    scores: dict[str, int] = field(default_factory=dict)
    rationales: dict[str, str] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "answer": self.answer,
            "citation_count": self.citation_count,
            "unsupported_count": self.unsupported_count,
            "over_limit": self.over_limit,
            "scores": self.scores,
            "rationales": self.rationales,
            "error": self.error,
        }


@dataclass(frozen=True)
class EvalReport:
    generated_at: str
    model: str
    judge_model: str
    case_count: int
    voice_corpus_size: int
    outcomes: list[CaseOutcome]
    retrieval: RetrievalReport | None = None

    @property
    def failed_cases(self) -> int:
        return sum(1 for outcome in self.outcomes if outcome.error is not None)

    @property
    def answers_with_unsupported_claims(self) -> int:
        return sum(1 for outcome in self.outcomes if outcome.unsupported_count > 0)

    @property
    def answers_over_limit(self) -> int:
        return sum(1 for outcome in self.outcomes if outcome.over_limit)

    def axis_scores(self, axis: str) -> list[int]:
        return [o.scores[axis] for o in self.outcomes if axis in o.scores]

    def axis_mean(self, axis: str) -> float | None:
        scores = self.axis_scores(axis)
        return sum(scores) / len(scores) if scores else None

    def skipped_axes(self) -> list[str]:
        return [axis for axis in AXES if not self.axis_scores(axis)]

    def to_dict(self) -> dict:
        axes = {}
        for axis in AXES:
            scores = self.axis_scores(axis)
            if not scores:
                continue
            axes[axis] = {
                "mean": sum(scores) / len(scores),
                "min": min(scores),
                "max": max(scores),
                "n": len(scores),
            }
        return {
            "generated_at": self.generated_at,
            "model": self.model,
            "judge_model": self.judge_model,
            # Stated in the artefact itself so nobody reads these as end-to-end numbers. Ingest and
            # research are pinned per case; only drafting is exercised.
            "evaluates": "draft stage only",
            "case_count": self.case_count,
            "failed_cases": self.failed_cases,
            "voice_corpus_size": self.voice_corpus_size,
            "axes": axes,
            "skipped_axes": self.skipped_axes(),
            "deterministic": {
                "answers_with_unsupported_claims": self.answers_with_unsupported_claims,
                "answers_over_limit": self.answers_over_limit,
                "mean_citations_per_answer": (
                    sum(o.citation_count for o in self.outcomes) / len(self.outcomes)
                    if self.outcomes
                    else 0.0
                ),
            },
            "retrieval": self.retrieval.to_dict() if self.retrieval else None,
            "outcomes": [o.to_dict() for o in self.outcomes],
        }


def evals_engine() -> Engine:
    """The dedicated evals database, created and migrated if it does not exist.

    Separate from both the development library and the test database: the harness replaces the whole
    library with the committed snapshot, which must never happen to Basil's real data.
    """
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    dbname = settings.evals_database_url.rsplit("/", 1)[-1]
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": dbname}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    admin.dispose()

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", settings.evals_database_url)
    command.upgrade(cfg, "head")
    return create_engine(settings.evals_database_url)


def _run_one(
    session: Session,
    llm,
    embedder: Embedder,
    case: EvalCase,
    artifacts_dir: Path,
) -> tuple[JobState, list]:
    """Draft one case through the real node, then discard the throwaway job row.

    draft_node writes Draft rows keyed to a job, so the eval needs a job to exist. It is created and
    deleted inside this function so an eval run never leaves anything on the application board.
    """
    job = Job(
        id=uuid.uuid4(),
        source_kind="text",
        source_value=f"eval:{case.case_id}",
        status="saved",
        run_status="idle",
    )
    session.add(job)
    session.flush()

    parsed = case_to_parsed(case)
    state = JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value=f"eval:{case.case_id}",
        parsed=parsed,
        brief=case_to_brief(case),
    )
    deps = NodeDeps(llm=llm, session=session, embedder=embedder, artifacts_dir=artifacts_dir)
    try:
        result, _usage = draft_node(state, deps)
        entries = search_library(
            session,
            embedder,
            f"{parsed.role} {case.question}",
            k=RETRIEVAL_K,
            verified_only=True,
        )
        return result, entries
    finally:
        # Cascades to the Draft rows the node wrote.
        session.delete(session.get(Job, job.id))
        session.flush()


def run_eval(
    session: Session,
    llm,
    judge_llm,
    embedder: Embedder,
    cases: list[EvalCase],
    voice_samples: list[VoiceSample],
    *,
    artifacts_dir: Path | None = None,
    retrieval_report: RetrievalReport | None = None,
) -> EvalReport:
    """Draft every case and score it. One bad case never ends the run."""
    artifacts_dir = artifacts_dir or Path(settings.artifacts_dir)
    outcomes: list[CaseOutcome] = []

    for case in cases:
        try:
            state, entries = _run_one(session, llm, embedder, case, artifacts_dir)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(CaseOutcome(case_id=case.case_id, error=f"{type(exc).__name__}: {exc}"))
            continue

        if state.failed_node is not None or not state.answers:
            outcomes.append(
                CaseOutcome(case_id=case.case_id, error=state.error or "draft node produced no answer")
            )
            continue

        answer = state.answers[0]
        verdict = judge_answer(judge_llm, case, answer, entries, voice_samples)
        outcomes.append(
            CaseOutcome(
                case_id=case.case_id,
                answer=answer.answer,
                citation_count=len(answer.citations),
                unsupported_count=len(answer.unsupported_claims),
                over_limit=answer.over_limit,
                scores=verdict.scores,
                rationales=verdict.rationales,
                error=verdict.error,
            )
        )

    return EvalReport(
        generated_at=datetime.now(UTC).isoformat(),
        model=settings.anthropic_model,
        judge_model=settings.judge_model,
        case_count=len(cases),
        voice_corpus_size=len(voice_samples),
        outcomes=outcomes,
        retrieval=retrieval_report,
    )
```

Note that `_run_one` deliberately re-runs `search_library` to recover the entries the node saw. `draft_node` does not return them, and the judge needs them to check grounding. Retrieval is deterministic for a fixed embedder and library, so the second call sees the same entries as the first.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_evals_run.py -q && uv run ruff check`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add api/app/evals/run.py api/tests/test_evals_run.py
git commit -m "feat: run the eval corpus through the real draft node"
```

---

### Task 6: Calibration and judge self-consistency

Without this task the eval is a model asserting the model is good. This is the task that makes the number defensible in an interview, and it is also where the gate tolerance comes from.

**Files:**
- Create: `api/app/evals/calibration.py`, `api/evals/labels/README.md`, `api/evals/labels/judge_labels.jsonl`
- Test: `api/tests/test_evals_calibration.py`

**Interfaces:**
- Consumes: `app.evals.judge.AXES`, `app.evals.run.EvalReport`.
- Produces: `HandLabel` (Pydantic: `case_id: str`, `axis: str`, `score: int` 1 to 5), `AxisAgreement` (frozen dataclass: `axis`, `n`, `exact`, `within_one`, `kappa: float | None`, `mean_absolute_error`), `load_labels(path=None) -> list[HandLabel]`, `quadratic_weighted_kappa(a: list[int], b: list[int], scale: int = 5) -> float | None`, `agreement(judge_scores, human_scores, axis: str = "") -> AxisAgreement`, `calibrate(report, labels) -> dict[str, AxisAgreement]`, `self_consistency(first, second) -> dict[str, AxisAgreement]`, and `suggested_tolerance(consistency) -> dict[str, float]`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_evals_calibration.py`:

```python
import pytest

from app.evals.calibration import (
    HandLabel,
    agreement,
    calibrate,
    quadratic_weighted_kappa,
    self_consistency,
    suggested_tolerance,
)
from app.evals.run import CaseOutcome, EvalReport


def _report(scores_by_case):
    return EvalReport(
        generated_at="now",
        model="m",
        judge_model="j",
        case_count=len(scores_by_case),
        voice_corpus_size=3,
        outcomes=[CaseOutcome(case_id=cid, scores=s) for cid, s in scores_by_case.items()],
    )


def test_perfect_agreement():
    result = agreement([5, 4, 3], [5, 4, 3])
    assert result.n == 3
    assert result.exact == 1.0
    assert result.within_one == 1.0
    assert result.mean_absolute_error == 0.0
    assert result.kappa == 1.0


def test_within_one_agreement_is_looser_than_exact():
    result = agreement([5, 4, 3], [4, 4, 4])
    assert result.exact == pytest.approx(1 / 3)
    assert result.within_one == 1.0
    assert result.mean_absolute_error == pytest.approx(2 / 3)


def test_kappa_is_undefined_when_neither_rater_varies():
    """Twenty labels that are all 5 cannot show whether the judge discriminates. Reporting kappa 1.0
    here would be a made-up number."""
    assert quadratic_weighted_kappa([5, 5, 5], [5, 5, 5]) is None


def test_kappa_penalises_systematic_disagreement():
    good = quadratic_weighted_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    bad = quadratic_weighted_kappa([1, 2, 3, 4, 5], [5, 4, 3, 2, 1])
    assert good == 1.0
    assert bad is not None and bad < 0


def test_calibrate_lines_labels_up_with_the_judge_by_case_and_axis():
    report = _report({"c1": {"grounding": 5, "coverage": 3}, "c2": {"grounding": 4, "coverage": 4}})
    labels = [
        HandLabel(case_id="c1", axis="grounding", score=5),
        HandLabel(case_id="c2", axis="grounding", score=4),
        HandLabel(case_id="c1", axis="coverage", score=2),
        HandLabel(case_id="c2", axis="coverage", score=4),
    ]
    result = calibrate(report, labels)
    assert result["grounding"].exact == 1.0
    assert result["coverage"].exact == 0.5
    assert result["grounding"].n == 2


def test_calibrate_ignores_a_label_for_a_case_the_judge_did_not_score():
    report = _report({"c1": {"grounding": 5}})
    labels = [
        HandLabel(case_id="c1", axis="grounding", score=5),
        HandLabel(case_id="ghost", axis="grounding", score=1),
    ]
    assert calibrate(report, labels)["grounding"].n == 1


def test_calibrate_reports_an_axis_with_no_labels_as_zero_n():
    report = _report({"c1": {"grounding": 5, "voice": 4}})
    result = calibrate(report, [HandLabel(case_id="c1", axis="grounding", score=5)])
    assert result["voice"].n == 0
    assert result["voice"].kappa is None


def test_self_consistency_compares_two_judge_runs():
    first = _report({"c1": {"grounding": 5}, "c2": {"grounding": 3}})
    second = _report({"c1": {"grounding": 5}, "c2": {"grounding": 4}})
    result = self_consistency(first, second)
    assert result["grounding"].n == 2
    assert result["grounding"].exact == 0.5
    assert result["grounding"].mean_absolute_error == 0.5


def test_the_suggested_tolerance_comes_from_measured_noise():
    """A tolerance invented before measuring either waves regressions through or fails CI on noise."""
    consistency = self_consistency(
        _report({"c1": {"grounding": 5}, "c2": {"grounding": 3}}),
        _report({"c1": {"grounding": 5}, "c2": {"grounding": 4}}),
    )
    tolerance = suggested_tolerance(consistency)
    assert tolerance["grounding"] == pytest.approx(0.5)


def test_the_suggested_tolerance_has_a_floor_when_the_judge_looks_perfect():
    consistency = self_consistency(_report({"c1": {"grounding": 5}}), _report({"c1": {"grounding": 5}}))
    assert suggested_tolerance(consistency)["grounding"] >= 0.2


def test_a_label_outside_one_to_five_is_rejected():
    with pytest.raises(ValueError):
        HandLabel(case_id="c1", axis="grounding", score=7)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_calibration.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals.calibration'`.

- [ ] **Step 3: Implement calibration**

Create `api/app/evals/calibration.py`:

```python
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from app.evals.corpus import labels_dir
from app.evals.judge import AXES
from app.evals.run import EvalReport

# Even a judge that agreed with itself perfectly on a small sample is not proven to that precision,
# so the gate never gets a tolerance tighter than this.
MIN_TOLERANCE = 0.2


class HandLabel(BaseModel):
    """One score Basil assigned by hand. Never written by an agent."""

    case_id: str
    axis: str
    score: int = Field(ge=1, le=5)
    labeller: str = "basil"
    note: str = ""


@dataclass(frozen=True)
class AxisAgreement:
    axis: str
    n: int
    exact: float
    within_one: float
    mean_absolute_error: float
    kappa: float | None

    def to_dict(self) -> dict:
        return {
            "axis": self.axis,
            "n": self.n,
            "exact_agreement": self.exact,
            "within_one_agreement": self.within_one,
            "mean_absolute_error": self.mean_absolute_error,
            "quadratic_weighted_kappa": self.kappa,
        }


def load_labels(path: Path | None = None) -> list[HandLabel]:
    path = path or labels_dir() / "judge_labels.jsonl"
    if not path.exists():
        return []
    labels = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            labels.append(HandLabel.model_validate(json.loads(line)))
        except Exception as exc:
            raise ValueError(f"judge_labels.jsonl line {number}: {exc}") from exc
    return labels


def quadratic_weighted_kappa(a: list[int], b: list[int], scale: int = 5) -> float | None:
    """Cohen's kappa with quadratic weights, for ordinal 1 to 5 scores.

    Quadratic rather than unweighted because these are ordinal: a judge that says 4 where Basil said
    5 is much closer to right than one that says 1, and unweighted kappa treats both as simply wrong.

    Returns None when the expected-disagreement denominator is zero, which happens when neither
    rater varies. Kappa is genuinely undefined there, and returning 1.0 would invent a number that
    reads as proof the judge discriminates when the data cannot show that either way.
    """
    if not a or len(a) != len(b):
        return None
    n = len(a)
    observed = [[0.0] * scale for _ in range(scale)]
    for x, y in zip(a, b, strict=True):
        observed[x - 1][y - 1] += 1.0

    hist_a = [sum(observed[i]) for i in range(scale)]
    hist_b = [sum(observed[i][j] for i in range(scale)) for j in range(scale)]

    numerator = 0.0
    denominator = 0.0
    for i in range(scale):
        for j in range(scale):
            weight = ((i - j) ** 2) / ((scale - 1) ** 2)
            expected = hist_a[i] * hist_b[j] / n
            numerator += weight * observed[i][j]
            denominator += weight * expected
    if denominator == 0:
        return None
    return 1.0 - numerator / denominator


def agreement(judge_scores: list[int], human_scores: list[int], axis: str = "") -> AxisAgreement:
    n = len(judge_scores)
    if n == 0:
        return AxisAgreement(axis=axis, n=0, exact=0.0, within_one=0.0, mean_absolute_error=0.0, kappa=None)
    diffs = [abs(j - h) for j, h in zip(judge_scores, human_scores, strict=True)]
    return AxisAgreement(
        axis=axis,
        n=n,
        exact=sum(1 for d in diffs if d == 0) / n,
        within_one=sum(1 for d in diffs if d <= 1) / n,
        mean_absolute_error=sum(diffs) / n,
        kappa=quadratic_weighted_kappa(judge_scores, human_scores),
    )


def _paired(report: EvalReport, axis: str, wanted: dict[str, int]) -> tuple[list[int], list[int]]:
    judge, human = [], []
    for outcome in report.outcomes:
        if axis not in outcome.scores or outcome.case_id not in wanted:
            continue
        judge.append(outcome.scores[axis])
        human.append(wanted[outcome.case_id])
    return judge, human


def calibrate(report: EvalReport, labels: list[HandLabel]) -> dict[str, AxisAgreement]:
    """Judge-human agreement per axis, over the cases that carry a hand label.

    A label naming a case the judge did not score is ignored rather than counted as disagreement:
    the corpus changes and a stale label is not evidence about the judge.
    """
    out: dict[str, AxisAgreement] = {}
    for axis in AXES:
        wanted = {label.case_id: label.score for label in labels if label.axis == axis}
        judge, human = _paired(report, axis, wanted)
        out[axis] = agreement(judge, human, axis=axis)
    return out


def self_consistency(first: EvalReport, second: EvalReport) -> dict[str, AxisAgreement]:
    """How much the judge disagrees with itself across two runs over the same outputs.

    llm.py cannot send sampling parameters, so judge scores are not deterministic. This measures how
    much of any score change is noise, which is what suggested_tolerance turns into the gate.
    """
    out: dict[str, AxisAgreement] = {}
    for axis in AXES:
        wanted = {o.case_id: o.scores[axis] for o in second.outcomes if axis in o.scores}
        a, b = _paired(first, axis, wanted)
        out[axis] = agreement(a, b, axis=axis)
    return out


def suggested_tolerance(consistency: dict[str, AxisAgreement]) -> dict[str, float]:
    """Per-axis gate tolerance derived from measured judge noise, never below MIN_TOLERANCE."""
    return {
        axis: max(MIN_TOLERANCE, round(result.mean_absolute_error, 2))
        for axis, result in consistency.items()
    }
```

- [ ] **Step 4: Create the labels directory with its rule stated in the file**

Create `api/evals/labels/judge_labels.jsonl` containing exactly this one line:

```
// Basil's hand labels. One JSON object per line: {"case_id": "...", "axis": "grounding|voice|coverage", "score": 1-5, "note": ""}
```

Create `api/evals/labels/README.md`:

```markdown
# Judge calibration labels

`judge_labels.jsonl` holds Basil's hand labels. It is the only thing judge-human agreement is measured against.

**Agents must never write a row into this file.** A label written by a model turns the agreement number into the judge agreeing with itself, which is worse than reporting no number, because it looks like evidence. If labels are missing, the calibration command says so and exits non-zero under `--require-labels`.

## How to label

Run an eval first so there are outputs to score, then walk them:

```bash
cd api
uv run python -m app.evals.cli run --out evals/reports/latest.json
uv run python -m app.evals.cli label --report evals/reports/latest.json --count 20
```

The command prints one case at a time (the question, the answer, its citations, and the flagged claims) and asks for a score of 1 to 5 on each axis. It appends to this file and never overwrites it, so labelling can stop and resume.

Aim for roughly 20 labelled cases, spread across companies and question types rather than the first 20 in the file.

## The scale

Same 1 to 5 scale the judge is given, so the two are comparable:

- **grounding** - 5: every factual claim traces to an entry that actually says it. 1: at least one confident factual claim has no support anywhere and was not flagged.
- **voice** - 5: reads as though Basil wrote it. 1: reads as though a different person or a generic assistant wrote it.
- **coverage** - 5: engages the requirements this posting actually states. 1: generic, would read identically sent to anyone.
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_evals_calibration.py -q && uv run ruff check`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add api/app/evals/calibration.py api/evals/labels api/tests/test_evals_calibration.py
git commit -m "feat: measure judge-human agreement and judge self-consistency"
```

---

### Task 7: The eval CLI and the regression gate

The gate is the piece the spec names explicitly: a prompt change that degrades scores must fail CI. It is a pure function over two dictionaries so it can be tested without a model, a database, or a network.

**Files:**
- Create: `api/app/evals/gate.py`, `api/app/evals/cli.py`, `api/evals/baselines/current.json`
- Test: `api/tests/test_evals_gate.py`

**Interfaces:**
- Consumes: `EvalReport.to_dict()` output and the baseline JSON, which have the same shape.
- Produces: `DEFAULT_TOLERANCE`, `RECALL_TOLERANCE = 0.05`, `MAX_FAILURE_RATE = 0.1`, `check(report: dict, baseline: dict, tolerance: dict[str, float] | None = None) -> list[str]`, and a Typer app `cli` with the commands `run`, `retrieval`, `calibrate`, `consistency`, `label`, `baseline`, `gate`, `export-library`, `export-voice`.

- [ ] **Step 1: Write the failing test**

Create `api/tests/test_evals_gate.py`:

```python
from app.evals.gate import check


def _report(**over):
    base = {
        "case_count": 30,
        "failed_cases": 0,
        "voice_corpus_size": 5,
        "axes": {
            "grounding": {"mean": 4.5, "min": 4, "max": 5, "n": 30},
            "voice": {"mean": 4.0, "min": 3, "max": 5, "n": 30},
            "coverage": {"mean": 4.2, "min": 3, "max": 5, "n": 30},
        },
        "skipped_axes": [],
        "deterministic": {"answers_with_unsupported_claims": 2, "answers_over_limit": 0},
        "retrieval": {"case_count": 12, "k": 5, "modes": {"hybrid": {"recall_at_5": 0.8}}},
    }
    base.update(over)
    return base


def test_an_unchanged_report_passes():
    assert check(_report(), _report()) == []


def test_an_axis_drop_beyond_tolerance_fails():
    degraded = _report()
    degraded["axes"]["grounding"]["mean"] = 3.9
    failures = check(degraded, _report(), tolerance={"grounding": 0.3})
    assert len(failures) == 1
    assert "grounding" in failures[0]
    assert "3.9" in failures[0] and "4.5" in failures[0]


def test_an_axis_drop_inside_tolerance_passes():
    """Judge scores are sampled, so a small wobble is noise and must not fail CI."""
    degraded = _report()
    degraded["axes"]["grounding"]["mean"] = 4.3
    assert check(degraded, _report(), tolerance={"grounding": 0.3}) == []


def test_an_improvement_never_fails():
    improved = _report()
    improved["axes"]["grounding"]["mean"] = 5.0
    assert check(improved, _report()) == []


def test_a_hallucination_fails_regardless_of_the_mean():
    """A single answer scored 1 on grounding is the failure this whole product promises not to have.
    Averaging it away would defeat the point."""
    degraded = _report()
    degraded["axes"]["grounding"]["min"] = 1
    failures = check(degraded, _report())
    assert any("grounding" in f and "1" in f for f in failures)


def test_a_recall_drop_fails():
    degraded = _report()
    degraded["retrieval"]["modes"]["hybrid"]["recall_at_5"] = 0.7
    failures = check(degraded, _report())
    assert any("recall" in f for f in failures)


def test_a_small_recall_wobble_passes():
    degraded = _report()
    degraded["retrieval"]["modes"]["hybrid"]["recall_at_5"] = 0.78
    assert not any("recall" in f for f in check(degraded, _report()))


def test_too_many_failed_cases_fails():
    degraded = _report(failed_cases=5)
    assert any("failed" in f for f in check(degraded, _report()))


def test_a_couple_of_transient_failures_pass():
    assert not any("failed" in f for f in check(_report(failed_cases=2), _report()))


def test_an_axis_the_baseline_gated_but_the_report_skipped_fails():
    """Silently dropping an axis must not read as a pass."""
    degraded = _report()
    del degraded["axes"]["voice"]
    degraded["skipped_axes"] = ["voice"]
    failures = check(degraded, _report())
    assert any("voice" in f for f in failures)


def test_an_axis_neither_side_gated_is_not_missed():
    baseline = _report()
    del baseline["axes"]["voice"]
    baseline["skipped_axes"] = ["voice"]
    report = _report()
    del report["axes"]["voice"]
    report["skipped_axes"] = ["voice"]
    assert check(report, baseline) == []


def test_a_shrinking_corpus_fails():
    """Deleting the cases that score badly is a way to pass the gate. It should not be."""
    failures = check(_report(case_count=20), _report())
    assert any("case_count" in f or "corpus" in f for f in failures)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_evals_gate.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evals.gate'`.

- [ ] **Step 3: Implement the gate**

Create `api/app/evals/gate.py`:

```python
# Replaced by the measured per-axis tolerance from Task 6 once judge self-consistency has been run.
# Until then this is the conservative default, and the baseline file records which one was used.
DEFAULT_TOLERANCE = 0.3
RECALL_TOLERANCE = 0.05
MAX_FAILURE_RATE = 0.1


def _tolerance_for(axis: str, tolerance: dict[str, float] | None) -> float:
    if tolerance is None:
        return DEFAULT_TOLERANCE
    return tolerance.get(axis, DEFAULT_TOLERANCE)


def check(
    report: dict,
    baseline: dict,
    tolerance: dict[str, float] | None = None,
) -> list[str]:
    """Compare an eval report against the committed baseline. Empty list means the gate passes.

    Every rule here answers a specific way a prompt change can look fine and not be: a mean that
    slid, a single hallucination hidden by a good mean, retrieval that got worse, a run that mostly
    errored, an axis that quietly stopped being scored, or a corpus that got smaller because the
    hard cases were deleted.
    """
    failures: list[str] = []

    baseline_axes = baseline.get("axes", {})
    report_axes = report.get("axes", {})
    for axis, base in baseline_axes.items():
        current = report_axes.get(axis)
        if current is None:
            failures.append(
                f"axis {axis} was scored in the baseline (mean {base['mean']:.2f}) "
                f"but is not scored in this report"
            )
            continue
        allowed = _tolerance_for(axis, tolerance)
        if current["mean"] < base["mean"] - allowed:
            failures.append(
                f"axis {axis} mean fell to {current['mean']:.2f} from {base['mean']:.2f} "
                f"(tolerance {allowed:.2f})"
            )
        if current.get("min", 5) <= 1 and base.get("min", 5) > 1:
            failures.append(
                f"axis {axis} has an answer scored 1, which the baseline did not; "
                f"a single unsupported claim is not averaged away"
            )

    base_recall = (
        baseline.get("retrieval", {}).get("modes", {}).get("hybrid", {}).get("recall_at_5")
    )
    current_recall = (
        report.get("retrieval", {}).get("modes", {}).get("hybrid", {}).get("recall_at_5")
    )
    if base_recall is not None and current_recall is not None:
        if current_recall < base_recall - RECALL_TOLERANCE:
            failures.append(
                f"hybrid recall@5 fell to {current_recall:.3f} from {base_recall:.3f} "
                f"(tolerance {RECALL_TOLERANCE})"
            )

    case_count = report.get("case_count", 0)
    if case_count and report.get("failed_cases", 0) / case_count > MAX_FAILURE_RATE:
        failures.append(
            f"{report['failed_cases']} of {case_count} cases failed to produce an answer, "
            f"above the {MAX_FAILURE_RATE:.0%} ceiling"
        )

    if case_count < baseline.get("case_count", 0):
        failures.append(
            f"corpus shrank: case_count {case_count} is below the baseline's "
            f"{baseline['case_count']}"
        )

    return failures
```

- [ ] **Step 4: Run the gate tests**

Run: `cd api && uv run pytest tests/test_evals_gate.py -q`
Expected: PASS.

- [ ] **Step 5: Write the CLI**

Create `api/app/evals/cli.py`:

```python
import json
from pathlib import Path

import typer
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db import SessionLocal
from app.evals.calibration import calibrate, load_labels, self_consistency, suggested_tolerance
from app.evals.corpus import (
    baselines_dir,
    corpus_dir,
    install_snapshot,
    labels_dir,
    load_cases,
    load_retrieval_cases,
    load_snapshot,
    load_voice_samples,
)
from app.evals.gate import check
from app.evals.judge import AXES
from app.evals.retrieval import run_retrieval_eval
from app.evals.run import evals_engine, run_eval
from app.library.embedder import get_embedder
from app.models import Draft, Edit, LibraryEntry
from app.pipeline.llm import get_client

cli = typer.Typer(help="Tailor eval harness. Tests check the machinery, evals check the intelligence.")

REPORTS = Path("evals/reports")


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n")


@cli.command("pack-secret")
def pack_secret():
    """Print the gzipped base64 corpus blob to paste into the TAILOR_EVAL_CORPUS repo secret.

    Basil's library and accepted answers are never committed, so this is how CI gets them. Measured
    at 24,672 bytes for the 20-entry snapshot, well inside GitHub's 48,000 byte secret limit.
    """
    import base64
    import gzip
    import io
    import tarfile

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in ("library_snapshot.jsonl", "voice_samples.jsonl"):
            path = corpus_dir() / name
            if path.exists():
                tar.add(path, arcname=name)
    typer.echo(base64.b64encode(gzip.compress(buf.getvalue())).decode())


@cli.command("unpack-secret")
def unpack_secret():
    """Restore the corpus from TAILOR_EVAL_CORPUS in the environment. Used by CI, not by hand."""
    import base64
    import gzip
    import io
    import os
    import tarfile

    blob = os.environ.get("TAILOR_EVAL_CORPUS", "")
    if not blob:
        typer.echo("TAILOR_EVAL_CORPUS is not set")
        raise typer.Exit(1)
    raw = gzip.decompress(base64.b64decode(blob))
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as tar:
        for member in tar.getmembers():
            # Refuse anything that is not one of the two expected plain files, so a malformed or
            # tampered secret cannot write outside the corpus directory.
            if member.name not in {"library_snapshot.jsonl", "voice_samples.jsonl"} or not member.isfile():
                raise ValueError(f"unexpected member in corpus archive: {member.name}")
        tar.extractall(corpus_dir())
    typer.echo(f"restored corpus into {corpus_dir()}")


@cli.command("export-library")
def export_library():
    """Refresh the local library snapshot from the live verified library. Gitignored on purpose."""
    with SessionLocal() as session:
        rows = session.scalars(
            select(LibraryEntry).where(LibraryEntry.verified.is_(True)).order_by(LibraryEntry.source_ref)
        ).all()
        lines = [
            json.dumps(
                {
                    "source_ref": row.source_ref,
                    "title": row.title,
                    "content": row.content,
                    "source": row.source,
                    "category": row.category,
                    "details": row.details or {},
                    "verified": True,
                }
            )
            for row in rows
        ]
    path = corpus_dir() / "library_snapshot.jsonl"
    path.write_text("\n".join(lines) + "\n")
    typer.echo(f"exported {len(lines)} verified entries to {path}")


@cli.command("export-voice")
def export_voice():
    """Refresh the voice corpus from accepted edits."""
    with SessionLocal() as session:
        rows = session.execute(
            select(Draft.question, Edit.after_text).join(Draft, Draft.id == Edit.draft_id).order_by(Edit.seq)
        ).all()
        lines = [json.dumps({"question": q, "answer": a}) for q, a in rows]
    path = corpus_dir() / "voice_samples.jsonl"
    path.write_text(("\n".join(lines) + "\n") if lines else "")
    typer.echo(f"exported {len(lines)} accepted answers to {path}")


@cli.command("retrieval")
def retrieval(k: int = typer.Option(5, "--k"), out: Path = typer.Option(REPORTS / "retrieval.json", "--out")):
    """Recall@k for hybrid against vector-only over the labelled cases."""
    engine = evals_engine()
    embedder = get_embedder()
    with sessionmaker(bind=engine)() as session:
        entries = load_snapshot()
        install_snapshot(session, embedder, entries)
        session.commit()
        cases = load_retrieval_cases(known_refs={e.source_ref for e in entries})
        report = run_retrieval_eval(session, embedder, cases, k=k)
    _write(out, report.to_dict())
    typer.echo(
        f"hybrid recall@{k} {report.modes['hybrid'].recall_at_5:.3f}  "
        f"vector {report.modes['vector'].recall_at_5:.3f}  delta {report.delta:+.3f}  "
        f"over {report.case_count} cases"
    )


@cli.command("run")
def run(
    out: Path = typer.Option(REPORTS / "latest.json", "--out"),
    limit: int = typer.Option(0, "--limit", help="run only the first N cases; 0 runs all"),
    skip_retrieval: bool = typer.Option(False, "--skip-retrieval"),
):
    """Draft every case, judge it, and write the report."""
    engine = evals_engine()
    embedder = get_embedder()
    llm = get_client()
    with sessionmaker(bind=engine)() as session:
        entries = load_snapshot()
        install_snapshot(session, embedder, entries)
        session.commit()

        retrieval_report = None
        if not skip_retrieval:
            retrieval_report = run_retrieval_eval(
                session, embedder, load_retrieval_cases(known_refs={e.source_ref for e in entries})
            )

        cases = load_cases()
        if limit:
            cases = cases[:limit]
        report = run_eval(
            session, llm, llm, embedder, cases, load_voice_samples(), retrieval_report=retrieval_report
        )
        session.commit()

    _write(out, report.to_dict())
    for axis in AXES:
        mean = report.axis_mean(axis)
        typer.echo(f"{axis:>10}: {mean:.2f}" if mean is not None else f"{axis:>10}: skipped")
    typer.echo(
        f"{report.case_count} cases, {report.failed_cases} failed, "
        f"{report.answers_with_unsupported_claims} with flagged claims -> {out}"
    )
```

Note that `run` passes `llm` for both the generator and the judge client. They are the same Anthropic client object; the model differs because `judge_answer` passes `settings.judge_model` to `extract`. Keep this explicit rather than collapsing the two parameters, so a future local-model judge only has to change the call site.

- [ ] **Step 6: Add the remaining CLI commands**

Append to `api/app/evals/cli.py`:

```python
@cli.command("label")
def label(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    count: int = typer.Option(20, "--count"),
):
    """Walk eval outputs and record Basil's hand labels. Only a human runs this."""
    blob = json.loads(report.read_text())
    already = {(entry.case_id, entry.axis) for entry in load_labels()}
    path = labels_dir() / "judge_labels.jsonl"
    written = 0

    for outcome in blob["outcomes"]:
        if written >= count:
            break
        if outcome.get("error"):
            continue
        typer.echo("\n" + "=" * 72)
        typer.echo(f"case {outcome['case_id']}")
        typer.echo(f"\nANSWER:\n{outcome['answer']}")
        typer.echo(f"\ncitations: {outcome['citation_count']}  flagged claims: {outcome['unsupported_count']}")
        for axis in AXES:
            if axis not in outcome["scores"] or (outcome["case_id"], axis) in already:
                continue
            raw = typer.prompt(f"{axis} 1-5 (blank to skip)", default="", show_default=False)
            if not raw.strip():
                continue
            with path.open("a") as handle:
                handle.write(
                    json.dumps(
                        {"case_id": outcome["case_id"], "axis": axis, "score": int(raw), "labeller": "basil"}
                    )
                    + "\n"
                )
            written += 1
    typer.echo(f"\nwrote {written} labels to {path}")


@cli.command("calibrate")
def calibrate_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    out: Path = typer.Option(REPORTS / "calibration.json", "--out"),
    require_labels: bool = typer.Option(False, "--require-labels"),
):
    """Report judge-human agreement. Reports missing labels rather than inventing a number."""
    from app.evals.run import CaseOutcome, EvalReport

    blob = json.loads(report.read_text())
    loaded = EvalReport(
        generated_at=blob["generated_at"],
        model=blob["model"],
        judge_model=blob["judge_model"],
        case_count=blob["case_count"],
        voice_corpus_size=blob["voice_corpus_size"],
        outcomes=[CaseOutcome(case_id=o["case_id"], scores=o["scores"]) for o in blob["outcomes"]],
    )
    labels = load_labels()
    if not labels:
        typer.echo("no hand labels found in evals/labels/judge_labels.jsonl")
        typer.echo("judge-human agreement is unavailable until Basil labels; see evals/labels/README.md")
        raise typer.Exit(1 if require_labels else 0)

    result = calibrate(loaded, labels)
    _write(out, {axis: value.to_dict() for axis, value in result.items()})
    for axis, value in result.items():
        if value.n == 0:
            typer.echo(f"{axis:>10}: no labels")
            continue
        kappa = f"{value.kappa:.3f}" if value.kappa is not None else "undefined"
        typer.echo(
            f"{axis:>10}: n={value.n}  exact={value.exact:.0%}  "
            f"within-1={value.within_one:.0%}  kappa={kappa}  mae={value.mean_absolute_error:.2f}"
        )


@cli.command("consistency")
def consistency_cmd(
    first: Path = typer.Option(..., "--first"),
    second: Path = typer.Option(..., "--second"),
    out: Path = typer.Option(REPORTS / "consistency.json", "--out"),
):
    """Compare two judge runs over the same outputs and suggest the gate tolerance."""
    from app.evals.run import CaseOutcome, EvalReport

    def _load(path: Path) -> EvalReport:
        blob = json.loads(path.read_text())
        return EvalReport(
            generated_at=blob["generated_at"],
            model=blob["model"],
            judge_model=blob["judge_model"],
            case_count=blob["case_count"],
            voice_corpus_size=blob["voice_corpus_size"],
            outcomes=[CaseOutcome(case_id=o["case_id"], scores=o["scores"]) for o in blob["outcomes"]],
        )

    result = self_consistency(_load(first), _load(second))
    tolerance = suggested_tolerance(result)
    _write(out, {"agreement": {a: v.to_dict() for a, v in result.items()}, "suggested_tolerance": tolerance})
    for axis, value in result.items():
        typer.echo(
            f"{axis:>10}: n={value.n}  exact={value.exact:.0%}  "
            f"mae={value.mean_absolute_error:.2f}  -> tolerance {tolerance[axis]:.2f}"
        )


@cli.command("redact")
def redact_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    out: Path = typer.Option(REPORTS / "summary.json", "--out"),
):
    """Drop the generated answers, keeping scores and rationales. What CI is allowed to upload."""
    blob = json.loads(report.read_text())
    for outcome in blob.get("outcomes", []):
        outcome.pop("answer", None)
    _write(out, blob)
    typer.echo(f"redacted {report} -> {out}")


@cli.command("baseline")
def baseline_cmd(report: Path = typer.Option(REPORTS / "latest.json", "--report")):
    """Promote a report to the committed baseline. Deliberate, never automatic."""
    blob = json.loads(report.read_text())
    blob.pop("outcomes", None)
    path = baselines_dir() / "current.json"
    _write(path, blob)
    typer.echo(f"baseline updated from {report} -> {path}")
    typer.echo("commit this file with the change that justified it")


@cli.command("gate")
def gate_cmd(
    report: Path = typer.Option(REPORTS / "latest.json", "--report"),
    baseline: Path = typer.Option(None, "--baseline"),
):
    """Fail if this report is worse than the baseline. This is the CI gate."""
    baseline = baseline or baselines_dir() / "current.json"
    if not baseline.exists():
        typer.echo(f"no baseline at {baseline}; run `baseline` once to establish one")
        raise typer.Exit(1)
    blob = json.loads(baseline.read_text())
    failures = check(json.loads(report.read_text()), blob, tolerance=blob.get("tolerance"))
    if not failures:
        typer.echo("eval gate passed")
        return
    for failure in failures:
        typer.echo(f"FAIL: {failure}")
    raise typer.Exit(1)


if __name__ == "__main__":
    cli()
```

- [ ] **Step 7: Verify the CLI wiring without spending money**

```bash
cd api
uv run python -m app.evals.cli --help
uv run python -m app.evals.cli retrieval --out evals/reports/smoke.json
uv run python -m app.evals.cli gate --report evals/reports/smoke.json
```

The first two must succeed. `retrieval` makes no model calls; it needs Postgres and will create `tailor_evals` on first run. The third must exit 1 with "no baseline"; that is the correct behaviour before a baseline exists.

- [ ] **Step 8: Run the full suite**

Run: `cd api && uv run pytest -q && uv run ruff check`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add api/app/evals/gate.py api/app/evals/cli.py api/tests/test_evals_gate.py
git commit -m "feat: add the eval CLI and the baseline regression gate"
```

---

### Task 8: Langfuse tracing on every agent run

Spec section 5: every agent run traced so silent failures have receipts. The wrapper's contract is that it can never be the reason a run fails.

**Files:**
- Create: `api/app/tracing.py`
- Modify: `api/pyproject.toml`, `api/app/config.py`, `api/app/pipeline/graph.py`, `api/app/pipeline/llm.py`, `api/app/worker.py`, `docker-compose.yml`, `.env.example`
- Test: `api/tests/test_tracing.py`

**Interfaces:**
- Consumes: `langfuse.Langfuse`, `langfuse.propagate_attributes`, `app.pipeline.events.Usage`.
- Produces: `configure_tracing(client=None) -> None`, `tracing_enabled() -> bool`, `reset_tracing() -> None`, `trace_run(job_id: str, source_kind: str)` context manager, `trace_node(name: str)` context manager yielding a handle with `.finish(usage: Usage | None, error: str | None)`, `trace_generation(name: str, model: str, prompt: str)` context manager yielding a handle with `.finish(output, usage)`, and `flush_tracing() -> None`.

- [ ] **Step 1: Add the dependency**

```bash
cd api && uv add langfuse
```

Expected: resolves to `langfuse>=4.14.2` and takes the project from 88 to 98 packages, all additions `opentelemetry-*`. Verified while writing this plan.

- [ ] **Step 2: Add the settings**

In `api/app/config.py`, after `artifacts_dir`:

```python
    # Tracing is optional everywhere. With no keys the Langfuse client disables itself and every span
    # call no-ops, which is what keeps local dev and CI free of a hard dependency on it.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://us.cloud.langfuse.com"
```

Append to `.env.example`:

```
# Optional. Leave empty to run without tracing; the client disables itself and every span no-ops.
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=https://us.cloud.langfuse.com
```

- [ ] **Step 3: Write the failing test**

Create `api/tests/test_tracing.py`:

```python
import json

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import tracing
from app.pipeline.events import Usage


@pytest.fixture()
def spans():
    """A real Langfuse client exporting to memory. No network, no keys that resolve."""
    exporter = InMemorySpanExporter()
    tracing.reset_tracing()
    tracing.configure_tracing(
        client=Langfuse(
            public_key="pk-lf-test",
            secret_key="sk-lf-test",
            span_exporter=exporter,
            tracing_enabled=True,
        )
    )
    yield exporter
    tracing.reset_tracing()


def _names(exporter):
    return [span.name for span in exporter.get_finished_spans()]


def test_tracing_is_off_until_configured():
    tracing.reset_tracing()
    assert tracing.tracing_enabled() is False


def test_a_run_produces_a_nested_span_tree(spans):
    with tracing.trace_run("job-1", "text"):
        with tracing.trace_node("draft") as node:
            with tracing.trace_generation("llm.extract", "claude-opus-5", "prompt") as gen:
                gen.finish("an answer", Usage(10, 5, 0, 0, 0))
            node.finish(Usage(10, 5, 0, 0, 0), None)

    assert _names(spans) == ["llm.extract", "node.draft", "pipeline.run"]


def test_the_generation_span_carries_the_model_and_usage(spans):
    with tracing.trace_run("job-1", "text"):
        with tracing.trace_generation("llm.extract", "claude-opus-5", "prompt") as gen:
            gen.finish("out", Usage(100, 20, 5, 3, 1))

    generation = next(s for s in spans.get_finished_spans() if s.name == "llm.extract")
    assert generation.attributes["langfuse.observation.type"] == "generation"
    usage = json.loads(generation.attributes["langfuse.observation.usage_details"])
    assert usage["input"] == 100
    assert usage["output"] == 20
    assert usage["cache_read_input_tokens"] == 5
    assert usage["web_searches"] == 1


def test_a_failing_node_is_marked_on_the_span(spans):
    with tracing.trace_run("job-1", "text"):
        with tracing.trace_node("research") as node:
            node.finish(None, "model declined the research request")

    node = next(s for s in spans.get_finished_spans() if s.name == "node.research")
    assert node.attributes["langfuse.observation.level"] == "ERROR"


def test_nothing_is_recorded_when_tracing_is_off():
    tracing.reset_tracing()
    with tracing.trace_run("job-1", "text"):
        with tracing.trace_node("draft") as node:
            node.finish(Usage.zero(), None)
    assert tracing.tracing_enabled() is False


def test_a_broken_tracing_client_never_breaks_the_caller():
    """Spec section 5 makes tracing advisory. A Langfuse outage or a bad key must not fail a run."""

    class Exploding:
        def start_as_current_observation(self, **kwargs):
            raise RuntimeError("langfuse is down")

        def flush(self):
            raise RuntimeError("langfuse is down")

    tracing.reset_tracing()
    tracing.configure_tracing(client=Exploding())
    reached = False
    with tracing.trace_run("job-1", "text"):
        with tracing.trace_node("draft") as node:
            node.finish(Usage.zero(), None)
            reached = True
    tracing.flush_tracing()
    assert reached, "the pipeline body must run even when tracing explodes"
    tracing.reset_tracing()


def test_configure_is_idempotent(spans):
    before = tracing.tracing_enabled()
    tracing.configure_tracing()
    assert tracing.tracing_enabled() == before
```

- [ ] **Step 4: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_tracing.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.tracing'`.

- [ ] **Step 5: Implement the tracing wrapper**

Create `api/app/tracing.py`:

```python
import logging
import sys
from contextlib import contextmanager

from app.config import settings
from app.pipeline.events import Usage

log = logging.getLogger("tailor.tracing")

_client = None


def configure_tracing(client=None) -> None:
    """Build the Langfuse client once, or accept an injected one for tests.

    Idempotent: the worker calls this at startup and nothing else should have to care whether it
    already ran. With no keys configured this leaves tracing off rather than building a client that
    logs an authentication error on every span.
    """
    global _client
    if _client is not None:
        return
    if client is not None:
        _client = client
        return
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return
    try:
        from langfuse import Langfuse

        _client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
    except Exception:  # noqa: BLE001
        # Tracing is advisory (spec section 5). A bad host or a broken install must not stop a worker
        # from processing jobs.
        log.exception("langfuse setup failed; continuing without tracing")
        _client = None


def reset_tracing() -> None:
    global _client
    _client = None


def tracing_enabled() -> bool:
    return _client is not None


def _usage_details(usage: Usage | None) -> dict[str, int] | None:
    """Map the Usage dataclass onto Langfuse usage keys.

    `input` and `output` are the keys Langfuse prices against. The cache and web-search counts ride
    along as extra dimensions so the raw numbers stay recoverable from a trace, matching the reason
    Usage stores counts rather than dollars.
    """
    if usage is None:
        return None
    return {
        "input": usage.input_tokens,
        "output": usage.output_tokens,
        "cache_read_input_tokens": usage.cache_read_tokens,
        "cache_creation_input_tokens": usage.cache_write_tokens,
        "web_searches": usage.web_searches,
    }


class _Handle:
    """Wraps one span so callers write straight-line code and never see a tracing error.

    Every method swallows. A tracing bug that took down a pipeline run would be a strictly worse
    outcome than a missing trace.
    """

    def __init__(self, span=None):
        self.span = span

    def _update(self, **kwargs) -> None:
        if self.span is None:
            return
        try:
            self.span.update(**kwargs)
        except Exception:  # noqa: BLE001
            log.debug("span update failed", exc_info=True)

    def finish(self, usage: Usage | None = None, error: str | None = None) -> None:
        if error is not None:
            self._update(level="ERROR", status_message=error, usage_details=_usage_details(usage))
            return
        self._update(usage_details=_usage_details(usage))


class _GenerationHandle(_Handle):
    def finish(self, output=None, usage: Usage | None = None, error: str | None = None) -> None:
        if error is not None:
            self._update(level="ERROR", status_message=error, usage_details=_usage_details(usage))
            return
        self._update(output=output, usage_details=_usage_details(usage))


@contextmanager
def _observation(handle_cls, **kwargs):
    """Open a span if tracing is on and working; otherwise yield an inert handle.

    Every tracing call is guarded, and an exception from the caller's body is deliberately not:
    the pipeline's own failure handling depends on those propagating. The span is entered and
    exited by hand rather than with a `with` block, because wrapping the yield in a try/except
    would either swallow the body's exception or yield a second time, and a generator that yields
    twice raises. The contract is that `with trace_node(...)` behaves identically whether Langfuse
    is configured, misconfigured, or on fire.
    """
    if _client is None:
        yield handle_cls(None)
        return

    manager = None
    span = None
    try:
        manager = _client.start_as_current_observation(**kwargs)
        span = manager.__enter__()
    except Exception:  # noqa: BLE001
        log.debug("could not start span %s", kwargs.get("name"), exc_info=True)
        manager = None
        span = None

    try:
        yield handle_cls(span)
    except BaseException:
        if manager is not None:
            try:
                manager.__exit__(*sys.exc_info())
            except Exception:  # noqa: BLE001
                log.debug("span exit failed", exc_info=True)
            manager = None
        raise
    finally:
        if manager is not None:
            try:
                manager.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                log.debug("span exit failed", exc_info=True)


@contextmanager
def trace_run(job_id: str, source_kind: str):
    """The root span for one pipeline run.

    session_id is the job id so every run and re-run of the same application groups together in the
    Langfuse UI, which is what makes cost per application readable rather than reconstructed.
    """
    with _observation(
        _Handle,
        name="pipeline.run",
        as_type="chain",
        input={"job_id": job_id, "source_kind": source_kind},
    ) as handle:
        propagation = None
        try:
            from langfuse import propagate_attributes

            propagation = propagate_attributes(session_id=job_id, tags=["pipeline"])
            propagation.__enter__()
        except Exception:  # noqa: BLE001
            log.debug("could not propagate trace attributes", exc_info=True)
            propagation = None
        try:
            yield handle
        finally:
            if propagation is not None:
                try:
                    propagation.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    log.debug("attribute propagation exit failed", exc_info=True)


@contextmanager
def trace_node(name: str):
    with _observation(_Handle, name=f"node.{name}", as_type="span") as handle:
        yield handle


@contextmanager
def trace_generation(name: str, model: str, prompt: str):
    with _observation(
        _GenerationHandle, name=name, as_type="generation", model=model, input=prompt
    ) as handle:
        yield handle


def flush_tracing() -> None:
    """Push queued spans. Called by the worker after each item so a demo sees traces promptly."""
    if _client is None:
        return
    try:
        _client.flush()
    except Exception:  # noqa: BLE001
        log.debug("langfuse flush failed", exc_info=True)
```

Two details here are load-bearing and easy to "simplify" into bugs. First, `_observation` enters and exits the span by hand instead of using `with manager as span:` around the `yield`. A `@contextmanager` generator that catches an exception from its own `yield` and then yields again raises `RuntimeError: generator didn't stop`, and swallowing it instead would eat the pipeline's own failures. Second, `trace_run` no longer branches on `_client is None` before delegating, because `_observation` already handles that case; the earlier shape had the same double-yield hazard.

- [ ] **Step 6: Run the tracing tests**

Run: `cd api && uv run pytest tests/test_tracing.py -q`
Expected: PASS. If `test_a_run_produces_a_nested_span_tree` fails on ordering, remember that OpenTelemetry finishes children before parents, so the innermost span is first in the exported list.

- [ ] **Step 7: Wire tracing into the graph**

In `api/app/pipeline/graph.py`, add the import:

```python
from app.tracing import trace_node, trace_run
```

In `_execute_node`, wrap the runner. Replace the block from `runner = RUNNERS[name]` through `duration_ms = int(...)` with:

```python
    runner = RUNNERS[name]
    started = time.monotonic()
    with trace_node(name) as span:
        try:
            state, usage = runner(state, deps)
        except Exception as exc:
            span.finish(None, str(exc))
            job.run_status = "failed"
            job.current_stage = name
            record_event(
                session,
                job.id,
                "run.failed",
                node=name,
                data={"error": str(exc)},
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            session.commit()
            raise
        span.finish(usage, state.error if state.failed_node is not None else None)
    duration_ms = int((time.monotonic() - started) * 1000)
```

In `run_pipeline`, wrap the graph invocation:

```python
def run_pipeline(session: Session, job: Job, deps: NodeDeps) -> JobState:
    """Execute the pipeline for one job, checkpointing and emitting an event after every node.

    Commits after each node so a crash leaves completed work on disk. Returns the final state; a node that
    reports a failure stops the run and leaves the job in `failed` for a later resume.
    """
    state = _load_state(job)
    record_event(session, job.id, "run.started", data={"source_kind": job.source_kind})
    session.commit()

    with trace_run(str(job.id), job.source_kind) as run_span:
        result = build_graph(session, job, deps).invoke(state)
        state = JobState.model_validate(result)
        run_span.finish(None, state.error if state.failed_node is not None else None)

    if state.failed_node is not None:
        return state

    job.run_status = "completed"
    job.current_stage = None
    record_event(session, job.id, "run.finished")
    session.commit()
    return state
```

- [ ] **Step 8: Wire tracing into the model calls**

In `api/app/pipeline/llm.py`, add `from app.tracing import trace_generation` and wrap the two calls.

In `extract`, replace the `resp = client.messages.parse(...)` call with:

```python
    with trace_generation("llm.extract", model or settings.anthropic_model, prompt) as span:
        resp = client.messages.parse(
            model=model or settings.anthropic_model,
            max_tokens=max_tokens,
            output_format=schema,
            output_config={"effort": effort},
            messages=[{"role": "user", "content": prompt}],
        )
        usage = Usage.from_response(resp)
        if resp.stop_reason == "refusal":
            span.finish(None, usage, "refusal")
            raise _with_usage(
                LLMRefusal(f"model declined the extraction request: {getattr(resp, 'stop_details', None)}"),
                usage,
            )
        if resp.stop_reason == "max_tokens":
            span.finish(None, usage, f"truncated at {max_tokens} tokens")
            raise _with_usage(
                LLMTruncated(f"extraction hit the {max_tokens} token cap before finishing"), usage
            )
        span.finish(resp.parsed_output, usage)
    return resp.parsed_output, usage
```

The refusal and truncation messages are unchanged; only the span calls and the single `usage` local are new.

In `research`, wrap the whole loop rather than each turn, because one research node is one logical generation even when the model pauses and resumes. Replace everything from `for _ in range(MAX_PAUSE_RESUMES + 1):` to the end of the function with this. The docstring and the four lines above the loop are unchanged.

```python
    with trace_generation("llm.research", settings.anthropic_model, prompt) as span:
        for _ in range(MAX_PAUSE_RESUMES + 1):
            try:
                resp = client.messages.create(
                    model=settings.anthropic_model,
                    max_tokens=max_tokens,
                    tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": max_uses}],
                    messages=messages,
                )
            except Exception as exc:
                # An SDK error on a resumed turn does not un-bill the turns before it.
                _with_usage(exc, total)
                span.finish(None, total, str(exc))
                raise
            total = total + Usage.from_response(resp)

            if resp.stop_reason == "refusal":
                span.finish(None, total, "refusal")
                raise _with_usage(
                    LLMRefusal(f"model declined the research request: {getattr(resp, 'stop_details', None)}"),
                    total,
                )
            if resp.stop_reason == "max_tokens":
                # The cap covers thinking, the search results, and the report together, so hitting it leaves
                # prose that stops mid-sentence or never starts. Returning it would let research_node shape a
                # fragment into a brief that reads complete and carries real citations.
                span.finish(None, total, f"truncated at {max_tokens} tokens")
                raise _with_usage(
                    LLMTruncated(f"research hit the {max_tokens} token cap before finishing"), total
                )

            text = _text_of(resp)
            if text:
                chunks.append(text)
            for url in _sources_of(resp):
                if url not in sources:
                    sources.append(url)

            if resp.stop_reason != "pause_turn":
                span.finish("\n".join(chunks), total)
                return "\n".join(chunks), sources, total

            paused_content.extend(resp.content)
            messages = [{"role": "user", "content": prompt}, {"role": "assistant", "content": paused_content}]

        span.finish(None, total, f"still paused after {MAX_PAUSE_RESUMES} resumes")

    raise _with_usage(RuntimeError(f"research still paused after {MAX_PAUSE_RESUMES} resumes"), total)
```

No exception type, message, or control-flow decision changed. The only additions are the `with` line, four `span.finish` calls, and the re-indent.

- [ ] **Step 9: Wire tracing into the worker**

In `api/app/worker.py`, add `from app.tracing import configure_tracing, flush_tracing, tracing_enabled`, then in `main()` after `logging.basicConfig(...)`:

```python
    configure_tracing()
    log.info("tracing %s", "enabled" if tracing_enabled() else "disabled")
```

and in the poll loop, after `worked = process_one(...)`:

```python
            if not worked:
                continue
            flush_tracing()
```

- [ ] **Step 10: Pass the keys through Compose**

In `docker-compose.yml`, add to the `worker` service's `environment` block and to the `api` service's:

```yaml
      LANGFUSE_PUBLIC_KEY: ${LANGFUSE_PUBLIC_KEY:-}
      LANGFUSE_SECRET_KEY: ${LANGFUSE_SECRET_KEY:-}
      LANGFUSE_HOST: ${LANGFUSE_HOST:-https://us.cloud.langfuse.com}
```

`api/tests/test_compose.py` asserts things about this file. Run it and, if it fails, read what it actually asserts and satisfy it rather than weakening the test.

- [ ] **Step 11: Run everything**

Run: `cd api && uv run pytest -q && uv run ruff check`
Expected: PASS, with the pre-existing pipeline tests unchanged. If `test_graph.py` or `test_llm.py` fails, the wiring changed behaviour and the wiring is wrong; tracing is a pure addition.

- [ ] **Step 12: Commit**

```bash
git add api/app/tracing.py api/app/config.py api/app/pipeline/graph.py api/app/pipeline/llm.py \
        api/app/worker.py api/pyproject.toml api/uv.lock api/tests/test_tracing.py \
        docker-compose.yml .env.example
git commit -m "feat: trace every agent run, node and model call to Langfuse"
```

---

### Task 9: GitHub Actions

Two workflows. `ci.yml` is fast, free and runs always. `evals.yml` costs money and runs only when it can tell you something.

**Files:**
- Create: `.github/workflows/ci.yml`, `.github/workflows/evals.yml`

- [ ] **Step 1: Write the always-on workflow**

Create `.github/workflows/ci.yml`:

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  api:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: pgvector/pgvector:pg16
        env:
          POSTGRES_USER: tailor
          POSTGRES_PASSWORD: tailor
          POSTGRES_DB: tailor
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U tailor"
          --health-interval 5s
          --health-timeout 3s
          --health-retries 10
    env:
      DATABASE_URL: postgresql+psycopg://tailor:tailor@localhost:5432/tailor
      TEST_DATABASE_URL: postgresql+psycopg://tailor:tailor@localhost:5432/tailor_test
      REDIS_URL: redis://localhost:6379/0
      # No API keys in this workflow. Every test uses a fake embedder and a fake model client, which
      # is what keeps the always-on gate free and deterministic.
      FAKE_EMBEDDINGS: "1"
    steps:
      - uses: actions/checkout@v5
      - uses: astral-sh/setup-uv@v7
        with:
          enable-cache: true
          working-directory: api
      - name: Install
        working-directory: api
        run: uv sync --locked
      - name: Lint
        working-directory: api
        run: uv run ruff check
      - name: Test
        working-directory: api
        run: uv run pytest -q

  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-node@v6
        with:
          node-version: "22"
          cache: npm
          cache-dependency-path: web/package-lock.json
      - name: Install
        working-directory: web
        run: npm ci
      - name: Types
        working-directory: web
        run: npx tsc --noEmit
      - name: Lint
        working-directory: web
        run: npx eslint .
      - name: Build
        working-directory: web
        run: npm run build

  e2e:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-node@v6
        with:
          node-version: "22"
          cache: npm
          cache-dependency-path: web/package-lock.json
      - name: Install
        working-directory: web
        run: npm ci
      - name: Install browsers
        working-directory: web
        run: npx playwright install --with-deps chromium
      - name: Test
        working-directory: web
        run: npx playwright test
      - uses: actions/upload-artifact@v5
        if: failure()
        with:
          name: playwright-report
          path: web/playwright-report
          retention-days: 7
```

The Playwright suite mocks the API in `web/e2e/mock-api.ts`, so the `e2e` job needs no backend. Confirm that is still true by reading `mock-api.ts` before relying on it; if any spec talks to a real API, that spec needs the `api` service too and this job needs the same Postgres block.

- [ ] **Step 2: Write the eval workflow**

Create `.github/workflows/evals.yml`:

```yaml
name: Evals

# Deliberately not on every push. A full run makes one generation call and up to three judge calls
# per case, so it costs real money; it runs when it can actually tell you something.
on:
  workflow_dispatch:
  schedule:
    - cron: "0 7 * * *"
  pull_request:
    paths:
      - "api/app/pipeline/**"
      - "api/app/memory/**"
      - "api/app/library/search.py"
      - "api/app/evals/**"
      - "api/evals/corpus/**"
      - "api/evals/baselines/**"
      - ".github/workflows/evals.yml"

concurrency:
  group: evals-${{ github.ref }}
  cancel-in-progress: true

jobs:
  evals:
    runs-on: ubuntu-latest
    timeout-minutes: 45
    services:
      postgres:
        image: pgvector/pgvector:pg16
        env:
          POSTGRES_USER: tailor
          POSTGRES_PASSWORD: tailor
          POSTGRES_DB: tailor
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U tailor"
          --health-interval 5s
          --health-timeout 3s
          --health-retries 10
    env:
      DATABASE_URL: postgresql+psycopg://tailor:tailor@localhost:5432/tailor
      EVALS_DATABASE_URL: postgresql+psycopg://tailor:tailor@localhost:5432/tailor_evals
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
      VOYAGE_API_KEY: ${{ secrets.VOYAGE_API_KEY }}
      FAKE_EMBEDDINGS: "0"
    steps:
      - uses: actions/checkout@v5
      - uses: astral-sh/setup-uv@v7
        with:
          enable-cache: true
          working-directory: api
      - name: Install
        working-directory: api
        run: uv sync --locked
      # Basil's library and accepted answers are never committed. They arrive as one gzipped base64
      # secret, are written to the gitignored corpus paths, and never touch a log or an artifact.
      - name: Restore the eval corpus
        working-directory: api
        env:
          TAILOR_EVAL_CORPUS: ${{ secrets.TAILOR_EVAL_CORPUS }}
        run: uv run python -m app.evals.cli unpack-secret
      - name: Run the eval suite
        working-directory: api
        run: uv run python -m app.evals.cli run --out evals/reports/latest.json
      - name: Gate against the committed baseline
        working-directory: api
        run: uv run python -m app.evals.cli gate --report evals/reports/latest.json
      # The full report embeds every generated answer, which is Basil's material rephrased. Only the
      # aggregate numbers and the judge rationales leave the runner.
      - name: Strip generated answers from the uploaded report
        if: always()
        working-directory: api
        run: uv run python -m app.evals.cli redact --report evals/reports/latest.json --out evals/reports/summary.json
      - uses: actions/upload-artifact@v5
        if: always()
        with:
          name: eval-report
          path: api/evals/reports/summary.json
          retention-days: 30
```

The report is uploaded with `if: always()` so a failing gate still leaves the evidence attached to the run. That is the difference between "CI went red" and "here is which three cases regressed and what the judge said about them".

- [ ] **Step 3: Check the workflow files parse**

```bash
cd /Users/basilliu/Projects/tailor
python3 -c "
import sys, pathlib
try:
    import yaml
except ImportError:
    sys.exit('pyyaml not available; skip and let the push validate')
for p in pathlib.Path('.github/workflows').glob('*.yml'):
    yaml.safe_load(p.read_text())
    print('ok', p)
"
```

If `pyyaml` is not available, do not install it; GitHub validates on push and Step 4 of Task 11 will show the result.

- [ ] **Step 4: Record the secrets Basil has to set**

The eval workflow needs `ANTHROPIC_API_KEY` and `VOYAGE_API_KEY` as repository secrets. Do not attempt to set them, and never echo a key value into a log, a commit, or the pull request body. This goes on Basil's action list in Task 11.

- [ ] **Step 5: Commit**

```bash
git add .github/workflows
git commit -m "ci: run tests on every push and evals when generation changes"
```

---

### Task 10: Boundary tests and failure-mode hardening

The eval work exists to find real failure modes. This task pins the architectural boundaries the spec depends on, and then adds a test for whatever the first real eval run actually surfaced.

**Files:**
- Create: `api/tests/test_boundaries.py`
- Test: also extends `api/tests/test_draft.py`

**Interfaces:**
- Consumes: the module graph under `api/app/`.
- Produces: no new production code.

- [ ] **Step 1: Write the boundary tests**

Create `api/tests/test_boundaries.py`:

```python
import ast
import pathlib

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def _imports(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def _modules(*relative: str) -> list[pathlib.Path]:
    paths: list[pathlib.Path] = []
    for part in relative:
        paths.extend(sorted((APP / part).rglob("*.py")))
    return paths


def test_the_pipeline_never_imports_the_eval_harness():
    """Spec section 5: judge and eval failures are advisory and never block drafting.

    A one-way dependency is what makes that structural. The moment a node imports the harness, an
    eval bug can take down a real application run.
    """
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _modules("pipeline", "memory", "library", "routes", "mcp")
        if any(name.startswith("app.evals") for name in _imports(path))
    ]
    assert offenders == [], f"these modules import app.evals: {offenders}"


def test_the_eval_harness_never_imports_the_web_or_route_layer():
    """The harness must exercise the same internals the product uses, not the HTTP surface."""
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _modules("evals")
        if any(name.startswith(("app.routes", "app.main")) for name in _imports(path))
    ]
    assert offenders == [], f"these eval modules import the route layer: {offenders}"


def test_only_the_eval_harness_may_pass_a_non_default_search_mode():
    """A generation path that quietly dropped to vector-only would change what gets cited without
    anyone measuring it.

    Matched on the call site rather than on the text `mode=`, because draft.py legitimately calls
    model_dump(mode="json") and a substring check would flag it forever.
    """
    offenders = []
    for path in _modules("pipeline", "memory", "routes", "mcp"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name == "search_library" and any(kw.arg == "mode" for kw in node.keywords):
                offenders.append(path.relative_to(APP).as_posix())
    assert offenders == [], f"these modules pass a search mode: {offenders}"


def test_the_tracing_module_is_importable_without_langfuse_configured():
    from app import tracing

    tracing.reset_tracing()
    assert tracing.tracing_enabled() is False
```

- [ ] **Step 2: Run them**

Run: `cd api && uv run pytest tests/test_boundaries.py -q`
Expected: PASS. If `test_the_pipeline_never_imports_the_eval_harness` fails, a previous task wired the harness the wrong way round; fix the import, not the test.

The grounding boundary the judge audits is already pinned. `api/tests/test_draft.py` has `test_a_citation_to_an_unretrieved_entry_becomes_an_unsupported_claim` (line 186) and `test_a_fact_memory_can_never_become_a_citation` (line 570), which together cover a citation naming an entry the call never retrieved. Checked while writing this plan; do not add a third test for the same behaviour.

- [ ] **Step 3: Add a test for whatever the eval actually found**

This step is only completable after Task 11 Step 3 has run the real eval. Come back to it. When the first real run reports a case with a low grounding score, a flagged claim that should not have been flagged, or an over-limit answer, reproduce the mechanism as a deterministic unit test with a fake model client. Add the test here, not to the eval suite: eval scores never enter pytest.

If the first real run surfaces nothing, say so plainly in the commit message rather than inventing a test to fill the step.

- [ ] **Step 4: Run the full suite and commit**

```bash
cd api && uv run pytest -q && uv run ruff check
git add api/tests
git commit -m "test: pin the eval, tracing and retrieval boundaries"
```

---

### Task 11: Real eval run, calibration, documentation, and the daily gate

Nothing here is optional. A Day 6 that ends with a harness and no numbers has not delivered Day 6.

**Files:**
- Modify: `README.md`, `docs/notes/backlog.md`, `api/evals/baselines/current.json`
- Create: `docs/notes/day7-startup.md`

- [ ] **Step 1: Rebuild the stack and confirm it is healthy**

```bash
cd /Users/basilliu/Projects/tailor
docker compose up -d --build
docker compose exec -T postgres psql -U tailor -d tailor -c "select version_num from alembic_version"
docker compose logs worker --tail 20
```

Expect `0009` and a worker line reporting whether tracing is enabled. No new migration is added by this plan, so `0009` is correct.

- [ ] **Step 2: Run the retrieval eval with real embeddings**

```bash
cd api
FAKE_EMBEDDINGS=0 uv run python -m app.evals.cli retrieval --out evals/reports/retrieval.json
```

Record the real hybrid recall@5, the vector-only recall@5, and the delta. This is a README number, so paste the actual output. If the delta is negative or zero, that is a real finding about this corpus, not something to tune away: report it, look at which cases missed, and say so in the handoff.

- [ ] **Step 3: Run the full eval**

```bash
cd api
FAKE_EMBEDDINGS=0 uv run python -m app.evals.cli run --out evals/reports/latest.json
```

Start with `--limit 3` to confirm the wiring and see the real cost of one case before committing to all thirty. Then run the whole corpus. Record: per-axis means, the number of cases that failed, the number of answers with flagged claims, and the number over limit. Read three or four of the judge rationales and check whether you agree; a judge whose rationales are obviously wrong is a finding worth more than the mean it produced.

- [ ] **Step 4: Measure judge self-consistency and set the tolerance**

```bash
cd api
FAKE_EMBEDDINGS=0 uv run python -m app.evals.cli run --out evals/reports/second.json
uv run python -m app.evals.cli consistency --first evals/reports/latest.json --second evals/reports/second.json
```

The second run redrafts as well as re-judges, so it measures end-to-end run-to-run noise, which is what the gate actually has to tolerate. Take the suggested per-axis tolerance and write it into the baseline in Step 6 under a `tolerance` key. Record the measured mean absolute error per axis; it goes in the README next to the scores, because a score without its noise is half a number.

- [ ] **Step 5: Compare the two candidate judge models**

```bash
cd api
FAKE_EMBEDDINGS=0 JUDGE_MODEL=claude-opus-5 uv run python -m app.evals.cli run --out evals/reports/judge-opus.json
```

Compare the per-axis means and rationale quality against the `claude-sonnet-5` run from Step 3. This does not decide anything on its own: the deciding number is judge-human agreement in Step 7. Keep both reports so Step 7 can calibrate whichever one Basil labelled against.

- [ ] **Step 6: Establish the baseline**

```bash
cd api
uv run python -m app.evals.cli baseline --report evals/reports/latest.json
```

Then open `api/evals/baselines/current.json` and add the measured tolerance from Step 4:

```json
  "tolerance": {"grounding": 0.3, "voice": 0.4, "coverage": 0.3}
```

using the real measured numbers, not these. Verify the gate now passes against its own baseline, and that it fails when it should:

```bash
uv run python -m app.evals.cli gate --report evals/reports/latest.json
python3 -c "
import json, pathlib
p = pathlib.Path('evals/reports/degraded.json')
blob = json.loads(pathlib.Path('evals/reports/latest.json').read_text())
blob['axes']['grounding']['mean'] -= 2.0
p.write_text(json.dumps(blob))
"
uv run python -m app.evals.cli gate --report evals/reports/degraded.json; echo "exit: $?"
rm evals/reports/degraded.json
```

Expected: the first passes, the second prints a FAIL line and exits 1. A gate that cannot fail is not a gate, so do not skip the negative check.

- [ ] **Step 7: Hand the calibration to Basil**

Calibration needs Basil's labels and an agent must never write them. Run the labelling command far enough to confirm it works, then stop:

```bash
cd api && uv run python -m app.evals.cli calibrate --report evals/reports/latest.json
```

With no labels this prints the "no hand labels found" message and exits 0. That is the correct state at handoff. Put the labelling instructions on Basil's list in Step 10 and record in the handoff note that judge-human agreement is **not yet measured**. Do not write a number, an estimate, or a placeholder for it anywhere, including the README.

- [ ] **Step 8: Verify tracing against real Langfuse if keys exist**

If Basil has Langfuse keys, put them in `.env`, run `docker compose up -d worker api`, re-run one job from the dashboard, and confirm a `pipeline.run` trace appears with `node.*` children and `llm.*` generations carrying token counts. If he does not have keys, confirm the negative instead: the worker logs `tracing disabled`, the run completes normally, and no error is logged. Record which of the two you verified. Do not claim a Langfuse UI screenshot you did not take.

- [ ] **Step 9: Run every suite**

```bash
cd api && uv run pytest -q && uv run ruff check
cd ../web && npx tsc --noEmit && npx eslint . && npm run build && npx playwright test
```

Record the real counts. Expect roughly 380 backend tests and 18 Playwright cases. Do not claim completion without pasting the actual output.

- [ ] **Step 10: Update the documentation**

In `README.md`, add an "Evals" section with the real numbers from Steps 2, 3 and 4: per-axis means with their measured run-to-run noise, hybrid and vector-only recall@5 with the delta, corpus size, and judge model. State plainly that judge-human agreement is not yet measured and that the harness reports it once Basil labels. State that the eval covers the draft stage only. Add a short "Tracing" section covering the three Langfuse variables and the fact that tracing is optional. Add a "CI" section describing the two workflows and when each runs.

In `docs/notes/backlog.md`, add three entries:

1. **The library snapshot is gitignored and lives in a repo secret.** `api/evals/corpus/library_snapshot.jsonl` and `voice_samples.jsonl` hold Basil's resume material, his phone number, his personal email and his real application answers, so they are never committed; CI receives them through the `TAILOR_EVAL_CORPUS` secret. The consequence to record is maintenance, not exposure: the secret goes stale whenever `master.md` is re-imported, and `pack-secret` is how it is refreshed. The related `api/app/tailor/template.tex` contact-details item is unchanged and still open.
2. **`past_answers` was never built.** Spec section 4 names a `past_answers` table as the voice corpus; Day 4 built `edits` instead and accepted answers live in `edits.after_text`. The voice eval reads from there. Forced by any work that needs accepted answers that did not come from an edit, such as importing `content/past-applications.md`.
3. **Fact memories still cannot be injected.** Unchanged from Day 5, restated only if the existing entry does not already cover it. Do not duplicate it if it does.

Create `docs/notes/day7-startup.md` following the shape of `day6-startup.md`: what merged, where things stand, the real eval and retrieval numbers, what is configured, Day 7 scope from the spec (AWS or Railway deploy, README with eval numbers and the edit-distance graph, the demo recording), what stays out of scope, and Basil's action items. Include the Day 5 handoff's still-open MCP deployment items: `MCP_TOKEN` must be generated and persisted, the remote client needs the bearer header, and the SDK transport-security allowlist needs explicit public Host and Origin values.

Basil's action items must include, at minimum:

1. Hand-label roughly 20 cases: `cd api && uv run python -m app.evals.cli label --report evals/reports/latest.json --count 20`, then `calibrate` to see agreement. Until this happens the judge is uncalibrated and the README says so.
2. Set three repository secrets so the eval workflow can run: `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, and `TAILOR_EVAL_CORPUS`. Generate the third with `cd api && uv run python -m app.evals.cli pack-secret` and paste the output; it is the library and voice corpus, which is deliberately not in git. Refresh it whenever `master.md` is re-imported or more edits are accepted.
3. Accept more draft edits while dogfooding: the voice corpus has too few accepted answers for the voice axis to be scored, and `export-voice` refreshes it.
4. Optionally add Langfuse keys to `.env` if tracing was verified only in the negative.

- [ ] **Step 11: Commit and run the daily gate**

```bash
git add README.md docs/notes api/evals/baselines api/evals/corpus
git commit -m "docs: record the Day 6 eval numbers and the Day 7 handoff"
git push no-mistakes day6-evals-tracing-and-ci
```

One gated push covers the whole day's diff. Do not commit `api/evals/reports/`; it is gitignored. If the gate reports findings, fix them or surface them to Basil. Do not bypass the gate to avoid a finding.

- [ ] **Step 12: Open the pull request**

```bash
gh pr create --draft --title "Day 6: evals, calibration, tracing and CI" --body "..."
```

Summarise the harness, the real per-axis numbers with their measured noise, the recall@5 delta, the CI gate, and the tracing wiring. State explicitly that judge-human agreement is pending Basil's labels rather than leaving it unmentioned.

---

## Self-review against the spec

**Spec coverage.** Section 2.8 asks for roughly 30 test cases, an LLM judge on grounding, voice and JD coverage, calibration against roughly 20 hand labels with agreement reported, a separate retrieval eval reporting recall@5 for hybrid versus vector-only, and GitHub Actions failing CI on a prompt regression. The corpus is Task 2, the judge is Task 4, the runner is Task 5, calibration is Task 6, the retrieval eval is Tasks 1 and 3, and CI plus the gate are Tasks 7 and 9. Section 3's requirement that every agent run be traced in Langfuse is Task 8, wired at the run, node and generation levels. Section 5's rule that judge and eval failures never block drafting is enforced three ways: `judge_answer` never raises, `run_eval` records a failed case and continues, and `test_boundaries.py` forbids the pipeline from importing the harness at all. Section 6's separation between tests and evals is a Global Constraint and is why every new test uses a fake client. Section 9's "calibrated LLM-as-judge evals gating CI" and "hybrid RAG with a measured retrieval number" are the two headline outputs of Tasks 7 and 3.

**Day 6 scope from the startup note.** All seven bullets map to tasks: eval harness (2, 5), judge axes (4), calibration with agreement reported (6), retrieval eval with recall@5 (1, 3), CI with a failing prompt regression (7, 9), Langfuse tracing (8), and test hardening without mixing eval scores into unit tests (10, plus the Global Constraint).

**What this plan does not do.** `resume_variants` stays deferred, matching the startup note. Fact-memory injection stays blocked on claim-level validation. The eval covers the draft stage only, and the report says so in its own JSON so the limitation travels with the number. Judge-human agreement will not have a value at the end of Day 6 unless Basil labels, and Task 11 Step 7 makes reporting that absence mandatory rather than optional.

**Constraints preserved.** Every generation path still calls `search_library` with `verified_only=True`; Task 1 adds a `mode` parameter whose default is the production path and Task 10 adds a test that no generation module passes anything else. No migration is added, so the schema stays at `0009`. No `drafts` or `resume_versions` row is mutated; the eval runner creates a throwaway job and deletes it, with a test asserting the board is untouched.

**Type consistency.** `EvalCase.case_id` is the join key everywhere: `CaseOutcome.case_id`, `HandLabel.case_id`, `RetrievalCase.case_id`, and the keys of `ModeResult.per_case`. `AXES` is imported from `judge.py` by `run.py`, `calibration.py` and `cli.py` rather than re-declared. `recall_at_5` is the field name in `ModeResult` and in both the report JSON and the gate, while `k` is the parameter, and `RetrievalReport.k` records what was actually run. `check` is the pure function in `gate.py` and `gate_cmd` is its Typer command, mirroring the `save_job`/`create_job` split Day 5 used. `Usage` is the existing dataclass from `pipeline/events.py` throughout; `_usage_details` is the only place it is reshaped for Langfuse.

**Checked against the real files rather than assumed.** The 12 retrieval cases in Task 2 use `source_ref` values pulled from the live database, so they resolve. The two Cortex Labs eval cases are the live job's parsed JD verbatim. `extract`'s new `model` parameter is the minimum change that lets the judge be a different model, and every existing caller keeps its behaviour by omitting it. The `_execute_node` rewrite in Task 8 preserves the existing failure handling line for line and only adds span calls. `test_compose.py` exists and asserts things about `docker-compose.yml`, which is why Task 8 Step 10 says to read it rather than assume the edit is free.

**The soft spots left.** Three, all named rather than hidden. First, the corpus target of 30 depends on the variant entries carrying enough real requirement text; Task 2 Step 8 says to accept fewer rather than fabricate, and `case_count` in the report means the number can never be overstated. Second, `_run_one` re-runs `search_library` to recover the entries the draft node saw, which is correct only because retrieval is deterministic for a fixed embedder and library; if that ever stops being true, `draft_node` has to return its retrieval results instead. Third, the gate's default tolerance of 0.3 is a placeholder until Task 11 Step 4 measures real noise, and the baseline file carries the measured value under `tolerance` so the placeholder cannot silently survive.

## Rough shape of the day

Task 1 is thirty minutes. Task 2 is the long pole of the morning at roughly two hours, almost all of it writing the case corpus by hand, and it is worth the time because everything downstream is arithmetic over it. Tasks 3 through 5 are the harness proper, roughly two and a half hours, and they are pure code with fast tests. Task 6 is an hour. Task 7 is an hour and a half. Task 8 is the afternoon's second half at roughly two hours, most of it in the wiring rather than the wrapper. Task 9 is thirty minutes of YAML plus however long the first red CI run takes to diagnose. Task 10 is thirty minutes plus whatever the real eval surfaces.

If the day runs long, the cut line is the corpus size, not the harness: run Task 11 against 15 cases rather than 30, record the real count, and leave adding cases on Basil's list. Do not cut Task 6, because an uncalibrated judge is the exact thing the spec added calibration to avoid, and do not cut Task 11, because a day that ends without real numbers has produced a harness rather than an eval.
