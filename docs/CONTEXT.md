# Project Context - read this first

This file captures the full brainstorming conversation (2026-07-27, in the Resumes repo session) that defined this project. Nothing has been built yet. Basil paused before approving the final design because he wants to lock in the specific agentic workflow himself first.

## What this project is for

This is Basil's next flagship AI project - the main project he will put on his resume and talk about in interviews, aimed at AI startups and forward-deployed-engineer-type roles. The goal is to show he loves building, has high agency, and ships fast. It replaces Lattice as the headline AI project (Lattice stays on the resume; SolPredict remains the ML/chemistry project).

## Hard constraints from Basil

- One-week sprint, at least 8 hours/day, built heavily with AI agents (Claude Code).
- No real users required. The deliverable is a demo (a video he can send someone) plus strong resume bullets.
- Needed ASAP: fall internship recruiting is happening right now (July 2026).
- Must be an actual useful product, not a tech demo. If it uses RAG, RAG must be doing something useful.
- Not chemistry (SolPredict covers that lane). Not security (avoid deepening the BMO security pigeonhole).
- Vertical: agent tooling / dev / business, but applicable to normal people. Not a random vertical like farming.
- Human-in-the-loop is required: the agent drafts, a human reviews and approves, nothing submits itself.
- Leave room for later improvements/additions after week one.

## Skills the project must demonstrate (from Basil's pasted job descriptions, filtered)

Table stakes in 2026 AI-startup JDs: LLM integration, prompt engineering, structured outputs; agentic workflows that automate a repeatable high-volume process; RAG + vector databases; an agent framework (LangGraph etc.); FastAPI/Docker/deployed API; evals (the most-weighted skill in 2026 interview loops); MCP.

Gaps in Basil's current resume this project must close: RAG + vector DB (marked "NOT claimed" on several tailored resume variants), LLM evals, building an MCP server (he has only consumed MCP), AWS (also repeatedly "NOT claimed").

## The idea (Basil's own, refined together)

A job-application copilot with a personal memory. Basil's manual workflow today: find a job on job boards (or via an Instagram reel), research the company, tailor his LaTeX resume from his master content library (see ~/Documents/Resumes), draft application answers, track everything in an Excel sheet. The product automates that pipeline with an agent while keeping him in the approval seat:

1. Ingest a job URL or pasted JD text (raw paste is first-class; many boards block scrapers). Extract company, role, requirements, application questions.
2. Agent researches the company on the web, producing a research brief.
3. Hybrid retrieval over his experience library picks relevant projects/bullets; agent produces a tailored resume (bullet plan + .tex from his template, compiled to PDF).
4. Agent drafts grounded answers to application questions. Every factual claim carries a citation to the library entry it came from; claims without a source get flagged, never invented ("never invent facts" enforced by software).
5. Review UI: when Basil edits a draft, the system diffs his edit against the draft and extracts a typed memory (voice rule / fact correction / preference, e.g. "stop reusing the same wording about Lattice"). Memories are embedded, stored, and retrieved into all future drafts. This preference-memory loop is the differentiator vs commodity auto-apply tools.
6. Kanban pipeline dashboard replacing the Excel sheet: Saved, Researched, Drafted, In Review, Ready, Submitted, Replied.
7. MCP server exposing ingest_job / get_pipeline / get_drafts / add_memory so he can fire a job link at it from any Claude chat.
8. Lightweight eval suite: ~30 real-JD test cases, LLM-as-judge scoring grounding, voice match (vs his accepted past answers), and JD coverage; runs in GitHub Actions as a CI gate.

Positioning (Basil approved): a copilot with a personal memory, grounded in a verified experience library, learns voice and preferences from edits, human approves everything, eval suite as the quality gate. Explicitly NOT an auto-apply spam bot.

## Decisions locked in conversation

- Eval suite: IN scope for week one (lightweight, ~half a day). Basil initially questioned it; convinced by the "how did you confirm it worked" interview angle.
- Cloud: AWS (ECS Fargate + RDS Postgres + ElastiCache Redis), budgeted for the last day, Railway as fallback. Costs ~$40-60/month while live; tear down or downshift after the demo video.
- Stack: Next.js + TypeScript + Tailwind + shadcn frontend; Python FastAPI backend; LangGraph agent (upgrades his thin "briefly used" claim to a real project claim); Postgres + pgvector (app data and vectors in one store); Redis + worker queue for long-running agent runs (async workers, retries, idempotency, SSE progress streaming); Anthropic API (Claude + web search tool) plus an embeddings provider; Langfuse tracing; pytest + light Playwright; Docker Compose for local dev.
- Scope decisions from the 2026-07-27 validation session: (1) Email integration stays parked past week one, but the status/events model must support a future Gmail watcher; Submitted/Replied stay manual columns for now. (2) Library ingestion in week one is master.md plus one GitHub repo connector; library_entries carry source and verified fields, and auto-ingested entries need Basil's one-time approval before drafts may cite them. LinkedIn can only ever come via its data-export archive (live API unusable, scraping violates ToS). No connector framework.
- Impressiveness-review adoptions (2026-07-27): retrieval eval reporting recall@5 hybrid vs vector-only; LLM judge calibrated against ~20 hand labels with agreement reported; edit-distance-over-time graph plus cost/latency per application as the demo centerpiece (log from day one, dogfood real applications all week); pre-agreed overrun cut order (kanban polish -> Playwright -> AWS-to-Railway -> GitHub connector) with memory loop, evals, citations, and MCP never cut; demo video is a 3-moment script, not a feature tour.
- Application-reality decisions (2026-07-27): resume mode per job (tailor fresh, or attach a saved resume variant and skip the tailor stage); no-questions postings are first-class (draft stage no-ops); parsed questions carry word/char limits drafts must respect; cover letters are a draft type; standard form fields come from a profile-facts store, never generated; ingest flags company+role duplicates. Considered and skipped for week one: JD screenshots, non-English postings, deadline tracking, portal autofill, recruiter-outreach tracking. Spec sections 8-9 slimmed: demo video planned post-build (only its day-one logging requirements remain), resume bullets replaced by a key-capabilities list.
- Week plan and full design: see docs/specs/2026-07-27-tailor-design.md (APPROVED 2026-07-27).

## Open items (why work is paused)

- RESOLVED 2026-07-27: Basil defined the agentic workflow (fixed four-stage LangGraph, structured-output calls at the joints, bounded ReAct loop only in research, typed checkpointed JobState, one end-of-pipeline review gate, manual-by-default run policy with auto-run toggle and daily cap; see spec section 3).
- RESOLVED 2026-07-27: Basil gave final design sign-off. The spec is APPROVED; next step is the implementation plan, then the build.
- Product name unconfirmed. "Tailor" is a working name only (folder name is easy to change).
- Stretch goals parked for after week one: Gmail inbox monitoring, Instagram reel ingestion, browser auto-fill of forms (he has Stagehand experience from Hermes).

## Related repos

- ~/Documents/Resumes - the manual workflow being automated. content/master.md is the seed corpus for the experience library; content/past-applications.md is the voice corpus. Its AGENTS.md documents his rules (never invent facts, no em dashes, tight bullets).
- ~/Projects/lattice - current flagship (multi-agent orchestration, Thompson Sampling router, DAG workflows).
- ~/Projects/solpredict - the ML/chemistry flagship.

## When resuming

1. Read this file and the draft design spec.
2. Ask Basil for his agentic-workflow decision and any design changes, then get explicit design approval.
3. Only then write an implementation plan (superpowers:writing-plans) and start building. Toolchain decisions are recorded in AGENTS.md: superpowers = process framework, no-mistakes = once-daily push gate, firstmate = deliberately deferred.
