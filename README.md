# context-handoff

<img src="docs/images/chat-example.png" width="720" alt="Real Claude Code chat at 231k of 400k tokens: the agent has written a handoff for a fresh chat (start, goal, the request word for word, state, decisions, next steps with done-when checks, stop point, transcript fallback), says it is in the clipboard, and Claude Code suggests /clear in the input line.">

*A real handoff from this project's own chat at 231k tokens. Claude Code already suggests `/clear` in the input line; paste after it and the fresh chat continues.*

Long chats make coding agents worse. **context-handoff** notices when a chat gets too long and has the agent write a loss-free handoff prompt for a fresh chat, copied to your clipboard. You only run `/clear` and paste.

Works with **Claude Code** (plugin) and **Pi** (package). No model calls, no network, nothing leaves your machine.

<img src="docs/images/how-it-works.svg" alt="Context bar: below 50 % of the context window nothing happens, from 50 % (max 200k tokens) the agent offers a handoff, from 62.5 % (max 250k) it writes the handoff first. Flow: you send a prompt, the context guard reads the token count, the agent gets a hidden instruction, the handoff skill writes the prompt, it is copied to the clipboard, you continue in a fresh chat.">

| Context | What happens |
|---|---|
| below 50 % of the context window* | Nothing. |
| 🟠 from 50 % (max 200k tokens) | The agent answers normally and offers the handoff **once**, at the end of its answer. |
| 🔴 from 62.5 % (max 250k) | The agent starts no new big work. It writes the handoff **first**, with your prompt word for word as the next step. Quick questions are still answered, and if you say "continue here", it does. |

\* With Claude Code's default 400k window that is 200k and 250k tokens. Larger windows stay at 200k / 250k, smaller ones trigger earlier, see [When does it trigger?](#when-does-it-trigger)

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
| Context window | **Not told to hooks.** Taken from your auto-compact setting, otherwise 200k / 250k (see below). | **Reported by Pi for every model**, so the limits adapt automatically. |
| Token count | Read from the transcript after the last answer | Pi's own context estimate |
| Visible notice | One line when the level changes | A Pi notification when the level changes |
| Continue | `/clear`, paste. The `/clear` in the input line is Claude Code's own guess at your next step, not guaranteed. | `/new`, paste |
| Old chat | `claude --resume` | `/resume` |

**Where Pi can do more:** extensions may fill the input line (`ctx.ui.setEditorText`) and start a fresh session themselves (`ctx.newSession`). A future `/handoff-new` command could open the new chat with the handoff already in the input, no clipboard needed. Claude Code hooks cannot do either; there the clipboard plus `/clear` is the limit. Not built yet.

**Settings:** the same `HANDOFF_WARN_TOKENS` / `HANDOFF_ALERT_TOKENS` work in both. Only Claude Code needs the window configured for small-window models; Pi gets it for free.

## When does it trigger?

The guard counts the tokens in the context after the agent's last answer (input + cache + output, the same number the agent pays for on the next turn). It never reads the conversation text.

**The limits follow the context window.** By default they are **50 %** and **62.5 %** of the window, capped at **200k** and **250k**: long chats degrade before the window is full, so a 1M model does not wait until 500k.

| Window | Offer from | Handoff first from |
|---|---|---|
| 64k | 32k | 40k |
| 128k | 64k | 80k |
| 200k | 100k | 125k |
| 272k | 136k | 170k |
| 400k (Claude Code's default auto-compact window) | 200k | 250k |
| 1M | 200k | 250k |

How the window is found:

| Agent | Source |
|---|---|
| **Pi** | Pi reports the model's window to extensions: automatic for every model. |
| **Claude Code** | Hooks are not told the window. The guard uses the auto-compact window you configured: `HANDOFF_CONTEXT_WINDOW`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, or `"autoCompactWindow"` in the project's or your `~/.claude/settings.json`. Nothing set → 200k / 250k, which fits the default 400k window. **On a model with a smaller window, set one of them**, e.g. `"autoCompactWindow": 200000`. |

Fixed limits instead: `HANDOFF_WARN_TOKENS` and `HANDOFF_ALERT_TOKENS` (token counts) replace 200k / 250k; the window rule still lowers them for small windows. Set environment variables in your shell profile or, for Claude Code, under `"env"` in `~/.claude/settings.json`. All defaults live in `guard.json`.

## How it works

```text
your prompt
  → guard  (Claude Code: hooks/context_guard.py, UserPromptSubmit hook
            Pi: extensions/context-guard.ts, before_agent_start)
      reads the token count of the last answer, nothing else
      below 50 % of the window (max 200k) → silent · above → offer once
      above 62.5 % (max 250k) → handoff first, every prompt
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
