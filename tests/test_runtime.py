import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Hooks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.script = self.home / "runtime.py"
        self.script.write_bytes((ROOT / "runtime.py").read_bytes())

    def hook(self, event, limit=None, **kwargs):
        data = dict(session_id="s", model="gpt-6.2-sol", hook_event_name=event, **kwargs)
        env = os.environ.copy()
        env.pop("GPT_HARNESS_MAX_AGENTS", None)
        if limit is not None:
            env["GPT_HARNESS_MAX_AGENTS"] = str(limit)
        output = subprocess.check_output(
            [sys.executable, self.script],
            input=json.dumps(data),
            text=True,
            env=env,
        )
        return json.loads(output)

    def test_commands(self):
        for command in (
            "git reset --hard",
            "git -C src push --force origin main",
            "cat .env",
            "cat ~/.ssh/id_rsa",
            "git status\ngit clean -fd",
        ):
            r = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
            self.assertEqual(r["hookSpecificOutput"]["permissionDecision"], "deny")
        for command in ("git status", "git clean -n", "cat .env.example", 'echo "git reset --hard"'):
            self.assertFalse(self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}))

    def test_patch(self):
        self.assertTrue(
            self.hook(
                "PreToolUse", tool_name="apply_patch", tool_input={"command": "*** Update File: .env\n"}
            )
        )

    def test_usage(self):
        for role in ("reviewer", "extractor"):
            self.hook("SubagentStart", agent_id=role, agent_type=role)
            self.hook(
                "PostModelRequest",
                agent_id=role,
                status="completed",
                token_usage={"input_tokens": 40, "cached_input_tokens": 10, "output_tokens": 2},
            )
            self.hook(
                "PostToolUse", agent_id=role, tool_name="Bash", tool_input={"command": "private_marker"}
            )
        self.hook("PostModelRequest", token_usage=None, status="failed", error="private_marker")
        data = json.loads(subprocess.check_output([sys.executable, self.script, "report"]))
        self.assertEqual(data["input_tokens"], 80)
        self.assertEqual(data["missing_usage"], 1)
        self.assertEqual(data["children"], 2)
        self.assertEqual(data["tools"], 2)
        for path in self.home.glob("*.sqlite*"):
            self.assertNotIn(b"private_marker", path.read_bytes())

    def test_agent_report(self):
        profile = self.home / "profile"
        directory = profile / "gpt-harness"
        directory.mkdir(parents=True)
        self.script = directory / "runtime.py"
        self.script.write_bytes((ROOT / "runtime.py").read_bytes())
        args = dict(agent_id="private_marker", agent_type="implementer")
        self.hook("SubagentStart", **args)
        for size in (100, 20):
            self.hook("PostModelRequest", **args, token_usage={
                "input_tokens": size, "cached_input_tokens": 15, "output_tokens": 4})
            self.hook("SubagentStop", **args, last_assistant_message="NOT DONE")
        self.hook("PostModelRequest", agent_id="other", token_usage=None)
        self.hook("PostModelRequest", token_usage=None)
        with sqlite3.connect(directory / "activity.sqlite") as db:
            db.execute("UPDATE events SET ts = 100 + rowid")
        def report(since):
            raw = subprocess.check_output(
                [sys.executable, ROOT / "harness.py", "report", "--agents", "--since", str(since)],
                env={**os.environ, "CODEX_HOME": str(profile)}, text=True)
            self.assertNotIn("private_marker", raw)
            return json.loads(raw)

        first, other = report(0)
        self.assertEqual(first["requests"], 2)
        self.assertEqual(first["cache_hit_pct"], 25)
        self.assertEqual(first["peak_input_tokens"], 100)
        self.assertEqual(first["uncached_input_tokens"], 90)
        self.assertEqual(first["output_tokens"], 8)
        self.assertEqual(first["observed_seconds"], 4)
        self.assertTrue(first["saw_start"] and first["ended_with_stop"])
        self.assertIsNone(other["cache_hit_pct"])
        self.assertEqual(other["missing_usage"], 1)
        self.assertFalse(other["ended_with_stop"])
        recent = report(104)[0]
        self.assertFalse(recent["saw_start"])
        self.assertEqual(recent["uncached_input_tokens"], 5)
        self.assertEqual(recent["observed_seconds"], 1)

        # A delayed stop may be written after a newer model request.
        large = 2**53 + 1
        self.hook("PostModelRequest", **args, token_usage={
            "input_tokens": large, "cached_input_tokens": large - 1, "output_tokens": large})
        self.hook("SubagentStop", **args, last_assistant_message="NOT DONE")
        with sqlite3.connect(directory / "activity.sqlite") as db:
            db.execute("UPDATE events SET ts = 200 - rowid WHERE ts > 200")
        latest = report(150)[0]
        self.assertEqual(latest["uncached_input_tokens"], 1)
        self.assertEqual(latest["output_tokens"], large)
        self.assertFalse(latest["ended_with_stop"])

    def spawn(self, message, role="reviewer", **kwargs):
        return self.hook("PreToolUse", tool_name="collaborationspawn_agent",
                         tool_input={"agent_type": role, "message": message}, **kwargs)

    def test_long_session(self):
        for i in range(15):
            self.assertFalse(self.spawn(f"Review task {i}"))

    def test_repeat_guard(self):
        for i in range(3):
            self.assertFalse(self.spawn("private_marker A", tool_use_id=str(i)))
        denied = self.spawn("  private_marker   A ", tool_use_id="new")
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse(self.spawn("private_marker A", role="implementer"))
        self.assertFalse(self.spawn("private_marker B"))
        for path in self.home.glob("*.sqlite*"):
            self.assertNotIn(b"private_marker", path.read_bytes())

    def test_retry_window(self):
        args = dict(tool_name="spawn_agent", tool_input={"items": [{"type": "text", "text": "A"}]})
        self.assertFalse(self.hook("PreToolUse", limit=1, **args))
        self.assertTrue(self.spawn("A", role="default", limit=1))
        db = sqlite3.connect(self.home / "activity.sqlite")
        self.addCleanup(db.close)
        with db:
            db.execute("UPDATE events SET ts=ts-601 WHERE kind='spawn'")
        self.assertFalse(self.hook("PreToolUse", limit=1, **args))

    def test_budget(self):
        self.assertTrue(self.spawn("A", limit=0))
        for i in range(3):
            result = self.hook("PreToolUse", tool_name="collaborationspawn_agent",
                               tool_use_id=str(i), limit=2)
            self.assertEqual(bool(result), i == 2)
        self.assertFalse(self.spawn("B", limit=2))

    def test_no_fake_evidence(self):
        self.hook("SubagentStart", agent_id="a", agent_type="reviewer")
        args = dict(agent_id="a", agent_type="reviewer", last_assistant_message="CONFIRMED")
        self.assertEqual(self.hook("SubagentStop", **args)["decision"], "block")
        self.assertFalse(self.hook("SubagentStop", stop_hook_active=True, **args))

    def test_unsupported_claims(self):
        args = dict(agent_id="a", agent_type="reviewer")
        self.assertFalse(self.hook("SubagentStop", **args, last_assistant_message="NOT DONE"))
        self.assertTrue(self.hook("SubagentStop", **args, last_assistant_message="Проверил, дефектов нет"))
        self.hook("PostToolUse", **args, tool_name="Bash")
        self.assertFalse(self.hook("SubagentStop", **args, last_assistant_message="CONFIRMED"))

    def test_nested_agent(self):
        self.assertTrue(self.hook("PreToolUse", tool_name="collaborationspawn_agent", agent_id="child"))

    def test_separate_agent_turns(self):
        args = dict(agent_id="a", agent_type="reviewer")
        self.hook("SubagentStart", **args)
        self.hook("PostToolUse", **args, tool_name="Bash")
        self.assertFalse(self.hook("SubagentStop", **args, last_assistant_message="checked"))
        self.hook("SubagentStart", **args)
        self.assertTrue(self.hook("SubagentStop", **args, last_assistant_message="checked"))

    def test_incomplete_usage(self):
        self.hook("PostModelRequest", token_usage={"cached_input_tokens": 1000})
        self.hook(
            "PostModelRequest", token_usage={"input_tokens": 1, "cached_input_tokens": 10, "output_tokens": 4}
        )
        data = json.loads(subprocess.check_output([sys.executable, self.script, "report"]))
        self.assertEqual(data["estimated_known_credits"], 0)
        self.assertEqual(data["missing_usage"], 2)

    def test_mixed_hook_group(self):
        from harness import hook_config

        cfg = json.loads(hook_config(self.script, None))
        groups = cfg["hooks"]["PreToolUse"]
        other = {"type": "command", "command": "true"}
        groups[0]["hooks"].append(other)
        updated = hook_config(self.script, json.dumps(cfg))
        entries = [e for g in json.loads(updated)["hooks"]["PreToolUse"] for e in g["hooks"]]
        self.assertEqual(len(entries), 2)
        self.assertIn(other, entries)
        self.assertEqual(hook_config(self.script, updated), updated)

    def test_journal_unavailable(self):
        self.hook("PostToolUse", tool_name="Bash")
        journal = self.home / "activity.sqlite-journal"
        journal.mkdir()
        self.assertFalse(self.hook("PostToolUse", tool_name="Bash"))
        self.assertFalse(self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git status"}))
        for tool, command in [("Bash", "git reset --hard"), ("apply_patch", "*** Add File: .env\n"),
                              ("collaborationspawn_agent", "")]:
            result = self.hook("PreToolUse", tool_name=tool, tool_input={"command": command})
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        journal.rmdir()
        self.hook("PostToolUse", tool_name="Bash")
        data = json.loads(subprocess.check_output([sys.executable, self.script, "report"]))
        self.assertEqual(data["tools"], 2)
        self.assertIsInstance(data["last_storage_error"], int)

    def test_unavailable_database(self):
        (self.home / "activity.sqlite").mkdir()
        self.assertFalse(self.hook("PostModelRequest"))
        self.assertTrue(self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "cat .env"}))
        args = dict(agent_id="a", agent_type="reviewer", last_assistant_message="PASS")
        self.assertEqual(self.hook("SubagentStop", **args)["decision"], "block")
        self.assertFalse(self.hook("SubagentStop", stop_hook_active=True, **args))
        result = subprocess.run([sys.executable, self.script, "report"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)

    def test_insert_failure(self):
        import sqlite3
        self.hook("PostToolUse", tool_name="Bash")
        from contextlib import closing
        with closing(sqlite3.connect(self.home / "activity.sqlite")) as db:
            db.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON events
                          BEGIN SELECT RAISE(ABORT, 'unable to open database file'); END""")
        self.assertFalse(self.hook("PostToolUse", tool_name="Bash"))
        result = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git reset --hard"})
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertTrue(self.hook("PreToolUse", tool_name="collaborationspawn_agent"))

    def test_lost_turn_boundary(self):
        args = dict(agent_id="a", agent_type="reviewer")
        self.hook("PostToolUse", **args, tool_name="Bash")
        journal = self.home / "activity.sqlite-journal"
        journal.mkdir()
        self.hook("SubagentStop", **args, last_assistant_message="NOT DONE")
        self.hook("SubagentStart", **args)
        journal.rmdir()
        self.assertTrue(self.hook("SubagentStop", **args, last_assistant_message="PASS"))
        self.hook("PostToolUse", **args, tool_name="Bash")
        self.assertFalse(self.hook("SubagentStop", **args, last_assistant_message="PASS"))
