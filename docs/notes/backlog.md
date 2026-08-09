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

## The extracted opening-style voice rule is inactive, so drafts still open generically (Basil, 2026-08-06)

Reviewing eight drafted answers during Day 7 labelling, Basil's consistent criticism was that the content is right and the openings are wrong: "the start is always just too generic," and the fix he wants is a straightforward opening that then brings in resume experience or research. His own two accepted edits did exactly that.

The memory loop already learned it. The first extracted `voice_rule` reads "Lead with the takeaway in the first sentence and close by stating the general lesson explicitly; avoid em dashes and avoid opening with scene-setting narrative." It is `active=false`, so retrieval never injects it and new drafts keep opening the way he dislikes. The two active rules cover em dashes and formal register, neither of which addresses the opening.

Establish why it is inactive before changing behaviour: it may have been deactivated deliberately in the review UI, or superseded when the second rule was extracted, since both mention em dashes. If overlapping extractions silently deactivate an earlier rule, that is a memory-lifecycle bug, and the em-dash overlap would have cost the unrelated opening guidance. Reactivating one row is trivial; the question worth answering first is whether anything deactivates rules automatically.

## Answers should prefer Tailor as the flagship project (Basil, 2026-08-06)

On two of the eight reviewed cases Basil said the evidence was sound but he would have chosen a different project, and that Tailor is his flagship from now on. Agent Garden was actively unwanted as evidence, which is what drove deleting it from the Tailor-facing library the same day.

Nothing currently expresses project preference. Retrieval ranks on similarity, so a well-matched but unwanted project still wins. This is a `preference` memory rather than a code change, but it is worth capturing deliberately because it is the difference between a technically grounded answer and one Basil would actually send.

## Voice has two consistent scores and still no gate tolerance (updated 2026-08-09)

Grounding scored 5 on every case Basil reviewed and coverage varied, so the axis he had criticism about was the one with no score. Two paid runs on `day7-deployment-readme-demo` scored it: **4.172 then 4.167**, a gap of 0.005.

That does not close the item, it sharpens it. The pair shows the run *mean* is reproducible; it is not the per-case exact-agreement and mean-absolute-error that the grounding and coverage tolerances were derived from, so voice still has no tolerance and the gate still cannot protect it. Deriving one needs per-case comparison across the two reports, not just their means. The deeper problem is unchanged: a stable 4.17 from an uncalibrated judge sits next to a human who is still unhappy with how the answers open, and only human labels can say which is wrong. Growing the corpus past three accepted answers matters at least as much.

## The gate compares means, so one bad case is invisible (updated 2026-08-09)

The first pull-request run had 1 outright failure and a grounding worst case of 2, where the committed baseline had 0 and 4. The repeat had neither, so both were sampling noise and the gate was right to pass. That is the useful version of the finding: the gate behaved correctly here, but it would behave identically for a real per-case regression, because it only ever compares means against tolerances.

The other number that moved is more interesting. Answers carrying flagged unsupported claims went from 4 to 10 across identical code. That count is deterministic given an answer, so the variance is entirely in what the model generated. Any future claim about the flag rate needs several runs behind it.

Worth deciding deliberately: whether the gate should also fail on a new outright failure, or on a per-case drop beyond some threshold. Gating on a raw minimum is not obviously right, since one harsh judge call would then block a branch, which is why this is a decision rather than a fix.

## The review dossier marks missing sources with a check-circle icon (cosmetic, found 2026-08-08)

`web/src/components/review/resume-review.tsx` uses `CheckCircle2` for verified sources, unverified sources and, since the Day 7 gate fixes, missing ones. A check mark for "Missing source" reads wrong at a glance, and the missing row also prints the phrase twice, once as its heading and once in its body. Both are one-line fixes; neither is urgent, because the path only renders when the tailor validator has already failed to drop an unresolved bullet.

## MCP is unreachable through the deployed web rewrite (found in the Day 7 smoke)

Every other `/api/*` path works through the ALB: the board, artifacts, the PDF and `library/search` were all exercised against the deployed stack. `/api/mcp/` is the exception. Next.js strips the trailing slash and answers 308, the rewrite forwards to the API without it, FastAPI's `app.mount("/mcp", ...)` answers 307 pointing at `/mcp/`, and because FastAPI builds that redirect from the Host it saw, the client is sent to `http://api.tailor.local:8000/mcp/`. Two things are wrong with that: an internal Cloud Map hostname reaches an external client, and no external client can resolve it.

The MCP server itself is fine. Deterministic tests cover the bearer gate and the transport allowlists, a live container returned 421 for an unlisted Host and 403 for an unlisted Origin, and `MCP_TOKEN` is injected at the expected 48 characters. What is broken is only the public route to it.

The likely fix is `skipTrailingSlashRedirect: true` in `next.config.ts`, which stops Next issuing the redirect and lets the rewrite pass `/api/mcp/` through unchanged; verify the option against `node_modules/next/dist/docs/` first, because this Next version has removed options that older ones had. Whether MCP answers over Cloud Map from inside the VPC was not confirmed: the probe needs to run in the web security group, since the API group deliberately admits port 8000 from the web group alone.

Until this is fixed, MCP can be demonstrated locally but not against the deployed URL, and the README must not claim otherwise.
