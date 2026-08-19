# Day 8 startup and handoff

Written 2026-08-08. Day 7 is complete: all ten tasks of `docs/plans/2026-08-03-day7-deployment-readme-and-demo.md` are executed except the parts only Basil can do. **The AWS stack is live and Basil chose to leave it up**, so read the cost section before anything else.

## Read this first: where you are working

All Day 7 work is in a git worktree, **not** in the root checkout:

```
/Users/basilliu/Projects/tailor/.worktrees/day7-deployment-readme-demo
```

The root checkout is still on `main` at Day 6's merge. `api/evals/reports/` is gitignored, so `second.json` and `product-metrics.json` exist only inside the worktree. Any command given to Basil needs the full worktree path; he lost time in Day 7 running things from `~/Projects/tailor/api` and hitting missing files.

Branch `day7-deployment-readme-demo`, working tree clean, pushed to `origin`, reviewed by the no-mistakes gate once at the end of the run, and open as **draft pull request [#8](https://github.com/3-rt/tailor/pull/8)** with all five CI checks green, including the paid eval. Nothing has been merged; merging is Basil's call. The gate created the PR as ready-for-review and it was converted to draft afterwards, because the plan requires a draft.

**The gate found and fixed three real defects**, all in the Day 7 review-UI work, none of which the deterministic suite could catch:

1. **The PDF-first review view downloaded instead of rendering.** `FileResponse` with a `filename=` sets `Content-Disposition: attachment`, so the new iframe triggered a download. Confirmed against the live deployment before authorizing the fix. Now `content_disposition_type="inline"`, with a header assertion in `api/tests/test_jobs_api.py` so it cannot regress.
2. **Per-bullet provenance had been lost.** The PDF-first rewrite dropped each bullet's `source_ref` and the `Missing source <id>` warning, leaving only an aggregate list, while a code comment still claimed every bullet was traceable. Basil chose to restore the mapping rather than weaken the claim, so it is back inside the collapsed bullet-plan disclosure.
3. **The source summary could contradict itself.** It counted only `resume.sources`, so an unresolved bullet still produced "1 source, all verified" while the expanded plan showed a missing source. The summary is now derived from the bullet entry ids, the verified claim is suppressed when anything is unresolved, and the disclosure renders an explicit missing-source row so all three surfaces agree.

**The live stack predates those fixes.** It runs the image built during Task 7, so the deployed review page still downloads the PDF rather than rendering it inline. That does not affect the demo, which runs moments 1 through 3 against local Compose, but it does mean a redeploy is needed before anyone judges the deployed UI. The deployment section of the README describes what was verified at the time it was verified, which remains accurate.

One lint warning was approved rather than fixed: `web/AGENTS.md` contains em dashes, but both are emitted verbatim by `next/dist/server/lib/generate-agent-files.js`, and `next dev` rewrites the block, so editing them out only re-creates the change.

## What only Basil can do now

1. **Record and publish the demo.** This is the actual deliverable per `docs/CONTEXT.md`. `docs/demo-script.md` is the six-minute shot list, and it names its own prerequisites. Then replace the "not published yet" line at the top of `README.md` with the URL.
2. **Add the missing Namecheap CNAME**, or the deployment segment of the demo cannot be filmed. Details below.
3. **Merge the pull request** when he is satisfied.
4. **Decide teardown**, or let the recorded deadline below take effect.
5. **Optionally label eval cases**, which is the only way judge-human agreement stops being zero.

## The AWS stack is live and costing credit

`tailor-app` is `CREATE_COMPLETE`, created `2026-08-07T15:13:44Z`. Three ECS services at 1/1, verified healthy again on 2026-08-08: `https://<LoadBalancerDns>/` returns 200 and `/api/health/ready` returns `{"status":"ready"}`.

Roughly **$0.13 per hour**, about $3.15 of credit a day. That is one coarse console reading over the first live day, consistent with the $0.12 per hour published-rate estimate in `infra/README.md`. The Cost Explorer API returns near-zero for every service on this account, so there is currently no second source to check it against.

**The budget alarm cannot protect him.** `tailor-monthly` exists with an $80 limit and reports actual spend `0.0`, because budgets track net cost after credits, so the 50/80/100 percent email alerts stay silent until credits are exhausted. The only real control is deleting the stack. There is no API for the remaining credit balance; check Billing then Credits in the console, and note credits usually expire on a fixed date regardless of use.

**Teardown deadline: 2026-08-14.** That is one week from stack creation. Delete `tailor-app` on or before that date unless Basil deliberately extends it. Teardown is section 11 of `infra/README.md`; deleting only the ECS services saves about half, because RDS, ElastiCache, EFS and the ALB bill regardless.

The load balancer allows exactly one `/32`, set to Basil's home public IP (read the live value from the stack parameter or the security group; it is deliberately not written down here, because this repository is public). A home IP changes; if the deployed URL ever hangs with no error, check that first. Do not widen the group to make something work.

## What is proven on AWS, against the real stack

- All 9 Alembic migrations ran against RDS including `CREATE EXTENSION vector`, which needed `MasterUsername: tailor` for `rds_superuser`
- `rediss://` TLS works: `worker ready, polling tailor:runs`
- HTTPS through the ALB, the web `/api` rewrite, and `/health/ready` returning `ready`
- The certificate chain verifies for `tailor.basilliu.dev`, confirmed with a local resolve override since public DNS does not resolve yet
- Library seeded from S3: `imported 19, deleted 0`, seed object deleted, bucket confirmed empty again on 2026-08-08 (0 objects)
- Real Voyage retrieval on the deployed API, `master.md#projects-tailor` in the top 3
- **One complete four-stage run**: 233.8s wall, **$0.8019 Claude cost**, stages ingest 7.6s, research 64.7s, tailor 67.6s, draft 93.5s. Re-exported from RDS on 2026-08-08 through a one-off `aws ecs run-task` writing to `/dev/stdout`, so these are reproducible from the live database rather than transcribed
- PDF: 103,958 bytes, valid PDF 1.7
- **EFS persistence**: byte-identical PDF, same sha256, from a replacement task after the original was killed
- Direct connections to task public IPs, RDS and Redis all refused

## Known defects, in priority order

**Namecheap CNAME still missing.** The ACM certificate for `tailor.basilliu.dev` is ISSUED and valid to 2027-02-19, and the validation CNAME is in place, but the **second record does not exist**: host `tailor`, type CNAME, value `tailor-LoadB-o2fm1LtPgcWU-1840241760.ca-central-1.elb.amazonaws.com`, no trailing dot. Until it exists `dig +short tailor.basilliu.dev` returns nothing and everything must be reached through the load balancer hostname. Namecheap's Host field is relative to the domain and its Value takes no trailing dot; getting either wrong makes DNS silently never resolve. Namecheap logs out often, so Basil must sign in first, and no agent may enter his credentials.

**MCP is unreachable through the deployed URL.** `/api/mcp/` chains 308 then 307 and lands on `http://api.tailor.local:8000/mcp/`, leaking an internal Cloud Map hostname to an external client that cannot resolve it. Every other `/api/*` path works. The MCP server itself is fine: 401, 421 and 403 all verified, token injected at 48 characters. Likely fix is `skipTrailingSlashRedirect: true` in `next.config.ts`, verified against `node_modules/next/dist/docs/` first. Demo Moment 3 therefore runs against local Compose, which `docs/demo-script.md` states explicitly. Fixing needs a web rebuild, a new ECR tag, and a stack update, roughly 15 minutes.

**The board is the wrong shape.** Seven columns, most of them usually empty, horizontal scroll below about 1980px. Basil's own reasoning: most applications end up in submitted, and most jobs need only a resume without research. Deliberately not attempted, because it is a redesign, not a tweak. The README screenshot is captured at 2100px so all seven columns fit; that is a framing choice for the still, not a fix.

**No read-only view for an already-submitted application.** Answered questions collapse, but the page is still an editor with Save buttons. Basil asked for this directly.

**No first-run guidance.** Entering the app gives no direction about what to do.

**The extracted opening voice rule is `active=false`.** It reads "avoid opening with scene-setting narrative", which is exactly Basil's main criticism of the drafts, and it is switched off so retrieval never injects it. Establish *why* it is inactive before changing behaviour; if overlapping extractions silently deactivate earlier rules, that is a memory-lifecycle bug.

Full detail for all of these is in `docs/notes/backlog.md`.

## Verification, as of this note

Every command below was run from clean installs on 2026-08-08 and exited 0.

| Command | Result |
| --- | --- |
| `cd api && uv sync --locked && uv run ruff check` | clean |
| `cd api && uv run pytest -q` | **470 passed** |
| `cd web && npm ci && npx tsc --noEmit` | clean |
| `cd web && npx eslint .` | clean |
| `cd web && npm run build` | clean |
| `cd web && PLAYWRIGHT_PORT=3101 npx playwright test` | **20 passed** |
| `cd web && npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |
| `uvx cfn-lint==1.53.3 infra/bootstrap.yml infra/app.yml` | clean |
| `docker build --platform linux/arm64 -t tailor-api:final api` | built |
| `docker build --platform linux/arm64 --build-arg API_ORIGIN=... -t tailor-web:final web` | built |
| GitHub checks on PR #8: `api`, `web`, `e2e`, `infra`, `evals` | **all 5 green, on both pushes** |

Those counts predate the gate's three fix commits, which added one API assertion and reworked the review Playwright coverage. The authoritative post-fix result is the green CI on PR #8.

The audit passed only after a fix made during this run. `npm audit --omit=dev` began failing on GHSA-2v37-7h3g-55p8, nanoid below 3.3.17, which reaches production through `next@16.3.0` pinning `postcss@8.5.23`. `npm audit fix` resolved it inside the existing range, so no manifest change was needed. Day 7's earlier green audit was not wrong; the advisory landed after it.

## Evidence state, and what can honestly be claimed

**Local database** has Basil's 3 accepted edits, normalized distances **0.634, 0.338, 0.119**, and a voice corpus of 3 samples. `docs/assets/edit-distance.svg` is rendered from them and committed. Both the metrics export and the SVG were regenerated during this run and reproduce byte-identical, so the figure in the README is verifiably derived from the database and not hand-written.

**Deployed database** has the one complete run and its latency and cost, but zero edits. Each database honestly reports only what it holds; the exporter nulls the other section with a stated reason rather than zero-filling.

**Calibration is unmeasured. There are 0 labels.** Basil read eight cases and gave scores verbally, but verbal scores cannot become labels without him typing them, and the labelling command is resumable so partial work is fine. The README says judge-human agreement was not measured and the judge is not human-calibrated. What it reports instead is judge self-consistency across two full 30-case runs: grounding 83% exact agreement at 0.17 mean absolute error, coverage 73% at 0.27, which are the gate tolerances.

**Voice is now scored, twice.** The pull request ran the paid eval two separate times, and both scored voice for the first time in the project's history. Do not describe voice as skipped, do not describe it as calibrated, and do not quote it without saying what kind of measurement it is.

| | Run 1 | Run 2 |
| --- | --- | --- |
| cases scored | 29 of 30 | 30 of 30 |
| grounding | 4.86, min 2 | 4.90, min 4 |
| voice | 4.172, min 2 | 4.167, min 3 |
| coverage | 3.517, min 1 | 3.500, min 1 |
| failed cases | 1 | 0 |
| answers with flagged unsupported claims | 4 | 10 |
| answers over a stated limit | 0 | 0 |
| citations per answer | 7.43 | 7.93 |
| retrieval recall@5 hybrid / vector | 0.958 / 0.958 | 0.958 / 0.958 |

**Both runs passed the gate.** Three things in that pair matter more than the individual numbers.

Voice reproduced to within 0.005. That is agreement between two run means, **not** the per-case exact-agreement and mean-absolute-error that the grounding and coverage tolerances were derived from, so voice still has no tolerance of its own and the gate still cannot protect it. Deriving one needs a per-case comparison of the two reports.

Run 1's outright failure and its grounding score of 2 did not recur, so both were sampling noise rather than a regression. The gate was right to pass. It would also pass a genuine per-case regression, because it only compares means; that question is in the backlog.

The flagged-unsupported-claim count went from 4 to 10 on identical code. That count is deterministic given an answer, so the variance is entirely in what the model generated. Never quote a single run's flag rate.

The comparison against the committed baseline is not controlled either: the baseline was measured on the old 20-entry library and both runs used the current 19-entry one. **The baseline was deliberately not rewritten**, because the plan excluded a Day 7 baseline rewrite.

**Retrieval**: hybrid 0.958, vector 0.958, delta +0.000 over 12 cases, unchanged after the library edit. Do not claim a hybrid advantage.

**Baseline**: grounding 4.90/5, coverage 3.37/5, 0 failed cases, 6 answers with flagged unsupported claims, 1 over limit, 7.8 citations per answer.

The `r01-langgraph` retrieval case gained `master.md#projects-tailor` on Basil's explicit approval, and the measured recall did not move.

## Library provenance

The Tailor-facing library comes from `~/Documents/Resumes/content/master-tailor.md`, a trimmed copy. **Basil's real `master.md` is untouched and must stay that way.** The copy drops Agent Garden, 11 resume-variant backlog bullets, and the section preamble, and corrects a LangGraph note that contradicted the Skills section.

`source_prefix` is the hardcoded literal `"master.md"` in `importer.py:67`, so `source_ref` values are identical whatever the filename. **Upload to S3 under the object key `master.md`**; renaming it rewrites every reference, orphans draft citations, and breaks the labelled retrieval cases.

The two files will drift. There is no sync mechanism. That is recorded in the backlog.

## Repository safety

**This repository is not safe to make public.** The vendored resume template `api/app/tailor/template.tex` still carries Basil's real phone number and email, and the `TAILOR_EVAL_CORPUS` secret holds real application answers. Gitignoring the corpus and keeping metrics aggregate-only are necessary, not sufficient. The README says this in as many words. A sanitized public mirror is separate work.

The same applies to the demo. `docs/demo-script.md` calls out that the compiled resume PDF shows the template's real contact details on camera and asks Basil to decide deliberately, before the PDF is on screen, rather than discovering it mid-recording.

## Practical gotchas that cost time

- **Every push to an open pull request re-runs the paid eval, whatever the push contains.** `evals.yml` has `paths` filters, but on a `pull_request` event GitHub evaluates them against the **whole pull-request diff**, not the pushed commit. This PR touches `api/app/evals/**`, so a documentation-only push re-triggered a full 30-case paid run. It cost money during Day 7 for exactly that reason. Batch follow-up commits and push once, or expect to pay each time. `concurrency.cancel-in-progress` only helps while a previous run is still going.
- **Next 16 refuses a second dev server for the same directory.** A dev server already running this worktree blocks Playwright from starting its own on any port. Kill it, or point `PLAYWRIGHT_PORT` at the one already up. `npm start` on a production build has no such lock and can run alongside it.
- **`PLAYWRIGHT_PORT`**: `playwright.config.ts` has `reuseExistingServer` on a default port 3000, so the suite silently tests whatever Compose is serving instead of the worktree. Always run `PLAYWRIGHT_PORT=3101 npx playwright test`.
- **Compose project name**: the running project is `tailor`, configured from the **day6** worktree, sharing volume `tailor_pgdata`. Running `docker compose up` from the day7 worktree creates a second project and collides on port 5432, which would give an empty database. Use `-p tailor`.
- **The push hook false-positives on `main` as a substring.** A commit body containing "remains" or "maintenance" blocks the whole command. Keep `git push` in its own invocation.
- **ECR tags are immutable.** A failed manifest push can leave a tag pointing at a 167-byte attestation stub. Verify with `docker buildx imagetools inspect --raw` before deploying; a real API image is about 285 MB with 10 layers.
- **Check response field names, do not guess them.** Day 7 lost time three times assuming `board_status`, `version` and `pdf_path`; the real keys were `status` and a nested resume object.
- `aws cloudformation deploy` exceeds the 10-minute tool timeout. Run it backgrounded and poll `describe-stacks`.
- A `ROLLBACK_COMPLETE` stack cannot be updated; it must be deleted first.
- **To read the deployed database without opening a port**, run a one-off task with a command override and write to `/dev/stdout`, then read CloudWatch. That is how the deployed metrics were re-exported.

The three GitHub repository secrets are set, so the draft pull request triggers one paid 30-case eval. That run also scores voice for the first time. It gates against the Day 6 baseline, which was measured on the old 20-entry library; a red gate there is information, not necessarily a regression.
