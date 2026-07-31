# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 3 of 7 implemented (2026-07-30).** The checkpointed pipeline now runs four stages: ingest the posting, research the company, tailor and compile an entry-grounded resume, then draft cited answers for every application question. Jobs run on the Redis worker, persist usage and latency events, resume from completed stages, stream replayable progress, and expose reviewable artifacts on `/runs`. Tailoring uses verified-only, category-supplemented retrieval, stops the run rather than guessing when the library holds no verified experience, projects or skills entry, and prints the library's own titles, dates and numbers rather than the model's. Numeric grounding also preserves qualifiers and local claim context, preventing a count from being reassigned to an unrelated policy, pipeline, or subject. Drafting accepts citations only from retrieved verified entries and checks every stated word and character limit.

For local use, copy `.env.example` to `.env`, provide the API keys, run `docker compose up --build`, then open `http://localhost:3000/runs` and paste a job URL or full posting. The API and worker images include TeX Live so they can compile the vendored pdfTeX resume template; the images are intentionally large as a result.

Library management runs inside the worker:

```bash
docker compose exec -T worker python -m app.cli import-master --path /path/to/master.md
docker compose exec -T worker python -m app.cli import-github --repo owner/repo
docker compose exec -T worker python -m app.cli list-unverified
docker compose exec -T worker python -m app.cli verify --id <entry-id>
docker compose exec -T worker python -m app.cli search --verified-only "agent orchestration"
```

Run output is available from `GET /jobs/{id}/artifacts`, while `GET /jobs/{id}/resume.pdf` serves the latest compiled resume. Compiled files land in `data/artifacts/<job_id>/`; only paths relative to that artifact root are stored in Postgres.

- Full background and decisions: [docs/CONTEXT.md](docs/CONTEXT.md)
- Design spec: [docs/specs/2026-07-27-tailor-design.md](docs/specs/2026-07-27-tailor-design.md)
