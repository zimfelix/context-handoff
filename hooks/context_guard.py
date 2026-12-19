#!/usr/bin/env python3
"""Claude Code UserPromptSubmit hook: recommend a handoff before a long chat degrades.

Reads the context size from the transcript (usage of the last main-chain answer) and, from the
warning threshold on, tells Claude to offer a handoff; from the alert threshold on, to write it
before new substantial work. Thresholds and texts come from ../guard.json (shared with the Pi
extension); HANDOFF_WARN_TOKENS / HANDOFF_ALERT_TOKENS override the thresholds, a configured
auto-compact window lowers them proportionally (see context_window). No model call,
no network, no conversation text leaves the machine; any error prints nothing so the prompt
always goes through. Standard library only.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

CONFIG_PATH = Path(__file__).resolve().parent.parent / "guard.json"
TAIL_BYTES = 4 * 1024 * 1024
STATE_DIR = Path.home() / ".claude" / "context-guard"


def load_config(path=CONFIG_PATH, env=os.environ):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    for key, name in (("warnTokens", "HANDOFF_WARN_TOKENS"), ("alertTokens", "HANDOFF_ALERT_TOKENS")):
        value = env.get(name, "")
        if value.isdigit() and int(value) > 0:
            config[key] = int(value)
    return config


def number(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def usage_tokens(entry):
    """Context size after this entry, or None if it says nothing about the context."""
    if entry.get("type") == "system" and entry.get("subtype") == "compact_boundary":
        return 0
    if entry.get("type") != "assistant" or entry.get("isSidechain"):
        return None
    usage = (entry.get("message") or {}).get("usage")
    if not isinstance(usage, dict):
        return None
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
    total = sum(number(usage.get(key)) for key in keys)
    return total or None


def last_tokens(lines):
    for line in reversed(lines):
        if b'"assistant"' not in line and b"compact_boundary" not in line:
            continue  # cheap filter: most lines are tool results
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        tokens = usage_tokens(entry) if isinstance(entry, dict) else None
        if tokens is not None:
            return tokens
    return None


def context_tokens(transcript, tail=TAIL_BYTES):
    with Path(transcript).open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        start = max(0, size - tail)
        stream.seek(start)
        lines = stream.read().split(b"\n")
    if start:
        lines = lines[1:]  # first line is cut
    tokens = last_tokens(lines)
    if tokens is None and start:
        return context_tokens(transcript, tail=size)
    return tokens


def positive_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and value > 0 else None


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def context_window(cwd=None, env=os.environ, home=Path.home()):
    """Tokens at which Claude Code compacts, or None if unknown.

    Hooks are not told the model's window, so this uses what the user configured, first match:
    HANDOFF_CONTEXT_WINDOW, CLAUDE_CODE_AUTO_COMPACT_WINDOW, then "autoCompactWindow" in the
    project's .claude/settings.local.json, .claude/settings.json, then ~/.claude/settings.json.
    """
    for name in ("HANDOFF_CONTEXT_WINDOW", "CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
        value = positive_int(env.get(name, ""))
        if value:
            return value
    config_dir = Path(env.get("CLAUDE_CONFIG_DIR") or Path(home) / ".claude")
    files = [config_dir / "settings.json"]
    if isinstance(cwd, str) and cwd:
        files = [Path(cwd) / ".claude" / "settings.local.json", Path(cwd) / ".claude" / "settings.json"] + files
    for path in files:
        value = positive_int(read_json(path).get("autoCompactWindow"))
        if value:
            return value
    return None


def thresholds(config, window=None):
    """Absolute limits, lowered for a window too small to ever reach them (same rule as Pi)."""
    if not window:
        return config["warnTokens"], config["alertTokens"]
    return (min(config["warnTokens"], round(window * config["warnShareOfWindow"])),
            min(config["alertTokens"], round(window * config["alertShareOfWindow"])))


def level_of(tokens, warn, alert):
    return 2 if tokens >= alert else 1 if tokens >= warn else 0


def state_path(session, transcript, state_dir):
    key = hashlib.sha256(f"{session}:{transcript}".encode()).hexdigest()
    return state_dir / f"{key}.json"


def load_level(path):
    try:
        return int(json.loads(path.read_text()).get("level", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def save_level(path, level):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".guard-")
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"level": level}, stream)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def decide(data, state_dir=STATE_DIR, config=None):
    """Hook output as a dict, or None when nothing is to be said."""
    transcript, session = data.get("transcript_path"), data.get("session_id")
    if not isinstance(transcript, str) or not isinstance(session, str):
        return None
    tokens = context_tokens(transcript)
    if tokens is None:
        return None
    config = config or load_config()
    warn, alert = thresholds(config, context_window(data.get("cwd")))
    level = level_of(tokens, warn, alert)
    path = state_path(session, transcript, state_dir)
    previous = load_level(path)
    if level != previous:
        save_level(path, level)  # also resets after /compact or /clear
    if level == 0 or (level == 1 and previous >= 1):
        return None  # the warning is given once; the alert on every prompt
    values = {"tokens": round(tokens / 1000), "warn": warn // 1000,
              "alert": alert // 1000, "transcript": transcript}
    text, notice = (config["alertText"], config["alertNotice"]) if level == 2 else \
        (config["warnText"], config["warnNotice"])
    result = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                     "additionalContext": text.format(**values)}}
    if level != previous:  # the visible line only when the level changes
        result["systemMessage"] = notice.format(**values)
    return result


def main():
    try:
        data = json.load(sys.stdin)
        result = decide(data) if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return
    if result:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
