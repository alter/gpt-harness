import json
import subprocess
import tempfile
import tomllib
import unittest
from threading import Event
from time import monotonic
from pathlib import Path
from unittest.mock import patch

import harness
import statusline


class Statusline(unittest.TestCase):
    def test_slow_git_does_not_block_footer(self):
        release = Event()
        started = Event()

        def slow_git(*args, **kwargs):
            started.set()
            release.wait(1)
            return "topic\n"

        state = dict(thread=dict(workspace=dict(cwd="/repo")))
        with (patch.object(statusline, "branches", statusline.BranchCache()),
              patch("statusline.subprocess.check_output", side_effect=slow_git) as git):
            try:
                start = monotonic()
                row = statusline.render(state)
                self.assertLess(monotonic() - start, 0.25)
                self.assertTrue(started.wait(1))
                self.assertEqual(statusline.render(state), row)
                git.assert_called_once()
            finally:
                release.set()
            for _ in range(100):
                row = statusline.render(state)
                if row["children"][-1]["children"] == ["topic"]:
                    break
                Event().wait(0.01)
            self.assertEqual(row["children"][-1]["children"], ["topic"])
            git.assert_called_once()

    def test_partial_startup_snapshot(self):
        state = dict(thread=dict(model=None, usage=dict(context=None)),
                     account=dict(rate_limits=[None, dict(limit_id="codex",
                         primary_limit=dict(window_minutes=300))]))
        read = statusline.dispatch(dict(method="resources/read", params={
            "uri": statusline.URI, "_meta": {"com.openai/codex-statusline-state": state}}))
        row = json.loads(read["contents"][0]["text"])
        self.assertEqual(row["props"]["wrap"], "nowrap")
        self.assertEqual(row["children"][0]["children"], ["Codex"])

    def test_install_read_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / "config.toml"
            original = b'[tui] # preferences\nstatus_line = ["weekly-limit"]\n'
            config.write_bytes(original)
            backups = home / "gpt-harness/backups"
            with patch.multiple(harness, HOME=home, BACKUPS=backups, SKILLS=home / "skills"):
                files = harness.targets()
                cfg = tomllib.loads(files[config].decode())
                selection = cfg["tui"]["status_line_provider"]
                server = cfg["mcp_servers"][selection["server"]]
                with patch("harness.subprocess.run"):
                    harness.apply(files)
                self.assertEqual(files, harness.targets())
                requests = [dict(id=1, method="tools/list")]
                cases = [(99, "green"), (21, "green"), (20, "#ff9500"),
                         (11, "#ff9500"), (10, "red"), (0, "red")]
                for left, _ in cases:
                    limits = dict(limit_id="codex", primary_limit=dict(used_percent=90),
                                  secondary_limit=dict(used_percent=100-left))
                    state = dict(account=dict(rate_limits=[limits]))
                    requests.append(dict(id=2, method="resources/read", params={
                        "uri": "ui://local-limits/footer",
                        "_meta": {"com.openai/codex-statusline-state": state}}))
                output = subprocess.check_output([server["command"], *server["args"]], text=True,
                    input="".join(json.dumps(r) + "\n" for r in requests), timeout=5)
                tools, *reads = [json.loads(line)["result"] for line in output.splitlines()]
                self.assertEqual(tools["tools"][0]["name"], selection["tool"])
                for (left, color), read in zip(cases, reads, strict=True):
                    items = json.loads(read["contents"][0]["text"])["children"]
                    self.assertEqual(items[-1]["children"], [f"weekly {left}% left"])
                    self.assertEqual(items[-1]["props"]["color"], color)
                    self.assertEqual(items[-3]["props"]["color"], "red")
                backup, = backups.iterdir()
                harness.restore(backup.name)
                self.assertEqual(config.read_bytes(), original)
                self.assertFalse(Path(server["args"][-1]).exists())

    def test_preserve_provider(self):
        original = b'[tui]\nstatus_line_provider = "default"\n'
        cfg = tomllib.loads(harness.config(original).decode())
        self.assertEqual(cfg["tui"]["status_line_provider"], "default")
        self.assertNotIn("mcp_servers", cfg)

    def test_toml_variants(self):
        for header in ('[tui]\r\n', '["tui"]\n', 'mcp_servers = {}\n[tui]\n'):
            with self.subTest(header=header):
                cfg = tomllib.loads(harness.config((header + 'status_line = ["weekly-limit"]\r\n').encode()).decode())
                self.assertIn("local-limits", cfg["mcp_servers"])
                self.assertEqual(cfg["tui"]["status_line_provider"]["server"], "local-limits")
