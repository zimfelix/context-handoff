"""Context guard tests on temporary transcripts; the real ~/.claude is never touched.

Run from the repository root: python3 -m unittest -v tests/test_context_guard.py
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))
import context_guard as guard  # noqa: E402


def answer(cached, sidechain=False):
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 100, "cache_read_input_tokens": cached,
             "output_tokens": 300}
    return {"type": "assistant", "isSidechain": sidechain, "message": {"usage": usage}}


COMPACT = {"type": "system", "subtype": "compact_boundary"}
TOOL_RESULT = {"type": "user", "message": {"content": "x" * 2000}}


class ContextGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.transcript = self.dir / "chat.jsonl"
        self.transcript.write_text("")

    def add(self, *entries):
        with self.transcript.open("a") as stream:
            for entry in entries:
                stream.write(json.dumps(entry) + "\n")

    def prompt(self, session="s1"):
        data = {"session_id": session, "transcript_path": str(self.transcript)}
        return guard.decide(data, state_dir=self.dir / "state")

    def test_small_context_says_nothing(self):
        self.add(answer(150_000), TOOL_RESULT)
        self.assertIsNone(self.prompt())

    def test_warning_once_with_visible_line_and_transcript_path(self):
        self.add(answer(210_000))
        first = self.prompt()
        context = first["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(first["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("210k", context)
        self.assertIn("handoff", context)
        self.assertIn(str(self.transcript), context)
        self.assertIn("210k", first["systemMessage"])
        self.add(answer(220_000))
        self.assertIsNone(self.prompt())  # not again at the same level

    def test_alert_on_every_prompt_but_visible_line_only_once(self):
        self.add(answer(260_000))
        first, second = self.prompt(), self.prompt()
        self.assertIn("Write the handoff first", first["hookSpecificOutput"]["additionalContext"])
        self.assertIn("systemMessage", first)
        self.assertIn("Write the handoff first", second["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("systemMessage", second)

    def test_compaction_resets_so_the_warning_returns_later(self):
        self.add(answer(260_000))
        self.prompt()
        self.add(COMPACT)
        self.assertIsNone(self.prompt())
        self.add(answer(205_000))
        self.assertIn("handoff", self.prompt()["hookSpecificOutput"]["additionalContext"])

    def test_subagent_answers_do_not_count(self):
        self.add(answer(100_000), answer(300_000, sidechain=True))
        self.assertIsNone(self.prompt())

    def test_answer_before_the_read_tail_is_still_found(self):
        self.add(answer(210_000), *[TOOL_RESULT] * 20)
        self.assertEqual(guard.context_tokens(self.transcript, tail=5000), 210_402)

    def test_sessions_are_tracked_separately(self):
        self.add(answer(210_000))
        self.assertIsNotNone(self.prompt("a"))
        self.assertIsNotNone(self.prompt("b"))

    def test_hook_process_prints_json_or_nothing_and_never_fails(self):
        self.add(answer(260_000))
        script = str(ROOT / "hooks" / "context_guard.py")
        env = {"HOME": str(self.dir), "PATH": "/usr/bin:/bin"}
        cases = [json.dumps({"session_id": "p", "transcript_path": str(self.transcript)}),
                 json.dumps({"session_id": "p", "transcript_path": str(self.dir / "missing")}),
                 "not json"]
        outputs = [subprocess.run([sys.executable, script], input=case, capture_output=True, text=True,
                                  env=env, timeout=10) for case in cases]
        self.assertEqual([o.returncode for o in outputs], [0, 0, 0])
        self.assertIn("additionalContext", json.loads(outputs[0].stdout)["hookSpecificOutput"])
        self.assertEqual([o.stdout + o.stderr for o in outputs[1:]], ["", ""])

    def test_alert_asks_for_the_current_prompt_word_for_word(self):
        self.add(answer(260_000))
        self.assertIn("word for word", self.prompt()["hookSpecificOutput"]["additionalContext"])

    def test_environment_overrides_thresholds_and_ignores_junk(self):
        config = guard.load_config(env={"HANDOFF_WARN_TOKENS": "50000", "HANDOFF_ALERT_TOKENS": "abc"})
        self.assertEqual((config["warnTokens"], config["alertTokens"]), (50_000, 250_000))
        self.add(answer(60_000))
        data = {"session_id": "e", "transcript_path": str(self.transcript)}
        result = guard.decide(data, state_dir=self.dir / "state", config=config)
        self.assertIn("warning threshold 50k", result["hookSpecificOutput"]["additionalContext"])

    def test_plugin_hook_points_to_this_script(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())
        command = hooks["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/context_guard.py", command)

if __name__ == "__main__":
    unittest.main()
