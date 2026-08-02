# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 6 of 7 implemented (2026-08-01).** Tailor now opens on a responsive seven-stage application board (Saved, Researched, Drafted, In review, Ready, Submitted, Replied) that keeps durable application status separate from worker lifecycle; every generated resume and answer is an immutable numbered version; and the job dossier exposes the structured research brief, verified resume evidence, compiled PDF with a `.tex` fallback, citations, unsupported claims, limit state, learned-memory attribution, and curated profile facts. Saved answer edits are authoritative, reject stale browser state, record exact character edit distance, and asynchronously extract one typed, embedded memory. Active memories now feed back into future resume and answer prompts, Tailor's application pipeline, drafts, memories, and profile facts are available through a five-tool MCP server, and a separate eval harness measures draft quality and retrieval without writing into the application board.

The four-stage pipeline underneath is unchanged: ingest the posting, research the company, tailor and compile an entry-grounded resume, then draft cited answers for every application question. Tailoring uses verified-only, category-supplemented retrieval, stops the run rather than guessing when the library holds no verified experience, projects or skills entry, and prints the library's own titles, dates and numbers rather than the model's. Numeric grounding also preserves qualifiers and local claim context, preventing a count from being reassigned to an unrelated policy, pipeline, or subject. Drafting accepts citations only from retrieved verified entries and checks every stated word and character limit.

For local use, copy `.env.example` to `.env`, provide the API keys, run `docker compose up --build`, then open `http://localhost:3000`, add an application, and start its run explicitly. The API and worker images include TeX Live so they can compile the vendored pdfTeX resume template; the images are intentionally large as a result.

## Evals

The committed baseline covers 30 representative application questions at the draft stage only. With `claude-opus-5` generating and `claude-sonnet-5` judging, the first complete real run scored grounding 4.90/5 and job-description coverage 3.37/5, with 0 failed cases, 6 answers carrying visibly flagged unsupported claims, and 1 answer visibly flagged over its stated limit. Voice was skipped because the private voice corpus has 1 accepted answer and the minimum is 3. Judge-human agreement is not yet measured; the harness reports it after Basil hand-labels outputs, so these judge scores are not presented as calibrated human-quality measurements.

The complete 30-case repeat scored grounding 4.93/5 and job-description coverage 3.43/5 with 0 failures and 9 answers carrying visibly flagged unsupported claims. Against the first complete run, grounding exact agreement was 83%, mean absolute error was 0.17, and every score was within one point; coverage exact agreement was 73%, mean absolute error was 0.27, and every score was within one point. The regression gate therefore uses measured tolerances of 0.20 and 0.27 respectively. The voice tolerance remains unused while that axis is skipped.

The planned `claude-opus-5` judge comparison completed all 30 cases with grounding 4.63/5, coverage 3.53/5, 0 failures, and 11 answers carrying visibly flagged unsupported claims. Both judges produced non-empty, case-specific rationales, but the comparison regenerated every answer, so score differences are not a controlled judge-only result. Opus was slower and showed no consistent rationale-specificity advantage, so `claude-sonnet-5` remains the default judge pending Basil's human labels; Opus remains available as an optional audit judge.

The separate retrieval corpus has 12 labelled queries. Real Voyage embeddings produced recall@5 of 0.958 for hybrid search and 0.958 for vector-only search, a measured delta of 0.000. Both modes missed one of two expected entries on the same retrieval-augmented-generation case, so this corpus currently shows no hybrid advantage.

The real library snapshot and accepted-answer samples are gitignored because they contain private application material. Locally they are exported from the working database; CI restores the same files from the `TAILOR_EVAL_CORPUS` repository secret. Common commands are:

```bash
cd api
FAKE_EMBEDDINGS=0 uv run python -m app.evals.cli retrieval
FAKE_EMBEDDINGS=0 uv run python -m app.evals.cli run
uv run python -m app.evals.cli gate --report evals/reports/latest.json
uv run python -m app.evals.cli label --report evals/reports/latest.json --count 20
uv run python -m app.evals.cli calibrate --report evals/reports/latest.json
```

## Tracing

Every production pipeline run, node, and model generation is wrapped in optional Langfuse tracing. Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST` to enable it; leave the keys empty and the wrapper safely becomes a no-op. Node and run failures are marked on their spans, model generations carry token usage, and the worker flushes completed traces after each job. Day 6 verified the no-key path against the real Compose stack: the worker reported tracing disabled, reached its polling loop, and the API stayed healthy without tracing errors.

## CI

`.github/workflows/ci.yml` runs deterministic API tests and lint, web type checking, lint and build, and the fully mocked Playwright suite on every pull request and on pushes to `main`. `.github/workflows/evals.yml` runs the paid real-model eval on a daily schedule, by manual dispatch, and on pull requests that change generation, retrieval, corpus, baseline, or eval code. The paid workflow restores the private corpus from repository secrets, gates the result against the committed baseline, strips generated answers, and uploads only the redacted report even when the gate fails. Pull requests skip the paid job with a visible notice when those secrets are unavailable, while scheduled and manual runs fail so missing production configuration cannot go unnoticed.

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
