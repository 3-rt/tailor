# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 5 of 7 implemented (2026-08-01).** Tailor now opens on a responsive seven-stage application board (Saved, Researched, Drafted, In review, Ready, Submitted, Replied) that keeps durable application status separate from worker lifecycle; every generated resume and answer is an immutable numbered version; and the job dossier exposes the structured research brief, verified resume evidence, compiled PDF with a `.tex` fallback, citations, unsupported claims, limit state, learned-memory attribution, and curated profile facts. Saved answer edits are authoritative, reject stale browser state, record exact character edit distance, and asynchronously extract one typed, embedded memory. Active memories now feed back into future resume and answer prompts, and Tailor's application pipeline, drafts, memories, and profile facts are available through a five-tool MCP server.

The four-stage pipeline underneath is unchanged: ingest the posting, research the company, tailor and compile an entry-grounded resume, then draft cited answers for every application question. Tailoring uses verified-only, category-supplemented retrieval, stops the run rather than guessing when the library holds no verified experience, projects or skills entry, and prints the library's own titles, dates and numbers rather than the model's. Numeric grounding also preserves qualifiers and local claim context, preventing a count from being reassigned to an unrelated policy, pipeline, or subject. Drafting accepts citations only from retrieved verified entries and checks every stated word and character limit.

For local use, copy `.env.example` to `.env`, provide the API keys, run `docker compose up --build`, then open `http://localhost:3000`, add an application, and start its run explicitly. The API and worker images include TeX Live so they can compile the vendored pdfTeX resume template; the images are intentionally large as a result.

## MCP server

Tailor exposes a streamable HTTP MCP endpoint at `http://localhost:8000/mcp`. Add the local server to Claude Code with:

```bash
claude mcp add --transport http tailor http://localhost:8000/mcp
```

The server exposes five tools:

- `ingest_job` saves pasted text or a posting URL and can optionally queue the pipeline.
- `get_pipeline` returns every board card and counts by application status.
- `get_drafts` keeps `answer` as the newest accepted-or-generated text, exposes generated and accepted text separately, identifies the current source, and makes clear that citations and unsupported claims describe the generated answer. Its current `over_limit` value is recalculated from the returned text.
- `add_memory` stores one reusable `voice_rule`, `fact`, or `preference` memory.
- `get_profile_facts` returns curated standard-form values and never guesses missing values.

`MCP_TOKEN` is optional for local development. When it is non-empty, every MCP request must send `Authorization: Bearer <token>`; set a strong value before the API has a public address. The MCP SDK also enables DNS-rebinding protection with a localhost-only Host and Origin allowlist when its HTTP app uses the default `127.0.0.1` host. A deployment must explicitly allow its public Host and Origin values while keeping that protection enabled; setting `MCP_TOKEN` alone does not widen the SDK allowlist.

## How the memory loop works

Saving an accepted answer records the edit and asynchronously extracts at most one typed memory. Future tailor and draft runs retrieve only active `voice_rule` and `preference` memories whose scope applies to the current company and role, inject them into a separately labelled instruction block, and store only the injected memory ids on the new immutable artifact version so the review dossier can show which rules shaped it. Fact memories remain stored and visible in the ledger, but are not injected into generative prompts until claim-level validation can prove their free text against verified library entries. Deactivation keeps the ledger and historical attribution but excludes the memory from future runs. Memories govern how to write and can never become citations or evidence; factual claims still require entries from the verified experience library.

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
