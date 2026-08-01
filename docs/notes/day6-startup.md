# Day 6 startup and handoff

## The Day 6 plan

The plan is written: `docs/plans/2026-08-02-day6-evals-tracing-and-ci.md`, eleven tasks, awaiting Basil's approval. Once approved, execute it task by task with subagent-driven-development (a fresh subagent per task with a review between each) or executing-plans for batches with checkpoints. Do not write a second plan, and do not re-read the background docs to plan again; the plan carries every constraint it needs. Work on a branch named `day6-evals-tracing-and-ci`, which is the name its final task assumes for `git push no-mistakes`.

Nine judgement calls need confirming before execution starts, and they are listed in the plan's "Decisions taken while writing this plan" section. The four worth deciding deliberately: the judge is `claude-sonnet-5` rather than the generation model, so it is not grading its own output; the eval isolates the draft stage rather than running the whole graph, so scores do not depend on live web search; the 31 verified library entries are committed to the repo as a snapshot so CI can reproduce recall numbers, which puts real resume content in git while the repo stays private; and the gate tolerance is measured from judge self-consistency rather than picked.

Two things the plan deliberately cannot finish on its own. Judge-human agreement needs Basil's hand labels, and the plan forbids any agent from writing that file, so Day 6 ends reporting agreement as not yet measured unless Basil labels. The voice axis stays unscored until the voice corpus has at least 3 accepted answers; there is 1 today.

**Day 5 delivery:** Day 5 is merged through [PR #5](https://github.com/3-rt/tailor/pull/5) as `36998b1` on 2026-08-01. It added scope-filtered memory retrieval to the tailor and draft stages, immutable applied-memory attribution in the review dossier, the streamable HTTP MCP server and its five tools, the profile-facts store and review panel, and the remaining board overflow affordance. The implementation and final-review fix wave completed on `day5-memory-retrieval-and-mcp`, and the no-mistakes gate reached `checks-passed` before merge.

## Where things stand

The Day 5 preference loop is closed. Active `voice_rule` and `preference` memories are retrieved by an allowlist of applicable global, company, and role scopes, injected only as writing instructions, and recorded on each new immutable resume or draft row in retrieval order. Fact memories remain stored and visible but are excluded from generative retrieval and artifact attribution until claim-level validation exists. The verified-only grounding boundary is unchanged: a memory has no library entry id, cannot become a citation, and cannot license an unsupported factual claim. Deactivation is soft, so it removes a rule from future retrieval while preserving the review ledger and historical artifact attribution.

Tailor now exposes streamable HTTP MCP at `http://localhost:8000/mcp` with `ingest_job`, `get_pipeline`, `get_drafts`, `add_memory`, and `get_profile_facts`. The tools call the same internals as the REST application. In `get_drafts`, backward-compatible `answer` is the current accepted-or-generated text, generated and accepted text are separate fields, `answer_source` identifies the current source, `grounding_applies_to` states that citations and unsupported claims describe `generated_answer`, and `over_limit` is recalculated from the current text. Accepted edits are not implied to be grounded because they have not been revalidated. The profile-facts tool returns only explicitly curated values. The profile-facts table is currently empty, so no standard-form answer should be inferred yet.

The live Cortex Labs job `f4e453ba-8e2c-4495-965b-3a48af982a2c` is at board status `drafted`, `run_status` `completed`, and no current stage after the verification reruns. The library still contains 31 verified and 88 unverified entries. Migrations are applied through `0009`.

### Real memory-loop verification

The Day 4 memory was `e73824c8-0ee6-457a-9627-ca9de04420f3`, a global `voice_rule` requiring takeaway-first openings, explicit general-lesson closings, no em dashes, and no scene-setting opening. It is inactive at handoff because the no-memory half of the real test deliberately deactivated it.

| Question | Baseline | Memory on | Memory off |
| --- | --- | --- | --- |
| Agentic system | v1 `41331f82-2740-4494-bec8-c35f64395de9`, no applied memories | v2 `bc2823bc-bcc0-427c-917c-1d286c96f623`, applied `e73824c8-0ee6-457a-9627-ca9de04420f3` | v3 `fe5efed4-f4c4-4d17-9ab6-716022139204`, no applied memories |
| Outside-of-work learning | v1 `87cdd2d4-69fa-4bf9-8e43-6fabd79f65ef`, no applied memories | v2 `b49a8d39-1aaf-4879-8fca-ae472915b8f9`, applied `e73824c8-0ee6-457a-9627-ca9de04420f3` | v3 `d8378a1b-abd7-450c-933e-d06700b3a5b5`, no applied memories |

The memory produced a real behavioral change rather than attribution alone. Agentic-system v2 opened with the difficulty takeaway and closed with a general lesson about logging and verification, while v3 returned to a project-introduction opening and omitted the general lesson. Outside-of-work v2 opened with `The biggest thing I've learned recently is that people beat tutorials.` and closed with a transferable lesson, while v3 returned to `Coming home for the summer I needed a new gym` scene-setting and did not close with a general lesson. The live UI showed two `Written under 1 learned rule` strips for v2 and zero after v3, and Postgres retained all six rows.

### MCP verification and active memory state

Claude Code 2.1.220 was the real MCP client. A project-local `tailor` HTTP entry was added without removing the existing Google, Linear, or Playwright entries. Claude discovered all five tools, called `get_pipeline` and `get_drafts` for the live job, observed both answers at version 3, and added exactly one global `voice_rule`: `Avoid em dashes in all application writing; use a plain hyphen or rewrite the sentence.` Its memory id is `e1b29e35-bda9-4987-9c77-7668f41e5121`, it is the sole active memory, and the real review ledger renders it.

A securely generated temporary bearer token was passed only through the API recreation environment. An unauthenticated MCP initialize returned 401; the same initialize with the bearer header returned 200, server name `tailor`, and protocol version `2025-11-25`. The shared `.env` remained byte-for-byte unchanged. The API was then recreated in the known local state with `MCP_TOKEN` unset, and an unauthenticated initialize returned 200. The handoff endpoint is therefore open and must not be exposed publicly in this state.

The MCP SDK's default `127.0.0.1` HTTP host automatically enables DNS-rebinding protection with only localhost Host and Origin values allowed. Day 7 deployment must supply an explicit transport-security allowlist for the public Host and Origin while keeping the protection enabled; a bearer token does not replace or widen this allowlist.

### Test and verification counts

- `cd api && uv run pytest -q`: 332 passed in 13.17 seconds, with no warnings emitted by the final command.
- `cd api && uv run ruff check`: `All checks passed!`.
- `cd web && npx tsc --noEmit`: clean with no diagnostics.
- `cd web && npx eslint .`: clean with no diagnostics.
- `cd web && npm run build`: Next.js 16.2.12 production build completed successfully, including five generated routes/pages.
- `cd web && npx playwright test --config=playwright.worktree.config.ts`: 18 passed in 9.3 seconds against a dedicated server launched from this worktree on port 3127; the temporary config was removed after the run.

The only warning in the final web suite was Node reporting repeatedly that `NO_COLOR` was ignored because `FORCE_COLOR` was set, with its standard suggestion to use `node --trace-warnings`. The Compose web service's separate automatic `npm install` reported four high-severity audit findings and an available npm 12 major update; no automatic audit fix was run because it may make breaking dependency changes. A pre-pass encountered the documented Turbopack `.next/dev` cache panic; moving only that ignored generated cache out of the worktree produced the clean 18-of-18 final run. The earlier host/container absolute-root cache hazard remains recorded in the backlog.

## What is configured

The Compose project `tailor` is running from the Day 5 linked worktree: Postgres on 5432, Redis on 6379, the API on 8000, and the web application on 3000. The API and worker images were rebuilt from this branch, the web bind mount points at this branch, and the worker applies migrations before consuming queue work. `.env` still supplies the existing model, embedding, and GitHub credentials through its shared symlink; no credential values were copied into documentation or logs.

Claude Code has a project-local `tailor` entry pointing to `http://localhost:8000/mcp`. `MCP_TOKEN` is intentionally unset in the shared `.env` at handoff so local Claude remains connected. Before a public deploy, generate and persist a deployment token securely, add the bearer header to the remote client configuration, and configure the public Host and Origin allowlist.

## Day 6 scope from the approved spec

- Build the separate eval harness with roughly 30 representative job-description and library cases.
- Implement the LLM-as-judge axes for grounding, voice, and job-description coverage.
- Calibrate the judge against roughly 20 Basil hand labels and report judge-human agreement instead of trusting the judge by assertion.
- Build a labelled query-to-entry retrieval eval and report recall@5 for hybrid search versus vector-only retrieval.
- Run tests and evals in GitHub Actions, and make a prompt regression fail the CI gate.
- Add Langfuse tracing for every agent run so latency, cost, model calls, and silent failures have receipts.
- Harden tests around the failure modes revealed by the eval and tracing work without mixing eval quality scores into deterministic unit tests.

## What stays out of scope

Do not pull `resume_variants` into Day 6 unless Day 6 explicitly needs a run mode that skips tailoring for speed; the import path, selector, persistence, and graph branch are recorded in `docs/notes/backlog.md`. Do not inject fact memories until the claim-level validation backlog item is implemented. AWS or Railway deployment, Gmail, scheduling, automatic application submission, and the demo remain Day 7. Do not action unrelated backlog findings during the eval day.

## Basil's action items

1. Review the sole active memory `e1b29e35-bda9-4987-9c77-7668f41e5121` and deactivate it only if the exact plain-hyphen rule is not desired. The broader Day 4 takeaway-first memory is already inactive from verification.
2. Curate any standard-form values that should exist in `profile_facts`; the store is intentionally empty and Tailor will not guess work authorization, sponsorship, salary, links, or EEO answers.
3. Hand-label roughly 20 representative outputs for grounding, voice, and job-description coverage, and label a small query-to-entry set for retrieval recall. These labels are the Day 6 calibration source of truth.
4. Before Day 7 exposes the API, generate a persistent `MCP_TOKEN`, configure the remote client bearer header, and choose the exact public Host and Origin values for the SDK transport-security allowlist. Do not place the token in a ticket or commit.
5. Optional and unchanged: verify any of the 88 GitHub entries that should be citable with `python -m app.cli verify --id <id>`; they remain correctly excluded until verified.
