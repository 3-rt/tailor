# AGENTS.md - Tailor

Before doing anything in this repo, read docs/CONTEXT.md (full project context and constraints) and the draft spec in docs/specs/.

Current state: design phase, nothing built. The design is NOT yet approved: Basil wants to define the specific agentic workflow himself first. Ask for that decision and his design sign-off before writing any implementation code.

## Quality gate (no-mistakes)

This repo uses the no-mistakes push gate (github.com/kunchenguid/no-mistakes). Rules once implementation starts:
- Commit locally as often as you like, but push feature-sized or multi-file changes through the gate: `git push no-mistakes <branch>`, never straight to origin. The gate runs AI review, tests, docs, and lint in a disposable worktree, then pushes and opens the PR itself.
- Push at milestones (feature complete, end of day), not every small commit, to keep review cost reasonable.
- Trivial non-code pushes (docs typos, notes) may go direct to origin.
- If the gate reports findings, fix them or surface them to Basil; do not bypass the gate to avoid a finding.

House rules (carried over from Basil's other repos):
- Never use the em dash. Use a plain dash instead.
- Keep prose paragraphs on one physical line in Markdown; line breaks only between paragraphs or for structure.
- Never invent facts about Basil's experience; the source of truth is ~/Documents/Resumes/content/master.md.
- Do not add an agent name as commit co-author.
