# Day 3 startup and handoff

**Day 2 PR:** [#2](https://github.com/3-rt/tailor/pull/2) - open, merge-clean, and published after the no-mistakes gate passed; GitHub currently has no separate CI checks configured. No-mistakes found and fixed pipeline failure accounting, replay and resume gaps, SSRF and response-boundary issues, queue durability, source grounding, SSE cursor handling, worker recovery, and fresh-stack migration ordering.

Read this first. Day 3's plan does not exist yet; write it just in time with the `writing-plans` workflow from the approved spec and the forced backlog items named below. Do not begin implementation until Basil approves the plan.

## How Basil wants Day 3 run

Preserve the day-by-day process: write one bounded implementation plan, then execute it task by task with the protocol that plan defines. Keep the work agent-agnostic, optimize for token cost, commit at task boundaries, and use the no-mistakes gate once at the end of the day.

## Where things stand

Day 2 is complete on branch `worktree-day2-pipeline-exec`. PR #2 contains the checkpointed ingest and research pipeline, Redis worker, jobs and events storage, replayable SSE API, bare `/runs` page, all review and test fixes through implementation head `63a0881`, and this final handoff commit. The PR is ready for Basil to review and merge; do not merge it on his behalf.

The pipeline accepts a pasted job URL or raw text, checkpoints after each node, resumes unfinished work, records token and latency events, and produces a research brief grounded in genuine source URLs. The live Anthropic end-to-end run completed successfully, and the final no-mistakes run passed review, tests, documentation, lint, push, PR creation, and its CI phase with no registered GitHub checks.

## Environment is already configured

The gitignored `.env` has real Anthropic, Voyage, and GitHub credentials. `ANTHROPIC_API_KEY` drives `claude-opus-5`, `VOYAGE_API_KEY` uses `voyage-4`, and `GITHUB_TOKEN` provides the authenticated GitHub API limit.

The Compose stack includes postgres, redis, api, worker, and web. The worker waits for database migrations before polling, reclaims orphaned work, and uses durable queue ownership. The library remains imported with real Voyage embeddings: 37 entries from `master.md` and `3-rt/lattice`.

## Day 3 planning prerequisites

Pull the library chunk granularity fix from `docs/notes/backlog.md` into the Day 3 plan before implementing grounded tailoring or drafts. Current `master.md` chunks are too broad for precise citations.

Resolve the GitHub connector relevance item in the same plan: either filter out setup, prerequisite, and troubleshooting material or use the spec-sanctioned cut to master.md-only. Add `3-rt/solpredict` only after that decision and any required filtering, so noisy documentation does not enter the verified experience library.

## What remains out of scope

Day 3 is limited to the tailor and draft nodes plus the retrieval prerequisites above. The kanban dashboard and review UI remain Day 4, memory retrieval and the MCP server remain Day 5, and evals and Langfuse remain Day 6. The silent library wipe on an unreachable private repository and Ruff formatting adoption remain deferred unless a future day forces them.

## Basil's action items

Review and merge PR #2. Before approving the Day 3 plan, choose whether the GitHub connector should be relevance-filtered or cut to master.md-only; the approved spec allows either path.
