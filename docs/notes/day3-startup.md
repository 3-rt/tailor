# Day 3 startup and handoff

**Day 2 PR:** [#2](https://github.com/3-rt/tailor/pull/2) - merged into `main` as `22d82f2` after the no-mistakes gate passed; GitHub had no separate CI checks configured. No-mistakes found and fixed pipeline failure accounting, replay and resume gaps, SSRF and response-boundary issues, queue durability, source grounding, SSE cursor handling, worker recovery, and fresh-stack migration ordering.

## The Day 3 plan exists and is approved

`docs/plans/2026-07-30-day3-grounded-generation.md`, approved by Basil on 2026-07-30, has been executed through its close-out checks. Its unchecked no-mistakes gate and post-gate handoff steps are all that remain. Do not rerun completed implementation steps.

Do not re-plan, do not re-brainstorm, and do not ask for approval again.

## Decisions Basil made while the plan was written, 2026-07-30

- **GitHub connector: filter, do not cut.** He chose relevance filtering over the spec's sanctioned master.md-only cut. `3-rt/solpredict` is added after the filter lands.
- **Resume bullets: select and reword, entry-grounded.** Every bullet carries the `entry_id` it came from, and a validator drops any bullet whose entry was not retrieved or whose numbers do not survive from the source. He chose this over free synthesis with section-level citations.
- **`pdflatex`, not tectonic.** Approved after being shown both options. His template uses pdfTeX primitives (`\input{glyphtounicode}`, `\pdfgentounicode=1`) that give the PDF an ATS-readable text layer; tectonic's XeTeX engine cannot compile them at all. Verified: `python:3.12-slim` plus three TeX Live packages compiles the unmodified template to a one-page 112,731-byte PDF, matching his own build. The worker image grows to roughly 939MB.

## How Basil wants Day 3 run

The task-by-task implementation is complete. Preserve the single no-mistakes gate, record its outcome in `docs/notes/day4-startup.md`, and stop without beginning Day 4.

## Where things stand

Day 3 implementation is complete on `day3-grounded-generation`. The current product status and common local usage are in `README.md`; the checked plan boxes are the execution record, and the next unchecked step is the no-mistakes gate.

Environment is configured and was re-verified on 2026-07-30: `.env` holds working Anthropic, Voyage and GitHub credentials, `core.hooksPath` points at `.githooks`, the `no-mistakes` remote is set, and Docker has roughly 34GB free after a prune that reclaimed 10.76GB (images and build cache only; all `pgdata` volumes were preserved). The Compose stack was left running.

`master.md` has been re-imported as heading-aware leaf chunks with grounding metadata. Filtered entries from `3-rt/lattice` and `3-rt/solpredict` remain unverified and therefore excluded from generation until Basil reviews them.

## What remains out of scope

Day 3 is limited to the tailor and draft nodes plus the retrieval prerequisites. The kanban dashboard and review UI remain Day 4, memory retrieval and the MCP server remain Day 5, evals and Langfuse remain Day 6. Resume variants, the profile-facts store and the past-answers voice corpus land with the days that need them. The silent library wipe on an unreachable private repository and Ruff formatting adoption remain deferred.

## Basil's action items

Two remain before Day 4 begins, and the plan's post-gate handoff collects them into `docs/notes/day4-startup.md`:

- Approve or reject the unverified GitHub library entries imported in Task 11, per entry, with `python -m app.cli verify --id <id>`. Until he does, drafts cite `master.md` only, which is correct rather than a limitation.
- Merge the PR the gate opens. The agent never merges.
