# Day 8 startup and handoff

Written 2026-08-09. Day 7 executed Tasks 0 through 7 of `docs/plans/2026-08-03-day7-deployment-readme-and-demo.md`. Tasks 8 and 9 remain. **The AWS stack is live and Basil chose to leave it up**, so read the cost section before anything else.

## Read this first: where you are working

All Day 7 work is in a git worktree, **not** in the root checkout:

```
/Users/basilliu/Projects/tailor/.worktrees/day7-deployment-readme-demo
```

The root checkout is still on `main` at Day 6's merge. `api/evals/reports/` is gitignored, so `second.json` exists only inside the worktree. Any command given to Basil needs the full worktree path; he lost time in Day 7 running things from `~/Projects/tailor/api` and hitting missing files.

Branch `day7-deployment-readme-demo`, 18 commits, all pushed to `origin`, working tree clean. No pull request opened yet and the no-mistakes gate has **not** been run.

## The AWS stack is live and costing credit

`tailor-app` is `CREATE_COMPLETE`, created `2026-08-07T15:13:44Z`. Three ECS services at 1/1.

Measured, not estimated: **usage $4.35, credits −$4.35, net $0.00** to Basil. His new-account credits are absorbing it at roughly **$0.131/hour**, about $3.15/day of credit.

**The budget alarm cannot protect him.** `tailor-monthly` reports actual spend `0.0` because budgets track net cost after credits, so the 50/80/100 percent email alerts stay silent until credits are exhausted. The only real control is deleting the stack. There is no API for the remaining credit balance; check Billing then Credits in the console, and note credits usually expire on a fixed date regardless of use.

Teardown is in `infra/README.md` section 11. Deleting only the ECS services saves about half; RDS, ElastiCache and the ALB bill regardless.

## What is proven on AWS, against the real stack

- All 9 Alembic migrations ran against RDS including `CREATE EXTENSION vector`, which needed `MasterUsername: tailor` for `rds_superuser`
- `rediss://` TLS works: `worker ready, polling tailor:runs`
- HTTPS through the ALB, the web `/api` rewrite, and `/health/ready` returning `ready`
- Library seeded from S3: `imported 19, deleted 0`, seed object deleted, bucket empty
- Real Voyage retrieval on the deployed API, `master.md#projects-tailor` in the top 3
- **One complete four-stage run**: 233.8s wall, **$0.80 Claude cost**, stages ingest 7.6s, research 64.7s, tailor 67.6s, draft 93.5s
- PDF: 103,958 bytes, valid PDF 1.7
- **EFS persistence**: byte-identical PDF, same sha256, from a replacement task after the original was killed
- Direct connections to task public IPs, RDS and Redis all refused

## Known defects, in priority order

**MCP is unreachable through the deployed URL.** `/api/mcp/` chains 308 then 307 and lands on `http://api.tailor.local:8000/mcp/`, leaking an internal Cloud Map hostname to an external client that cannot resolve it. Every other `/api/*` path works. The MCP server itself is fine: 401, 421 and 403 all verified, token injected at 48 characters. Likely fix is `skipTrailingSlashRedirect: true` in `next.config.ts`, verified against `node_modules/next/dist/docs/` first. **Demo Moment 3 cannot run against the deployed URL until this is fixed**; locally only. Fixing needs a web rebuild, a new ECR tag, and a stack update, roughly 15 minutes. Basil has not decided whether to spend it.

**The board is the wrong shape.** Seven columns, five empty, horizontal scroll to hold three applications. Basil's own reasoning: most applications end up in submitted, and most jobs need only a resume without research. Deliberately not attempted on Day 7 because it is a redesign, not a tweak.

**No read-only view for an already-submitted application.** Answered questions collapse, but the page is still an editor with Save buttons. Basil asked for this directly.

**No first-run guidance.** Entering the app gives no direction about what to do.

**The extracted opening voice rule is `active=false`.** It reads "avoid opening with scene-setting narrative", which is exactly Basil's main criticism of the drafts, and it is switched off so retrieval never injects it. He chose not to reactivate it yet because he wants to see what the system generates as-is. Establish *why* it is inactive before changing behaviour; if overlapping extractions silently deactivate earlier rules that is a memory-lifecycle bug.

Full detail for all of these is in `docs/notes/backlog.md`.

## Evidence state, and what can honestly be claimed

**Local database** has Basil's 3 accepted edits, normalized distances **0.634, 0.338, 0.119**, and a voice corpus of 3 samples. `docs/assets/edit-distance.svg` is rendered from them and committed.

**Deployed database** has the one complete run and its latency and cost, but zero edits. Each database honestly reports only what it holds; the exporter nulls the other section with a stated reason rather than zero-filling.

**Calibration is unmeasured. There are 0 labels.** Basil read eight cases and gave scores verbally, but verbal scores cannot become labels without him typing them, and the labelling command is resumable so partial work is fine. Until then the README must say judge-human agreement was not measured and the judge is not human-calibrated.

**Voice is unscored but not blocked.** `MIN_VOICE_SAMPLES = 3` and the corpus has 3, so the pull request's paid eval will score voice automatically. It will be a single-run number with no measured tolerance and no calibration. Do not describe voice as skipped, and do not describe it as calibrated.

**Retrieval**: hybrid 0.958, vector 0.958, delta +0.000 over 12 cases, unchanged after the library edit. Do not claim a hybrid advantage.

The `r01-langgraph` retrieval case gained `master.md#projects-tailor` on Basil's explicit approval, and the measured recall did not move.

## Library provenance

The Tailor-facing library comes from `~/Documents/Resumes/content/master-tailor.md`, a trimmed copy. **Basil's real `master.md` is untouched and must stay that way.** The copy drops Agent Garden, 11 resume-variant backlog bullets, and the section preamble, and corrects a LangGraph note that contradicted the Skills section.

`source_prefix` is the hardcoded literal `"master.md"` in `importer.py:67`, so `source_ref` values are identical whatever the filename. **Upload to S3 under the object key `master.md`**; renaming it rewrites every reference, orphans draft citations, and breaks the labelled retrieval cases.

The two files will drift. There is no sync mechanism. That is recorded in the backlog.

## Remaining work

**Task 8**: rewrite `README.md` around measured evidence, write `docs/demo-script.md` as a six-minute three-moment shot list, embed the edit-distance figure. Order and honesty constraints are in the plan. Do not claim a hybrid advantage, a calibrated judge, or a deployed MCP.

**Task 9**: full deterministic suite from clean installs, privacy scan, one `git push no-mistakes day7-deployment-readme-demo`, then push to `origin` and open a **draft** pull request. Never merge.

**Basil's items, which no agent can do**: record and publish the demo (the actual deliverable per `docs/CONTEXT.md`), merge the pull request, decide teardown, add the Namecheap CNAME, and optionally the labelling.

## Namecheap

The ACM certificate for `tailor.basilliu.dev` is **ISSUED** and valid to 2027-02-19. The validation CNAME is in place. The **second record is missing**: host `tailor`, type CNAME, value `tailor-LoadB-o2fm1LtPgcWU-1840241760.ca-central-1.elb.amazonaws.com`, no trailing dot. Until it exists the hostname does not resolve and everything must be reached through the ALB DNS name with `curl -k`. Namecheap logs out often; Basil must sign in before an agent can add it, and no agent may enter his credentials.

Namecheap's Host field is relative to the domain and its Value takes no trailing dot. Getting either wrong makes DNS silently never resolve.

## Practical gotchas that cost time on Day 7

- **`PLAYWRIGHT_PORT`**: `playwright.config.ts` had `reuseExistingServer` on a fixed port 3000, so the suite silently tested whatever Compose was serving instead of the worktree. Always run `PLAYWRIGHT_PORT=3101 npx playwright test`. A manually started dev server on the same port also blocks Playwright from starting its own.
- **A dev server may still be running on port 3102** for Basil's UI review. Compose serves the older UI on 3000; those are different code.
- **Compose project name**: the running project is `tailor`, configured from the **day6** worktree, sharing volume `tailor_pgdata`. Running `docker compose up` from the day7 worktree creates a second project and collides on port 5432, which would give an empty database. Use `-p tailor`, or run a container directly on the `tailor_default` network.
- **The push hook false-positives on `main` as a substring.** A commit body containing "remains" or "maintenance" blocks the whole command. Keep `git push` in its own invocation.
- **ECR tags are immutable.** A failed manifest push can leave a tag pointing at a 167-byte attestation stub. Verify with `docker buildx imagetools inspect --raw` before deploying; a real API image is about 285 MB with 10 layers.
- **Check response field names, do not guess them.** Day 7 lost time three times assuming `board_status`, `version` and `pdf_path`; the real keys were `status` and a nested resume object.
- `aws cloudformation deploy` exceeds the 10-minute tool timeout. Run it backgrounded and poll `describe-stacks`.
- A `ROLLBACK_COMPLETE` stack cannot be updated; it must be deleted first.

## Test and verification counts

- `cd api && uv run pytest -q`: **470 passed**
- `cd api && uv run ruff check`: clean
- `cd web && npx tsc --noEmit`, `npx eslint .`: clean
- `cd web && PLAYWRIGHT_PORT=3101 npx playwright test`: **20 passed**
- `cd web && npm audit --omit=dev --audit-level=high`: **exit 0, 0 vulnerabilities**
- `uvx cfn-lint==1.53.3 infra/bootstrap.yml infra/app.yml`: clean

All three GitHub repository secrets are set, so the draft pull request will trigger one paid 30-case eval. That run will also score voice for the first time. It gates against the Day 6 baseline, which was measured on the old 20-entry library; a red gate there is information, not necessarily a regression.
