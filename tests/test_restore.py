import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import harness


class Restore(unittest.TestCase):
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
