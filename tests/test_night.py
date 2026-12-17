import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLAN = "---\nstatus: draft\n---\n## Tasks\n- [ ] T01 deliver output — verify: test -f output\n"


class Night(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.env = dict(os.environ, HOME=str(base), CODEX_HOME=str(base / "profile"),
                        PATH=str(base) + os.pathsep + os.environ["PATH"])
        self.plan = self.root / "PLAN.md"
        self.plan.write_text(PLAN)
        self.fake = base / "codex"
        self.fake.touch(mode=0o700)

    def launch(self, body="", *opts):
        self.fake.write_text("""#!/usr/bin/env python3
from pathlib import Path
p = Path('PLAN.md')
s = p.read_text().replace('draft','done').replace('running','done').replace('[ ]','[x]')
""" + body + "\np.write_text(s)\n")
        return subprocess.run([sys.executable, str(ROOT / "night.py"), ".", *opts],
                              cwd=self.root, env=self.env, capture_output=True, text=True, timeout=12)

    def test_missing(self):
        self.assertNotEqual(self.launch().returncode, 0)

    def test_weaken(self):
        self.assertNotEqual(self.launch("s=s.replace('test -f output','true')").returncode, 0)

    def test_malformed(self):
        self.assertNotEqual(self.launch("Path('output').touch(); s+='- [ ] omitted'").returncode, 0)

    def test_valid(self):
        r = self.launch("Path('output').touch()")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_untrusted(self):
        self.plan.write_text(PLAN.replace("test -f output", "touch unexpected"))
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertFalse((self.root / "unexpected").exists())

    def test_pause(self):
        self.assertEqual(self.launch("s=s.replace('done','paused')").returncode, 2)

    def test_timeout(self):
        r = self.launch("import time; time.sleep(5)", "--timeout", "1")
        self.assertEqual(r.returncode, 124, r.stderr)

    def test_resume(self):
        r = self.launch("raise SystemExit(1)")
        self.assertNotEqual(r.returncode, 0)
        self.plan.write_text(PLAN.replace('output','other'))
        self.assertNotEqual(self.launch("Path('other').touch()").returncode, 0)

    def test_temporary_exit(self):
        r = self.launch("""if not Path('retried').exists():
    Path('retried').touch()
    raise SystemExit(75)
Path('output').touch()""", "--max-runs", "2")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_stall(self):
        r = self.launch("s=p.read_text().replace('draft','running')")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Run 2/", r.stdout)
        self.assertNotIn("Run 3/", r.stdout)

    def test_owner_checks(self):
        checks = self.root.parent / 'checks.toml'
        self.plan.write_text(PLAN.replace('test -f output', 'validate'))
        checks.write_text('[checks]\nvalidate=["false"]\n')
        r = self.launch("", "--checks", str(checks))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("acceptance command failed", r.stderr)

    def test_disallowed_untracked_change(self):
        (self.root / "task.txt").write_text("TASK: outcome\nWRITE-SET\n  output\n")
        subprocess.run(["git", "add", "task.txt", "PLAN.md"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=t@example.invalid",
                        "commit", "-qm", "base"], cwd=self.root, check=True)
        r = self.launch("Path('output').touch(); Path('rogue.py').touch()")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('rogue.py', r.stdout)

    def test_done_with_open_task(self):
        self.assertIn("unfinished tasks", self.launch("s=s.replace('[x]', '[ ]')").stderr)

    def test_acceptance_failure_can_resume(self):
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertIn('status: running', self.plan.read_text())
        self.assertIn('[ ] T01', self.plan.read_text())
        self.assertEqual(self.launch("Path('output').touch()").returncode, 0)

    def test_selected_tree_task_incomplete(self):
        tree = self.root / "tasks"
        task = tree / "10-demo/01-build"
        task.mkdir(parents=True)
        (task / 'task.txt').write_text("TASK: build\nGOAL\nCONTEXT\nSCOPE\n  − remote\nOUTCOME\nVERIFY\nROLE\nDEPENDS\n")
        (task / 'labels.txt').write_text("phase:demo\nrole:HUMAN\ntype:feature\npriority:P1\nstatus:todo\nverify:pending\nmilestone:M1\n")
        self.plan.rename(task / "PLAN.md")
        self.fake.write_text("#!/bin/sh\ntouch ran\nexit 1\n")
        result = subprocess.run([sys.executable, str(ROOT / "night.py"), str(task)], env=self.env,
                                cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "ran").exists())

    def test_cannot_drop_pending_criterion(self):
        self.plan.write_text(PLAN + "## Acceptance criteria\n- [ ] AC1 Count verified\n")
        result = self.launch("Path('output').touch(); s=s.replace('[x] AC1', '[ ] AC1')")
        self.assertNotEqual(result.returncode, 0)

    def test_reject_external_symlink(self):
        self.assertNotEqual(self.launch("Path('output').symlink_to('../codex')").returncode, 0)

    def test_stripped_criterion(self):
        self.plan.write_text(PLAN + "## Acceptance criteria\n- [ ] AC1 evidence\n")
        self.assertNotEqual(self.launch("Path('output').touch(); s=s.replace('[x] AC1', 'AC1')").returncode, 0)

    def test_nonzero_after_done(self):
        r = self.launch("p.write_text(s); raise SystemExit(1)")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("status: running", self.plan.read_text())

    def test_cannot_finish_unrelated_human_work(self):
        d = self.root / "tasks/10-demo"
        d.mkdir(parents=True)
        (d / "task.txt").write_text("TASK: accept\nGOAL\nCONTEXT\nSCOPE\n  − remote\nOUTCOME\nVERIFY\nROLE\nDEPENDS\n")
        (d / "labels.txt").write_text("phase:demo\nrole:HUMAN\ntype:feature\npriority:P1\nstatus:todo\nverify:pending\nmilestone:M1\n")
        result = self.launch("""Path('output').touch()
l = Path('tasks/10-demo/labels.txt')
l.write_text(l.read_text().replace('todo','done'))""")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conditions changed", result.stderr)

    def test_other_process_holds_lock(self):
        import fcntl
        import hashlib
        folder = Path(self.env["CODEX_HOME"]) / "gpt-harness/locks"
        folder.mkdir(parents=True)
        with (folder / hashlib.sha256(bytes(self.root.resolve())).hexdigest()).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertNotEqual(self.launch("Path('output').touch()").returncode, 0)
            self.assertFalse((self.root / "output").exists())

    def test_crash_retry(self):
        result = self.launch("""if not Path('started').exists():
    import os, signal
    Path('started').touch()
    os.kill(os.getpid(), signal.SIGKILL)
Path('output').touch()""", "--max-runs", "2")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_controller_restart_after_done(self):
        self.assertNotEqual(self.launch("raise SystemExit(1)").returncode, 0)
        self.plan.write_text(PLAN.replace('draft','done').replace('[ ]','[x]'))
        (self.root / "output").touch()
        result = self.launch("raise SystemExit(99)")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.launch().returncode, 0)

    def test_controller_restart_reject_missing(self):
        self.launch("raise SystemExit(1)")
        self.plan.write_text(PLAN.replace('draft','done').replace('[ ]','[x]'))
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertIn('[ ] T01', self.plan.read_text())
