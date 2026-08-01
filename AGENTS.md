# AGENTS.md - Tailor

Before doing anything in this repo, read docs/CONTEXT.md (full project context and constraints) and the approved spec in docs/specs/. Exception: if you are here to execute the current day's plan, read that day's startup note in docs/notes/ and the plan itself instead; the plan carries the constraints it needs and re-reading background costs tokens for nothing.

Current delivery state and resume instructions live in the latest startup note under `docs/notes/`; the approved design lives in `docs/specs/`. Day plans are written just-in-time in `docs/plans/`, and each carries its execution protocol. Deferred non-blocking findings live in `docs/notes/backlog.md`; do not action them out of turn.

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
- Commit locally as often as you like.
- Push a working branch to origin whenever it is useful: a backup, a draft PR, something for Basil to read. This does not consume a gate run. What the gate protects is main, and a branch push does not touch main.
- **Gate ONCE per execution run, at the end of it: `git push no-mistakes <branch>`.** The unit is the run, not the calendar. Basil's workflow is plan, then hand the plan to an agent to execute; by the end of one execution run there is enough work to justify exactly one review, and that review covers the whole run's diff. Do not gate mid-run, and do not gate again just because the clock rolled over into a new day.
- Extra gated runs only when Basil explicitly asks (e.g. before a deploy or after a risky refactor).
- **Never push to main or master, never force-push, never merge your own work.** The committed .githooks/pre-push hook enforces this for any agent or human by inspecting the destination ref; .claude/settings.json mirrors it for earlier feedback in Claude Code. Merging is Basil's call.
- If the gate reports findings, fix them or surface them to Basil; do not bypass the gate to avoid a finding.

This replaced an earlier rule that blocked every push to origin. That rule protected main no better, since a branch push cannot land on main, and it meant no agent could save work or share a plan without Basil running a command by hand. The gate is a pre-merge review, not a pre-push toll booth.

## Learning area (learning/)

learning/ is Basil's personal study area, gitignored, with its own agent instructions in learning/AGENTS.md. Build agents must not read, modify, or rely on anything inside it.

House rules (carried over from Basil's other repos):
- Never use the em dash. Use a plain dash instead.
- Keep prose paragraphs on one physical line in Markdown; line breaks only between paragraphs or for structure.
- Never invent facts about Basil's experience; the source of truth is ~/Documents/Resumes/content/master.md.
- Do not add an agent name as commit co-author.
