# Day 5 startup and handoff

**Day 4 PR:** [#4](https://github.com/3-rt/tailor/pull/4), merged into `main` as `91a6fde` on 2026-07-31. The no-mistakes gate raised one finding: two simultaneous answer saves could both pass the stale-write check because the draft row was never locked before reading its latest edit, so one accepted edit would be silently superseded instead of rejected with a 409. Basil chose to fix it, and the gate serialized the save path with a row lock and added a regression test; no findings remain. The repo has no GitHub Actions workflows, so PRs carry no status checks; verification is the gate's own run plus the local suites recorded below.

## How Basil wants Day 5 run

Day 4 is merged and closed out. Start from `main`, use the writing-plans workflow to write the Day 5 implementation plan just in time, get Basil's approval, then execute that approved plan with its review checkpoints. Do not rerun Day 4.

Day 5 is the memory retrieval and MCP day. Preserve the verified-only grounding boundary, the four-stage pipeline, and the Day 4 separation between application status and worker lifecycle.

## Where things stand

Day 4 is complete and merged to `main`. The bare run page is gone. Tailor now opens on a responsive seven-column application board, and every job has a review dossier where the research brief, the resume bullet plan with its verified evidence, and every generated answer can be inspected and edited.

`jobs.status` is now purely the durable application board state and is constrained to `saved`, `researched`, `drafted`, `in_review`, `ready`, `submitted`, and `replied`. Worker ownership lives in the new `run_status` and `current_stage` columns, so a failed or interrupted run no longer rewinds application progress and a card sitting in review no longer blocks a re-run. Only a run explicitly marked `queued` is claimable, which is what keeps a duplicate queue entry from starting a second concurrent run.

Generated artifacts are immutable numbered versions. `resume_versions.version` and `drafts.version` are unique within their lineage, compiled resumes are written as `resume-v<n>.pdf`, and re-running a stage invalidates only that stage and its dependents while the previous versions stay in history. The review read model always selects the newest version per artifact.

A saved answer edit is authoritative user input: it rejects stale browser state with a 409, records exact Levenshtein character distance, and commits before anything is queued, so a memory queue that is down loses the learning rather than the answer. Each saved edit enqueues a tagged `memory` work item on the same reliable Redis list the pipeline uses, and the existing single worker extracts at most one typed memory from the before text, after text, question, role, and company alone. It never consults the experience library.

### Test and verification counts

- 290 backend tests pass (`cd api && uv run pytest -q`), Ruff clean.
- 12 Playwright cases pass (`cd web && npm run test:e2e`), ESLint and `tsc --noEmit` clean, `npm run build` succeeds.
- Migrations `0005`, `0006`, and `0007` are applied; the Compose database reports `0007`.

### The real Day 4 verification run

The live job is still `f4e453ba-8e2c-4495-965b-3a48af982a2c` (Cortex Labs, Agent Infrastructure Engineer). It survived the status migration with board status `drafted`, `run_status` `completed`, `current_stage` null, resume version 1 with a working PDF and no compile error, both answers at version 1, all 13 citations intact, and all 4 resume evidence entries still `verified: true`.

Through the UI, its board status was moved `drafted -> in_review`, which persisted and logged an append-only `job.status_changed` event with `actor: human`. Its current board status is therefore `in_review`, not `drafted`.

The second answer ("What is something you have learned recently outside of work?") was rewritten through the side-by-side editor to lead with the takeaway. The UI reported 491 of 600 characters before saving. The save returned immediately, recorded an edit distance of 351 characters, and the worker resolved the extraction to `complete`. The stored memory is type `voice_rule`, scope `global`, content "Lead with the takeaway in the first sentence and close by stating the general lesson explicitly; avoid em dashes and avoid opening with scene-setting narrative." Its embedding is 1024 dimensions, and the `memory.extracted` event recorded 1130 input tokens, 81 output tokens, and 5566 ms. That memory is visible and deactivatable in the review ledger and does not affect generation yet.

## What is already configured

`.env` holds working Anthropic, Voyage and GitHub credentials. `core.hooksPath` points at `.githooks`, and the `no-mistakes` remote is configured. The Compose stack was rebuilt from the Day 4 code and left running: API on `http://localhost:8000`, web on `http://localhost:3000`, Postgres on 5432, Redis on 6379. The worker applies migrations before consuming work, and both API and worker images contain TeX Live for `pdflatex`.

The library still holds 31 verified `master.md` entries and 88 unverified GitHub entries. Generation continues to exclude every unverified entry, and one active memory exists.

## Day 5 scope from the approved spec

- Retrieve active memories into the tailor and draft prompts, closing the preference loop Day 4 only opened.
- Build the MCP server and its tools.
- Finish flow polish left open by Day 4.
- Revisit resume variants and the attach-a-saved-resume mode only if the Day 5 plan identifies them as required for the run-start flow. Do not pull them into Day 4 close-out.

## What remains out of scope

Do not implement Day 5 from this note; its detailed plan must be written and approved just in time. Evals, judge calibration, retrieval evals, Langfuse, and CI eval gates remain Day 6. AWS or Railway deployment, Gmail, scheduling, auto-apply, and the demo remain Day 7. Deferred non-blocking findings live in `docs/notes/backlog.md`; four new ones were added on Day 4.

## Basil's action items

1. Read the extracted memory above and deactivate it in the review ledger if it does not match how you actually want future answers written. It is display-only until Day 5 wires retrieval, so this is the cheap moment to correct it.
2. Optional, unchanged from Day 4: the 88 GitHub entries remain unverified and are correctly excluded from generation. Verify any you want cited with `python -m app.cli verify --id <id>`. This is not a Day 5 blocker.
