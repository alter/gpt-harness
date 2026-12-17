import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess

import agenttest


class Benchmark(unittest.TestCase):
    def test_missing_usage_is_unknown(self):
        self.assertIsNone(agenttest.usage("{}", "gpt-6.2-sol"))

    def test_cached_input_counted_once(self):
        event = json.dumps({"type": "turn.completed", "usage": {
            "input_tokens": 11000, "cached_input_tokens": 1000, "output_tokens": 1000}})
        usage = agenttest.usage(event + "\n" + event, "gpt-6.2-sol")
        self.assertAlmostEqual(usage["estimated_standard_credits"], 1.505)

    def test_live_contract_without_network(self):
        import subprocess
        original = subprocess.run
        def fake(argv, **kwargs):
            if argv[:2] == ["codex", "exec"]:
                self.assertIn("workspace-write", argv)
                Path(argv[argv.index("-o") + 1]).write_text("pricing.py:4 checkout.py:2")
                return CompletedProcess(argv, 0, stdout='{"type":"turn.completed","usage":{"output_tokens":12}}')
            return original(argv, **kwargs)
        with patch("agenttest.subprocess.run", side_effect=fake):
            row = agenttest.experiment(agenttest.CASES / "scout-smoke", "gpt-6-luna", "low", 10)
        self.assertTrue(row["accepted"])
        self.assertEqual(row["usage"]["output_tokens"], 12)

    def test_false_verdict_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            answer = Path(folder) / "answer"
            answer.write_text("D1 verify:passed")
            self.assertFalse(agenttest.judge(agenttest.CASES / "verifier-decision", Path(folder), answer))
