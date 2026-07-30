# Day 3 startup and handoff

**Day 2 PR:** [#2](https://github.com/3-rt/tailor/pull/2) - merged into `main` as `22d82f2` after the no-mistakes gate passed; GitHub had no separate CI checks configured. No-mistakes found and fixed pipeline failure accounting, replay and resume gaps, SSRF and response-boundary issues, queue durability, source grounding, SSE cursor handling, worker recovery, and fresh-stack migration ordering.

## The Day 3 plan exists and is approved

`docs/plans/2026-07-30-day3-grounded-generation.md`, approved by Basil on 2026-07-30. **Go read it and execute it.** It opens with a "Start here" section carrying the branch command, the baseline check, and the verified preconditions. Everything you need is in that file; this note is only the handoff record.

Do not re-plan, do not re-brainstorm, and do not ask for approval again.

## Decisions Basil made while the plan was written, 2026-07-30

- **GitHub connector: filter, do not cut.** He chose relevance filtering over the spec's sanctioned master.md-only cut. `3-rt/solpredict` is added after the filter lands.
- **Resume bullets: select and reword, entry-grounded.** Every bullet carries the `entry_id` it came from, and a validator drops any bullet whose entry was not retrieved or whose numbers do not survive from the source. He chose this over free synthesis with section-level citations.
- **`pdflatex`, not tectonic.** Approved after being shown both options. His template uses pdfTeX primitives (`\input{glyphtounicode}`, `\pdfgentounicode=1`) that give the PDF an ATS-readable text layer; tectonic's XeTeX engine cannot compile them at all. Verified: `python:3.12-slim` plus three TeX Live packages compiles the unmodified template to a one-page 112,731-byte PDF, matching his own build. The worker image grows to roughly 939MB.

## How Basil wants Day 3 run

Preserve the day-by-day process: execute the one bounded plan task by task with the protocol that plan defines. Inline in a single session, no subagents, commit at task boundaries, and use the no-mistakes gate once at the end of the day. Optimize for token cost, not speed. He is not watching; if you get blocked, write `docs/notes/day3-blockers.md` and stop rather than improvising.

## Where things stand

Day 2 is complete and merged into `main` at `40acd3c`. The pipeline accepts a pasted job URL or raw text, checkpoints after each node, resumes unfinished work, records token and latency events, and produces a research brief grounded in genuine source URLs.

Environment is configured and was re-verified on 2026-07-30: `.env` holds working Anthropic, Voyage and GitHub credentials, `core.hooksPath` points at `.githooks`, the `no-mistakes` remote is set, and Docker has roughly 34GB free after a prune that reclaimed 10.76GB (images and build cache only; all `pgdata` volumes were preserved). The Compose stack was left running.

The library is still at Day 2 granularity: 7 coarse `master.md` chunks plus 30 mostly-noise `3-rt/lattice` entries. Task 1 and Task 2 of the plan fix that, and Task 11 re-imports.

## What remains out of scope

Day 3 is limited to the tailor and draft nodes plus the retrieval prerequisites. The kanban dashboard and review UI remain Day 4, memory retrieval and the MCP server remain Day 5, evals and Langfuse remain Day 6. Resume variants, the profile-facts store and the past-answers voice corpus land with the days that need them. The silent library wipe on an unreachable private repository and Ruff formatting adoption remain deferred.

## Basil's action items

None before execution starts. Two land during the day, and the plan's close-out collects them into `docs/notes/day4-startup.md`:

- Approve or reject the unverified GitHub library entries imported in Task 11, per entry, with `python -m app.cli verify --id <id>`. Until he does, drafts cite `master.md` only, which is correct rather than a limitation.
- Merge the PR the gate opens. The agent never merges.
