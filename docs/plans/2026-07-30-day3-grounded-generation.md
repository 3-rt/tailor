# Day 3: Grounded Tailoring and Drafting Implementation Plan

**Status: APPROVED by Basil, 2026-07-30. Execute as written.**

## Start here

You have been sent to execute this plan. Do not re-plan it, do not brainstorm, and do not ask Basil to approve it again; he already has. If you disagree with something in it, follow rule 2 in the execution protocol below.

Read this file and nothing else first. `docs/CONTEXT.md`, `docs/specs/`, and `docs/notes/backlog.md` have already been distilled into this document, and re-reading them costs tokens for no new information.

Your first two actions, in order:

```bash
git checkout -b day3-grounded-generation
cd api && uv run pytest -q          # confirm the baseline is green before you touch anything
```

Then start at Task 1, Step 1, and work top to bottom.

**Preconditions were verified on 2026-07-30 and need no re-checking.** `.env` holds working `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `GITHUB_TOKEN` and `GITHUB_LIBRARY_REPO`; `core.hooksPath` points at `.githooks` so the origin-push block is live; the `no-mistakes` remote is configured; Docker is up with roughly 34GB free; `~/Documents/Resumes/Basil_liu_Resume.tex` and `content/master.md` are both present. The Compose stack was left running, so `docker compose ps` may already show postgres, redis, api and worker up. If your baseline test run fails for an environment reason, that is a blocker, not something to work around.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Implementation record:** The task snippets preserve the approved starting point. Current runtime contracts are owned by the implementation and its tests, including review fixes made after each task commit.

**Goal:** A run that already has a parsed JD and a research brief goes on to select verified library entries, produce a bullet plan whose every bullet carries the library entry it came from, render and compile a tailored resume PDF, and draft an answer to every application question with per-claim citations, refusing to state anything it cannot ground.

**Architecture:** Two new LangGraph nodes extend the Day 2 chain to `ingest -> research -> tailor -> draft`. Both are deterministic Python around focused structured-output Claude calls, and both retrieve from the library with the existing hybrid RRF search restricted to verified entries. Grounding is enforced in code, not by asking the model nicely: a bullet whose `entry_id` was not in the retrieved set is dropped, and a bullet containing a number that does not appear in its source entry is dropped. The tailor node renders a vendored copy of Basil's own LaTeX template and compiles it with `pdflatex` in the worker container; a compile failure ships the `.tex` plus the bullet plan rather than failing the run. Two retrieval prerequisites land first, because citations are only meaningful if library entries are small enough to point at: the chunker gains sub-heading and per-bullet splitting, and the GitHub connector drops setup documentation.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, LangGraph, Redis, the Anthropic SDK (`claude-opus-5`), Voyage embeddings, TeX Live `pdflatex`, pytest, Next.js 16 (App Router).

## Global Constraints

Every task's requirements implicitly include this section.

### Claude API

- Model ID is exactly `claude-opus-5`. Never append a date suffix.
- `temperature`, `top_p`, `top_k`, and `thinking: {type: "enabled", budget_tokens: N}` all return 400 on `claude-opus-5`. Never send them.
- Thinking is ON by default on `claude-opus-5`, and `max_tokens` caps thinking plus response text together. Size `max_tokens` with headroom.
- Effort goes inside `output_config` as `{"effort": "low"|"medium"|"high"|"xhigh"|"max"}`, never top-level. `extract()` in `app/pipeline/llm.py` already takes an `effort` argument; pass it explicitly for the new calls rather than relying on its `low` default.
- Check `response.stop_reason == "refusal"` before reading `response.content` on every Claude call. `extract()` already does this; do not add a second unconditional read anywhere.
- **Do not write self-verification instructions into prompts.** `claude-opus-5` verifies its own work unprompted, and phrases like "double-check your answer", "re-verify before responding", or "include a final verification step" cause over-verification and burn tokens for nothing. This inverts the usual prompting advice and is deliberate.
- Keep prompts scoped. `claude-opus-5` expands task scope and writes longer than prior models unless told not to; every new prompt in this plan states its output limits explicitly.

### Grounding

- A resume bullet or draft citation may only reference a library entry that was actually returned by the retrieval call that fed that generation. An `entry_id` outside that set is a hallucination and is dropped in code, never repaired by asking the model again.
- Draft and tailor retrieval is **verified-only**. Auto-ingested GitHub entries are not citable until Basil approves them (spec section 4).
- A claim with no source is flagged, not invented (spec section 2.4). Flagged material is recorded on the row and surfaced; it is never silently deleted and never silently kept as if sourced.

### Repo rules

- No em dashes anywhere, in code comments, docstrings, or prose. Use a plain dash.
- Markdown prose paragraphs stay on one physical line.
- Tests must not make real network calls. Every Claude call and every embedding call in tests goes through an injected fake.
- `cd api && uv run pytest -q` and `uv run ruff check .` must both pass at every task boundary. Do not run `ruff format` (the repo has not adopted it; see docs/notes/backlog.md).
- Never push to origin. One gated push at the end of the day (see Day 3 close-out).

---

## Execution protocol

Carried forward from Day 2 at Basil's instruction: execute this plan **inline in a single session, with no subagents**. He does not care how long it takes; he does care about token cost. **Optimize for tokens, not speed.**

**Never call the Agent tool for any task in this plan.** A subagent starts cold and re-derives context that is already written down here, which is the expensive path. Type the code that is already in this document.

### Working rules

1. **One task at a time, top to bottom.** Do not read ahead to later tasks. Do not batch tasks.
2. **This plan is the source of truth for the code.** Write what is written here rather than re-deriving or improving it mid-flight. If a piece of it is genuinely wrong, fix it, note the fix in one line of the commit body, and keep going.
3. **Read narrowly.** Open only the file you are about to edit, and use `offset`/`limit` when you need one region of a long file. Never re-read a file you just edited; `Edit` fails loudly if it did not apply.
4. **Do not re-read the background docs.** `docs/CONTEXT.md`, `docs/specs/`, `docs/notes/backlog.md`, and the `claude-api` skill have already been distilled into Global Constraints above and into each task. Re-reading them buys nothing and costs a lot.
5. **Run the narrowest check that proves the step**: `cd api && uv run pytest tests/test_<name>.py -q`. Run the full suite and `ruff check .` only at a task's final step.
6. **Keep command output small.** Pipe noisy commands through `tail`. Never `cat` a file to read it; use the Read tool.
7. **Batch independent tool calls** into one message.
8. **Keep prose short.** At most two sentences to the user per completed task. No narration between steps, no restating the plan back.
9. **Tick the checkbox** (`- [ ]` to `- [x]`) as you finish each step, and include the plan file in that task's commit. This is the resume mechanism, so do not skip it.
10. **Commit at every task boundary**, using the commit command written in the task. Never leave a task half-committed.
11. **Do not push to origin.** One gated push at the end of the day.

### If you are resuming a compacted or fresh session

Read `docs/notes/day3-startup.md`, then this file. The first unticked `- [ ]` is the next step; everything above it is committed and working. Run `cd api && uv run pytest -q` once to confirm the baseline is green, then continue from that step. Do not restart from Task 1 and do not re-verify completed tasks.

### If you get blocked

Stop. Write what you tried and what failed into `docs/notes/day3-blockers.md`, commit it, and say so in one sentence. Do not retry the same failing approach more than twice, and do not go exploring for a workaround. Basil will read the blocker file when he is back.

### Branch

Work on `day3-grounded-generation`, branched from `main` at `40acd3c`:

```bash
git checkout -b day3-grounded-generation
```

---

## Decisions already made, do not relitigate

- **GitHub connector: filter, do not cut.** Basil chose relevance filtering over the spec's sanctioned master.md-only cut (2026-07-30). `3-rt/solpredict` is added after the filter lands, in Task 11.
- **Bullet policy: select and reword, entry-grounded.** Basil chose per-bullet provenance over free synthesis (2026-07-30). Every bullet carries the `entry_id` it came from, and a validator rejects bullets whose `entry_id` was not retrieved or whose numbers do not survive from the source.
- **`pdflatex`, not tectonic. Basil approved this deviation explicitly on 2026-07-30 after being shown both options.** The spec named tectonic, but Basil's template opens with `\input{glyphtounicode}` and `\pdfgentounicode=1`, which are pdfTeX primitives. Tectonic is XeTeX-based and would fail on both. Those two lines are what makes the PDF's text extract cleanly in an ATS, so dropping them to satisfy the spec's tool choice would damage the actual product. Verified 2026-07-30: `python:3.12-slim` plus `texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended` compiles the unmodified template to a 1-page 112KB PDF, exit 0, matching Basil's own build. The image grows from roughly 200MB to 939MB, which is the price.
- **Local artifact storage.** Compiled PDFs go to a bind-mounted `data/artifacts/<job_id>/` directory, and `resume_versions.pdf_path` stores the path relative to that root so the value survives a container path change. S3 is a Day 7 deploy concern.

## Deliberately out of scope today

Resume variants and the tailor-fresh-versus-attach mode switch (needs the Day 4 UI to pick a mode), the `profile_facts` store, the `past_answers` voice corpus, memory retrieval feeding drafts (Day 5, that is where the loop closes), the kanban dashboard and review editor (Day 4), evals and Langfuse (Day 6). `master.md` content pruning stays Basil's own task. The silent library wipe on an unreachable private repo and Ruff formatting adoption remain deferred.

---

### Task 1: chunk the library at citation granularity

**Files:**
- Modify: `api/app/library/chunker.py` (rewrite)
- Test: `api/tests/test_chunker.py` (extend)

**Interfaces:**
- Consumes: nothing new.
- Produces: `chunk_markdown(text: str, source_prefix: str) -> list[Chunk]` with the same signature and the same `Chunk(title, content, source_ref)` shape as today, but finer output. `Chunk` stays importable from `app.library.chunker` for `importer.py` and `github.py`.

Today the chunker splits on `##` only, so `master.md` yields 7 entries and the units that matter are trapped inside them: `backlog-notes` is 34,365 characters holding every personal-color story, `experience` is 20,014 characters holding BMO and Siemens together, `projects` is 11,055 characters holding all six projects. A citation reading `master.md#projects` cannot tell a reader which project a claim came from, which breaks the grounded-citation promise in spec section 2.4, and with 7 chunks total Day 6's recall@5 would be close to meaningless.

Two new rules. A `##` section carrying `###` subsections becomes one chunk per subsection. A long `##` section that is really a list of separate items becomes one chunk per top-level bullet. Everything else stays whole, so `## Skills` (five bullets, roughly 1.2K characters) is not shredded into five uncitable fragments.

Sub-chunk refs are parent-prefixed (`master.md#projects-lattice`, `master.md#backlog-notes-summerhacks-2026`) so a citation names both the section and the subject. Changing the slug scheme changes every `source_ref`, but `sync_chunks` deletes stale refs under the prefix, so the re-import in Task 11 replaces the old rows cleanly rather than orphaning them.

- [ ] **Step 1: Write the failing tests**

Replace the whole of `api/tests/test_chunker.py` with:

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

NESTED = """## Projects

### Lattice - *TypeScript, Node.js, Express*
*Mar 2026 - Present*

- Built a relay server routing tasks across agents with a Thompson Sampling router
- Shipped a dashboard streaming live agent activity over SSE with full event replay

### SolPredict - *Python, PyTorch, scikit-learn*
*Mar 2026*

- Trained models reaching 0.75 test R2 on the 1,128 molecule ESOL benchmark dataset
"""

LISTY = "## Backlog / Notes\n\nDrop anything worth remembering here and we polish it later on.\n\n" + "".join(
    f"- **Item number {i} (confirmed 2026-07-26).** {'filler prose ' * 60}\n"
    "  - a nested sub-bullet that must not become its own chunk\n"
    for i in range(5)
)


def test_chunks_by_heading():
    titles = [c.title for c in chunk_markdown(DOC, source_prefix="master.md")]
    assert titles == ["intro", "Lattice", "SolPredict"]


def test_drops_tiny_sections():
    assert all(c.title != "Tiny" for c in chunk_markdown(DOC, source_prefix="master.md"))


def test_source_refs_stable_and_unique():
    refs = [c.source_ref for c in chunk_markdown(DOC, source_prefix="master.md")]
    assert refs == ["master.md#intro", "master.md#lattice", "master.md#solpredict"]
    assert len(set(refs)) == len(refs)


def test_duplicate_titles_get_suffixes():
    doc = "## Role\n" + ("a" * 50) + "\n## Role\n" + ("b" * 50)
    refs = [c.source_ref for c in chunk_markdown(doc, source_prefix="x.md")]
    assert refs == ["x.md#role", "x.md#role-2"]


def test_content_keeps_heading_and_bullets():
    lattice = next(c for c in chunk_markdown(DOC, source_prefix="master.md") if c.title == "Lattice")
    assert lattice.content.startswith("## Lattice")
    assert "Thompson Sampling" in lattice.content


def test_subheadings_become_separate_chunks():
    chunks = chunk_markdown(NESTED, source_prefix="master.md")
    assert [c.title for c in chunks] == ["Lattice", "SolPredict"]
    assert [c.source_ref for c in chunks] == ["master.md#projects-lattice", "master.md#projects-solpredict"]


def test_subheading_chunk_carries_parent_and_own_body():
    lattice = next(c for c in chunk_markdown(NESTED, source_prefix="master.md") if c.title == "Lattice")
    assert lattice.content.startswith("## Projects\n### Lattice")
    assert "Thompson Sampling" in lattice.content
    assert "ESOL" not in lattice.content, "a project chunk must not carry a sibling project's claims"


def test_long_bullet_list_splits_per_item():
    chunks = chunk_markdown(LISTY, source_prefix="master.md")
    items = [c for c in chunks if c.title.startswith("Item number")]
    assert len(items) == 5
    assert items[0].source_ref == "master.md#backlog-notes-item-number-0"
    assert "filler prose" in items[0].content
    assert "Item number 1" not in items[0].content


def test_bullet_split_keeps_nested_bullets_with_their_item():
    items = [c for c in chunk_markdown(LISTY, source_prefix="master.md") if c.title.startswith("Item")]
    assert all("nested sub-bullet" in c.content for c in items)


def test_short_bullet_section_stays_whole():
    doc = "## Skills\n" + "".join(f"- **Group {i}:** one, two, three, four, five\n" for i in range(5))
    chunks = chunk_markdown(doc, source_prefix="master.md")
    assert [c.title for c in chunks] == ["Skills"]
    assert "Group 4" in chunks[0].content


def test_slug_drops_heading_detail_tail():
    doc = "## Projects\n\n### Hermes - *React, Electron, Stagehand, Gemini, Groq, BrowserBase*\n" + ("body text " * 20)
    chunk = chunk_markdown(doc, source_prefix="master.md")[0]
    assert chunk.title == "Hermes"
    assert chunk.source_ref == "master.md#projects-hermes"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_chunker.py -q`
Expected: the five new tests fail (a single `Projects` chunk, a single `Backlog / Notes` chunk); the five original tests still pass.

- [ ] **Step 3: Rewrite the chunker**

Replace the whole of `api/app/library/chunker.py` with:

```python
import re
from dataclasses import dataclass

MIN_CHUNK_CHARS = 40
# A section this long holds independent subjects rather than one. master.md's Backlog / Notes is 34k
# characters of separate stories, and a citation reading `master.md#backlog-notes` tells a reader
# nothing about which story a claim came from.
BULLET_SPLIT_MIN_CHARS = 3000
BULLET_SPLIT_MIN_ITEMS = 4
# Slugs are citation identifiers, so they stay readable rather than reproducing a whole heading
# including its tech-stack tail.
SLUG_MAX_WORDS = 8

_H2 = re.compile(r"^## +", re.MULTILINE)
_H3 = re.compile(r"^### +", re.MULTILINE)
# Column-anchored on purpose: a wrapped continuation line and a nested sub-bullet are both indented,
# and neither starts a new item.
_BULLET = re.compile(r"^- +", re.MULTILINE)
_BULLET_LEAD = re.compile(r"^- +")
_BOLD_LEAD = re.compile(r"^\*\*(.+?)\*\*", re.DOTALL)
# The detail tail of a heading or bullet lead: a dash-delimited clause or a parenthetical aside.
# The em and en dash characters appear here because master.md's own headings use them; this is input
# data the pattern has to match, not prose, so the no-em-dash house rule does not apply to it.
_DETAIL = re.compile(r"\s+[—–-]\s+|\s+\(")
_EMPHASIS = re.compile(r"[*`_]")


@dataclass(frozen=True)
class Chunk:
    title: str
    content: str
    source_ref: str


def _short_title(text: str) -> str:
    """The human name at the head of a heading or bullet, without its trailing detail.

    A bullet leads with bolded text and a heading leads with a plain name, so both reduce to the
    first line up to the first dash clause or parenthetical.
    """
    text = text.strip()
    bold = _BOLD_LEAD.match(text)
    candidate = bold.group(1) if bold else text.split("\n", 1)[0]
    head = _DETAIL.split(candidate, maxsplit=1)[0]
    head = _EMPHASIS.sub("", head).strip().rstrip(".,:;")
    return head or candidate.strip()


def _slug(text: str) -> str:
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", text.lower()).split() if w]
    return "-".join(words[:SLUG_MAX_WORDS]) or "section"


def _sections(text: str) -> list[tuple[str, str]]:
    """(heading, body) per `##` section, with any preamble first under the name `intro`."""
    parts = _H2.split(text)
    out = [("intro", parts[0].strip())]
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        out.append((heading.strip(), body.strip()))
    return out


def _by_subheading(body: str) -> list[tuple[str, str]] | None:
    """(title source, body) per `###` subsection, or None when the section has none.

    A leading title source of "" marks the section's own preamble, which belongs to the parent.
    """
    if not _H3.search(body):
        return None
    parts = _H3.split(body)
    out: list[tuple[str, str]] = []
    if parts[0].strip():
        out.append(("", parts[0].strip()))
    for part in parts[1:]:
        heading, _, sub = part.partition("\n")
        out.append((heading.strip(), f"### {heading.strip()}\n{sub.strip()}"))
    return out


def _by_bullet(body: str) -> list[tuple[str, str]] | None:
    """(title source, body) per top-level bullet, or None when this is not a list of separate items."""
    if len(body) < BULLET_SPLIT_MIN_CHARS:
        return None
    starts = [m.start() for m in _BULLET.finditer(body)]
    if len(starts) < BULLET_SPLIT_MIN_ITEMS:
        return None
    out: list[tuple[str, str]] = []
    if body[: starts[0]].strip():
        out.append(("", body[: starts[0]].strip()))
    bounds = starts + [len(body)]
    for start, end in zip(bounds, bounds[1:]):
        item = body[start:end].strip()
        out.append((_BULLET_LEAD.sub("", item), item))
    return out


def chunk_markdown(text: str, source_prefix: str) -> list[Chunk]:
    """One chunk per retrievable subject.

    A `##` section carrying `###` subsections becomes one chunk per subsection, and a long section
    that is really a list of separate items becomes one chunk per top-level bullet. Anything else
    stays whole, so a short list like `## Skills` is not shredded into uncitable fragments. Sub-chunk
    refs are parent-prefixed so a citation names both the section and the subject.
    """
    chunks: list[Chunk] = []
    seen: dict[str, int] = {}

    def add(title: str, content: str, slug: str) -> None:
        if len(content) < MIN_CHUNK_CHARS:
            return
        seen[slug] = seen.get(slug, 0) + 1
        ref = f"{source_prefix}#{slug}" if seen[slug] == 1 else f"{source_prefix}#{slug}-{seen[slug]}"
        chunks.append(Chunk(title=title, content=content, source_ref=ref))

    for heading, body in _sections(text):
        if heading == "intro":
            add("intro", body, "intro")
            continue
        parent_title = _short_title(heading)
        parent_slug = _slug(parent_title)
        parts = _by_subheading(body) or _by_bullet(body)
        if parts is None:
            add(parent_title, f"## {heading}\n{body}", parent_slug)
            continue
        for title_source, sub_body in parts:
            if not title_source:
                add(parent_title, f"## {heading}\n{sub_body}", parent_slug)
                continue
            title = _short_title(title_source)
            add(title, f"## {heading}\n{sub_body}", f"{parent_slug}-{_slug(title)}")
    return chunks
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_chunker.py -q`
Expected: PASS, 11 tests.

- [ ] **Step 5: Confirm the real corpus splits the way it should**

This is a one-off sanity check on Basil's actual content, not a test. Run:

```bash
cd api && uv run python -c "
from pathlib import Path
from app.library.chunker import chunk_markdown
cs = chunk_markdown(Path.home().joinpath('Documents/Resumes/content/master.md').read_text(), 'master.md')
print(len(cs), 'chunks, max', max(len(c.content) for c in cs), 'chars')
for c in cs[:40]: print(f'{len(c.content):6d}  {c.source_ref}')
"
```

This exact algorithm was run against `master.md` while this plan was being written, so the numbers below are measured rather than estimated. Expected: **31 chunks** with unique refs, the largest **12,151 characters**, the smallest 197.

Each project and each job is independently addressable: `master.md#projects-lattice`, `master.md#projects-solpredict`, `master.md#experience-database-activity-monitoring-governance-analyst`, and one ref per Backlog item such as `master.md#backlog-notes-personal-color-old-school-gym-find`.

Two results that look wrong and are not, so do not "fix" them:

- The BMO experience entry is still 12,151 characters. It is one job, and further splitting would separate its resume bullets from the stories that explain them. A citation naming that ref already tells a reader exactly which job a claim came from, which is what spec section 2.4 asks for, and a larger source entry makes the number-survival check in Task 8 stronger rather than weaker.
- `master.md#backlog-notes` exists at 197 characters. That is the section's own preamble, kept under the parent ref because it belongs to no single item.

If you get a materially different count, the chunker does not match what is written above; re-read it against the code in Step 3 rather than tuning the thresholds by trial and error.

- [ ] **Step 6: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/library/chunker.py api/tests/test_chunker.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: chunk the library at subheading and per-item granularity"
```

---

### Task 2: filter setup documentation out of the GitHub connector

**Files:**
- Modify: `api/app/library/github.py`
- Test: `api/tests/test_github.py` (extend)

**Interfaces:**
- Consumes: `Chunk` and `chunk_markdown` from Task 1.
- Produces: `import_github(session, embedder, repo, client=None) -> ImportStats` unchanged in signature, now dropping non-substantive chunks before embedding.

The connector imported setup documentation rather than engineering substance: `Step 2: Get the device token`, `Troubleshooting`, `Prerequisites` three times, `Step 4: Start Lattice`. Roughly 5 of 30 entries were useful. Setup instructions say nothing about Basil's contribution and are actively misleading as citation sources for an application answer.

The filter matches the chunk's ref slug rather than its title, because after Task 1 a subsection under `## Setup` carries a parent-prefixed slug (`setup-get-the-device-token`) whose own title (`Get the device token`) looks innocuous. Matching the slug catches both the section and everything under it. This filter is a noise reducer, not a safety boundary: the real backstop is that GitHub entries are imported unverified and are not citable until Basil approves them.

- [ ] **Step 1: Write the failing test**

Append to `api/tests/test_github.py`:

```python
NOISY_README = """## Architecture
Workers pull jobs from a durable queue and persist run state to Postgres on every node boundary.

## Prerequisites
You need Node 22 and a running Postgres instance before any of the following will work at all.

## Setup

### Step 2: Get the device token
Open the settings page, copy the device token, and paste it into your local environment file.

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
    assert titles == {"Architecture", "Tech Stack"}


def test_filter_reaches_subsections_of_a_skipped_section(session):
    import_github(session, FakeEmbedder(), "o/r", client=noisy_client())
    refs = [r.source_ref for r in session.execute(select(LibraryEntry)).scalars().all()]
    assert not any("get-the-device-token" in ref for ref in refs)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_github.py -q`
Expected: FAIL, the imported titles include `Prerequisites`, `Step 2` and `Troubleshooting`.

- [ ] **Step 3: Add the filter**

In `api/app/library/github.py`, add `import re` at the top of the imports, then add above `fetch_repo_docs`:

```python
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
```

Then replace the body of `import_github`:

```python
def import_github(
    session: Session, embedder: Embedder, repo: str, client: httpx.Client | None = None
) -> ImportStats:
    chunks: list[Chunk] = []
    for path, text in fetch_repo_docs(repo, client):
        chunks.extend(c for c in chunk_markdown(text, source_prefix=f"{repo}/{path}") if is_substantive(c))
    return sync_chunks(session, embedder, chunks, source="github_repo", verified=False, ref_prefix=f"{repo}/")
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_github.py -q`
Expected: PASS. The pre-existing `test_import_github_is_unverified` still expects `imported == 2`, and the fixture's `Overview` and `Architecture` sections both survive the filter, so it stays green.

- [ ] **Step 5: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/library/github.py api/tests/test_github.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: skip setup and troubleshooting sections when importing GitHub docs"
```

---

### Task 3: retrieval that can be cited and can be trusted

**Files:**
- Modify: `api/app/library/search.py`
- Modify: `api/app/main.py:20-22`
- Modify: `api/app/cli.py:63-69`
- Test: `api/tests/test_search.py` (extend)

**Interfaces:**
- Consumes: nothing new.
- Produces: `SearchResult(entry_id: str, source_ref: str, title: str, content: str, source: str, verified: bool, score: float)` and `search_library(session, embedder, query: str, *, k: int = 8, verified_only: bool) -> list[SearchResult]`. Both the tailor node and the draft node depend on this exact shape.

Three changes, all forced by citations. Results must carry `source_ref`, because that is the human-readable thing a citation points at. Results must carry full `content` rather than a 300 character snippet, because the generation prompt needs the whole entry. And callers must state whether unverified entries are allowed, because drafts may only cite verified ones.

`verified_only` is keyword-only with **no default**. Every call site has to say what it wants. A default here would be a latent bug: the wrong one silently lets an unapproved GitHub entry become a citation in a real application.

- [ ] **Step 1: Write the failing tests**

Append to `api/tests/test_search.py`:

```python
def seed_mixed(session):
    seed(session)
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Draft Repo", "## Draft Repo\nMulti agent orchestration notes pulled from a public repository.", "o/r/README.md#draft-repo")],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )


def test_verified_only_excludes_unapproved_entries(session):
    seed_mixed(session)
    results = search_library(session, FakeEmbedder(), "multi agent orchestration", verified_only=True)
    assert results, "the verified corpus should still match"
    assert all(r.verified for r in results)
    assert all(r.title != "Draft Repo" for r in results)


def test_unverified_entries_are_reachable_when_asked_for(session):
    seed_mixed(session)
    results = search_library(session, FakeEmbedder(), "multi agent orchestration", k=20, verified_only=False)
    assert any(r.title == "Draft Repo" for r in results)


def test_results_carry_source_ref_and_full_content(session):
    seed(session)
    lattice = next(
        r for r in search_library(session, FakeEmbedder(), "orchestration", verified_only=False)
        if r.title == "Lattice"
    )
    assert lattice.source_ref == "master.md#lattice"
    assert lattice.content.startswith("## Lattice")
    assert "DAG workflows" in lattice.content
```

Update the two existing calls in that file to pass the new argument: `search_library(session, FakeEmbedder(), "multi agent orchestration router", verified_only=False)`, `search_library(session, FakeEmbedder(), "Stagehand", verified_only=False)`, `search_library(session, FakeEmbedder(), "telemetry", k=30, verified_only=False)` and `search_library(session, FakeEmbedder(), "project", k=2, verified_only=False)`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_search.py -q`
Expected: FAIL with `TypeError: search_library() got an unexpected keyword argument 'verified_only'`.

- [ ] **Step 3: Rewrite the search module**

Replace the whole of `api/app/library/search.py` with:

```python
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

RRF_K = 60
CANDIDATES = 20

# The verified filter sits inside both candidate CTEs rather than on the outer query. Filtering after
# the fact would let unverified rows consume candidate slots and silently shrink the pool the ranking
# actually sees.
SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
    FROM library_entries
    WHERE NOT CAST(:verified_only AS boolean) OR verified
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :cand
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, plainto_tsquery('english', :q)) DESC) AS r
    FROM library_entries
    WHERE tsv @@ plainto_tsquery('english', :q)
      AND (NOT CAST(:verified_only AS boolean) OR verified)
    ORDER BY r
    LIMIT :cand
)
SELECT e.id, e.source_ref, e.title, e.content, e.source, e.verified,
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
    source_ref: str
    title: str
    content: str
    source: str
    verified: bool
    score: float


def search_library(
    session: Session,
    embedder: Embedder,
    query: str,
    *,
    k: int = 8,
    verified_only: bool,
) -> list[SearchResult]:
    """Hybrid RRF search over the library.

    `verified_only` is deliberately required. Drafts may only cite entries Basil has approved, and a
    default here would eventually let an unapproved GitHub entry become a citation in a real
    application without anyone choosing that.
    """
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL),
        {
            "qvec": str(qvec),
            "q": query,
            "cand": CANDIDATES,
            "rrf": RRF_K,
            "k": k,
            "verified_only": verified_only,
        },
    ).all()
    return [
        SearchResult(str(r.id), r.source_ref, r.title, r.content, r.source, r.verified, float(r.score))
        for r in rows
    ]
```

- [ ] **Step 4: Update the two call sites**

In `api/app/main.py`, drop the `from dataclasses import asdict` import and replace `library_search`:

```python
@app.get("/library/search")
def library_search(
    q: str, k: int = 8, verified_only: bool = False, session: Session = Depends(get_session)
) -> list[dict]:
    """Debug view over the library. Defaults to showing unverified entries too, unlike the pipeline."""
    return [
        {
            "entry_id": r.entry_id,
            "source_ref": r.source_ref,
            "title": r.title,
            "snippet": r.content[:300],
            "source": r.source,
            "verified": r.verified,
            "score": r.score,
        }
        for r in search_library(session, get_embedder(), q, k=k, verified_only=verified_only)
    ]
```

In `api/app/cli.py`, replace the `search` command:

```python
@cli.command("search")
def search(query: str, verified_only: bool = typer.Option(False, "--verified-only")):
    """Hybrid search over the library."""
    with SessionLocal() as session:
        for r in search_library(session, get_embedder(), query, verified_only=verified_only):
            flag = "" if r.verified else "  [UNVERIFIED]"
            typer.echo(f"{r.score:.4f}  {r.source_ref}  {r.title}{flag}")
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_search.py tests/test_cli.py -q`
Expected: PASS. `test_search_endpoint_shape` still asserts `snippet`, which the endpoint still emits.

- [ ] **Step 6: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/library/search.py api/app/main.py api/app/cli.py api/tests/test_search.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: search returns source refs and full content, callers state verified-only"
```

---

### Task 4: resume_versions and drafts tables

**Files:**
- Create: `api/alembic/versions/0003_resume_versions_and_drafts.py`
- Modify: `api/app/models.py` (append after `Event`)
- Modify: `api/app/config.py` (add `artifacts_dir`)
- Modify: `api/tests/conftest.py:37` (truncate the new tables between tests)
- Test: `api/tests/test_models.py` (append)

**Interfaces:**
- Consumes: `Base`, `Job` from `app.models`.
- Produces: `ResumeVersion` (columns `id: uuid`, `job_id: uuid`, `plan: dict`, `tex: str`, `pdf_path: str | None`, `compile_error: str | None`, `created_at`) and `Draft` (columns `id: uuid`, `job_id: uuid`, `question: str`, `word_limit: int | None`, `char_limit: int | None`, `answer: str`, `citations: list`, `unsupported_claims: list`, `over_limit: bool`, `version: int`, `created_at`). Also `settings.artifacts_dir: str`.

`pdf_path` stores a path relative to `settings.artifacts_dir` rather than an absolute one, so the value keeps working when the same row is read from the API container, the worker container, and a laptop. A row with a null `pdf_path` and a non-null `compile_error` is the documented spec section 5 fallback: ship the `.tex` plus the bullet plan and flag it for manual compilation.

Both tables allow many rows per job because a re-run should produce a new version rather than overwrite the last one. There is no duplicate-row hazard on a crash-and-resume: the node flushes its insert and `_execute_node` commits the insert, the checkpoint and the event together, so either all three land or none do.

- [ ] **Step 1: Write the failing test**

Append to `api/tests/test_models.py`:

```python
def test_resume_version_round_trip(session):
    job = Job(status="tailoring", source_kind="text", source_value="Senior Engineer at Acme")
    session.add(job)
    session.flush()

    session.add(
        ResumeVersion(
            job_id=job.id,
            plan={"roles": [{"title": "Engineer", "bullets": [{"text": "Shipped X", "entry_id": "e1"}]}]},
            tex="\\documentclass{article}",
            pdf_path=f"{job.id}/resume.pdf",
        )
    )
    session.commit()

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.plan["roles"][0]["bullets"][0]["entry_id"] == "e1"
    assert row.pdf_path.endswith("resume.pdf")
    assert row.compile_error is None


def test_resume_version_records_a_compile_failure_without_a_pdf(session):
    """A LaTeX failure ships the tex plus the plan and flags it, rather than losing the run."""
    job = Job(status="drafting", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()

    session.add(ResumeVersion(job_id=job.id, plan={}, tex="broken", compile_error="! Undefined control sequence."))
    session.commit()

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.pdf_path is None
    assert "Undefined control sequence" in row.compile_error


def test_draft_round_trip(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()

    session.add(
        Draft(
            job_id=job.id,
            question="Why do you want to work here?",
            word_limit=200,
            answer="Because I have shipped agent tooling.",
            citations=[{"claim": "shipped agent tooling", "entry_id": "e1", "source_ref": "master.md#projects-lattice"}],
            unsupported_claims=["I have used your product for years"],
        )
    )
    session.commit()

    row = session.scalars(select(Draft).where(Draft.job_id == job.id)).one()
    assert row.citations[0]["source_ref"] == "master.md#projects-lattice"
    assert row.unsupported_claims == ["I have used your product for years"]
    assert row.char_limit is None
    assert row.over_limit is False
    assert row.version == 1


def test_artifacts_survive_a_job_delete_only_by_cascade(session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(ResumeVersion(job_id=job.id, plan={}, tex="x"))
    session.add(Draft(job_id=job.id, question="q", answer="a"))
    session.commit()

    session.delete(job)
    session.commit()

    assert session.scalars(select(ResumeVersion)).all() == []
    assert session.scalars(select(Draft)).all() == []
```

Extend the existing `app.models` import at the top of that file to include `Draft` and `ResumeVersion`.

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd api && uv run pytest tests/test_models.py -q`
Expected: FAIL with `ImportError: cannot import name 'ResumeVersion' from 'app.models'`.

- [ ] **Step 3: Add the migration**

Create `api/alembic/versions/0003_resume_versions_and_drafts.py`:

```python
"""resume versions and drafts"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resume_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("tex", sa.Text(), nullable=False),
        # Null pdf_path with a non-null compile_error is the spec section 5 fallback: ship the tex
        # plus the bullet plan and flag it for manual compilation.
        sa.Column("pdf_path", sa.Text(), nullable=True),
        sa.Column("compile_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resume_versions_job_id", "resume_versions", ["job_id"])

    op.create_table(
        "drafts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("word_limit", sa.Integer(), nullable=True),
        sa.Column("char_limit", sa.Integer(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("citations", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("unsupported_claims", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("over_limit", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_drafts_job_id", "drafts", ["job_id"])


def downgrade() -> None:
    op.drop_table("drafts")
    op.drop_table("resume_versions")
```

- [ ] **Step 4: Add the models and the artifacts setting**

Append to `api/app/models.py`:

```python
class ResumeVersion(Base):
    """One tailored resume for one job: the plan behind it, the .tex, and the compiled PDF.

    `pdf_path` is relative to `settings.artifacts_dir` so the same row reads correctly from the API
    container, the worker container, and a laptop.
    """

    __tablename__ = "resume_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"))
    plan: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    tex: Mapped[str] = mapped_column(Text)
    pdf_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    compile_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Draft(Base):
    """One answer to one application question, with the library entry behind each factual claim."""

    __tablename__ = "drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    word_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    answer: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    unsupported_claims: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    over_limit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

In `api/app/config.py`, add one field to `Settings`:

```python
    # Compiled resumes land here. Relative to the api working directory locally, bind-mounted in
    # Compose. Only the path relative to this root is stored on the row.
    artifacts_dir: str = "./data/artifacts"
```

In `api/tests/conftest.py`, extend the truncate so artifacts do not leak between tests:

```python
        s.execute(text("TRUNCATE library_entries, drafts, resume_versions, events, jobs RESTART IDENTITY CASCADE"))
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd api && uv run pytest tests/test_models.py -q`
Expected: PASS. The `test_engine` fixture runs `alembic upgrade head`, so `0003` is applied automatically on the first test that touches the database.

- [ ] **Step 6: Confirm the migration also applies to a fresh stack**

```bash
cd api && uv run alembic upgrade head 2>&1 | tail -3
```

Expected: the `0002 -> 0003` line, or `Running upgrade` output ending clean. If the local dev database is already at head, this is a no-op and that is fine.

- [ ] **Step 7: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/alembic/versions/0003_resume_versions_and_drafts.py api/app/models.py api/app/config.py api/tests/conftest.py api/tests/test_models.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: resume_versions and drafts tables"
```

---

### Task 5: give nodes one dependency object

**Files:**
- Create: `api/app/pipeline/deps.py`
- Modify: `api/app/pipeline/nodes/ingest.py:167`
- Modify: `api/app/pipeline/nodes/research.py:25`
- Modify: `api/app/pipeline/graph.py`
- Modify: `api/app/queue.py:104-129`
- Modify: `api/app/worker.py`
- Test: `api/tests/test_ingest.py`, `api/tests/test_research.py`, `api/tests/test_graph.py`, `api/tests/test_queue.py`, `api/tests/test_jobs_api.py` (mechanical updates)

**Interfaces:**
- Produces: `NodeDeps(llm, session=None, embedder=None, artifacts_dir=None)` with `require_retrieval() -> tuple[Session, Embedder, Path]`. Every node's signature becomes `node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]`; `ingest_node` keeps its extra `http_client` keyword. `run_pipeline(session, job, deps)` and `process_one(session, redis_client, llm_client, embedder)`.

This is a pure refactor with no behaviour change, kept as its own task so the review sees a structural diff rather than structure buried inside the tailor node. The tailor and draft nodes need a session, an embedder and a place to write PDFs on top of the model client, and Day 5's memory retrieval will need the session too. Threading four positional arguments through `run_pipeline` and a dispatch table is the shape that goes wrong later, so the nodes take one object now.

- [ ] **Step 1: Add the deps object**

Create `api/app/pipeline/deps.py`:

```python
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.library.embedder import Embedder


@dataclass(frozen=True)
class NodeDeps:
    """Everything the nodes may need, assembled once per run.

    Ingest and research only make model calls, so the retrieval and persistence deps default to None
    and their tests build deps without touching Postgres. Tailor and draft need all four and say so
    through `require_retrieval`, which fails at the node boundary rather than deep inside a prompt.
    """

    llm: object
    session: Session | None = None
    embedder: Embedder | None = None
    artifacts_dir: Path | None = None

    def require_retrieval(self) -> tuple[Session, Embedder, Path]:
        if self.session is None or self.embedder is None or self.artifacts_dir is None:
            raise ValueError("this node needs a session, an embedder and an artifacts dir")
        return self.session, self.embedder, self.artifacts_dir
```

- [ ] **Step 2: Update the two existing nodes**

In `api/app/pipeline/nodes/ingest.py`, change the signature and the one call inside it:

```python
def ingest_node(state: JobState, deps: NodeDeps, http_client: httpx.Client | None = None) -> tuple[JobState, Usage]:
```

and `parsed, usage = extract(deps.llm, INGEST_PROMPT.format(source=source), ParsedJD)`. Add `from app.pipeline.deps import NodeDeps` to its imports.

In `api/app/pipeline/nodes/research.py`, change the signature to `def research_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:` and replace both `llm_client` uses with `deps.llm`. Add the same import.

- [ ] **Step 3: Update the graph, the queue and the worker**

In `api/app/pipeline/graph.py`, rename the `llm_client` parameter to `deps` in `_execute_node`, `build_graph` and `run_pipeline`, pass `deps` through to the two lambdas, and change `state, usage = runner(state, llm_client)` to `state, usage = runner(state, deps)`. Add `from app.pipeline.deps import NodeDeps` and type the parameters as `deps: NodeDeps`.

In `api/app/queue.py`, replace the `process_one` signature and its `run_pipeline` call:

```python
def process_one(session: Session, redis_client, llm_client, embedder) -> bool:
    """Pop one job and run it. Returns False when the queue was empty."""
    job_id = dequeue(redis_client)
    if job_id is None:
        return False

    job = claim(session, job_id)
    if job is None:
        acknowledge(redis_client, job_id)
        return False
    session.commit()

    deps = NodeDeps(
        llm=llm_client,
        session=session,
        embedder=embedder,
        artifacts_dir=Path(settings.artifacts_dir),
    )
    try:
        run_pipeline(session, job, deps)
```

Leave the rest of the function body untouched, and add `from pathlib import Path` and `from app.pipeline.deps import NodeDeps` to its imports (`settings` is already imported).

In `api/app/worker.py`, build the embedder once next to the client and pass it in:

```python
from app.library.embedder import get_embedder
```

```python
    redis_client = get_redis()
    llm_client = get_client()
    embedder = get_embedder()
```

```python
                worked = process_one(session, redis_client, llm_client, embedder)
```

- [ ] **Step 4: Update the tests mechanically**

In `api/tests/test_ingest.py` and `api/tests/test_research.py`, add `from app.pipeline.deps import NodeDeps` and rewrite every call site:

```bash
cd api && sed -i '' 's/llm_client=object()/deps=NodeDeps(llm=object())/g' tests/test_ingest.py tests/test_research.py
```

In `api/tests/test_graph.py`, add `from app.pipeline.deps import NodeDeps` and replace every `run_pipeline(session, job, llm_client=object())` with `run_pipeline(session, job, NodeDeps(llm=object()))`. The patched node lambdas take two positional arguments already, so `lambda s, c: ...` keeps working; leave them alone.

In `api/tests/test_queue.py`, add `from app.library.embedder import FakeEmbedder` and `from app.pipeline.deps import NodeDeps`, then:
- `def fake_run(sess, job, llm_client)` becomes `def fake_run(sess, job, deps)`, and `def boom(sess, job, llm_client)` becomes `def boom(sess, job, deps)`.
- All three `process_one(session, redis, llm_client=object())` calls become `process_one(session, redis, object(), FakeEmbedder())`.
- Add one test pinning the wiring, since nothing else covers it:

```python
def test_process_one_hands_the_nodes_a_complete_deps_object(session, monkeypatch):
    """Tailor and draft need a session, an embedder and an artifacts dir, not just a model client."""
    seen = {}

    def capture(sess, job, deps):
        seen["deps"] = deps
        return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)

    monkeypatch.setattr("app.queue.run_pipeline", capture)
    job = _job(session)
    redis = FakeRedis()
    enqueue(redis, str(job.id))
    embedder = FakeEmbedder()

    process_one(session, redis, object(), embedder)

    deps = seen["deps"]
    assert deps.session is session
    assert deps.embedder is embedder
    assert deps.artifacts_dir is not None
    assert deps.require_retrieval() == (session, embedder, deps.artifacts_dir)
```

In `api/tests/test_jobs_api.py`, add `from app.library.embedder import FakeEmbedder` and give its one `process_one` call the embedder:

```python
    assert process_one(session, client.fake_redis, SimpleNamespace(messages=FakeMessages()), FakeEmbedder()) is True
```

- [ ] **Step 5: Run the full suite to verify nothing changed**

Run: `cd api && uv run pytest -q`
Expected: PASS. This task adds one test and changes no behaviour, so a failure anywhere else means the rename missed a call site.

- [ ] **Step 6: Lint and commit**

```bash
cd api && uv run ruff check .
cd .. && git add api/app/pipeline api/app/queue.py api/app/worker.py api/tests docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "refactor: nodes take one NodeDeps object instead of a bare model client"
```

---

### Task 6: the LaTeX template and its renderer

**Files:**
- Create: `api/app/tailor/__init__.py` (empty)
- Create: `api/app/tailor/template.tex` (copied from Basil's own resume, then marked up)
- Create: `api/app/tailor/render.py`
- Modify: `api/app/pipeline/state.py` (append the plan models)
- Test: `api/tests/test_render.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `PlannedBullet(text, entry_id)`, `PlannedRole(title, org, location, dates, bullets)`, `PlannedProject(name, stack, dates, link, bullets)`, `BulletPlan(rationale, roles, projects, skills, dropped)` in `app.pipeline.state`; `latex_escape(text) -> str` and `render_resume(plan: BulletPlan) -> str` in `app.tailor.render`. Task 8 produces the `BulletPlan` and calls `render_resume`.

The template is a vendored copy of `~/Documents/Resumes/Basil_liu_Resume.tex`, which the Resumes repo names as its source of truth. Header, Education and all the macro definitions stay literal; the Experience entries, the Projects entries and the Skills lines become markers the renderer fills.

`latex_escape` is load-bearing rather than cosmetic. Model-written prose reaches a `.tex` file, and a single unescaped `%` comments out the rest of its line, silently truncating a bullet in a PDF that a human then sends to an employer.

**Note for the backlog, not for today:** the vendored template carries Basil's real phone number and email. The repo is private, so this is fine now, but it should be parameterized before the repo is ever made public. Record it in `docs/notes/backlog.md` during the close-out; do not build a config layer for it today.

- [ ] **Step 1: Vendor the template**

```bash
mkdir -p api/app/tailor && touch api/app/tailor/__init__.py
cp ~/Documents/Resumes/Basil_liu_Resume.tex api/app/tailor/template.tex
```

Then make exactly three edits to `api/app/tailor/template.tex`, leaving every other line byte-identical:

1. In the Experience section, replace everything strictly between the `\resumeSubHeadingListStart` line and the `\resumeSubHeadingListEnd` line (the two `\resumeSubheading` blocks for BMO and Siemens) with a single line reading `%%EXPERIENCE%%`.
2. In the Projects section, replace everything strictly between its `\resumeSubHeadingListStart` and `\resumeSubHeadingListEnd` (the three `\resumeProjectHeading` blocks) with a single line reading `%%PROJECTS%%`.
3. In the Skills section, replace the five `\textbf{...}{: ...} \\` lines inside `\small{\item{ ... }}` with a single line reading `%%SKILLS%%`.

Confirm nothing else moved:

```bash
diff <(grep -c '' ~/Documents/Resumes/Basil_liu_Resume.tex) <(grep -c '' api/app/tailor/template.tex) ; grep -n '%%' api/app/tailor/template.tex
```

Expected: the three marker lines at the three places above. The line counts will differ (that is the point); the `diff` is only there to show you the delta is the removed blocks and nothing else.

- [ ] **Step 2: Add the plan models**

Append to `api/app/pipeline/state.py`:

```python
class PlannedBullet(BaseModel):
    """One resume bullet plus the library entry it was written from.

    `entry_id` is what makes the bullet checkable: the tailor node rejects any id that was not in the
    retrieval results that fed the call.
    """

    text: str
    entry_id: str


class PlannedRole(BaseModel):
    """One Experience entry. Renders as a resumeSubheading block."""

    title: str
    org: str
    location: str
    dates: str
    bullets: list[PlannedBullet] = Field(default_factory=list)


class PlannedProject(BaseModel):
    """One Projects entry. Renders as a resumeProjectHeading block."""

    name: str
    stack: str
    dates: str
    link: str | None = None
    bullets: list[PlannedBullet] = Field(default_factory=list)


class BulletPlan(BaseModel):
    """The tailored selection behind one resume.

    `dropped` is not asked for in the prompt; the validator overwrites whatever the model puts there
    with the bullets it refused and why, so the reason a bullet is missing is never lost.
    """

    rationale: str
    roles: list[PlannedRole] = Field(default_factory=list)
    projects: list[PlannedProject] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    dropped: list[str] = Field(default_factory=list)
```

- [ ] **Step 3: Write the failing tests**

Create `api/tests/test_render.py`:

```python
import pytest

from app.pipeline.state import BulletPlan, PlannedBullet, PlannedProject, PlannedRole
from app.tailor.render import latex_escape, render_resume


def _plan(**kw) -> BulletPlan:
    base = dict(
        rationale="Lattice leads because the posting is agent tooling.",
        roles=[
            PlannedRole(
                title="Cybersecurity Engineer",
                org="BMO Financial Group",
                location="Toronto, ON",
                dates="May 2026 -- Present",
                bullets=[PlannedBullet(text="Built 3 detection pipelines over query logs", entry_id="e1")],
            )
        ],
        projects=[
            PlannedProject(
                name="Lattice",
                stack="TypeScript, Node.js, React",
                dates="Mar 2026 -- Present",
                link="https://github.com/3-rt/lattice",
                bullets=[PlannedBullet(text="Shipped a Thompson Sampling router", entry_id="e2")],
            )
        ],
        skills=["Languages: TypeScript, Python", "Backend: FastAPI, Docker"],
    )
    return BulletPlan(**{**base, **kw})


def test_escape_neutralises_every_latex_special():
    assert latex_escape("100% & $5 #1 a_b {x} ~y ^z") == (
        r"100\% \& \$5 \#1 a\_b \{x\} \textasciitilde{}y \textasciicircum{}z"
    )


def test_escape_does_not_double_escape_a_backslash():
    assert latex_escape("a\\b") == r"a\textbackslash{}b"


def test_percent_in_a_bullet_cannot_comment_out_the_rest_of_the_line():
    plan = _plan(roles=[
        PlannedRole(
            title="Engineer",
            org="Acme",
            location="Toronto, ON",
            dates="2026",
            bullets=[PlannedBullet(text="Cut latency 40% while keeping the tail flat", entry_id="e1")],
        )
    ])
    tex = render_resume(plan)
    assert r"40\% while keeping the tail flat" in tex


def test_render_fills_all_three_markers():
    tex = render_resume(_plan())
    assert "%%EXPERIENCE%%" not in tex
    assert "%%PROJECTS%%" not in tex
    assert "%%SKILLS%%" not in tex


def test_render_keeps_the_fixed_header_and_education():
    tex = render_resume(_plan())
    assert "\\section{Education}" in tex
    assert "University of Illinois Urbana-Champaign" in tex
    assert "\\pdfgentounicode=1" in tex, "the ATS unicode mapping must survive templating"


def test_render_emits_role_and_project_blocks():
    tex = render_resume(_plan())
    assert "\\resumeSubheading" in tex
    assert "{Cybersecurity Engineer}{May 2026 -- Present}" in tex
    assert "{BMO Financial Group}{Toronto, ON}" in tex
    assert "\\resumeProjectHeading" in tex
    assert "\\textbf{Lattice}" in tex
    assert "\\href{https://github.com/3-rt/lattice}{GitHub}" in tex


def test_render_drops_an_unsafe_link_rather_than_breaking_the_compile():
    plan = _plan(projects=[
        PlannedProject(
            name="Archie",
            stack="React",
            dates="2026",
            link="javascript:alert(1)",
            bullets=[PlannedBullet(text="Built a voice-first co-builder", entry_id="e2")],
        )
    ])
    tex = render_resume(plan)
    assert "javascript:" not in tex
    assert "\\textbf{Archie}" in tex


def test_render_splits_a_skills_line_into_label_and_value():
    tex = render_resume(_plan())
    assert "\\textbf{Languages}{: TypeScript, Python}" in tex


def test_render_skips_an_entry_left_with_no_bullets():
    plan = _plan(projects=[
        PlannedProject(name="Empty", stack="x", dates="2026", bullets=[]),
        PlannedProject(
            name="Lattice", stack="TypeScript", dates="2026",
            bullets=[PlannedBullet(text="Shipped a router", entry_id="e2")],
        ),
    ])
    tex = render_resume(plan)
    assert "\\textbf{Empty}" not in tex
    assert "\\textbf{Lattice}" in tex


def test_render_refuses_a_plan_with_no_usable_entries():
    """An empty itemize is a LaTeX error, so this has to fail here with a readable message."""
    with pytest.raises(ValueError, match="no usable"):
        render_resume(_plan(projects=[]))
```

- [ ] **Step 4: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_render.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.tailor.render'`.

- [ ] **Step 5: Write the renderer**

Create `api/app/tailor/render.py`:

```python
import re
from pathlib import Path

from app.pipeline.state import BulletPlan, PlannedBullet, PlannedProject, PlannedRole

TEMPLATE = Path(__file__).with_name("template.tex")

EXPERIENCE_MARKER = "%%EXPERIENCE%%"
PROJECTS_MARKER = "%%PROJECTS%%"
SKILLS_MARKER = "%%SKILLS%%"

# Backslash is listed first and its replacement contains none of the other specials, so a single pass
# over the characters cannot double-escape.
_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
# A url is handed to \href unescaped, so only a conservative shape gets through. Anything else loses
# its link rather than breaking the compile or smuggling markup into the document.
_SAFE_URL = re.compile(r"^https://[A-Za-z0-9._/-]+$")


def latex_escape(text: str) -> str:
    """Make model-written prose safe to drop into the template.

    A stray `%` would comment out the rest of its line and silently truncate a bullet in a PDF a
    human then sends to an employer, so this is correctness rather than tidiness.
    """
    return "".join(_ESCAPES.get(ch, ch) for ch in text)


def _items(bullets: list[PlannedBullet]) -> str:
    lines = ["        \\resumeItemListStart"]
    lines += [f"            \\resumeItem{{{latex_escape(b.text)}}}" for b in bullets]
    lines.append("        \\resumeItemListEnd")
    return "\n".join(lines)


def _role(role: PlannedRole) -> str:
    return "\n".join(
        [
            "    \\resumeSubheading",
            f"        {{{latex_escape(role.title)}}}{{{latex_escape(role.dates)}}}",
            f"        {{{latex_escape(role.org)}}}{{{latex_escape(role.location)}}}",
            _items(role.bullets),
        ]
    )


def _project(project: PlannedProject) -> str:
    head = f"\\textbf{{{latex_escape(project.name)}}} $|$ \\emph{{{latex_escape(project.stack)}}}"
    if project.link and _SAFE_URL.match(project.link):
        head += f" $|$ \\href{{{project.link}}}{{GitHub}}"
    return "\n".join(
        [
            "    \\resumeProjectHeading",
            f"        {{{head}}}{{{latex_escape(project.dates)}}}",
            _items(project.bullets),
        ]
    )


def _skills(lines: list[str]) -> str:
    out = []
    for line in lines:
        label, _, value = line.partition(":")
        out.append(f"        \\textbf{{{latex_escape(label.strip())}}}{{: {latex_escape(value.strip())}}} \\\\")
    return "\n".join(out)


def render_resume(plan: BulletPlan, template: Path = TEMPLATE) -> str:
    """Fill the vendored template from a validated bullet plan.

    Entries whose bullets were all dropped by the validator are skipped, because an entry heading
    with no bullets under it reads as an omission. If that leaves a section empty the whole render
    fails: `\\begin{itemize}` with no `\\item` is a LaTeX error, and failing here with a readable
    message beats failing inside pdflatex with a stack of TeX diagnostics.
    """
    roles = [r for r in plan.roles if r.bullets]
    projects = [p for p in plan.projects if p.bullets]
    if not roles or not projects:
        raise ValueError("plan has no usable experience or project entries after validation")

    return (
        template.read_text()
        .replace(EXPERIENCE_MARKER, "\n".join(_role(r) for r in roles))
        .replace(PROJECTS_MARKER, "\n".join(_project(p) for p in projects))
        .replace(SKILLS_MARKER, _skills(plan.skills))
    )
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_render.py -q`
Expected: PASS, 10 tests.

- [ ] **Step 7: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/tailor api/app/pipeline/state.py api/tests/test_render.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: vendored resume template and a LaTeX renderer with escaping"
```

---

### Task 7: compile the resume to PDF

**Files:**
- Create: `api/app/tailor/compile.py`
- Modify: `api/Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `.gitignore`
- Test: `api/tests/test_compile.py`

**Interfaces:**
- Consumes: the `.tex` string from `render_resume`.
- Produces: `CompileError` and `compile_pdf(tex: str, out_dir: Path, name: str = "resume") -> Path`, returning the absolute path of the written PDF. Task 8 calls it and turns a `CompileError` into a stored `compile_error` rather than a failed run.

`pdflatex` runs twice because `hyperref` writes its outline file on the first pass and warns `Rerun to get outlines right`; a second pass settles it. It runs with `-no-shell-escape` because model-authored content reaches a TeX file and `\write18` would otherwise be arbitrary code execution in the worker container. The renderer's escaping already makes that unreachable, but a compiler flag is a cheaper backstop than trusting one function.

The tests skip when `pdflatex` is absent, which is the normal case on Basil's laptop. That is a real coverage gap and it is why the renderer above is tested so heavily and why Task 11 runs a compile inside the container.

- [ ] **Step 1: Write the failing tests**

Create `api/tests/test_compile.py`:

```python
import shutil

import pytest

from app.tailor.compile import CompileError, compile_pdf

pytestmark = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex is not installed here")

MINIMAL = r"""
\documentclass{article}
\begin{document}
Hello from a compiled resume.
\end{document}
"""


def test_compile_writes_a_pdf(tmp_path):
    out = compile_pdf(MINIMAL, tmp_path)
    assert out.exists()
    assert out.read_bytes().startswith(b"%PDF")
    assert out.parent == tmp_path


def test_compile_creates_the_output_directory(tmp_path):
    target = tmp_path / "job-1"
    out = compile_pdf(MINIMAL, target)
    assert out.parent == target


def test_compile_raises_with_the_log_tail_on_a_broken_document(tmp_path):
    with pytest.raises(CompileError) as excinfo:
        compile_pdf(r"\documentclass{article}\begin{document}\undefinedmacro\end{document}", tmp_path)
    assert "Undefined control sequence" in str(excinfo.value)


def test_compile_leaves_no_intermediates_next_to_the_pdf(tmp_path):
    compile_pdf(MINIMAL, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["resume.pdf"]


def test_compile_renders_the_real_template(tmp_path):
    """The vendored template uses pdfTeX primitives, so this is the check that the toolchain fits."""
    from app.pipeline.state import BulletPlan, PlannedBullet, PlannedProject, PlannedRole
    from app.tailor.render import render_resume

    plan = BulletPlan(
        rationale="check",
        roles=[PlannedRole(
            title="Engineer", org="Acme", location="Toronto, ON", dates="2026",
            bullets=[PlannedBullet(text="Cut p99 latency 40% with a queue rewrite", entry_id="e1")],
        )],
        projects=[PlannedProject(
            name="Lattice", stack="TypeScript", dates="2026",
            link="https://github.com/3-rt/lattice",
            bullets=[PlannedBullet(text="Shipped a Thompson Sampling router", entry_id="e2")],
        )],
        skills=["Languages: TypeScript, Python"],
    )
    out = compile_pdf(render_resume(plan), tmp_path)
    assert out.stat().st_size > 10_000
```

- [ ] **Step 2: Run the tests to verify they fail or skip**

Run: `cd api && uv run pytest tests/test_compile.py -q`
Expected: on a machine without `pdflatex`, 5 skipped. On one with it, FAIL with `ModuleNotFoundError: No module named 'app.tailor.compile'`. Either outcome is fine; do not install TeX Live on the host to make them run.

- [ ] **Step 3: Write the compiler**

Create `api/app/tailor/compile.py`:

```python
import shutil
import subprocess
import tempfile
from pathlib import Path

# Two passes: hyperref writes its outline file on the first and warns "Rerun to get outlines right".
PASSES = 2
COMPILE_TIMEOUT_SECONDS = 60
LOG_TAIL_CHARS = 2000


class CompileError(RuntimeError):
    """pdflatex did not produce a PDF. Carries the tail of the log so the failure is diagnosable."""


def _log_tail(log: Path) -> str:
    if not log.exists():
        return "no log was written"
    return log.read_text(errors="replace")[-LOG_TAIL_CHARS:]


def compile_pdf(tex: str, out_dir: Path, name: str = "resume") -> Path:
    """Compile `tex` and return the path of the PDF written into `out_dir`.

    The build runs in a temporary directory and only the PDF is copied out, so the .aux, .log and
    .out intermediates never land next to a deliverable. `-no-shell-escape` is not optional: model
    authored content reaches this file, and \\write18 would otherwise be code execution in the
    worker container.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as raw_tmp:
        tmp = Path(raw_tmp)
        source = tmp / f"{name}.tex"
        source.write_text(tex)

        for _ in range(PASSES):
            try:
                result = subprocess.run(
                    [
                        "pdflatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "-no-shell-escape",
                        f"-output-directory={tmp}",
                        str(source),
                    ],
                    cwd=tmp,
                    capture_output=True,
                    timeout=COMPILE_TIMEOUT_SECONDS,
                )
            except FileNotFoundError as exc:
                raise CompileError("pdflatex is not installed in this environment") from exc
            except subprocess.TimeoutExpired as exc:
                raise CompileError(f"pdflatex did not finish within {COMPILE_TIMEOUT_SECONDS}s") from exc
            if result.returncode != 0:
                raise CompileError(_log_tail(tmp / f"{name}.log"))

        built = tmp / f"{name}.pdf"
        if not built.exists():
            raise CompileError(f"pdflatex exited cleanly but wrote no PDF. {_log_tail(tmp / f'{name}.log')}")
        destination = out_dir / f"{name}.pdf"
        shutil.copyfile(built, destination)
        return destination
```

- [ ] **Step 4: Put a TeX toolchain in the image**

In `api/Dockerfile`, insert an apt layer before the `uv` install so the expensive layer caches above the ones that change every build:

```dockerfile
FROM python:3.12-slim
# pdflatex compiles the tailored resume. The template uses pdfTeX primitives (\pdfgentounicode,
# glyphtounicode) that give the PDF an ATS-readable text layer, so tectonic's XeTeX engine is not a
# substitute. This layer is roughly 700MB and is deliberately first so it caches.
RUN apt-get update && apt-get install -y --no-install-recommends \
      texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/api
RUN pip install --no-cache-dir uv
```

Leave the rest of the file unchanged.

In `docker-compose.yml`, give the api and worker services the artifacts directory. Add to **both** services:

```yaml
    environment:
      ARTIFACTS_DIR: /srv/artifacts
    volumes: ["./data/artifacts:/srv/artifacts"]
```

merging `ARTIFACTS_DIR` into each service's existing `environment` block rather than adding a second one.

Add to `.gitignore`:

```
data/
```

Create the host directory before the first `docker compose up`, so Docker does not create the bind mount root as a directory owned by root:

```bash
mkdir -p data/artifacts
```

- [ ] **Step 5: Verify the compile really works in the image**

```bash
docker compose build api 2>&1 | tail -5
docker compose run --rm --no-deps api uv run pytest tests/test_compile.py -q 2>&1 | tail -15
```

Expected: 5 passed. If they skip, `pdflatex` did not land in the image and the Dockerfile edit is wrong. If `test_compile_renders_the_real_template` fails, read the `CompileError` message: it is the tail of the pdflatex log and names the missing package or the bad macro.

- [ ] **Step 6: Confirm the compose config still parses**

```bash
docker compose config --quiet && echo compose ok
cd api && uv run pytest tests/test_compose.py -q
```

Expected: `compose ok` and a passing compose test.

- [ ] **Step 7: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/tailor/compile.py api/tests/test_compile.py api/Dockerfile docker-compose.yml .gitignore docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: compile the tailored resume to PDF with pdflatex in the worker image"
```

---

### Task 8: the tailor node

**Files:**
- Create: `api/app/pipeline/nodes/tailor.py`
- Modify: `api/app/pipeline/state.py` (three fields on `JobState`)
- Test: `api/tests/test_tailor.py`

**Interfaces:**
- Consumes: `search_library(..., verified_only=True)` (Task 3), `ResumeVersion` (Task 4), `NodeDeps` (Task 5), `BulletPlan` and `render_resume` (Task 6), `compile_pdf` and `CompileError` (Task 7), `extract` and `usage_of` from `app.pipeline.llm`.
- Produces: `tailor_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]`, and `JobState.plan: BulletPlan | None`, `JobState.resume_pdf_path: str | None`, `JobState.resume_compile_error: str | None`. Task 10 wires it into the graph.

This is where Basil's decision lands in code: the model selects and rewords, and two validators decide what survives. A bullet citing an entry that was not in this call's retrieval results is a hallucinated source and is dropped. A bullet containing a number the source entry does not contain is a fabricated metric, which is the single worst thing this product could ship, and is dropped. Neither is repaired by asking the model again; both are recorded in `plan.dropped` so the reason a bullet is missing is never lost.

A LaTeX failure is deliberately not a run failure. Per spec section 5, the `.tex` and the plan are stored with the error and the run continues to drafting.

- [ ] **Step 1: Add the state fields**

In `api/app/pipeline/state.py`, add three fields to `JobState`, after `brief`:

```python
    plan: BulletPlan | None = None
    # Relative to settings.artifacts_dir. None with resume_compile_error set is the ship-the-tex path.
    resume_pdf_path: str | None = None
    resume_compile_error: str | None = None
```

- [ ] **Step 2: Write the failing tests**

Create `api/tests/test_tailor.py`:

```python
import pytest
from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.models import Job, LibraryEntry, ResumeVersion
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.nodes.tailor import tailor_node
from app.pipeline.state import BulletPlan, JobState, ParsedJD, PlannedBullet, PlannedProject, PlannedRole
from app.tailor.compile import CompileError

LATTICE = (
    "## Projects\n### Lattice\nBuilt an agent orchestration platform with a Thompson Sampling router "
    "and 240+ automated tests across relay, adapters and dashboard."
)
BMO = (
    "## Experience\n### Cybersecurity Engineer\nBuilt 3 automated detection pipelines over database "
    "query logs and tagged roughly 800 databases with a config-as-code playbook."
)
DRAFT_REPO = "## Overview\nAn unverified repository note about orchestration that must never be cited."


def _seed(session) -> dict[str, str]:
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Lattice", LATTICE, "master.md#projects-lattice"), Chunk("Cybersecurity Engineer", BMO, "master.md#experience-cybersecurity-engineer")],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Overview", DRAFT_REPO, "o/r/README.md#overview")],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )
    return {r.source_ref: str(r.id) for r in session.execute(select(LibraryEntry)).scalars().all()}


def _job(session) -> Job:
    job = Job(status="tailoring", source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def _state(job) -> JobState:
    return JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(company="Acme", role="Agent Infrastructure Engineer", requirements=["LangGraph", "Python"]),
    )


def _deps(session, tmp_path) -> NodeDeps:
    return NodeDeps(llm=object(), session=session, embedder=FakeEmbedder(), artifacts_dir=tmp_path)


def _plan(ids, *, project_bullet="Shipped a Thompson Sampling router across agent workflows", project_entry=None,
          role_bullet="Built 3 automated detection pipelines over database query logs"):
    return BulletPlan(
        rationale="Lattice leads because the posting is agent infrastructure.",
        roles=[PlannedRole(
            title="Cybersecurity Engineer", org="BMO Financial Group", location="Toronto, ON",
            dates="May 2026 -- Present",
            bullets=[PlannedBullet(text=role_bullet, entry_id=ids["master.md#experience-cybersecurity-engineer"])],
        )],
        projects=[PlannedProject(
            name="Lattice", stack="TypeScript, Node.js", dates="Mar 2026 -- Present",
            link="https://github.com/3-rt/lattice",
            bullets=[PlannedBullet(text=project_bullet, entry_id=project_entry or ids["master.md#projects-lattice"])],
        )],
        skills=["Languages: TypeScript, Python"],
    )


@pytest.fixture()
def patched(monkeypatch, tmp_path):
    """Pin both boundaries the node does not own: the model call and pdflatex."""
    calls = {}

    def set_plan(plan):
        def fake_extract(client, prompt, schema, **kw):
            calls["prompt"] = prompt
            calls["effort"] = kw.get("effort")
            return plan, Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)

        monkeypatch.setattr("app.pipeline.nodes.tailor.extract", fake_extract)

    def fake_compile(tex, out_dir, name="resume"):
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{name}.pdf"
        target.write_bytes(b"%PDF-1.7 fake")
        calls["tex"] = tex
        return target

    monkeypatch.setattr("app.pipeline.nodes.tailor.compile_pdf", fake_compile)
    calls["set_plan"] = set_plan
    return calls


def test_tailor_node_produces_a_plan_and_a_stored_resume(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    state, usage = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.projects[0].name == "Lattice"
    assert state.resume_pdf_path == f"{job.id}/resume.pdf"
    assert usage.input_tokens == 10

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.compile_error is None
    assert "\\resumeProjectHeading" in row.tex
    assert row.plan["projects"][0]["bullets"][0]["entry_id"] == ids["master.md#projects-lattice"]


def test_tailor_node_prompts_with_the_retrieved_entries(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert ids["master.md#projects-lattice"] in patched["prompt"]
    assert "Thompson Sampling" in patched["prompt"]
    assert patched["effort"] == "high", "a bullet plan is not a low-effort extraction"


def test_tailor_node_never_offers_an_unverified_entry(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert ids["o/r/README.md#overview"] not in patched["prompt"]
    assert "must never be cited" not in patched["prompt"]


def test_tailor_node_drops_a_bullet_citing_an_unretrieved_entry(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, project_entry="11111111-1111-1111-1111-111111111111"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor", "dropping the only project leaves nothing to render"
    assert "unknown entry" in state.error


def test_tailor_node_drops_a_bullet_with_an_invented_number(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet="Built 7 automated detection pipelines over query logs"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "7" in state.error


def test_tailor_node_keeps_a_number_the_source_entry_contains(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, project_bullet="Shipped a router covered by 240+ automated tests"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.dropped == []


def test_tailor_node_accepts_an_approximate_number_from_the_source(session, tmp_path, patched):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet="Tagged roughly 800 databases with a config-as-code playbook"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None


def test_tailor_node_ships_the_tex_when_the_compile_fails(session, tmp_path, patched, monkeypatch):
    """Spec section 5: a LaTeX failure flags for manual compilation, it does not fail the run."""
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    def broken(tex, out_dir, name="resume"):
        raise CompileError("! Undefined control sequence.")

    monkeypatch.setattr("app.pipeline.nodes.tailor.compile_pdf", broken)
    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None, "the run continues to drafting"
    assert state.resume_pdf_path is None
    assert "Undefined control sequence" in state.resume_compile_error

    row = session.scalars(select(ResumeVersion).where(ResumeVersion.job_id == job.id)).one()
    assert row.tex
    assert row.pdf_path is None


def test_tailor_node_records_a_model_failure_on_state(session, tmp_path, patched, monkeypatch):
    _seed(session)
    job = _job(session)

    def boom(*a, **kw):
        raise RuntimeError("429 from the model")

    monkeypatch.setattr("app.pipeline.nodes.tailor.extract", boom)
    state, usage = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "429" in state.error
    assert usage == Usage.zero()


def test_tailor_node_fails_when_the_library_has_nothing_verified(session, tmp_path, patched):
    job = _job(session)
    patched["set_plan"](BulletPlan(rationale="empty"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "no verified library entries" in state.error


def test_tailor_node_requires_a_parsed_jd(session, tmp_path):
    job = _job(session)
    bare = JobState(job_id=str(job.id), source_kind="text", source_value="jd")
    with pytest.raises(ValueError, match="parsed JD"):
        tailor_node(bare, _deps(session, tmp_path))
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_tailor.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.nodes.tailor'`.

- [ ] **Step 4: Write the node**

Create `api/app/pipeline/nodes/tailor.py`:

```python
import re
import uuid

from app.library.search import SearchResult, search_library
from app.models import ResumeVersion
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import extract, usage_of
from app.pipeline.state import BulletPlan, JobState, ParsedJD, PlannedBullet
from app.tailor.compile import CompileError, compile_pdf
from app.tailor.render import render_resume

RETRIEVAL_K = 12
MAX_REQUIREMENTS_IN_QUERY = 12

TAILOR_PROMPT = """Select and reword resume content for one specific job application.

Job:
- Company: {company}
- Role: {role}
- What the posting asks for:
{requirements}

Company research:
{brief}

Basil's verified experience library. Each entry starts with the id you must cite for it:
---
{entries}
---

Produce:
- roles: the Experience entries worth including, most relevant first. Use the job titles, employers, locations and dates exactly as the library states them.
- projects: the Projects entries worth including, most relevant first, with the stack and dates the library states.
- skills: the skills lines to print, each formatted "Group: item, item, item", ordered so the groups this posting cares about come first.
- rationale: one sentence on why this selection fits this posting.

Rules:
- Every bullet must set entry_id to the id of the library entry it came from. A bullet drawn from anything not listed above is not allowed.
- You may reword a bullet to use the posting's language. You may not change what it claims.
- Every number, metric, count and date in a bullet must already appear in that bullet's source entry, written the same way. If a number is not in the entry, leave it out rather than estimating one.
- Do not write a bullet about work the library does not describe.
- Keep each bullet to one line of a resume, roughly 25 to 40 words.
- Aim for 2 roles and 3 projects, at most 4 bullets each. This is a one page resume."""

# Every digit run in a bullet has to appear in the entry it claims to come from. Thousands separators
# are normalised away so "800" still matches a source that writes "800" and a bullet that writes
# "1,128" still matches a source that writes "1128".
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _query(parsed: ParsedJD) -> str:
    return " ".join([parsed.role, *parsed.requirements[:MAX_REQUIREMENTS_IN_QUERY]])


def _corpus(results: list[SearchResult]) -> str:
    return "\n\n".join(f"[{r.entry_id}] {r.title} ({r.source_ref})\n{r.content}" for r in results)


def _digits(text: str) -> set[str]:
    return {m.group(0).replace(",", "") for m in _NUMBER.finditer(text)}


def _validate(plan: BulletPlan, results: list[SearchResult]) -> BulletPlan:
    """Drop every bullet that cannot be traced back to the entry it names.

    Both rules are enforced here rather than trusted to the prompt. A bullet citing an entry that was
    never retrieved has a hallucinated source. A bullet carrying a number its source entry does not
    contain has a fabricated metric, which is the single worst thing this product could ship. An
    entry left with no bullets is dropped whole, because a heading with nothing under it reads as an
    omission rather than as a filtered claim.
    """
    by_id = {r.entry_id: r for r in results}
    dropped: list[str] = []

    def keep(bullet: PlannedBullet) -> bool:
        entry = by_id.get(bullet.entry_id)
        if entry is None:
            dropped.append(f"unknown entry {bullet.entry_id}: {bullet.text}")
            return False
        invented = _digits(bullet.text) - _digits(entry.content)
        if invented:
            dropped.append(f"numbers not in {entry.source_ref} ({', '.join(sorted(invented))}): {bullet.text}")
            return False
        return True

    roles = [r.model_copy(update={"bullets": [b for b in r.bullets if keep(b)]}) for r in plan.roles]
    projects = [p.model_copy(update={"bullets": [b for b in p.bullets if keep(b)]}) for p in plan.projects]
    return plan.model_copy(
        update={
            "roles": [r for r in roles if r.bullets],
            "projects": [p for p in projects if p.bullets],
            "dropped": dropped,
        }
    )


def tailor_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:
    """Select verified entries, plan the bullets, render the resume, compile it. Never raises.

    A LaTeX failure is not a run failure: the .tex and the plan are stored with the error and the run
    goes on to drafting, which is the fallback spec section 5 asks for.
    """
    if state.parsed is None:
        raise ValueError("tailor_node requires a parsed JD; run ingest first")
    session, embedder, artifacts_dir = deps.require_retrieval()

    # Bound before the try so the failure path can report what the validator threw away. A plan whose
    # every bullet was dropped fails inside render_resume, and "no usable entries" on its own does not
    # tell anyone why.
    plan: BulletPlan | None = None
    try:
        results = search_library(session, embedder, _query(state.parsed), k=RETRIEVAL_K, verified_only=True)
        if not results:
            raise ValueError("no verified library entries matched this posting")
        drafted, usage = extract(
            deps.llm,
            TAILOR_PROMPT.format(
                company=state.parsed.company,
                role=state.parsed.role,
                requirements="\n".join(f"- {r}" for r in state.parsed.requirements) or "- not stated",
                brief=state.brief.summary if state.brief else "no research available",
                entries=_corpus(results),
            ),
            BulletPlan,
            max_tokens=8192,
            effort="high",
        )
        plan = _validate(drafted, results)
        tex = render_resume(plan)
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind, matching ingest and research: a rate limit or a transport error from the
        # SDK is not an LLMError, and letting one escape would break this node's contract.
        reason = str(exc)
        if plan is not None and plan.dropped:
            reason = f"{reason}. dropped: {'; '.join(plan.dropped)}"
        return state.model_copy(update={"failed_node": "tailor", "error": reason}), usage_of(exc)

    pdf_path: str | None = None
    compile_error: str | None = None
    try:
        pdf = compile_pdf(tex, artifacts_dir / str(state.job_id))
        pdf_path = str(pdf.relative_to(artifacts_dir))
    except CompileError as exc:
        compile_error = str(exc)

    session.add(
        ResumeVersion(
            job_id=uuid.UUID(state.job_id),
            plan=plan.model_dump(mode="json"),
            tex=tex,
            pdf_path=pdf_path,
            compile_error=compile_error,
        )
    )
    session.flush()

    return state.model_copy(
        update={
            "plan": plan,
            "resume_pdf_path": pdf_path,
            "resume_compile_error": compile_error,
            "failed_node": None,
            "error": None,
        }
    ), usage
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_tailor.py -q`
Expected: PASS, 11 tests.

- [ ] **Step 6: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/pipeline/nodes/tailor.py api/app/pipeline/state.py api/tests/test_tailor.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: tailor node with entry-grounded bullets and number-survival validation"
```

---

### Task 9: the draft node

**Files:**
- Create: `api/app/pipeline/nodes/draft.py`
- Modify: `api/app/pipeline/state.py` (append the answer models, one field on `JobState`)
- Test: `api/tests/test_draft.py`

**Interfaces:**
- Consumes: `search_library(..., verified_only=True)`, `Draft` from `app.models`, `NodeDeps`, `extract` and `usage_of`.
- Produces: `Citation(claim, entry_id, source_ref)`, `DraftedAnswer(answer, citations, unsupported_claims)`, `Answer(question, word_limit, char_limit, answer, citations, unsupported_claims, over_limit)` in `app.pipeline.state`; `JobState.answers: list[Answer] | None`; `draft_node(state, deps) -> tuple[JobState, Usage]`.

Three behaviours the spec asks for and this node has to actually deliver. A posting with no questions is first-class: the stage no-ops and the job goes to review with the brief and resume only. Stated word and character limits are respected, with one tightening retry before the answer is flagged as over. And a claim with no source is flagged rather than invented: a citation naming an entry that was not retrieved is moved into `unsupported_claims` rather than shown as sourced.

All rows are written after every question has been drafted, not as each one finishes. A failure halfway through would otherwise commit half the answers alongside a `failed` status, and the retry would insert them a second time.

- [ ] **Step 1: Add the answer models**

Append to `api/app/pipeline/state.py`:

```python
class Citation(BaseModel):
    """A factual claim in an answer and the library entry that supports it.

    `source_ref` is not asked for in the prompt; the node fills it from the retrieval results so a
    citation always points at a ref that exists.
    """

    claim: str
    entry_id: str
    source_ref: str = ""


class DraftedAnswer(BaseModel):
    """One application answer exactly as the model produced it, before validation."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)


class Answer(BaseModel):
    """A drafted answer after validation, as it is checkpointed and stored."""

    question: str
    word_limit: int | None = None
    char_limit: int | None = None
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    over_limit: bool = False
```

and one more field on `JobState`, after `resume_compile_error`:

```python
    # None means the draft node has not run. An empty list means it ran and the posting had no
    # questions, which is a first-class outcome rather than a failure.
    answers: list[Answer] | None = None
```

- [ ] **Step 2: Write the failing tests**

Create `api/tests/test_draft.py`:

```python
import pytest
from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.models import Draft, Job, LibraryEntry
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.nodes.draft import draft_node
from app.pipeline.state import Citation, DraftedAnswer, JobState, ParsedJD, Question

LATTICE = (
    "## Projects\n### Lattice\nBuilt an agent orchestration platform with a Thompson Sampling router "
    "and 240+ automated tests."
)
GYM = "## Backlog / Notes\n- Found an old-school gym inside an MMA place and learned more from the regulars than from years of videos."
UNVERIFIED = "## Overview\nAn unverified note that must never be cited in an application answer."


def _seed(session) -> dict[str, str]:
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Lattice", LATTICE, "master.md#projects-lattice"), Chunk("Gym", GYM, "master.md#backlog-notes-gym")],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Overview", UNVERIFIED, "o/r/README.md#overview")],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )
    return {r.source_ref: str(r.id) for r in session.execute(select(LibraryEntry)).scalars().all()}


def _job(session) -> Job:
    job = Job(status="drafting", source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def _state(job, questions) -> JobState:
    return JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(company="Acme", role="Agent Engineer", requirements=["Python"], questions=questions),
    )


def _deps(session, tmp_path) -> NodeDeps:
    return NodeDeps(llm=object(), session=session, embedder=FakeEmbedder(), artifacts_dir=tmp_path)


def _usage() -> Usage:
    return Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)


@pytest.fixture()
def answers(monkeypatch):
    """Queue up one DraftedAnswer per model call, and record the prompts."""
    state = {"queue": [], "prompts": []}

    def fake_extract(client, prompt, schema, **kw):
        state["prompts"].append(prompt)
        state["effort"] = kw.get("effort")
        return state["queue"].pop(0), _usage()

    monkeypatch.setattr("app.pipeline.nodes.draft.extract", fake_extract)
    return state


def test_no_questions_is_a_first_class_no_op(session, tmp_path, answers):
    _seed(session)
    job = _job(session)

    state, usage = draft_node(_state(job, []), _deps(session, tmp_path))

    assert state.answers == [], "an empty list means the node ran; None would mean it never did"
    assert state.failed_node is None
    assert usage == Usage.zero()
    assert session.scalars(select(Draft)).all() == []
    assert answers["prompts"] == [], "a posting with no questions must not cost a model call"


def test_drafts_one_answer_per_question_with_citations(session, tmp_path, answers):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice, an agent orchestration platform.",
            citations=[Citation(claim="built Lattice", entry_id=ids["master.md#projects-lattice"])],
        ),
        DraftedAnswer(answer="I found an old-school gym.", citations=[Citation(claim="gym", entry_id=ids["master.md#backlog-notes-gym"])]),
    ]

    state, usage = draft_node(
        _state(job, [Question(text="What have you built?"), Question(text="Tell us something recent.")]),
        _deps(session, tmp_path),
    )

    assert [a.question for a in state.answers] == ["What have you built?", "Tell us something recent."]
    assert state.answers[0].citations[0].source_ref == "master.md#projects-lattice"
    assert usage.input_tokens == 20, "usage across every question must be summed"
    assert answers["effort"] == "high"

    rows = session.scalars(select(Draft).where(Draft.job_id == job.id).order_by(Draft.created_at)).all()
    assert len(rows) == 2
    assert rows[0].citations[0]["source_ref"] == "master.md#projects-lattice"


def test_a_citation_to_an_unretrieved_entry_becomes_an_unsupported_claim(session, tmp_path, answers):
    """Never invent facts: an unresolvable source is flagged, not shown as if it were sourced."""
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(
            answer="I built Lattice and I have used your product for five years.",
            citations=[
                Citation(claim="built Lattice", entry_id=ids["master.md#projects-lattice"]),
                Citation(claim="used your product for five years", entry_id="11111111-1111-1111-1111-111111111111"),
            ],
        )
    ]

    state, _ = draft_node(_state(job, [Question(text="Why us?")]), _deps(session, tmp_path))

    answer = state.answers[0]
    assert [c.claim for c in answer.citations] == ["built Lattice"]
    assert "used your product for five years" in answer.unsupported_claims


def test_unverified_entries_are_never_offered_to_the_model(session, tmp_path, answers):
    ids = _seed(session)
    job = _job(session)
    answers["queue"] = [DraftedAnswer(answer="I built Lattice.")]

    draft_node(_state(job, [Question(text="What have you built?")]), _deps(session, tmp_path))

    assert ids["o/r/README.md#overview"] not in answers["prompts"][0]
    assert "must never be cited" not in answers["prompts"][0]


def test_a_word_limit_is_stated_in_the_prompt(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [DraftedAnswer(answer="Short answer.")]

    draft_node(_state(job, [Question(text="Why us?", word_limit=150)]), _deps(session, tmp_path))

    assert "150 words" in answers["prompts"][0]


def test_an_over_length_answer_is_retried_once_and_accepted_when_it_fits(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer=" ".join(["word"] * 40)),
        DraftedAnswer(answer=" ".join(["word"] * 8)),
    ]

    state, usage = draft_node(_state(job, [Question(text="Why us?", word_limit=10)]), _deps(session, tmp_path))

    assert len(answers["prompts"]) == 2, "exactly one retry, not a loop"
    assert state.answers[0].over_limit is False
    assert len(state.answers[0].answer.split()) == 8
    assert usage.input_tokens == 20, "the retry's spend is counted too"


def test_a_still_over_length_answer_keeps_the_shorter_draft_and_is_flagged(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [
        DraftedAnswer(answer=" ".join(["word"] * 40)),
        DraftedAnswer(answer=" ".join(["word"] * 25)),
    ]

    state, _ = draft_node(_state(job, [Question(text="Why us?", word_limit=10)]), _deps(session, tmp_path))

    assert state.answers[0].over_limit is True
    assert len(state.answers[0].answer.split()) == 25, "the closer of the two drafts wins"
    assert session.scalars(select(Draft)).all()[0].over_limit is True


def test_a_char_limit_is_enforced_on_characters(session, tmp_path, answers):
    _seed(session)
    job = _job(session)
    answers["queue"] = [DraftedAnswer(answer="x" * 300), DraftedAnswer(answer="x" * 90)]

    state, _ = draft_node(_state(job, [Question(text="Why us?", char_limit=100)]), _deps(session, tmp_path))

    assert state.answers[0].over_limit is False
    assert len(state.answers[0].answer) == 90


def test_a_failure_on_the_second_question_writes_no_rows_at_all(session, tmp_path, answers, monkeypatch):
    """A half-written set of drafts plus a failed status would be re-inserted by the retry."""
    ids = _seed(session)
    job = _job(session)
    calls = {"n": 0}

    def flaky(client, prompt, schema, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return DraftedAnswer(answer="I built Lattice.", citations=[Citation(claim="Lattice", entry_id=ids["master.md#projects-lattice"])]), _usage()
        raise RuntimeError("429 from the model")

    monkeypatch.setattr("app.pipeline.nodes.draft.extract", flaky)
    state, usage = draft_node(
        _state(job, [Question(text="One?"), Question(text="Two?")]), _deps(session, tmp_path)
    )

    assert state.failed_node == "draft"
    assert "429" in state.error
    assert state.answers is None, "a partial run must not look like a finished one"
    assert session.scalars(select(Draft)).all() == []
    assert usage.input_tokens == 10, "the first question's spend still happened and is still reported"


def test_draft_node_requires_a_parsed_jd(session, tmp_path):
    job = _job(session)
    bare = JobState(job_id=str(job.id), source_kind="text", source_value="jd")
    with pytest.raises(ValueError, match="parsed JD"):
        draft_node(bare, _deps(session, tmp_path))
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd api && uv run pytest tests/test_draft.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.nodes.draft'`.

- [ ] **Step 4: Write the node**

Create `api/app/pipeline/nodes/draft.py`:

```python
import uuid

from app.library.search import SearchResult, search_library
from app.models import Draft
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import extract, usage_of
from app.pipeline.state import Answer, DraftedAnswer, JobState, Question

RETRIEVAL_K = 8
MAX_TOKENS = 4096

DRAFT_PROMPT = """Draft one application answer for Basil, grounded in his verified experience library.

Job: {role} at {company}

Company research:
{brief}

Question: {question}{limit}

Library entries you may cite. Each starts with the id to cite it by:
---
{entries}
---

Produce:
- answer: the answer in Basil's own first person voice, plain prose, no headings and no preamble.
- citations: one entry per factual claim in the answer, giving the claim and the entry_id it came from.
- unsupported_claims: any claim the answer makes that no entry above supports.

Rules:
- Every factual claim about Basil's work, employers, projects, numbers or dates must come from an entry above and must be cited.
- If the question needs a fact the library does not contain, do not invent it. Either write the answer without that fact, or make the claim and list it in unsupported_claims.
- Answer only the question that was asked.{limit_rule}"""

RETRY_SUFFIX = """

Your previous answer was {actual} {unit}, over the stated limit of {limit}. Rewrite it to fit.
Keep the claims that were cited, drop the least important material, and do not add new claims."""


def _corpus(results: list[SearchResult]) -> str:
    return "\n\n".join(f"[{r.entry_id}] {r.title} ({r.source_ref})\n{r.content}" for r in results)


def _limit(question: Question) -> tuple[int, str] | None:
    """(limit, unit) for whichever limit the posting stated, or None when it stated neither."""
    if question.word_limit is not None:
        return question.word_limit, "words"
    if question.char_limit is not None:
        return question.char_limit, "characters"
    return None


def _measure(answer: str, unit: str) -> int:
    return len(answer.split()) if unit == "words" else len(answer)


def _resolve(drafted: DraftedAnswer, results: list[SearchResult]) -> tuple[list, list[str]]:
    """Split citations into resolvable ones and claims that turned out to have no source.

    A citation naming an entry this call never retrieved has no source, whatever the model believed.
    Showing it as sourced would be the exact failure this product promises not to have, so the claim
    moves to unsupported_claims where the reviewer sees it flagged.
    """
    by_id = {r.entry_id: r for r in results}
    kept, unsupported = [], list(drafted.unsupported_claims)
    for citation in drafted.citations:
        entry = by_id.get(citation.entry_id)
        if entry is None:
            unsupported.append(citation.claim)
            continue
        kept.append(citation.model_copy(update={"source_ref": entry.source_ref}))
    return kept, unsupported


def _draft_one(deps: NodeDeps, question: Question, results: list[SearchResult], parsed, brief) -> tuple[Answer, Usage]:
    limit = _limit(question)
    prompt = DRAFT_PROMPT.format(
        role=parsed.role,
        company=parsed.company,
        brief=brief.summary if brief else "no research available",
        question=question.text,
        limit=f"\nStated limit: {limit[0]} {limit[1]} maximum." if limit else "",
        limit_rule=f"\n- The answer must be at most {limit[0]} {limit[1]}." if limit else "",
        entries=_corpus(results),
    )

    drafted, usage = extract(deps.llm, prompt, DraftedAnswer, max_tokens=MAX_TOKENS, effort="high")
    over_limit = False
    if limit is not None:
        cap, unit = limit
        actual = _measure(drafted.answer, unit)
        if actual > cap:
            # One tightening pass, never a loop: a model that cannot hit the limit twice will not hit
            # it on the fifth try either, and the reviewer would rather see a flagged answer than pay
            # for four more calls.
            retried, retry_usage = extract(
                deps.llm,
                prompt + RETRY_SUFFIX.format(actual=actual, unit=unit, limit=cap),
                DraftedAnswer,
                max_tokens=MAX_TOKENS,
                effort="high",
            )
            usage = usage + retry_usage
            if _measure(retried.answer, unit) < actual:
                drafted, actual = retried, _measure(retried.answer, unit)
            over_limit = actual > cap

    citations, unsupported = _resolve(drafted, results)
    return (
        Answer(
            question=question.text,
            word_limit=question.word_limit,
            char_limit=question.char_limit,
            answer=drafted.answer,
            citations=citations,
            unsupported_claims=unsupported,
            over_limit=over_limit,
        ),
        usage,
    )


def draft_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:
    """Answer every application question from verified library entries. Never raises.

    A posting with no questions is a first-class outcome, not a failure: the node records an empty
    list and costs nothing. Rows are written only once every question has been drafted, so a failure
    halfway through cannot commit half the answers next to a `failed` status and have the retry
    insert them again.
    """
    if state.parsed is None:
        raise ValueError("draft_node requires a parsed JD; run ingest first")
    session, embedder, _ = deps.require_retrieval()

    if not state.parsed.questions:
        return state.model_copy(update={"answers": [], "failed_node": None, "error": None}), Usage.zero()

    total = Usage.zero()
    answers: list[Answer] = []
    try:
        for question in state.parsed.questions:
            results = search_library(
                session,
                embedder,
                f"{state.parsed.role} {question.text}",
                k=RETRIEVAL_K,
                verified_only=True,
            )
            answer, usage = _draft_one(deps, question, results, state.parsed, state.brief)
            total = total + usage
            answers.append(answer)
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind, matching the other nodes. Spend already billed on earlier questions is
        # kept: those calls happened whether or not a later one failed.
        return state.model_copy(update={"failed_node": "draft", "error": str(exc)}), total + usage_of(exc)

    for answer in answers:
        session.add(
            Draft(
                job_id=uuid.UUID(state.job_id),
                question=answer.question,
                word_limit=answer.word_limit,
                char_limit=answer.char_limit,
                answer=answer.answer,
                citations=[c.model_dump(mode="json") for c in answer.citations],
                unsupported_claims=answer.unsupported_claims,
                over_limit=answer.over_limit,
            )
        )
    session.flush()

    return state.model_copy(update={"answers": answers, "failed_node": None, "error": None}), total
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd api && uv run pytest tests/test_draft.py -q`
Expected: PASS, 10 tests.

- [ ] **Step 6: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/pipeline/nodes/draft.py api/app/pipeline/state.py api/tests/test_draft.py docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: draft node with per-claim citations and stated limit enforcement"
```

---

### Task 10: wire the four-stage pipeline and surface its output

**Files:**
- Modify: `api/app/pipeline/graph.py`
- Modify: `api/app/queue.py:15-18`
- Modify: `api/app/routes/jobs.py`
- Modify: `web/src/app/runs/page.tsx`
- Test: `api/tests/test_graph.py`, `api/tests/test_queue.py`, `api/tests/test_jobs_api.py`

**Interfaces:**
- Consumes: `tailor_node` (Task 8), `draft_node` (Task 9), `ResumeVersion` and `Draft` (Task 4).
- Produces: `NODES` with four entries, `STATUS_AFTER` mapping `{"ingest": "researching", "research": "tailoring", "tailor": "drafting", "draft": "drafted"}`, `GET /jobs/{id}/artifacts` and `GET /jobs/{id}/resume.pdf`.

The status after a node names the stage now in progress, except for the last node which names the finished state. `researched` therefore stops being produced, but stays in `RUNNABLE` so a Day 2 era job sitting at `researched` can be re-run and continue into tailoring rather than being unclaimable forever.

- [ ] **Step 1: Update the graph tests**

In `api/tests/test_graph.py`, extend `_patch_nodes` to cover all four nodes and update the assertions:

```python
from app.pipeline.state import BulletPlan, ParsedJD, PlannedBullet, PlannedProject, ResearchBrief


def _patch_nodes(monkeypatch, ingest=None, research=None, tailor=None, draft=None):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    brief = ResearchBrief(summary="Acme builds robots.")
    plan = BulletPlan(
        rationale="fit",
        projects=[PlannedProject(name="Lattice", stack="TypeScript", dates="2026", bullets=[PlannedBullet(text="Shipped a router", entry_id="e1")])],
    )
    monkeypatch.setattr(
        "app.pipeline.graph.ingest_node",
        ingest or (lambda s, c: (s.model_copy(update={"parsed": parsed}), _usage())),
    )
    monkeypatch.setattr(
        "app.pipeline.graph.research_node",
        research or (lambda s, c: (s.model_copy(update={"brief": brief}), _usage(2))),
    )
    monkeypatch.setattr(
        "app.pipeline.graph.tailor_node",
        tailor or (lambda s, c: (s.model_copy(update={"plan": plan}), _usage(3))),
    )
    monkeypatch.setattr(
        "app.pipeline.graph.draft_node",
        draft or (lambda s, c: (s.model_copy(update={"answers": []}), _usage(4))),
    )
```

Then, in that file:
- rename `test_run_pipeline_walks_both_nodes_and_lands_researched` to `test_run_pipeline_walks_every_node_and_lands_drafted`, and change its `assert job.status == "researched"` to `"drafted"`; add `assert state.plan is not None` and `assert state.answers == []`.
- in `test_run_pipeline_emits_an_event_stream`, extend the expected list with `("node.started", "tailor"), ("node.finished", "tailor"), ("node.started", "draft"), ("node.finished", "draft")` before `("run.finished", None)`. The existing `finished[1].input_tokens == 2` assertion still holds and needs no change.
- in `test_run_pipeline_stops_and_marks_failed_when_a_node_reports_an_error`, add `assert "node.started" not in [e.type for e in events if e.node == "tailor"]`.
- in `test_run_pipeline_resumes_from_a_checkpoint`, change the final assertion to `assert job.status == "drafted"`.
- in `test_run_pipeline_leaves_a_fully_checkpointed_rerun_claimable`, add `"plan": {"rationale": "fit", "roles": [], "projects": [], "skills": [], "dropped": []}` and `"answers": []` to the seeded `state` dict, patch all four nodes with `should_not_run`, and change the status assertion to `"drafted"`.

Add one new test:

```python
def test_a_tailor_failure_stops_the_run_before_drafting(session, monkeypatch):
    """Drafting without a resume is not a partial success, it is a run that has to be retried."""
    _patch_nodes(
        monkeypatch,
        tailor=lambda s, c: (s.model_copy(update={"failed_node": "tailor", "error": "library empty"}), Usage.zero()),
    )
    job = _job(session)

    state = run_pipeline(session, job, NodeDeps(llm=object()))
    session.commit()
    session.expire(job)

    assert state.failed_node == "tailor"
    assert job.status == "failed"
    events = session.scalars(select(Event).where(Event.job_id == job.id).order_by(Event.id)).all()
    assert "node.started" not in [e.type for e in events if e.node == "draft"]
```

- [ ] **Step 2: Run the graph tests to verify they fail**

Run: `cd api && uv run pytest tests/test_graph.py -q`
Expected: FAIL with `AttributeError: <module 'app.pipeline.graph'> does not have the attribute 'tailor_node'`.

- [ ] **Step 3: Wire the graph**

In `api/app/pipeline/graph.py`, add the two imports, extend the two tables, and replace `build_graph`:

```python
from app.pipeline.nodes.draft import draft_node
from app.pipeline.nodes.tailor import tailor_node
```

```python
# Ordered because a resume walks this list and skips whatever the checkpoint already satisfies.
NODES = [
    ("ingest", lambda state: state.parsed is not None),
    ("research", lambda state: state.brief is not None),
    ("tailor", lambda state: state.plan is not None),
    # An empty answers list is a finished draft stage on a posting with no questions, so this tests
    # for None rather than for truthiness.
    ("draft", lambda state: state.answers is not None),
]

# The status after a node names the stage now in progress, except for the last, which names the
# finished state.
STATUS_AFTER = {"ingest": "researching", "research": "tailoring", "tailor": "drafting", "draft": "drafted"}

RUNNERS = {"ingest": ingest_node, "research": research_node, "tailor": tailor_node, "draft": draft_node}
```

In `_execute_node`, replace the inline dispatch dict with `runner = RUNNERS[name]`.

Replace `build_graph`:

```python
def build_graph(session: Session, job: Job, deps: NodeDeps):
    """Compile the four-stage graph with its checkpoint and event boundaries.

    Every hop is conditional so a node that reports a failure ends the run instead of handing a
    half-built state to the next stage.
    """
    graph = StateGraph(JobState)
    names = [name for name, _ in NODES]
    for name in names:
        graph.add_node(name, lambda state, name=name: _execute_node(name, state, session, job, deps))
    graph.add_edge(START, names[0])
    for current, following in zip(names, names[1:]):
        graph.add_conditional_edges(
            current,
            lambda state, following=following: END if state.failed_node is not None else following,
            {END: END, following: following},
        )
    graph.add_edge(names[-1], END)
    return graph.compile()
```

In `api/app/queue.py`, widen the two status tuples:

```python
# `researched` is no longer produced by the pipeline, but Day 2 era rows hold it and have to stay
# claimable so a re-run continues them into tailoring rather than stranding them.
RUNNABLE = ("saved", "failed", "researched", "drafted")
# Statuses a job only holds while a worker is actively running it: claim() sets `running`, and
# save_checkpoint sets one of the stage names between nodes.
IN_FLIGHT = ("running", "researching", "tailoring", "drafting")
```

In `api/tests/test_queue.py`, extend `test_recover_orphans_releases_jobs_a_dead_worker_left_in_flight` to seed `tailoring` and `drafting` jobs too and expect `recover_orphans(session) == 4`.

- [ ] **Step 4: Run the graph and queue tests**

Run: `cd api && uv run pytest tests/test_graph.py tests/test_queue.py -q`
Expected: PASS.

- [ ] **Step 5: Write the failing API tests**

Append to `api/tests/test_jobs_api.py`:

```python
def test_artifacts_returns_the_resume_and_the_drafts(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(ResumeVersion(
        job_id=job.id,
        plan={"rationale": "Lattice leads", "dropped": ["numbers not in master.md#projects-lattice (7): ..."]},
        tex="\\documentclass{article}",
        pdf_path=f"{job.id}/resume.pdf",
    ))
    session.add(Draft(
        job_id=job.id,
        question="Why us?",
        word_limit=150,
        answer="Because I build agent tooling.",
        citations=[{"claim": "build agent tooling", "entry_id": "e1", "source_ref": "master.md#projects-lattice"}],
        unsupported_claims=["I have used your product for years"],
    ))
    session.commit()

    body = client.get(f"/jobs/{job.id}/artifacts").json()

    assert body["resume"]["rationale"] == "Lattice leads"
    assert body["resume"]["pdf_available"] is True
    assert body["resume"]["dropped"]
    assert body["drafts"][0]["question"] == "Why us?"
    assert body["drafts"][0]["citations"][0]["source_ref"] == "master.md#projects-lattice"
    assert body["drafts"][0]["unsupported_claims"] == ["I have used your product for years"]


def test_artifacts_is_empty_for_a_job_that_has_not_run(client, session):
    job = Job(status="saved", source_kind="text", source_value="jd")
    session.add(job)
    session.commit()

    body = client.get(f"/jobs/{job.id}/artifacts").json()
    assert body == {"resume": None, "drafts": []}


def test_resume_pdf_404s_when_the_compile_failed(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(ResumeVersion(job_id=job.id, plan={}, tex="x", compile_error="! Undefined control sequence."))
    session.commit()

    assert client.get(f"/jobs/{job.id}/resume.pdf").status_code == 404


def test_resume_pdf_serves_the_compiled_file(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routes.jobs.settings", type("S", (), {"artifacts_dir": str(tmp_path)})())
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    (tmp_path / str(job.id)).mkdir()
    (tmp_path / str(job.id) / "resume.pdf").write_bytes(b"%PDF-1.7 fake")
    session.add(ResumeVersion(job_id=job.id, plan={}, tex="x", pdf_path=f"{job.id}/resume.pdf"))
    session.commit()

    resp = client.get(f"/jobs/{job.id}/resume.pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")


def test_resume_pdf_refuses_a_path_outside_the_artifacts_root(client, session, tmp_path, monkeypatch):
    """pdf_path is written by our own code, but a traversal guard is cheaper than trusting that."""
    monkeypatch.setattr("app.routes.jobs.settings", type("S", (), {"artifacts_dir": str(tmp_path)})())
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add(ResumeVersion(job_id=job.id, plan={}, tex="x", pdf_path="../../etc/passwd"))
    session.commit()

    assert client.get(f"/jobs/{job.id}/resume.pdf").status_code == 404
```

Extend the file's `app.models` import to include `Draft` and `ResumeVersion`. The `client` fixture already exists at the top of the file and the new tests use it as written.

The same file already holds the one true full-stack test, which drives `POST /jobs`, `process_one` and the SSE replay against a fake Anthropic client. It now walks four nodes instead of two, so it needs three changes to stay meaningful rather than merely passing:

1. Extend `FakeMessages.parse` to answer for the tailor node's schema as well. Its current body branches on `schema is ParsedJD`; make it a three-way branch, with the plan citing an entry the test seeds:

```python
            if schema is ParsedJD:
                parsed = ParsedJD(
                    company="Acme Robotics",
                    role="Senior Backend Engineer",
                    requirements=["Python", "Postgres"],
                    questions=[],
                )
            elif schema is BulletPlan:
                parsed = BulletPlan(
                    rationale="Lattice is the closest match.",
                    roles=[PlannedRole(
                        title="Engineer", org="Acme", location="Toronto, ON", dates="2026",
                        bullets=[PlannedBullet(text="Shipped a relay server", entry_id=entry_ids["master.md#projects-lattice"])],
                    )],
                    projects=[PlannedProject(
                        name="Lattice", stack="TypeScript", dates="2026",
                        bullets=[PlannedBullet(text="Shipped a router", entry_id=entry_ids["master.md#projects-lattice"])],
                    )],
                    skills=["Languages: Python"],
                )
            else:
                parsed = ResearchBrief(summary="Acme Robotics builds warehouse robots.")
```

2. Before the `client.post("/jobs", ...)` call in that test, seed one verified entry the plan can cite and pin the compile boundary. `entry_ids` is the dict the fake closes over:

```python
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Lattice", "## Projects\n### Lattice\nBuilt a relay server routing tasks across agents with a learned router.", "master.md#projects-lattice")],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    entry_ids = {r.source_ref: str(r.id) for r in session.execute(select(LibraryEntry)).scalars().all()}
    monkeypatch.setattr("app.pipeline.nodes.tailor.compile_pdf", lambda tex, out_dir, name="resume": _fake_pdf(out_dir, name))
```

with a module-level helper and the `monkeypatch` fixture added to the test's arguments:

```python
def _fake_pdf(out_dir, name="resume"):
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}.pdf"
    target.write_bytes(b"%PDF-1.7 fake")
    return target
```

3. Update the two assertions that encode the old two-stage shape: `checkpoint["status"]` becomes `"drafted"`, and the expected SSE payload list gains the `tailor` and `draft` started/finished pairs before `("run.finished", None)`. The parsed JD has no questions, so the draft node no-ops and needs no fake of its own; add `assert checkpoint["state"]["answers"] == []` to pin that.

Add the imports the file now needs: `Chunk`, `FakeEmbedder`, `sync_chunks`, `LibraryEntry`, and `BulletPlan`, `PlannedBullet`, `PlannedProject`, `PlannedRole` from `app.pipeline.state`.

- [ ] **Step 6: Run the API tests to verify they fail**

Run: `cd api && uv run pytest tests/test_jobs_api.py -q`
Expected: FAIL with 404s on `/artifacts`, since the routes do not exist yet.

- [ ] **Step 7: Add the two endpoints**

In `api/app/routes/jobs.py`, add `from pathlib import Path` and `from app.config import settings`, extend the existing `from fastapi.responses import StreamingResponse` to `from fastapi.responses import FileResponse, StreamingResponse`, and extend `from app.models import Event, Job` to `from app.models import Draft, Event, Job, ResumeVersion`. Then add the two routes, after `get_job`:

```python
@router.get("/{job_id}/artifacts")
def get_artifacts(job_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    """The reviewable output of a run: the latest resume plus every drafted answer."""
    resume = session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job_id)
        .order_by(ResumeVersion.created_at.desc(), ResumeVersion.id.desc())
    ).first()
    drafts = session.scalars(
        select(Draft).where(Draft.job_id == job_id).order_by(Draft.created_at, Draft.id)
    ).all()
    return {
        "resume": None
        if resume is None
        else {
            "id": str(resume.id),
            "rationale": resume.plan.get("rationale"),
            "dropped": resume.plan.get("dropped", []),
            "pdf_available": resume.pdf_path is not None,
            "compile_error": resume.compile_error,
        },
        "drafts": [
            {
                "id": str(d.id),
                "question": d.question,
                "word_limit": d.word_limit,
                "char_limit": d.char_limit,
                "answer": d.answer,
                "citations": d.citations,
                "unsupported_claims": d.unsupported_claims,
                "over_limit": d.over_limit,
            }
            for d in drafts
        ],
    }


@router.get("/{job_id}/resume.pdf")
def get_resume_pdf(job_id: uuid.UUID, session: Session = Depends(get_session)) -> FileResponse:
    """Serve the compiled resume. 404 covers both "never compiled" and "compile failed"."""
    resume = session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job_id)
        .order_by(ResumeVersion.created_at.desc(), ResumeVersion.id.desc())
    ).first()
    if resume is None or resume.pdf_path is None:
        raise HTTPException(status_code=404, detail="no compiled resume for this job")

    root = Path(settings.artifacts_dir).resolve()
    path = (root / resume.pdf_path).resolve()
    # pdf_path is written by the tailor node, not by a user, but a containment check costs one line
    # and turns a future bug into a 404 instead of an arbitrary file read.
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="no compiled resume for this job")
    return FileResponse(path, media_type="application/pdf", filename=f"resume-{job_id}.pdf")
```

- [ ] **Step 8: Run the API tests to verify they pass**

Run: `cd api && uv run pytest tests/test_jobs_api.py -q`
Expected: PASS.

- [ ] **Step 9: Show the output on the run page**

In `web/src/app/runs/page.tsx`, add the artifact types, fetch them when the run reaches a terminal event, and render them below the event list.

Add to the types at the top:

```tsx
type Citation = { claim: string; entry_id: string; source_ref: string };

type DraftOut = {
  id: string;
  question: string;
  answer: string;
  citations: Citation[];
  unsupported_claims: string[];
  over_limit: boolean;
};

type Artifacts = {
  resume: { rationale: string | null; dropped: string[]; pdf_available: boolean; compile_error: string | null } | null;
  drafts: DraftOut[];
};
```

Add `const [artifacts, setArtifacts] = useState<Artifacts | null>(null);` next to the other state, clear it in `start()` alongside `setEvents([])`, and load it when the stream ends. Replace the two `TERMINAL.has(event.type)` and `stream.close()` branches in `stream.onmessage` with:

```tsx
        setEvents((prev) => [...prev, event]);
        if (TERMINAL.has(event.type)) {
          stream.close();
          setRunning(false);
          fetch(`/api/jobs/${job.id}/artifacts`)
            .then((r) => (r.ok ? r.json() : null))
            .then(setArtifacts)
            .catch(() => setArtifacts(null));
        }
```

Then render, after the `<ol>` of events:

```tsx
      {artifacts?.resume && (
        <section className="flex flex-col gap-2 rounded-md border p-4">
          <h2 className="font-medium">Tailored resume</h2>
          {artifacts.resume.rationale && (
            <p className="text-muted-foreground text-sm">{artifacts.resume.rationale}</p>
          )}
          {artifacts.resume.pdf_available && jobId ? (
            <a className="text-sm underline" href={`/api/jobs/${jobId}/resume.pdf`} target="_blank" rel="noreferrer">
              Open the compiled PDF
            </a>
          ) : (
            <p className="text-sm text-amber-600">
              Compile failed, the .tex and the bullet plan were kept: {artifacts.resume.compile_error}
            </p>
          )}
          {artifacts.resume.dropped.length > 0 && (
            <ul className="text-muted-foreground list-disc pl-5 text-xs">
              {artifacts.resume.dropped.map((reason) => (
                <li key={reason}>Dropped: {reason}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {artifacts?.drafts.map((draft) => (
        <section key={draft.id} className="flex flex-col gap-2 rounded-md border p-4">
          <h2 className="font-medium">{draft.question}</h2>
          <p className="text-sm whitespace-pre-wrap">{draft.answer}</p>
          {draft.over_limit && <p className="text-sm text-amber-600">Over the stated limit.</p>}
          <ul className="text-muted-foreground list-disc pl-5 text-xs">
            {draft.citations.map((c) => (
              <li key={`${c.entry_id}-${c.claim}`}>
                {c.claim} <span className="font-mono">{c.source_ref}</span>
              </li>
            ))}
          </ul>
          {draft.unsupported_claims.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-red-600">
              {draft.unsupported_claims.map((claim) => (
                <li key={claim}>Unsourced: {claim}</li>
              ))}
            </ul>
          )}
        </section>
      ))}
```

Then check the page renders and lints:

```bash
cd web && npx tsc --noEmit && npm run lint 2>&1 | tail -10
```

Expected: no type errors and no new lint errors.

- [ ] **Step 10: Full suite, lint, commit**

```bash
cd api && uv run pytest -q && uv run ruff check .
cd .. && git add api/app/pipeline/graph.py api/app/queue.py api/app/routes/jobs.py api/tests web/src/app/runs/page.tsx docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "feat: four-stage pipeline with artifact endpoints and run page output"
```

---

### Task 11: re-import the library and run the whole thing for real

**Files:**
- Modify: `README.md`
- Modify: `docs/notes/backlog.md`

**Interfaces:** none. This task proves the pipeline works against the real Anthropic API, the real library and the real LaTeX toolchain, and leaves the library in the state Day 4 expects.

Everything above is unit-tested against fakes. Fakes cannot tell you that the tailor prompt produces a usable bullet plan, that the plan renders to LaTeX the real template accepts, or that a real posting's questions come back with citations that resolve. This is the task that can actually fail.

- [ ] **Step 1: Rebuild and start the stack**

```bash
docker compose build api worker 2>&1 | tail -5
docker compose up -d
docker compose ps
```

Expected: postgres, redis, api, worker and web all up. The worker runs `alembic upgrade head` before polling, so `0003` applies on boot.

- [ ] **Step 2: Re-import master.md at the new granularity**

```bash
docker compose exec -T worker python -m app.cli import-master --path /dev/stdin < ~/Documents/Resumes/content/master.md
```

If the CLI cannot read `/dev/stdin` as a path, copy the file in instead:

```bash
docker compose cp ~/Documents/Resumes/content/master.md worker:/tmp/master.md
docker compose exec -T worker python -m app.cli import-master --path /tmp/master.md
```

Expected: `imported 31, deleted 7`. The delete count is the seven old coarse chunks being replaced, which is the intended cleanup rather than a problem. Then confirm the shape:

```bash
docker compose exec -T postgres psql -U tailor -d tailor -c \
  "select source_ref, length(content) from library_entries where source = 'master_md' order by length(content) desc limit 10;"
```

Expected: per-project and per-job refs like `master.md#projects-lattice`, and a largest entry of 12,151 characters (the BMO job) rather than the old 34,365 character Backlog blob.

- [ ] **Step 3: Re-import the filtered GitHub repos**

```bash
docker compose exec -T worker python -m app.cli import-github --repo 3-rt/lattice
docker compose exec -T worker python -m app.cli import-github --repo 3-rt/solpredict
docker compose exec -T worker python -m app.cli list-unverified
```

Expected: far fewer Lattice entries than the previous 30, with no `Prerequisites`, `Troubleshooting` or `Step N` titles, plus SolPredict's `architecture`, `ml-pipeline`, `models` and `api-reference` material. `list-unverified` prints them all.

**Do not run `verify` on them.** Auto-ingested entries are not citable until Basil approves them, and approving them yourself would remove the only human gate on the corpus. Copy the `list-unverified` output into the Day 4 startup note as a Basil action item during the close-out.

- [ ] **Step 4: Run one real posting end to end**

Use a posting with application questions so the draft node actually runs. This costs real Anthropic and Voyage credit; run it **once**.

```bash
JD=$(python3 -c '
import json
print(json.dumps({"source": """Agent Infrastructure Engineer at Cortex Labs (San Francisco, hybrid)

We are building the orchestration layer for production LLM agents. You will own the runtime that
schedules agent work, streams progress to operators, and keeps long-running runs recoverable.

What we look for:
- Strong Python and TypeScript
- Experience building agentic workflows with a framework such as LangGraph
- Retrieval systems: vector search, hybrid ranking, evaluation of retrieval quality
- FastAPI, Postgres, Redis, Docker
- Comfort owning a system end to end, from schema to dashboard

Application questions:
1. Tell us about an agentic system you have built and what made it hard. (200 words maximum)
2. What is something you have learned recently outside of work? (600 characters maximum)
"""}))')

JOB=$(curl -s -X POST localhost:8000/jobs -H 'Content-Type: application/json' -d "$JD" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
echo "job $JOB"
curl -s -X POST "localhost:8000/jobs/$JOB/run" > /dev/null
curl -sN --max-time 900 "localhost:8000/jobs/$JOB/events/stream" | grep --line-buffered '^data: '
```

Expect the stream to emit `run.started`, then a started/finished pair for each of `ingest`, `research`, `tailor` and `draft`, then `run.finished`, and close on its own. Each `node.finished` should carry a duration and token counts.

- [ ] **Step 5: Check what the run actually produced**

```bash
docker compose exec -T postgres psql -U tailor -d tailor -c \
  "select status, company, role from jobs where id = '$JOB';"
docker compose exec -T postgres psql -U tailor -d tailor -c \
  "select pdf_path, compile_error, jsonb_pretty(plan) from resume_versions where job_id = '$JOB';"
docker compose exec -T postgres psql -U tailor -d tailor -c \
  "select question, word_limit, char_limit, over_limit, jsonb_pretty(citations), unsupported_claims from drafts where job_id = '$JOB';"
curl -s -o /tmp/resume.pdf -w '%{http_code} %{size_download}\n' "localhost:8000/jobs/$JOB/resume.pdf"
```

The bar for calling this task done:

- `status = drafted`.
- `resume_versions` has a row with a non-null `pdf_path` and a null `compile_error`, and the PDF downloads with HTTP 200 and a non-trivial size. **If `compile_error` is set, that is a real finding, not an acceptable fallback for today.** The fallback exists for a bad model output, not for a broken toolchain. Read the log tail in the column and fix it.
- Every bullet in `plan` carries an `entry_id`, and `plan.dropped` is either empty or explains itself. A long `dropped` list is worth a line in the commit body: it means the prompt and the validator disagree about what is groundable, which is signal for Day 6's evals.
- Two `drafts` rows, one per question, with the stated limits recorded. The 200 word answer should be at or under 200 words and the 600 character one at or under 600 characters, with `over_limit = false`.
- Citations resolve: every `source_ref` in a citation is a `source_ref` that exists in `library_entries`, and every cited entry is `verified = true`. Check the last part directly:

```bash
docker compose exec -T postgres psql -U tailor -d tailor -c \
  "select c->>'source_ref' as ref, e.verified from drafts d, jsonb_array_elements(d.citations) c
   left join library_entries e on e.source_ref = c->>'source_ref' where d.job_id = '$JOB';"
```

Expected: every row `verified = t` and no NULLs. A NULL means a citation points at a ref that does not exist, which is a grounding bug and a blocker.

- [ ] **Step 6: Open the PDF and read it**

```bash
open /tmp/resume.pdf
```

House rule, and it matters more here than anywhere else today: this is a document that would go to an employer. Confirm it is one page, that the Experience and Projects sections are populated and correctly formatted, that no bullet is truncated mid-sentence (the tell for an escaping bug), that no stray `\` or `{` shows up in the text, and that the header and Education block are intact. If a bullet claims something Basil did not do, stop and write it into `docs/notes/day3-blockers.md`; that is the failure this whole day exists to prevent.

- [ ] **Step 7: One visual check of the run page**

Load `http://localhost:3000/runs` with the Playwright or Chrome tool, paste the same posting, and take exactly one screenshot after the run finishes. Confirm the resume section, the PDF link, and both drafted answers with their citations render, and that nothing overflows its container. Fix anything obviously broken and move on; Day 4 builds the real review UI.

- [ ] **Step 8: Update the docs**

In `README.md`, extend the pipeline description to four stages and document the new commands and endpoints: `GET /jobs/{id}/artifacts`, `GET /jobs/{id}/resume.pdf`, and the fact that compiled resumes land in `data/artifacts/<job_id>/`. Note that the worker image carries TeX Live and is therefore large.

Append to `docs/notes/backlog.md`:

```markdown
## Resume template carries real contact details (latent, no trigger today)

`api/app/tailor/template.tex` is a vendored copy of Basil's resume and holds his real phone number
and email. The repo is private, so this is fine today. Parameterize the header before the repo is
ever made public or handed to anyone outside the project.

## Draft node re-runs are not versioned (forced by Day 4)

`drafts.version` always writes 1. Day 4's review UI lets Basil edit and re-run a single stage, which
needs a real version per question rather than a column that is always 1.
```

- [ ] **Step 9: Commit**

```bash
git add README.md docs/notes/backlog.md docs/plans/2026-07-30-day3-grounded-generation.md
git commit -m "docs: four-stage pipeline, artifact endpoints, and new backlog items"
```

---

## Day 3 close-out

Do this once all eleven tasks are ticked. It is the last thing you do today.

- [ ] **Commit everything outstanding.** `git status --short` must come back empty. Loose work-in-progress never reaches the gate, so if anything is uncommitted, commit it now with a real message describing what it is.

- [ ] **Confirm the baseline is green before gating:** `cd api && uv run pytest -q && uv run ruff check .`, plus `cd web && npx tsc --noEmit`. Do not start the gate on a red suite; fix it first.

- [ ] **Confirm the real end-to-end run happened** (Task 11 steps 4 to 6) and met every item on that bar, especially the compiled PDF and the citation-resolution query. If it did not, that is a blocker, not a thing to gate around.

- [ ] **Run the no-mistakes gate.** Invoke the `no-mistakes` skill via the Skill tool (equivalently `/no-mistakes`). Do not hand-roll this as a bare `git push no-mistakes day3-grounded-generation` - the skill runs the full pipeline: AI code review, tests, lint, docs, the push, the PR, and CI. Let it finish.

  Rules from AGENTS.md that apply here, and are not negotiable:
  - **Gate exactly once for the day.** One review run covers the whole day's diff. Do not run it per task, and do not re-run it to see if a finding "went away."
  - **Never push straight to origin.** The committed `.githooks/pre-push` hook blocks it for any agent or human.
  - **If the gate reports findings, fix them.** Never bypass the gate to avoid a finding, and never use `--no-verify` to get around one. Commit each fix on `day3-grounded-generation` with a `no-mistakes(...)` prefix, matching Day 1 and Day 2.
  - If a finding is genuinely wrong or genuinely out of scope for Day 3, do not silently ignore it: write it into `docs/notes/day3-blockers.md` with your reasoning so Basil can rule on it.

- [ ] **Record the outcome for Basil.** The gate opens a PR. Put its number and URL, plus a one-line summary of any findings and what you did about them, at the top of `docs/notes/day4-startup.md`. He merges it; you do not.

- [ ] **Write `docs/notes/day4-startup.md`** in the same shape as `day3-startup.md`: how the day should be run, current delivery state, what is already configured, what is explicitly out of scope, and what Basil must do before Day 4 starts. Two things belong in his action items specifically: **approving the unverified GitHub entries** from Task 11 step 3 (paste the `list-unverified` output so he can approve or reject per entry, and note that `python -m app.cli verify --id <id>` is the per-entry command), and deciding whether the `plan.dropped` list from the live run points at a prompt problem worth fixing before evals. Append any new deferred findings to `docs/notes/backlog.md` rather than fixing them.

- [ ] **Stop.** Do not begin Day 4. Day plans are written just-in-time, one per day, and Day 4's plan does not exist yet.

