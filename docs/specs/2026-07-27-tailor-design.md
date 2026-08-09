# Tailor - Design Spec

Status: APPROVED by Basil 2026-07-27 (workflow defined by him, section 3). Background and constraints live in docs/CONTEXT.md.

## 1. Product definition

Working name Tailor (rename freely). A job-application copilot with a personal memory. Single-user (Basil), which removes auth and multi-tenancy from scope. One-sentence pitch: paste a job link, and an agent researches the company, tailors your resume from your verified experience library, and drafts every application answer grounded in facts you have confirmed, then learns your voice and preferences every time you edit its work. Nothing submits itself; the human approves everything.

## 2. Core flows

1. **Ingest**: paste a job URL or raw JD text (raw paste is first-class; many job boards block scrapers). Agent extracts company, role, requirements, and any application questions with their constraints (word/character limits). Flags a duplicate if the same company + role is already in the pipeline.
2. **Research**: agent runs web research on the company (product, funding, stack, recent news) via Claude's web search tool, producing a research brief.
3. **Tailor**: at run start Basil picks a resume mode: tailor fresh (default) or attach a saved resume variant (pre-made targeted resumes, or a past tailored output saved as a variant), which skips this stage entirely for speed and token savings. When tailoring: hybrid retrieval over the experience library selects relevant projects and bullets; the agent produces a bullet plan plus a tailored .tex from Basil's existing template, compiled to PDF in the worker container with `pdflatex`. If compilation is flaky, the fallback deliverable is the .tex plus the bullet plan.
4. **Draft**: for each application question, a grounded answer respecting the question's stated limits, where every factual claim carries a citation linking to the library entry it came from. A claim with no source is flagged, not invented. Cover letters are one more draft type when a posting asks for one. Many postings have no questions at all: the stage no-ops and the job goes to review with brief + resume only. Standard form fields (work authorization, sponsorship, salary expectation, links, EEO) come from a small profile-facts store, never from generation.
5. **Review + learn**: an editor prefilled with the generated answer, with the original draft and citations available on demand. On edit, the system diffs Basil's version against the draft and extracts a typed memory (voice rule / fact correction / preference). Memories are embedded, stored, and retrieved into future drafts. A visible memory panel shows what the system has learned.
6. **Pipeline dashboard**: kanban replacing the Excel tracker: Saved, Researched, Drafted, In Review, Ready, Submitted, Replied (last two manual for now; the status state machine and events log are designed so a future Gmail watcher can flip Submitted to Replied without rework).
7. **MCP server**: tools ingest_job(url_or_text), get_pipeline(), get_drafts(job), add_memory(text), and get_profile_facts(), callable from any Claude chat including phone.
8. **Evals**: ~30 test cases (real JDs plus the library), LLM-as-judge scoring three axes: grounding (any unsupported claim?), voice (similarity to accepted past answers), JD coverage. The judge itself is calibrated: Basil hand-labels ~20 outputs and the suite reports judge-human agreement. A separate small retrieval eval (labeled query-to-entry cases) reports recall@5 for hybrid search vs vector-only, so "hybrid retrieval" comes with a number. Runs in GitHub Actions; a prompt change that degrades scores fails CI.

Stretch goals, explicitly out of week one: scheduled runs (the queue makes this additive), Gmail inbox monitoring (status model already supports it), additional library sources (more GitHub repos; LinkedIn only via its data-export archive - the live API is unusable for personal profile data and scraping violates ToS), Instagram reel ingestion, browser auto-fill of application forms.

## 3. Architecture and data flow

```
Next.js dashboard --REST/SSE--> FastAPI --enqueue--> Redis queue --> Python worker
                                   |                                   |  LangGraph agent:
                                   v                                   |  ingest -> research ->
                            Postgres + pgvector <----------------------+  tailor -> draft
                            (app data + vectors)                          each node emits
                                                                          progress events
MCP server --> same FastAPI internals          Langfuse <-- traces from every agent run
```

Long-running agent work never blocks the API: jobs go on the Redis queue, a worker executes the LangGraph graph, each node emits progress events that stream to the dashboard over SSE (the Lattice pattern, now persisted). Retries with backoff and per-stage idempotency keys so a crashed run resumes instead of duplicating.

### Agentic workflow (defined by Basil, 2026-07-27)

A fixed LangGraph StateGraph with four stages: ingest -> research -> tailor -> draft. Nodes are deterministic code making focused structured-output LLM calls (Pydantic schemas). Only the research node runs a bounded ReAct-style tool loop (web search, capped iterations). No autonomous end-to-end agent: the pattern is a workflow with agentic nodes, which is also the interview story (predictable, debuggable, evaluable).

State: a typed JobState (Pydantic) flows through the graph - JD fields, research brief, retrieved entries with scores, bullet plan, drafts with citations - checkpointed to Postgres after every node so a crashed run resumes at the failed node. Tools: web_search (research node only), library_search, memory_search, latex_compile.

Human gate: one review at the end. The pipeline auto-runs through drafting; Basil reviews brief, resume, and answers together in In Review, and can edit the brief or re-run any single stage from there.

Run policy (customizable): ingested jobs land in Saved and never auto-run by default; Basil explicitly starts runs per job or in batch. Settings: auto-run-on-ingest toggle and a daily processing cap. Scheduled runs (process the queue at set times) are a stretch goal.

## 4. Data model (Postgres, one database, pgvector for embeddings)

- library_entries: chunked and embedded, with source (master_md | github_repo) and verified fields. master.md entries are verified by definition; auto-ingested GitHub entries (READMEs, docs from one repo in week one) are not citable by drafts until Basil approves them once. This extends "never invent facts" to the corpus itself: provenance plus a human verification gate. More sources later are additive - no connector framework in week one.
- past_answers: accepted application answers (voice corpus)
- jobs: parsed JD fields, research brief, status state machine
- resume_versions: bullet plan, tex, pdf path
- resume_variants: named reusable resumes (imported, or saved from a tailored output); a job may use one instead of tailoring fresh
- profile_facts: canned answers for standard form fields (authorization, sponsorship, salary, links, EEO)
- drafts: answer markdown, citations jsonb, version
- edits: before/after, link to extracted memory
- memories: type (voice_rule | fact | preference), scope, content, embedding
- events: append-only log powering SSE replay

## 5. Error handling

Scrape blocked: paste-text path. LLM call fails: worker retry with backoff, stage marked, UI shows a retryable state. LaTeX compile fails: ship .tex plus bullet plan, flag for manual compile. Judge/eval failures never block drafting (async, advisory). Every agent run traced in Langfuse so silent failures have receipts.

## 6. Testing

pytest on the backend: unit (chunking, retrieval ranking, memory extraction) and integration (full pipeline against fixture JDs with mocked LLM responses; fixtures include a no-questions posting and a strict word-limit question). Light Playwright pass on the dashboard. The eval suite is separate from tests: tests check the machinery, evals check the intelligence. Day-to-day code quality additionally goes through the no-mistakes push gate defined in `AGENTS.md`, with tests and evals in CI.

## 7. Week plan (8h/day, agent-built)

- Day 1: scaffold, Docker Compose (Postgres/Redis/API/web), schema and migrations, import master.md plus one GitHub repo into the library (source + verified fields, approval gate for auto-ingested entries), embeddings and hybrid search working.
- Day 2: LangGraph pipeline v1: ingest, JD parse, company research, brief; queue and SSE progress into a bare UI.
- Day 3: grounded answer drafting with citations; resume bullet plan, .tex, PDF compile.
- Day 4: dashboard proper: kanban, job detail, review/edit UI, edit-diff memory extraction, memory panel.
- Day 5: memory retrieval feeding back into drafts (the loop closes), MCP server, flow polish.
- Day 6: eval harness, judge plus calibration against hand labels, retrieval eval, CI gate, Langfuse tracing, test hardening.
- Day 7: AWS deploy (ECS Fargate, RDS Postgres, ElastiCache Redis; ~$40-60/month while live, tear down or downshift to Railway after the demo video), README with eval numbers and the edit-distance graph, record the demo (script below).

## 8. Demo requirements and cut order

The demo video itself is planned after the build. Only its build-time requirements live here: log edit distance per draft and cost/latency per application from day one (edits and events tables plus Langfuse), and dogfood real applications all week, so the closing graph - edit distance declining as memories accumulate - has real data.

Overrun cut order, pre-agreed so a panicked cut never hits a differentiator: (1) kanban degrades to a simple list with status chips, (2) Playwright is dropped, (3) AWS falls back to Railway, (4) GitHub connector drops to master.md-only. Never cut: the memory loop, evals, citations, the MCP server.

## 9. Key capabilities this must demonstrably hit

Hybrid RAG on pgvector with a measured retrieval number; grounded generation with per-claim citations; the preference-memory loop; an MCP server built, not consumed; a LangGraph workflow with typed checkpointed state; calibrated LLM-as-judge evals gating CI; async worker architecture with SSE; AWS deployment. After the week, attach the real numbers: judge-human agreement %, recall@5 delta, edit-distance decline %, applications processed, cost and latency per application.
