# Backlog - deferred fixes

Items found mid-build that are real but not blocking the current day's work. Pull them into a day plan when they reach the critical path; each one names the day that forces the issue.

## master.md content pruning (Basil, not an agent)

Basil's own content and voice, so he edits it. The new per-entry retrieval makes it easier to see which material is carrying weight. The Backlog / Notes section is higher value than its name suggests: it holds behavioral-answer material (the gym story, the coffee-chat story) that application questions need.

## Silent library wipe on an unreachable repo (latent, no trigger today)

`_get` in `api/app/library/github.py` treats 404 as absence and returns None, which is correct for an optional `docs/` folder but wrong for the repo itself. A private repo fetched without a token also returns 404, so `fetch_repo_docs` returns empty, and `sync_chunks` in `api/app/library/importer.py` then falls through to `true()` in its stale-entry cleanup and deletes every entry under the prefix. Cannot bite while `3-rt/lattice` is public.

Fix: check the repo endpoint first and raise if the repo itself is unreachable, and refuse to delete everything when a fetch returns zero documents.

## ruff format not adopted (cosmetic)

`ruff check` is the gate. Ruff formatting has not been adopted because its default line length disagrees with the codebase's wider style. Adopting it means picking a line length and taking an isolated mechanical diff so it never muddies a feature review.

## Resume template carries real contact details (latent, no trigger today)

`api/app/tailor/template.tex` is a vendored copy of Basil's resume and holds his real phone number and email. The repo is private, so this is fine today. Parameterize the header before the repo is ever made public or handed to anyone outside the project.

## Draft node re-runs are not versioned (forced by Day 4)

`drafts.version` always writes 1. Day 4's review UI lets Basil edit and re-run a single stage, which needs a real version per question rather than a column that is always 1.
