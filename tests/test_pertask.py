# test_pertask.py
import importlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
PERTASK_DIR = pathlib.Path(os.environ.get("PERTASK_DIR", HERE.parent / "pertask"))
sys.dont_write_bytecode = True
sys.path.insert(0, str(PERTASK_DIR))
budget = importlib.import_module("budget")

PLAN = "docs/plans/demo.md"


def measured(**seconds):
    state = budget.empty()
    for command, value in seconds.items():
        budget.note_run(state, command, value, 0)
    return state


class Project(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(os.path.realpath(tempfile.mkdtemp()))

    def tearDown(self):
        shutil.rmtree(self.root)

    def project_file(self, text):
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs" / "PROJECT.md").write_text(text, encoding="utf-8")


class Limit(Project):
    def test_limit_default(self):
        self.project_file("# Project\n\n## 6. Gate checks\n\n| Question | Answer |\n|---|---|\n| Coverage floor | 80 |\n")
        self.assertEqual(budget.limit(self.root), 30)

    def test_limit_from_project(self):
        layouts = [
            "## 6. Gate checks\n\n| Question | Answer |\n|---|---|\n| Per-task limit for gate checks, seconds | 45 |\n",
            "# Notes\n\n|Per-task limit for gate checks, seconds|45|\n\n## Gate\n\n```\nmake test\n```\n",
            "intro\n\n   |  Per-task limit for gate checks, seconds  |   45   |  measured at T00 |\n",
        ]
        for text in layouts:
            with self.subTest(text=text):
                self.project_file(text)
                self.assertEqual(budget.limit(self.root), 45)

    def test_limit_unanswered_row_is_default(self):
        for answer in ("_unanswered_", "", "0", "-5", "soon"):
            with self.subTest(answer=answer):
                self.project_file(f"| Per-task limit for gate checks, seconds | {answer} |\n")
                self.assertEqual(budget.limit(self.root), 30)

    def test_limit_argument_wins(self):
        self.project_file("| Per-task limit for gate checks, seconds | 45 |\n")
        self.assertEqual(budget.limit(self.root, 12), 12)

    def test_no_project_file(self):
        self.assertEqual(budget.limit(self.root), 30)
        path = budget.state_path(self.root, PLAN)
        budget.save(path, measured(lint=2))
        self.assertEqual(budget.load(path)["commands"]["lint"]["seconds"], 2)


class Decision(unittest.TestCase):
    def test_cheapest_first(self):
        state = measured(suite=193, lint=2, unit=5)
        self.assertEqual(budget.fitting(state, 30), ["lint", "unit"])
        self.assertTrue(budget.runs_now(state, "lint", 30))
        self.assertFalse(budget.runs_now(state, "suite", 30))

    def test_prefix_stops_at_the_limit(self):
        state = measured(a=20, b=15, c=1)
        self.assertEqual(budget.fitting(state, 30), ["c", "b"])
        self.assertEqual(budget.fitting(state, 36), ["c", "b", "a"])
        self.assertEqual(budget.fitting(state, 0.5), [])

    def test_set_at_the_limit_runs_whole(self):
        state = measured(a=10, b=20)
        self.assertEqual(sorted(budget.fitting(state, 30)), ["a", "b"])

    def test_unmeasured_command_runs_now(self):
        state = measured(suite=193)
        self.assertTrue(budget.runs_now(state, "never seen", 30))

    def test_failed_run_keeps_the_longer_measure(self):
        state = measured(suite=193)
        budget.note_run(state, "suite", 4, 1)
        self.assertEqual(state["commands"]["suite"]["seconds"], 193)
        budget.note_run(state, "suite", 250, 1)
        self.assertEqual(state["commands"]["suite"]["seconds"], 250)
        budget.note_run(state, "suite", 60, 0)
        self.assertEqual(state["commands"]["suite"]["seconds"], 60)


class Deferred(unittest.TestCase):
    def test_skip_is_owed_until_the_command_runs(self):
        state = measured(suite=193, lint=2)
        self.assertEqual(budget.deferred(state), [])
        budget.note_skip(state, "suite")
        self.assertEqual(budget.deferred(state), ["suite"])
        budget.note_run(state, "lint", 2, 0)
        self.assertEqual(budget.deferred(state), ["suite"])
        budget.note_run(state, "suite", 190, 0)
        self.assertEqual(budget.deferred(state), [])
        budget.note_skip(state, "suite")
        self.assertEqual(budget.deferred(state), ["suite"])


class State(Project):
    def test_state_roundtrip(self):
        state = measured(suite=193)
        budget.note_skip(state, "suite")
        path = budget.state_path(self.root, PLAN)
        budget.save(path, state)
        self.assertEqual(budget.load(path), state)

    def test_lost_state_is_unmeasured(self):
        path = budget.state_path(self.root, PLAN)
        self.assertEqual(budget.load(path), budget.empty())
        path.parent.mkdir(parents=True)
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(budget.load(path), budget.empty())

    def test_plan_forms_share_one_state(self):
        forms = [PLAN, "./" + PLAN, str(self.root / PLAN), "docs/../docs/plans/demo.md"]
        paths = {budget.state_path(self.root, form) for form in forms}
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths.pop().parent, self.root / ".gpt-harness" / "scratch" / "pertask")

    def test_plans_do_not_share_state(self):
        self.assertNotEqual(budget.state_path(self.root, PLAN), budget.state_path(self.root, "docs/plans/other.md"))


class Cli(Project):
    def call(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(PERTASK_DIR / "cli.py"), *args], cwd=cwd or self.root, capture_output=True, text=True, timeout=60)

    def seed(self, **seconds):
        state = budget.empty()
        for name, value in seconds.items():
            budget.note_run(state, f"touch {name}.ran", value, 0)
        budget.save(budget.state_path(self.root, PLAN), state)

    def state(self):
        return budget.load(budget.state_path(self.root, PLAN))

    def ran(self, name):
        return (self.root / f"{name}.ran").exists()

    def test_over_limit_skips(self):
        self.seed(lint=2, unit=5, suite=193)
        skipped = self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        self.assertEqual(skipped.returncode, 0)
        self.assertIn("SKIPPED (per-plan)", skipped.stdout)
        self.assertIn("193", skipped.stdout)
        self.assertIn("30", skipped.stdout)
        self.assertFalse(self.ran("suite"))
        for name in ("lint", "unit"):
            done = self.call("run", "--plan", PLAN, "--", f"touch {name}.ran")
            self.assertEqual(done.returncode, 0)
            self.assertNotIn("SKIPPED", done.stdout)
            self.assertTrue(self.ran(name))

    def test_within_limit_runs(self):
        self.seed(lint=10, unit=20)
        for name in ("lint", "unit"):
            done = self.call("run", "--plan", PLAN, "--", f"touch {name}.ran")
            self.assertEqual(done.returncode, 0)
            self.assertNotIn("SKIPPED", done.stdout)
            self.assertTrue(self.ran(name))
        self.assertEqual(budget.deferred(self.state()), [])

    def test_unmeasured_runs(self):
        self.seed(suite=193)
        done = self.call("run", "--plan", PLAN, "--", "touch fresh.ran")
        self.assertEqual(done.returncode, 0)
        self.assertTrue(self.ran("fresh"))
        record = self.state()["commands"]["touch fresh.ran"]
        self.assertIsInstance(record["seconds"], float)
        self.assertEqual(record["exit"], 0)

    def test_red_is_not_current_success(self):
        self.assertEqual(self.call("record", "--plan", PLAN, "--", "false").returncode, 1)
        self.assertNotEqual(self.call("status", "--plan", PLAN).returncode, 0)

    def test_exit_code_passes(self):
        self.assertEqual(self.call("run", "--plan", PLAN, "--", "exit 7").returncode, 7)
        self.assertEqual(self.call("record", "--plan", PLAN, "--", "exit 3").returncode, 3)
        self.assertEqual(self.state()["commands"]["exit 7"]["exit"], 7)
        self.assertEqual(self.state()["commands"]["exit 3"]["exit"], 3)

    def test_command_output_passes_through(self):
        done = self.call("run", "--plan", PLAN, "--", "echo to-out; echo to-err >&2")
        self.assertIn("to-out", done.stdout)
        self.assertIn("to-err", done.stderr)

    def test_skip_is_not_pass(self):
        state = budget.empty()
        budget.note_run(state, "touch suite.ran", 193, 1)
        budget.save(budget.state_path(self.root, PLAN), state)
        self.assertEqual(self.call("run", "--plan", PLAN, "--", "touch suite.ran").returncode, 0)
        after = self.state()
        self.assertEqual(after["commands"]["touch suite.ran"]["exit"], 1)
        self.assertEqual(budget.deferred(after), ["touch suite.ran"])
        self.assertNotEqual(self.call("status", "--plan", PLAN).returncode, 0)

    def test_status_deferred(self):
        self.seed(lint=2, suite=193)
        self.assertEqual(self.call("status", "--plan", PLAN).returncode, 0)
        self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        status = self.call("status", "--plan", PLAN)
        self.assertNotEqual(status.returncode, 0)
        self.assertIn("touch suite.ran", status.stdout)
        self.call("run", "--plan", PLAN, "--", "touch lint.ran")
        self.assertNotEqual(self.call("status", "--plan", PLAN).returncode, 0)

    def test_status_clear(self):
        self.assertEqual(self.call("status", "--plan", PLAN).returncode, 0)
        self.seed(suite=193)
        self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        self.assertNotEqual(self.call("status", "--plan", PLAN).returncode, 0)
        recorded = self.call("record", "--plan", PLAN, "--", "touch suite.ran")
        self.assertEqual(recorded.returncode, 0)
        self.assertTrue(self.ran("suite"))
        self.assertEqual(self.call("status", "--plan", PLAN).returncode, 0)

    def test_record_runs_over_the_limit(self):
        self.seed(suite=193)
        self.call("record", "--plan", PLAN, "--", "touch suite.ran")
        self.assertTrue(self.ran("suite"))
        self.assertLess(self.state()["commands"]["touch suite.ran"]["seconds"], 60)

    def test_limit_flag(self):
        self.seed(unit=20)
        self.assertIn("SKIPPED", self.call("run", "--plan", PLAN, "--limit", "10", "--", "touch unit.ran").stdout)
        self.assertFalse(self.ran("unit"))
        self.call("run", "--plan", PLAN, "--limit", "25", "--", "touch unit.ran")
        self.assertTrue(self.ran("unit"))

    def test_limit_row_reaches_the_command(self):
        self.project_file("| Per-task limit for gate checks, seconds | 300 |\n")
        self.seed(suite=193)
        self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        self.assertTrue(self.ran("suite"))

    def test_words_and_one_string_are_one_command(self):
        self.seed(suite=193)
        self.assertIn("SKIPPED", self.call("run", "--plan", PLAN, "--", "touch", "suite.ran").stdout)
        self.assertFalse(self.ran("suite"))

    def test_plan_path_from_a_subdirectory(self):
        self.seed(suite=193)
        sub = self.root / "docs"
        sub.mkdir(exist_ok=True)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for plan in (str(self.root / PLAN), "plans/demo.md"):
            with self.subTest(plan=plan):
                self.assertIn("SKIPPED", self.call("run", "--plan", plan, "--", "touch suite.ran", cwd=sub).stdout)

    def test_plans_keep_separate_sets(self):
        self.seed(suite=193)
        self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        self.assertEqual(self.call("status", "--plan", "docs/plans/other.md").returncode, 0)
        self.call("run", "--plan", "docs/plans/other.md", "--", "touch suite.ran")
        self.assertTrue(self.ran("suite"))

    def test_missing_command_is_a_usage_error(self):
        self.assertEqual(self.call("run", "--plan", PLAN).returncode, 2)
        self.assertEqual(self.call("run", "--", "true").returncode, 2)


class Fresh(Project):
    TASK_PLAN = "tasks/10-build/01-rates/PLAN.md"

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.write("src/a.py", "x = 1\n")
        self.write("CHANGELOG.md", "# Changelog\n")
        self.write(PLAN, "# plan\n")
        self.write(self.TASK_PLAN, "# plan\n")
        self.write("tasks/10-build/01-rates/labels.txt", "status:in_progress\n")
        self.write("tasks/10-build/01-rates/task.txt", "TASK\n")
        self.write(".gpt-harness/rules/area.md", "rule\n")
        self.write(".gpt-harness/scratch/kept.txt", "out\n")
        self.commit("base")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "-m", message)

    def call(self, *args):
        return subprocess.run([sys.executable, str(PERTASK_DIR / "cli.py"), *args], cwd=self.root, capture_output=True, text=True, timeout=60)

    def owed(self, plan=PLAN):
        return self.call("status", "--plan", plan).returncode != 0

    def test_owed_when_the_tree_changed(self):
        changes = {
            "an uncommitted edit": lambda: self.write("src/a.py", "x = 2\n"),
            "a committed edit": lambda: (self.write("src/a.py", "x = 3\n"), self.commit("edit")),
            "a tracked rule": lambda: self.write(".gpt-harness/rules/area.md", "other\n"),
            "a new Python file": lambda: self.write("src/extra.py", "z = 3\n"),
            "a staged new file": lambda: (self.write("src/b.py", "y = 1\n"), self.git("add", "src/b.py")),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                self.assertEqual(self.call("record", "--plan", PLAN, "--", "true").returncode, 0)
                self.assertFalse(self.owed())
                change()
                self.assertTrue(self.owed())

    def test_not_owed_by_what_a_run_and_a_close_write(self):
        self.write("src/a.py", "x = 2\n")
        self.call("record", "--plan", PLAN, "--ignore", "CHANGELOG.md", "--", "true")
        self.commit("the same content, committed")
        self.write(PLAN, "# plan\n- [x] T01\n")
        self.write("CHANGELOG.md", "# Changelog\n\n## entry\n")
        self.write(".gpt-harness/scratch/kept.txt", "more\n")
        self.commit("plan, changelog, scratch")
        self.write("cache/untracked.bin", "left by a test run\n")
        self.assertFalse(self.owed())
        self.call("record", "--plan", self.TASK_PLAN, "--", "true")
        self.write("tasks/10-build/01-rates/labels.txt", "status:done\n")
        self.write("tasks/10-build/01-rates/FULLRUN-1.md", "report\n")
        self.write(self.TASK_PLAN, "# plan\n- [x] T01\n")
        self.git("add", "tasks")
        self.assertFalse(self.owed(self.TASK_PLAN))
        self.write("tasks/10-build/01-rates/task.txt", "TASK changed\n")
        self.assertTrue(self.owed(self.TASK_PLAN))

    def test_changelog_counts_unless_ignored(self):
        self.call("record", "--plan", PLAN, "--", "true")
        self.write("CHANGELOG.md", "# Changelog\n\n## entry\n")
        self.assertTrue(self.owed())

    def test_green_run_on_the_same_tree_is_not_repeated(self):
        ran = self.root / "suite.ran"
        self.assertEqual(self.call("record", "--plan", PLAN, "--", "touch suite.ran").returncode, 0)
        ran.unlink()
        again = self.call("record", "--plan", PLAN, "--", "touch suite.ran")
        self.assertEqual(again.returncode, 0)
        self.assertIn("FRESH", again.stdout)
        self.assertFalse(ran.exists())
        self.call("record", "--plan", PLAN, "--force", "--", "touch suite.ran")
        self.assertTrue(ran.exists())
        ran.unlink()
        self.write("src/a.py", "x = 2\n")
        self.call("record", "--plan", PLAN, "--", "touch suite.ran")
        self.assertTrue(ran.exists())

    def test_red_run_is_repeated(self):
        ran = self.root / "suite.ran"
        self.assertEqual(self.call("record", "--plan", PLAN, "--", "touch suite.ran; exit 1").returncode, 1)
        ran.unlink()
        self.assertEqual(self.call("record", "--plan", PLAN, "--", "touch suite.ran; exit 1").returncode, 1)
        self.assertTrue(ran.exists())

    def test_state_without_a_fingerprint_keeps_the_old_rule(self):
        state = budget.empty()
        budget.note_run(state, "touch suite.ran", 193, 0)
        budget.save(budget.state_path(self.root, PLAN), state)
        self.write("src/a.py", "x = 2\n")
        self.assertFalse(self.owed())
        self.call("run", "--plan", PLAN, "--", "touch suite.ran")
        self.assertTrue(self.owed())


class NoGit(Project):
    def test_freshness_is_off_outside_git(self):
        done = subprocess.run([sys.executable, str(PERTASK_DIR / "cli.py"), "record", "--plan", PLAN, "--", "true"], cwd=self.root, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0)
        (self.root / "a.py").write_text("x = 1\n", encoding="utf-8")
        status = subprocess.run([sys.executable, str(PERTASK_DIR / "cli.py"), "status", "--plan", PLAN], cwd=self.root, capture_output=True, text=True, timeout=60)
        self.assertEqual(status.returncode, 0)
        self.assertIn("not a git repository", status.stdout)


if __name__ == "__main__":
    unittest.main()
