import json
import os
from pathlib import Path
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

    def hook(self, event, **kwargs):
        data = dict(session_id="s", model="gpt-6.2-sol", hook_event_name=event, **kwargs)
        output = subprocess.check_output(
            [sys.executable, self.script],
            input=json.dumps(data),
            text=True,
            env=dict(os.environ, GPT_HARNESS_MAX_AGENTS="2"),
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

    def test_budget(self):
        for i in range(3):
            result = self.hook("PreToolUse", tool_name="collaborationspawn_agent", tool_use_id=str(i))
            self.assertEqual(bool(result), i == 2)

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
