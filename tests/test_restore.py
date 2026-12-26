import json
import tempfile
import unittest
import tomllib
from pathlib import Path
from unittest.mock import patch

import harness


class Restore(unittest.TestCase):
    def test_balanced_install_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            backups = home / "gpt-harness/backups"
            path = home / "config.toml"
            original = b'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "high"\n'
            with patch.multiple(harness, HOME=home, BACKUPS=backups, SKILLS=home / "skills"), patch("harness.subprocess.run"):
                with self.assertRaisesRegex(ValueError, "Astra"):
                    harness.targets(balanced=True)
                path.write_bytes(original + b"tool_output_token_limit = 5000\n")
                with self.assertRaisesRegex(ValueError, "Existing"):
                    harness.targets(balanced=True)
                path.write_bytes(original + b"[features]\nsubagent_default_context_limits = false\n")
                with self.assertRaisesRegex(ValueError, "subagent_default_context_limits"):
                    harness.targets(balanced=True)
                path.write_bytes(original)
                files = harness.targets(balanced=True)
                harness.apply(files)
                cfg = tomllib.loads(path.read_text())
                self.assertEqual(cfg["agents"]["max_concurrent_threads_per_session"], 4)
                self.assertEqual(cfg["model_auto_compact_token_limit"], 180000)
                self.assertEqual(cfg["tool_output_token_limit"], 4000)
                self.assertEqual(cfg["model_reasoning_effort"], "high")
                self.assertTrue(cfg["features"]["subagent_default_context_limits"])
                for role in ("implementer", "reviewer", "extractor"):
                    agent = tomllib.loads((home / "agents" / (role + ".toml")).read_text())
                    self.assertNotIn("model_auto_compact_token_limit", agent)
                self.assertEqual(harness.targets(), files)
                self.assertEqual(harness.targets(balanced=True), files)
                header = b"# local preferences\n"
                path.write_bytes(header + files[path])
                self.assertEqual(harness.targets(), {**files, path: path.read_bytes()})
                self.assertEqual(harness.targets(balanced=True)[path], path.read_bytes())
                reset = harness.targets(reset_model=True)
                self.assertIn(header, reset[path])
                self.assertNotIn("subagent_default_context_limits", reset[path].decode())
                path.write_bytes(files[path])
                self.assertNotIn("model_auto_compact_token_limit", tomllib.loads(reset[path].decode()))
                backup, = backups.iterdir()
                harness.restore(backup.name)
                self.assertEqual(path.read_bytes(), original)

    def test_trust_after_hook_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            backups = home / 'gpt-harness/backups'
            config = home / 'config.toml'
            hooks = home / 'hooks.json'
            original = b'model = "custom"\n'
            config.write_bytes(original)
            trusted = original + b'\n[hooks.state.example]\ntrusted_hash = "fixture"\n'
            with patch.multiple(harness, HOME=home, BACKUPS=backups), patch('harness.subprocess.run'):
                harness.apply({config: original, hooks: b'{"hooks":{}}'})
                backup, = backups.iterdir()
                config.write_bytes(trusted)
                hooks.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    harness.restore(backup.name)
                self.assertEqual(json.loads(hooks.read_bytes()), {})
                hooks.write_bytes(b'{"hooks":{}}')
                harness.restore(backup.name)
                self.assertEqual(config.read_bytes(), trusted)
                self.assertFalse(hooks.exists())
