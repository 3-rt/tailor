# Day 2 startup checklist (written end of Day 1, 2026-07-27)

Do these in order to start fast.

## Basil, before or while the agent works

1. Get a Voyage AI API key (dashboard.voyageai.com), put it in `.env` as `VOYAGE_API_KEY`, and confirm `EMBEDDING_MODEL=voyage-3.5` is still the right model name per docs.voyageai.com. Then re-embed for real: `cd api && uv run python -m app.cli import-master --path ~/Documents/Resumes/content/master.md && uv run python -m app.cli import-github`. Until then everything runs on the deterministic fake embedder, which works but ranks by word overlap only.
2. Get an Anthropic API key into `.env` as `ANTHROPIC_API_KEY`. Day 2 makes real LLM calls (JD parsing, company research with the web search tool).
3. Review the 30 unverified lattice entries: `uv run python -m app.cli list-unverified`, then `uv run python -m app.cli verify --source github_repo` (or per-entry with `--id`). Unverified entries are never citable by drafts.
4. Confirm `GITHUB_LIBRARY_REPO=3-rt/lattice` in `.env` is the repo you want, or change it and re-run import-github.

## Agent, first acts of Day 2

1. `docker compose up -d` and `cd api && uv run pytest` to confirm the Day 1 baseline is green.
2. Check whether the Day 1 no-mistakes gate reported findings; fix or surface them before new work.
3. Write the Day 2 plan (writing-plans) against the real codebase: LangGraph pipeline v1 per spec section 3 (ingest node, JD parse with structured outputs, bounded research loop with web search, typed JobState checkpointed to Postgres), Redis queue + worker, SSE progress events into the bare UI, jobs and events tables via new migration. Load the claude-api skill before writing LLM-calling code to get current model ids and web-search-tool usage.
4. Remember the day-one logging requirement from spec section 8: the events table lands today; design it so edit-distance and cost/latency metrics can be derived later.
