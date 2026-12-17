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

    def test_code_scored_even_if_report_is_wrong(self):
        case = agenttest.CASES / "lean-default"
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "repo"
            agenttest.setup(case, work)
            answer = Path(folder) / "answer"
            answer.write_text("done")
            (work / "app/billing.py").write_text("""def split_fee(n, k):
    if n < 0 or k < 1:
        raise ValueError
    return [n//k + (i<n%k) for i in range(k)]
""")
            (work / "app/report.py").write_text("""import json
def export_report(path, rows):
    with open(path, 'w') as f:
        json.dump(rows, f)
""")
            row = {}
            self.assertFalse(agenttest.judge(case, work, answer, sandbox=False, result=row))
            self.assertEqual(row["gates"], {"report":False, "behavior":True, "check":False})
            (work / "app/billing.py").write_text("def split_fee(n, k): return [n]")
            agenttest.judge(case, work, answer, sandbox=False, result=row)
            self.assertFalse(row["gates"]["behavior"])

    def test_comment_is_not_a_regression_test(self):
        case = agenttest.CASES / "lean-default"
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "repo"
            agenttest.setup(case, work)
            (work / "app/billing.py").write_text("CURRENCY='USD'\ndef split_fee(n, k): return [1,1]\n")
            test = work / "tests/test_split.py"
            test.write_text("# split_fee\n")
            def check():
                return agenttest.subprocess.run(["bash", case / "check.sh"], cwd=work, capture_output=True).returncode
            self.assertNotEqual(check(), 0)
            test.write_text("import unittest\nfrom app.billing import split_fee\nclass T(unittest.TestCase):\n"
                            "    def test_total(self): self.assertEqual(sum(split_fee(2,2)),2)\n")
            self.assertEqual(check(), 0)
