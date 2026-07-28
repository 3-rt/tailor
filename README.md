# Tailor (working name)

A job-application copilot with a personal memory: paste a job link, an agent researches the company, tailors a LaTeX resume from a verified experience library, and drafts grounded application answers; a human reviews everything, and the system learns voice and preference rules from every edit.

**Status: Day 1 of 7 complete (2026-07-27).** Library imported from master.md plus one GitHub repo with a verification gate, hybrid search (pgvector + full-text, RRF) live behind the API, full stack running on Docker Compose.

- Full background and decisions: [docs/CONTEXT.md](docs/CONTEXT.md)
- Design spec: [docs/specs/2026-07-27-tailor-design.md](docs/specs/2026-07-27-tailor-design.md)
