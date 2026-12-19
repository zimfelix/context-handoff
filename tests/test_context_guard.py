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

    def test_below_the_limit_says_nothing_and_offers_nothing(self):
        self.add(answer(150_000), TOOL_RESULT)
        self.assertIsNone(self.prompt())
        self.add(answer(240_000))
        self.assertIsNone(self.prompt())  # no earlier offer stage

    def test_alert_carries_tokens_and_transcript_path(self):
        self.add(answer(260_000))
        first = self.prompt()
        context = first["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(first["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("260k", context)
        self.assertIn(str(self.transcript), context)
        self.assertIn("260k", first["systemMessage"])

    def test_alert_on_every_prompt_but_visible_line_only_once(self):
        self.add(answer(260_000))
        first, second = self.prompt(), self.prompt()
        self.assertIn("Write the handoff first", first["hookSpecificOutput"]["additionalContext"])
        self.assertIn("systemMessage", first)
        self.assertIn("Write the handoff first", second["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("systemMessage", second)

    def test_compaction_resets_so_the_notice_returns_later(self):
        self.add(answer(260_000))
        self.prompt()
        self.add(COMPACT)
        self.assertIsNone(self.prompt())
        self.add(answer(255_000))
        self.assertIn("systemMessage", self.prompt())

    def test_subagent_answers_do_not_count(self):
        self.add(answer(100_000), answer(300_000, sidechain=True))
        self.assertIsNone(self.prompt())

    def test_answer_before_the_read_tail_is_still_found(self):
        self.add(answer(210_000), *[TOOL_RESULT] * 20)
        self.assertEqual(guard.context_tokens(self.transcript, tail=5000), 210_402)

    def test_sessions_are_tracked_separately(self):
        self.add(answer(260_000))
        self.assertIn("systemMessage", self.prompt("a"))
        self.assertIn("systemMessage", self.prompt("b"))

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

    def test_environment_overrides_the_limit_and_ignores_junk(self):
        self.assertNotIn("fixedTokens", guard.load_config(env={"HANDOFF_ALERT_TOKENS": "abc"}))
        config = guard.load_config(env={"HANDOFF_ALERT_TOKENS": "50000"})
        self.add(answer(60_000))
        data = {"session_id": "e", "transcript_path": str(self.transcript)}
        result = guard.decide(data, state_dir=self.dir / "state", config=config)
        self.assertIn("above the 50k limit", result["hookSpecificOutput"]["additionalContext"])

    def test_window_comes_from_env_then_project_then_user_settings(self):
        home, project = self.dir / "home", self.dir / "project"
        (home / ".claude").mkdir(parents=True)
        (project / ".claude").mkdir(parents=True)
        self.assertIsNone(guard.context_window(str(project), env={}, home=home))
        (home / ".claude" / "settings.json").write_text('{"autoCompactWindow": 300000}')
        self.assertEqual(guard.context_window(str(project), env={}, home=home), 300_000)
        (project / ".claude" / "settings.json").write_text('{"autoCompactWindow": "64000"}')
        self.assertEqual(guard.context_window(str(project), env={}, home=home), 64_000)
        env = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "128000"}
        self.assertEqual(guard.context_window(str(project), env=env, home=home), 128_000)
        env["HANDOFF_CONTEXT_WINDOW"] = "1000000"
        self.assertEqual(guard.context_window(str(project), env=env, home=home), 1_000_000)
        (project / ".claude" / "settings.local.json").write_text("{ broken")
        self.assertEqual(guard.context_window(str(project), env={}, home=home), 64_000)

    def test_limit_is_a_share_of_any_window_without_cap(self):
        config = guard.load_config(env={})
        self.assertEqual(guard.limit(config, 64_000), 40_000)
        self.assertEqual(guard.limit(config, 200_000), 125_000)
        self.assertEqual(guard.limit(config, 1_000_000), 625_000)
        self.assertEqual(guard.limit(config, None), 250_000)  # Claude Code's default 400k window
        fixed = guard.load_config(env={"HANDOFF_ALERT_TOKENS": "300000"})
        self.assertEqual((guard.limit(fixed, 1_000_000), guard.limit(fixed, 200_000)), (300_000, 125_000))

    def test_configured_1m_window_is_not_stopped_at_250k(self):
        home = self.dir / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text('{"autoCompactWindow": 1000000}')
        window = guard.context_window(str(self.dir / "q"), env={}, home=home)
        self.assertEqual(guard.limit(guard.load_config(env={}), window), 625_000)

    def test_configured_window_triggers_the_alert_earlier(self):
        self.add(answer(45_000))
        project = self.dir / "p"
        (project / ".claude").mkdir(parents=True)
        (project / ".claude" / "settings.json").write_text('{"autoCompactWindow": 64000}')
        data = {"session_id": "w", "transcript_path": str(self.transcript), "cwd": str(project)}
        result = guard.decide(data, state_dir=self.dir / "state", config=guard.load_config(env={}))
        self.assertIn("above the 40k limit", result["hookSpecificOutput"]["additionalContext"])

    def test_plugin_hook_points_to_this_script(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())
        command = hooks["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/context_guard.py", command)

if __name__ == "__main__":
    unittest.main()
