# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 4 of 7 implemented (2026-07-31).** Tailor now opens on a responsive seven-stage application board (Saved, Researched, Drafted, In review, Ready, Submitted, Replied) that keeps durable application status separate from worker lifecycle, so a queued, running, or failed run never rewinds a card and a card never blocks a run; every generated resume and answer is kept as an immutable numbered version, so re-running any of the four stages invalidates only that stage and its dependents while the previous artifacts stay in history; the job dossier exposes the structured research brief with its sources, the full bullet plan with the verified library entry behind each bullet, the compiled PDF with a `.tex` fallback, and every citation, unsupported claim, and limit state; saved answer edits are authoritative, reject stale browser state, and record exact character edit distance; and each saved edit asynchronously extracts one typed, embedded memory whose pending, complete, skipped, or failed state is visible and retryable. Memories are display-only for now: retrieving them into future drafts, and the MCP server, are Day 5.

The four-stage pipeline underneath is unchanged: ingest the posting, research the company, tailor and compile an entry-grounded resume, then draft cited answers for every application question. Tailoring uses verified-only, category-supplemented retrieval, stops the run rather than guessing when the library holds no verified experience, projects or skills entry, and prints the library's own titles, dates and numbers rather than the model's. Numeric grounding also preserves qualifiers and local claim context, preventing a count from being reassigned to an unrelated policy, pipeline, or subject. Drafting accepts citations only from retrieved verified entries and checks every stated word and character limit.

For local use, copy `.env.example` to `.env`, provide the API keys, run `docker compose up --build`, then open `http://localhost:3000`, add an application, and start its run explicitly. The API and worker images include TeX Live so they can compile the vendored pdfTeX resume template; the images are intentionally large as a result.

Library management runs inside the worker:

```bash
docker compose exec -T worker python -m app.cli import-master --path /path/to/master.md
docker compose exec -T worker python -m app.cli import-github --repo owner/repo
docker compose exec -T worker python -m app.cli list-unverified
docker compose exec -T worker python -m app.cli verify --id <entry-id>
docker compose exec -T worker python -m app.cli search --verified-only "agent orchestration"
```

`GET /jobs/{id}/review` returns the current review state: the parsed posting, the research brief, the newest resume version with its resolved evidence, and the newest answer per question with any accepted edit. `GET /jobs/{id}/resume.pdf` serves the latest compiled resume and `GET /jobs/{id}/resume.tex` is the fallback when a compile failed. Compiled files land in `data/artifacts/<job_id>/` as `resume-v<n>.pdf`; only paths relative to that artifact root are stored in Postgres.

The web end-to-end suite runs against deterministic API mocks:

```bash
cd web && npm run test:e2e
```

- Full background and decisions: [docs/CONTEXT.md](docs/CONTEXT.md)
- Design spec: [docs/specs/2026-07-27-tailor-design.md](docs/specs/2026-07-27-tailor-design.md)
