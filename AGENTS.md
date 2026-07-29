# AGENTS.md - Tailor

Before doing anything in this repo, read docs/CONTEXT.md (full project context and constraints) and the approved spec in docs/specs/. Exception: if you are here to execute the current day's plan, read that day's startup note in docs/notes/ and the plan itself instead; the plan carries the constraints it needs and re-reading background costs tokens for nothing.

Current state: design APPROVED by Basil 2026-07-27 (spec section 3 is his agentic workflow). Day 1 (foundations: library, embeddings, hybrid search, Compose stack) is built, tested, and merged to main. Day 2 is in progress on branch `day2-pipeline`: the plan is written (docs/plans/2026-07-29-day2-pipeline.md) and the environment is fully configured (real Anthropic, Voyage, and GitHub keys; library embedded on voyage-4). Start at docs/notes/day2-startup.md. Day plans are written just-in-time, one per day, in docs/plans/, and each carries an execution protocol saying how Basil wants it run. Deferred non-blocking findings live in docs/notes/backlog.md; do not action them out of turn.

## Agent-agnostic setup (permanent rule)

This project must stay usable from any coding agent (Claude Code, Codex, or another harness) so Basil can switch providers mid-project. Keep it this way for the life of the project:
- All agent instructions live in AGENTS.md files - this one and per-folder ones (learning/AGENTS.md, web/AGENTS.md). Tool-specific entry files (CLAUDE.md and equivalents) are one-line pointers only; never put content in them.
- Enforcement must be tool-agnostic: the committed .githooks/ directory (after a fresh clone, activate with `git config core.hooksPath .githooks`) and, once CI exists, CI checks. Agent-specific config (.claude/settings.json) may duplicate a rule for earlier feedback but must never be the only line of defense.
- Docs, specs, and any future project skills must not assume a specific agent. When a workflow names a harness-specific tool (like the superpowers plugin), also state the intent plainly enough that any agent can follow it without that tool.
- When adding new tooling or automation, reach for the agnostic mechanism first.

## Process framework (superpowers)

The superpowers plugin (user scope) is the process framework for this project. Brainstorming, the spec, and design approval are done (docs/specs/). The flow continues day by day: writing-plans to produce each day's implementation plan, then executing-plans / subagent-driven development to build. If a superpowers workflow is clearly slowing a step down, ask Basil before skipping it; he has final say. In a harness without the plugin, follow the same flow manually: brainstorm -> design doc -> implementation plan -> execute with review checkpoints.

firstmate (github.com/kunchenguid/firstmate) was evaluated and deliberately NOT adopted for week one: running a crewmate per task multiplies token cost, overlaps superpowers' own subagent skills, and a solo sprint has little true parallelism. Revisit only if a genuinely parallel stretch appears (e.g. frontend/backend split mid-sprint) and Basil agrees.

## Quality gate (no-mistakes)

This repo uses the no-mistakes push gate (github.com/kunchenguid/no-mistakes). Rules once implementation starts, tuned to keep AI-review token cost low:
- Commit locally as often as you like during the day. Do not push mid-day.
- Gate ONCE per working day, at the end of the day's work: `git push no-mistakes <branch>`. One review run covers the whole day's diff. Never push straight to origin (the committed .githooks/pre-push hook blocks it for any agent or human; .claude/settings.json adds an earlier warning in Claude Code).
- Extra gated runs only when Basil explicitly asks (e.g. before a deploy or after a risky refactor).
- Trivial non-code pushes (docs typos, notes) may go direct to origin with `git push --no-verify origin <branch>`.
- If the gate reports findings, fix them or surface them to Basil; do not bypass the gate to avoid a finding.

## Learning area (learning/)

learning/ is Basil's personal study area, gitignored, with its own agent instructions in learning/AGENTS.md. Build agents must not read, modify, or rely on anything inside it.

House rules (carried over from Basil's other repos):
- Never use the em dash. Use a plain dash instead.
- Keep prose paragraphs on one physical line in Markdown; line breaks only between paragraphs or for structure.
- Never invent facts about Basil's experience; the source of truth is ~/Documents/Resumes/content/master.md.
- Do not add an agent name as commit co-author.
