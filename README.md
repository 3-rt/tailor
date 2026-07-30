# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 2 of 7 implemented (2026-07-30).** The verified experience library and hybrid search now feed a checkpointed ingest and company-research pipeline. Jobs run on the Redis worker, persist usage and latency events, resume from completed stages, and stream replayable progress to the bare `/runs` page.

For local use, copy `.env.example` to `.env`, provide the API keys, run `docker compose up --build`, then open `http://localhost:3000/runs` and paste a job URL or full posting.

- Full background and decisions: [docs/CONTEXT.md](docs/CONTEXT.md)
- Design spec: [docs/specs/2026-07-27-tailor-design.md](docs/specs/2026-07-27-tailor-design.md)
