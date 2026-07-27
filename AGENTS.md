# AGENTS.md - Tailor

Before doing anything in this repo, read docs/CONTEXT.md (full project context and constraints) and the draft spec in docs/specs/.

Current state: design phase, nothing built. The design is NOT yet approved: Basil wants to define the specific agentic workflow himself first. Ask for that decision and his design sign-off before writing any implementation code.

## Quality gate (no-mistakes)

This repo uses the no-mistakes push gate (github.com/kunchenguid/no-mistakes). Rules once implementation starts, tuned to keep AI-review token cost low:
- Commit locally as often as you like during the day. Do not push mid-day.
- Gate ONCE per working day, at the end of the day's work: `git push no-mistakes <branch>`. One review run covers the whole day's diff. Never push straight to origin (a hook blocks it).
- Extra gated runs only when Basil explicitly asks (e.g. before a deploy or after a risky refactor).
- Trivial non-code pushes (docs typos, notes) may go direct to origin.
- If the gate reports findings, fix them or surface them to Basil; do not bypass the gate to avoid a finding.

House rules (carried over from Basil's other repos):
- Never use the em dash. Use a plain dash instead.
- Keep prose paragraphs on one physical line in Markdown; line breaks only between paragraphs or for structure.
- Never invent facts about Basil's experience; the source of truth is ~/Documents/Resumes/content/master.md.
- Do not add an agent name as commit co-author.
