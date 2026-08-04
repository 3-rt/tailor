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

## Private eval corpus secret needs refreshing after library imports

`api/evals/corpus/library_snapshot.jsonl` and `voice_samples.jsonl` hold Basil's resume material, phone number, personal email, and real application answers, so they are gitignored and CI receives them only through the `TAILOR_EVAL_CORPUS` repository secret. The maintenance consequence is that the secret becomes stale whenever `master.md` is re-imported or accepted answers change. Refresh the local exports, run `cd api && uv run python -m app.evals.cli pack-secret`, and replace the repository secret. The separate `api/app/tailor/template.tex` contact-details item remains open.

## past_answers was never built

Spec section 4 names a `past_answers` table as the voice corpus, but Day 4 built `edits` instead and accepted answers currently live in `edits.after_text`. The voice eval exports from there. Any work that needs accepted answers not created through an edit, such as importing `content/past-applications.md`, forces a real accepted-answer source into scope.

## Mount-time fetch trips react-hooks/set-state-in-effect (lint suppression)

`pipeline-board.tsx` and `job-review.tsx` each carry one `eslint-disable-next-line react-hooks/set-state-in-effect` on their initial `void load()`. Every setState inside `load` runs after an await, but the rule cannot see through the async boundary. Both are polling clients, so they cannot move to a server component. Remove the suppressions if React or Next ships a data-loading primitive that fits a polling client.

## Host and container both npm install into web/node_modules (developer hazard)

The `web` service bind-mounts `./web` and runs `npm install` on every start, so a host-side `npm install` racing a container restart can leave the tree half-installed, and deleting `web/.next` under a running dev server corrupts the Turbopack cache. Both cost real time on Day 4. Fix by giving the container an anonymous volume for `node_modules`, or by not running `next dev` in Compose at all once the app is deployed elsewhere.

## Claim-level validation for fact memories (forced before fact prompt injection)

Fact memories remain stored and visible, but safe generative retrieval currently injects only `voice_rule` and `preference` memories. Prompt wording and citation resolution cannot prove every free-text resume or draft claim, so injecting a fact memory could license an uncited claim even though the memory itself cannot become a citation.

Fix: build claim-level validation that checks fact-memory content and every resulting claim against retrieved verified library entries before allowing fact memories into tailor or draft prompts. Keep fact memories out of artifact attribution until they are actually injected.

## resume_variants and skip-tailor runs (forced by the first speed-oriented run mode)

Spec sections 2.3 and 4 require named reusable resumes that can be imported or saved from a tailored output, selected at run start, and attached to a job while the graph skips the tailor stage. Day 5 deliberately deferred this because the table alone is not useful without the import path, run-mode selector, and graph branch. Any day that wants to skip tailoring for speed or token savings forces this work into scope.
