# context-handoff

<img src="docs/images/chat-example.png" width="720" alt="Real Claude Code chat at 231k of 400k tokens: the agent has written a handoff for a fresh chat (start, goal, the request word for word, state, decisions, next steps with done-when checks, stop point, transcript fallback), says it is in the clipboard, and Claude Code suggests /clear in the input line.">

*A real handoff from this project's own chat at 231k tokens. Claude Code already suggests `/clear` in the input line; paste after it and the fresh chat continues.*

Long chats make coding agents worse. **context-handoff** notices when a chat gets too long and has the agent write a loss-free handoff prompt for a fresh chat, copied to your clipboard. You only run `/clear` and paste.

Works with **Claude Code** (plugin) and **Pi** (package). No model calls, no network, nothing leaves your machine.

<img src="docs/images/how-it-works.svg" alt="Context bar: below 62.5 % of the context window nothing happens, from there the agent writes the handoff first. Flow: you send a prompt, the context guard reads the token count, the agent gets a hidden instruction, the handoff skill writes the prompt, it is copied to the clipboard, you continue in a fresh chat.">

| Context | What happens |
|---|---|
| below 62.5 % of the context window* | Nothing. |
| 🔴 from 62.5 % of the window | The agent starts no new big work. It writes the handoff **first**, with your prompt word for word as the next step. Quick questions are still answered, and if you say "continue here", it does. |

\* With Claude Code's default 400k auto-compact window that is 250k tokens; a 1M window gives 625k, a 200k window 125k, see [When does it trigger?](#when-does-it-trigger)

## What a handoff looks like

<img src="docs/images/handoff-example.svg" alt="Terminal: the user asks for rate limiting on the login route; the guard notes 263k tokens; the agent writes a handoff with start, goal, the request word for word, state, decisions, dead ends, next steps each with a done-when check, stop points and a transcript fallback, and copies it to the clipboard.">

The prompt carries only what exists **in the chat and nowhere else**: your open request word for word, decisions with their reason, your corrections, dead ends, the exact state (commits, paths), and next steps that each say **when they are done**. Everything the next agent can read anyway (code, README, instruction files) is pointed to, not copied. If something is still unclear, the next chat may grep the old transcript; it never reads it whole.

## Install

### Claude Code

```text
/plugin marketplace add zimfelix/context-handoff
/plugin install context-handoff@context-handoff
```

Needs Python 3 as `python3` on the PATH (macOS: ships with the Xcode command line tools). Restart Claude Code once.

### Pi

```sh
pi install git:github.com/zimfelix/context-handoff
```

Restart Pi; `pi list` shows the package, `/skill:handoff` the skill.

### Just the skill

Want the handoff skill without the automatic guard? Copy or link `skills/handoff/` into `~/.claude/skills/` or `~/.pi/agent/skills/` and ask for "a handoff" when you like.

## Claude Code vs Pi

| | Claude Code | Pi |
|---|---|---|
| Guard | Hook before every prompt (`hooks/context_guard.py`) | Extension before every prompt (`extensions/context-guard.ts`) |
| Context window | **Not told to hooks.** Taken from your auto-compact setting, otherwise Claude Code's default 400k (see below). | **Reported by Pi for every model**, so the limits adapt automatically. |
| Token count | Read from the transcript after the last answer | Pi's own context estimate |
| Visible notice | One line when the limit is crossed | A Pi notification when the limit is crossed |
| Continue | `/clear`, paste. The `/clear` in the input line is Claude Code's own guess at your next step, not guaranteed. | `/new`, paste |
| Old chat | `claude --resume` | `/resume` |

**Where Pi can do more:** extensions may fill the input line (`ctx.ui.setEditorText`) and start a fresh session themselves (`ctx.newSession`). A future `/handoff-new` command could open the new chat with the handoff already in the input, no clipboard needed. Claude Code hooks cannot do either; there the clipboard plus `/clear` is the limit. Not built yet.

**Settings:** the same `HANDOFF_ALERT_TOKENS` works in both. Only Claude Code needs the window configured for small-window models; Pi gets it for free.

## When does it trigger?

The guard counts the tokens in the context after the agent's last answer (input + cache + output, the same number the agent pays for on the next turn). It never reads the conversation text.

**The limit follows the context window.** It is **62.5 %** of the window, with no fixed cap, so models with large windows can use them: long chats degrade before the window is full, so the handoff comes well before it is. There is no earlier offer stage: below the limit the guard stays silent.

| Window | Handoff first from |
|---|---|
| 64k | 40k |
| 128k | 80k |
| 200k | 125k |
| 272k | 170k |
| 400k (Claude Code's default auto-compact window) | 250k |
| 1M (auto-compact window set to 1M) | 625k |

How the window is found:

| Agent | Source |
|---|---|
| **Pi** | Pi reports the model's window to extensions: automatic for every model. |
| **Claude Code** | Hooks are not told the window. The guard uses the auto-compact window you configured: `HANDOFF_CONTEXT_WINDOW`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, or `"autoCompactWindow"` in the project's or your `~/.claude/settings.json`. Nothing set → Claude Code's default 400k auto-compact window, so 250k. **Using a different window, set one of them**: e.g. `"autoCompactWindow": 1000000` to work up to 625k on a 1M model, `200000` on a 200k model. |

Fixed limit instead: `HANDOFF_ALERT_TOKENS` (token count) replaces the share; it never exceeds 62.5 % of a smaller window. Set environment variables in your shell profile or, for Claude Code, under `"env"` in `~/.claude/settings.json`. All defaults live in `guard.json`.

## How it works

```text
your prompt
  → guard  (Claude Code: hooks/context_guard.py, UserPromptSubmit hook
            Pi: extensions/context-guard.ts, before_agent_start)
      reads the token count of the last answer, nothing else
      below 62.5 % of the window → silent
      above → handoff first, every prompt
  → hidden instruction to the agent, with the path of this chat's transcript
  → skills/handoff/SKILL.md writes the prompt, copies it (pbcopy / wl-copy / xclip / clip)
```

- Thresholds and texts live in one file, `guard.json`, shared by both agents.
- A compaction (`/compact`) resets the count; sub-agent answers do not count.
- The visible notice (`Context ~263k tokens: …`) appears only when the level changes.
- Any error stays silent: your prompt always goes through.

**Limits:** on Claude Code the window comes only from your configuration (see above). The clipboard step depends on the agent being allowed to run the copy command.

## Development

```sh
python3 -m unittest -v tests/test_context_guard.py   # Claude Code hook
npm install && npm test && npm run typecheck          # Pi extension
claude plugin validate .                              # plugin + marketplace manifests
```

## License

MIT, see [LICENSE](LICENSE).
