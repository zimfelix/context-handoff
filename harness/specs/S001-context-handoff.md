# S001 — Context guard + handoff for Claude Code and Pi
Status: Modified
Source/scope: author's request 2026-12-19: own public repo for guard + handoff skill, skill improvements 1 (request word for word), 2 (done-when per step), 4 (portable: clipboard on Linux/Windows, no harness dependency), Pi support for offer and automatic handoff. Not: working mode line (private to the author's harness).

## Acceptance
- A1: Claude Code: below the limit no output (no offer stage since 2026-12-19, author's decision); alert on every prompt, visible notice only when the limit is crossed; compaction resets; sub-agents do not count; errors print nothing (exit 0).
- A2: Pi: same behaviour via a hidden custom message plus a notice; unknown usage after compaction and a new session reset; small context windows lower the limit; errors never block the prompt.
- A3: Limit and texts in `guard.json` only; `HANDOFF_ALERT_TOKENS` overrides; junk values ignored.
- A4: Installs as Claude Code plugin from its own marketplace and as Pi package; both load the `handoff` skill, Claude also the hook.
- A5: Skill asks for the open request word for word, a done-when check per next step, clipboard fallbacks, `/clear` and `/new`.
- A7: The limit is 62.5 % of the window, no fixed cap (author's decision 2026-12-19: 1M models must be usable). Pi from the reported window; Claude Code from HANDOFF_CONTEXT_WINDOW, CLAUDE_CODE_AUTO_COMPACT_WINDOW or autoCompactWindow (project local, project, user settings), else the default 400k (→ 250k). Broken settings files are skipped.
- A6: Live: in a real long chat Claude Code and Pi write the handoff from 62.5 % of the window and say nothing before.

## Check and work plan
Published 2026-12-19 (MIT). Author's setup switched the same day: Claude hook and `~/.claude/skills/handoff` point here, Pi uses the package (`pi install ~/Code/context-handoff`); guard removed from agent-cockpit, skill from v6. Remaining: A6 live in Pi and with this repo's hook in Claude Code.

## Evidence
- A7: Claude: 3 new tests in `tests/test_context_guard.py` (14 PASS, 2026-12-19, uncommitted); Pi: existing window test.
- A1, A3: `python3 -m unittest -v tests/test_context_guard.py` — 11 PASS (2026-12-19, uncommitted). Installed plugin copy against two real transcripts (443k, 313k): alert JSON, 0.04 s.
- A2, A3: `npm test` — 7 PASS, `npm run typecheck` clean (2026-12-19); API checked against installed Pi 1.1.0 types.
- A4: install from GitHub (isolated, after dropping the lockfile): Claude plugin without warning, Pi package loads `skill:handoff`. `claude plugin validate .` and marketplace manifest pass; install into an isolated `CLAUDE_CONFIG_DIR`: skill `handoff` + hook `UserPromptSubmit`. `pi install` into an isolated `PI_CODING_AGENT_DIR`; RPC `get_commands` lists `skill:handoff` from the package.
- A5: review of `skills/handoff/SKILL.md` (2026-12-19).
- A6: Claude Code observed by the author before the split (agent-cockpit hook, same logic). Pi: open. Live run of this repo's copy: open.
