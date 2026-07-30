# Backlog - deferred fixes

Items found mid-build that are real but not blocking the current day's work. Pull them into a day plan when they reach the critical path; each one names the day that forces the issue.

## Library chunk granularity (forced by Day 3, citations)

The chunker splits on `##` only, so the units that matter in master.md are trapped inside oversized chunks: `backlog-notes` is 34,365 chars (every personal-color story), `experience` is 20,014 chars (BMO and Siemens together), `projects` is 11,055 chars (all six projects). A citation reading `master.md#projects` cannot tell a reader which project a claim came from, which breaks the grounded-citation promise in spec section 2.4. It also makes Day 6's recall@5 close to meaningless: with 7 chunks total, retrieving 5 returns most of the library.

Fix: split at `###` when a section has them, and split bullet-delimited sections like Backlog / Notes into per-item chunks. Expected result is roughly 20-25 entries where each project, job, and story is independently retrievable and precisely citable. Re-import is a straight upsert on `source_ref`, so verified flags survive, but note that changing the slug scheme changes source_refs and will orphan the old rows.

## master.md content pruning (Basil, not an agent)

Basil's own content and voice, so he edits it. Worth doing after the chunker fix, when per-entry retrieval makes it obvious which material is carrying weight. The Backlog / Notes section is higher value than its name suggests: it holds behavioral-answer material (the gym story, the coffee-chat story) that application questions need.

## GitHub connector relevance filtering (forced by Day 3, or cut)

The connector imported setup documentation rather than engineering substance: `Step 2: Get the device token`, `Troubleshooting`, `Prerequisites` three times, `Step 4: Start Lattice`. Roughly 5 of the 30 entries are useful (`Architecture`, `Tech Stack`, `The pitch (one sentence)`, `Insights (analytics service)`). Setup instructions say nothing about Basil's contribution and are actively misleading as citation sources for application answers.

Fix: skip setup, prerequisites, and troubleshooting sections at import, or drop the connector to master.md-only. The connector is already item 4 in the pre-agreed cut order in spec section 8, so cutting it is sanctioned rather than a concession.

Once filtering exists, add `3-rt/solpredict` as a second repo (Basil asked 2026-07-29). No code change is needed: `import-github --repo` already namespaces `source_ref` per repo, and the stale-entry cleanup only touches that repo's prefix, so a second import is purely additive. SolPredict's docs are a better fit than Lattice's, carrying `architecture.md`, `ml-pipeline.md`, `models.md`, and `api-reference.md` rather than setup instructions. Importing it before the filter lands would just add more noise to hand-verify.

## Silent library wipe on an unreachable repo (latent, no trigger today)

`_get` in `api/app/library/github.py` treats 404 as absence and returns None, which is correct for an optional `docs/` folder but wrong for the repo itself. A private repo fetched without a token also returns 404, so `fetch_repo_docs` returns empty, and `sync_chunks` in `api/app/library/importer.py` then falls through to `true()` in its stale-entry cleanup and deletes every entry under the prefix. Cannot bite while `3-rt/lattice` is public.

Fix: check the repo endpoint first and raise if the repo itself is unreachable, and refuse to delete everything when a fetch returns zero documents.

## ruff format not adopted (cosmetic)

`ruff check` passes and is the gate; `ruff format --check` would reformat 14 of 25 Python files because no `line-length` is configured and ruff's 88-char default disagrees with the codebase's wider style (max line 161, 26 lines over 100). Adopting it means picking a line length and taking a mechanical diff across every Day 1 file. Basil's call, best done as its own isolated commit so it never muddies a gate review.

## Resume template carries real contact details (latent, no trigger today)

`api/app/tailor/template.tex` is a vendored copy of Basil's resume and holds his real phone number and email. The repo is private, so this is fine today. Parameterize the header before the repo is ever made public or handed to anyone outside the project.

## Draft node re-runs are not versioned (forced by Day 4)

`drafts.version` always writes 1. Day 4's review UI lets Basil edit and re-run a single stage, which needs a real version per question rather than a column that is always 1.
