# Project

Exported 2026-12-19 from harness-v6@5911319 (`tools/export.py`).

Keep only confirmed decisions and useful continuation context. Fill from the request and repository; do not ask again for supplied/delegated decisions. Small projects need a few concrete paragraphs, not a completed questionnaire.

## Goal and boundaries

Goal: long chats with coding agents (Claude Code, Pi) continue in a fresh chat without losing anything. A context guard notices a long chat; the `handoff` skill writes a compact, loss-free continuation prompt and copies it to the clipboard. Public for others; first user is the author.
Split out of `zimfelix/agent-cockpit` (context guard, spec S004 there) on 2026-12-19. This repo is the **only source** of the `handoff` skill (author's decision 2026-12-19); `agentic-harness-v6` and the global skill links point here once it is published.
Non-goals: switching or compacting chats automatically, reading conversation text (only token counts), extra model calls, network.
Mode: Shipping. Publishing (GitHub repo, push), license choice and changes in agent-cockpit/v6/global config need the author's approval.

## Architecture and tools

```
guard.json ── thresholds + texts, shared
  ├─ hooks/context_guard.py   Claude Code UserPromptSubmit hook (via hooks/hooks.json, plugin)
  └─ extensions/context-guard.ts  Pi before_agent_start, injects a hidden custom message
skills/handoff/SKILL.md ── writes the prompt (Claude plugin skill + Pi package skill)
.claude-plugin/ ── plugin.json + marketplace.json (repo = its own marketplace)
package.json "pi" ── Pi package manifest
```
Python standard library only; TypeScript dev dependencies only for tests/types (same versions as agent-cockpit). Plugin names must not start with `claude-` (reserved), hence the name.
Commands: `python3 -m unittest -v tests/test_context_guard.py`; `npm test`; `npm run typecheck`; `claude plugin validate .`.

## Acceptance and current work

Active record: [specs/S001-context-handoff.md](specs/S001-context-handoff.md).
