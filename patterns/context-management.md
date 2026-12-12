# Context Management Patterns

Long-running coding sessions degrade when the context window fills with stale tool
output, full-file reads, and unindexed history. These patterns keep signal dense
and state recoverable across sessions.

## 1. Progressive-Disclosure Skills

Instead of loading every rule and checklist into the system prompt at startup:
- Keep a compact index (`name` + one-line `whenToUse`) in context.
- Load the full `SKILL.md` only when a task matches that domain.
- Split large reference guides into indexed sections (`RULE-ID`) so the agent
  greps the section it needs rather than reading hundreds of lines.

## 2. Context-Budget Thresholds & Handoff

- Track token usage in the status bar with visual thresholds (e.g. warning at 100k,
  handoff prompt at 150k).
- At a task boundary or when hitting the 150k threshold, write a structured
  `context.md` handoff (goal, verified facts, decisions, open questions, exact next
  step) and resume in a fresh session from that file.

## 3. Per-Turn Auto-Commit for Agent Config

- Configuration repos (skills, hooks, agents) auto-commit per turn via a Stop hook
  and consolidate unpushed commits by scope, so clearing or crashing a session
  never loses prompt or tooling improvements.

## 4. Redacted Background Session Naming

- Name sessions automatically in the background using a fast-tier model, passing
  the opening prompt through `redact(..., "external")` first so no tokens, emails,
  or phone numbers leave the machine.
