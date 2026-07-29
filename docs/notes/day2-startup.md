# Day 2 startup and handoff (rewritten 2026-07-29)

Read this first, then `docs/plans/2026-07-29-day2-pipeline.md` and execute it. Do not read `docs/CONTEXT.md` or `docs/specs/` unless something in the plan genuinely does not make sense; the plan already carries the constraints that matter, and re-reading background costs tokens for nothing.

## How Basil wants today run

Inline in a single session, **no subagents**, unattended. Token cost matters, wall-clock time does not. The full working rules are in the plan under "Execution protocol"; follow them exactly. The short version: one task at a time, tick each checkbox as you go, commit at every task boundary, keep prose to two sentences per task, and never call the Agent tool.

## Where things stand

Branch is `day2-pipeline`, cut from `main` after Day 1's PR #1 merged. Three commits on it already, all environment and docs work, no pipeline code yet:

- `7fcf867` real embeddings on voyage-4 with token-aware batching and 429 backoff
- `ff2ca19` + `2f6a444` backlog of deferred fixes
- `3ae8011` the Day 2 plan itself

Day 1 is merged to `main` and green: 32 tests pass, `ruff check` is clean. `docker compose ps` should show postgres, redis, api, and web up; bring them up if not.

## Environment is fully configured, nothing is blocked

`.env` is gitignored and now holds real values for all of it:

- `ANTHROPIC_API_KEY` is set. Day 2 makes real Claude calls.
- `VOYAGE_API_KEY` is set and `EMBEDDING_MODEL=voyage-4` (voyage-3.5 is legacy and has no free tokens; voyage-4 gives 200M free and keeps the same 1024 dimensions, so no schema change).
- `GITHUB_TOKEN` is set, lifting the API rate limit from 60/hr to 5000/hr.

The library is already imported with **real** embeddings, not the deterministic fake: 37 entries, 7 verified `master_md` and 30 unverified `github_repo` from `3-rt/lattice`. Confirmed dense (zero zero-dimensions per vector) and semantically working. Nothing about the library needs re-running today.

Note the Voyage account has no payment method, so it sits below Tier 1 and throttles hard: a full re-embed takes about 80 seconds per import while the backoff paces it. That is expected, not a bug. Do not re-import unless a task asks you to.

## What is deliberately not today's work

`docs/notes/backlog.md` holds five real findings that are **out of scope for Day 2**: the library chunker granularity problem, master.md pruning, GitHub connector relevance filtering plus adding `3-rt/solpredict`, the silent library wipe on an unreachable private repo, and ruff format adoption. Two of them are forced by Day 3. Do not fix them today, and do not let them pull focus. If you find a sixth, append it to that file rather than acting on it.

## Basil's action items

None. Everything he needed to supply is supplied. If a task turns out to need something from him, write it into `docs/notes/day2-blockers.md`, commit, and stop.

## Definition of done for today

All ten tasks ticked, nothing left uncommitted, `cd api && uv run pytest -q` green, `ruff check .` clean, and one real job run end to end through the live Anthropic API producing a brief with genuine source URLs.

Then run the close-out at the bottom of the plan. The important part: **invoke the `no-mistakes` skill** (not a bare `git push`) to gate the day's work. It runs review, tests, lint, docs, push, PR, and CI in one pass. Gate exactly once for the whole day, fix any findings rather than bypassing them, and never push straight to origin. Finish by writing `docs/notes/day3-startup.md` in the same shape as this file, with the PR number at the top, so tomorrow starts cold-startable too. Do not start Day 3.
