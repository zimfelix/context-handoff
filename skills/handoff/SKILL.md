---
name: handoff
description: Write a compact but loss-free, copy-ready prompt that lets a fresh chat continue the current work. Use when the user wants to move to a new chat, asks for a handoff or continuation prompt, or the context has grown long (e.g. a context guard reports high usage).
---

# Handoff prompt

Goal: a fresh chat with only this prompt plus the repository continues without asking what was meant and without reopening settled questions. Compact, but nothing from the chat that matters may be lost. Starting fresh with a good handoff beats a bloated context; the prompt carries what exists only in this chat, the repo carries the rest.

## 1. Collect before writing

Go through the whole conversation, not just the last messages, and note what exists **only in the chat** and not in any file:

- the user's latest request that is not done yet, **word for word** (it becomes the first next step; a paraphrase loses scope and nuance);
- decisions and their one-line reason, so they are not reopened;
- corrections and preferences the user stated (wording, scope, "not X", tone), in their words where wording matters;
- dead ends: what was tried and failed, and why;
- current state: done, half done, uncommitted, running or published, with exact paths, commits, URLs;
- open questions and decisions the user still has to make;
- constraints and stop points ("show before committing", "do not touch file Y").

Check that referenced commits exist and paths are correct (`git status`, `git log`). If the project keeps a work record (a spec, plan, task or progress file), update it first so the prompt can point to it instead of carrying its content.

## 2. Write the prompt

Plain text in one code block, in the user's language, short headed lines or bullets, one fact per line:

- **Start:** working directory, the project's instruction file to read first (e.g. `AGENTS.md`, `CLAUDE.md`) and any file the next step depends on.
- **Goal:** the task in one sentence.
- **Request:** the user's open request word for word, in quotes. Leave out if nothing is open.
- **State:** what is done (by evidence: commit, file, URL), what is not.
- **Decisions / constraints:** items from step 1, one line each with reason.
- **Dead ends:** only if any.
- **Next steps:** in order, with exact paths and commands; each ends with `done when:` and a check the next agent can run or see (command and expected result, file content, visible behaviour). No step without it.
- **Open / stop:** decisions for the user and stop points.
- **Fallback:** the path of this chat's transcript with the line "Only if something above is unclear: search this file with grep for the keyword; never read it whole." A context guard names the path. Otherwise: Claude Code keeps it as the newest `~/.claude/projects/<working directory with / and . as ->/*.jsonl`, Pi under `~/.pi/agent/sessions/--<path>--/*.jsonl`; confirm with `grep -l` for a phrase from this chat. Leave the line out if no path is certain.

Leave out what the next chat loads or can read anyway (instruction files, global instructions, skills, READMEs, code), history and narration. Point to files instead of copying them. Length follows the content: usually 10–30 lines; a short task can be three lines. Never drop a chat-only decision to save space; shorten its wording instead.

Durable versus temporary: knowledge every future chat or project needs belongs in files (project instructions, notes, a skill); propose that separately, do not write it silently. Task-only knowledge stays in the prompt.

## 3. Check and deliver

Cold-start test before output: "Could a new agent act correctly with only this prompt and the repo? Would it repeat a dead end, ask the user something already settled, or not know when a step is finished?" Fix gaps.

Copy the prompt to the clipboard with exactly the code-block text, using the first tool that exists: macOS `pbcopy`; Linux `wl-copy`, `xclip -selection clipboard` or `xsel --clipboard --input`; Windows `clip.exe` (Git Bash/WSL) or `Set-Clipboard` (PowerShell). Pipe it from a quoted heredoc (`cat <<'EOF' | pbcopy`) so nothing is expanded. Say in one line that it has been copied, or that no clipboard tool worked, and how to continue: Claude Code `/clear`, Pi `/new`, then paste (the old chat stays reachable: `claude --resume`, Pi `/resume`). Below the block, name in one line anything deliberately left out or proposed for a durable file.
