# context-handoff

Long chats make coding agents worse. **context-handoff** notices when a chat gets too long and has the agent write a loss-free handoff prompt for a fresh chat, copied to your clipboard. You only run `/clear` and paste.

Works with **Claude Code** (plugin) and **Pi** (package). No model calls, no network, nothing leaves your machine.

<img src="docs/images/how-it-works.svg" alt="Context bar: below 200k nothing happens, from 200k the agent offers a handoff, from 250k it writes the handoff first. Flow: you send a prompt, the context guard reads the token count, the agent gets a hidden instruction, the handoff skill writes the prompt, it is copied to the clipboard, you continue in a fresh chat.">

| Context | What happens |
|---|---|
| below 200k tokens | Nothing. |
| 🟠 from 200k | The agent answers normally and offers the handoff **once**, at the end of its answer. |
| 🔴 from 250k | The agent starts no new big work. It writes the handoff **first**, with your prompt word for word as the next step. Quick questions are still answered, and if you say "continue here", it does. |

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

## Settings

| Variable | Default | Effect |
|---|---|---|
| `HANDOFF_WARN_TOKENS` | `200000` | From here the handoff is offered. |
| `HANDOFF_ALERT_TOKENS` | `250000` | From here the handoff is written first. |

Set them in your shell profile or, for Claude Code, under `"env"` in `~/.claude/settings.json`. In **Pi**, a model whose context window is too small for these limits gets lower ones automatically (50 % and 62.5 % of its window, e.g. 100k and 125k for a 200k model).

## How it works

```text
your prompt
  → guard  (Claude Code: hooks/context_guard.py, UserPromptSubmit hook
            Pi: extensions/context-guard.ts, before_agent_start)
      reads the token count of the last answer, nothing else
      < 200k → silent · ≥ 200k → offer once · ≥ 250k → handoff first, every prompt
  → hidden instruction to the agent, with the path of this chat's transcript
  → skills/handoff/SKILL.md writes the prompt, copies it (pbcopy / wl-copy / xclip / clip)
```

- Thresholds and texts live in one file, `guard.json`, shared by both agents.
- A compaction (`/compact`) resets the count; sub-agent answers do not count.
- The visible notice (`Context ~263k tokens: …`) appears only when the level changes.
- Any error stays silent: your prompt always goes through.

**Limits:** Claude Code does not tell hooks the model's context window, so its limits are absolute; on a model with a 200k window, Claude Code's own auto-compact comes first. The clipboard step depends on the agent being allowed to run the copy command.

## Development

```sh
python3 -m unittest -v tests/test_context_guard.py   # Claude Code hook
npm install && npm test && npm run typecheck          # Pi extension
claude plugin validate .                              # plugin + marketplace manifests
```

## License

MIT, see [LICENSE](LICENSE).
