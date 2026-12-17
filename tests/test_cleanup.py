# test_cleanup.py
import importlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CLEANUP_DIR = pathlib.Path(os.environ.get("CLEANUP_DIR", HERE.parent / "cleanup"))
sys.dont_write_bytecode = True

PLAN = "docs/plans/demo.md"
SCRATCH = ".gpt-harness/scratch/demo"
MB = 1024 * 1024


def git(root, *args):
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True, capture_output=True,
    )


class Repo(unittest.TestCase):
    def setUp(self):
        self.base = pathlib.Path(os.path.realpath(tempfile.mkdtemp()))
        self.root = self.base / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q")
        self.make("README.md")
        self.make("src/app.py")
        self.make(".gitignore", text="data/\n")
        self.plan()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")

    def tearDown(self):
        shutil.rmtree(self.base)

    def make(self, rel, size=10, text=None, data=None):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if data is not None:
            path.write_bytes(data)
        else:
            path.write_text(text if text is not None else "x" * size, encoding="utf-8")
        return path

    def plan(self, acceptance="", tasks="", leftovers=None):
        section = "" if leftovers is None else "## Leftovers\n" + "".join(f"- {line}\n" for line in leftovers) + "\n"
        self.make(PLAN, text=(
            "---\nstatus: running\n---\n# Demo\n\n"
            f"## Acceptance criteria\n{acceptance}\n\n"
            "## Assumptions\n\n"
            f"## Tasks\n{tasks}\n\n"
            f"{section}## Log\n"
        ))

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(CLEANUP_DIR / "cli.py"), "--repo", str(self.root), *args],
            capture_output=True, text=True, env={**os.environ, **(env or {})},
        )

    def exists(self, rel):
        return os.path.lexists(self.root / rel)


class Close(Repo):
    def test_close_deletes_scratch_and_delete_entries(self):
        self.make(f"{SCRATCH}/fetch.py")
        self.make(f"{SCRATCH}/venv/bin/python")
        self.make("downloads/raw.csv")
        self.make("generated.csv")
        self.make(".gpt-harness/scratch/other/kept-by-another-plan.txt")
        self.make("notes.txt")
        tree = self.base / "merged-tree"
        git(self.root, "worktree", "add", "-q", str(tree), "-b", "part")
        self.plan(leftovers=["downloads — delete: fetched for T03", "`generated.csv` — delete", f"{tree} — delete: worktree of a merged part"])
        done = self.run_cli("--plan", PLAN)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for gone in (SCRATCH, "downloads", "generated.csv"):
            self.assertFalse(self.exists(gone), gone)
        self.assertFalse(tree.exists())
        for stays in (".gpt-harness/scratch/other/kept-by-another-plan.txt", "notes.txt", "src/app.py", PLAN):
            self.assertTrue(self.exists(stays), stays)

    def test_close_keeps_what_the_plan_names(self):
        self.make(f"{SCRATCH}/close-selftest.txt")
        self.make(f"{SCRATCH}/red/guard.txt")
        self.make(f"{SCRATCH}/red/noise.txt")
        self.make(f"{SCRATCH}/report/live.out")
        self.make(f"{SCRATCH}/junk.py")
        self.make("data/kept.parquet")
        self.plan(
            acceptance=(
                f"- [ ] AC1 green — `! grep -q FAIL {SCRATCH}/close-selftest.txt`\n"
                f"- [ ] AC2 red first — `grep -q FAILED {SCRATCH}/red/guard.txt`"
            ),
            leftovers=["data/kept.parquet — keep: read once a quarter", f"{SCRATCH}/report — evidence"],
        )
        done = self.run_cli("--plan", PLAN)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for stays in (f"{SCRATCH}/close-selftest.txt", f"{SCRATCH}/red/guard.txt", f"{SCRATCH}/report/live.out", "data/kept.parquet"):
            self.assertTrue(self.exists(stays), stays)
        for gone in (f"{SCRATCH}/junk.py", f"{SCRATCH}/red/noise.txt"):
            self.assertFalse(self.exists(gone), gone)

    def test_task_line_keeps_nothing(self):
        self.make(f"{SCRATCH}/venv/bin/python")
        self.plan(tasks=f"- [x] T01 the venv `{SCRATCH}/venv` — verify: `test -d {SCRATCH}/venv`")
        self.run_cli("--plan", PLAN)
        self.assertFalse(self.exists(f"{SCRATCH}/venv"))

    def test_file_name_does_not_keep_directory(self):
        self.make(f"{SCRATCH}/live.txt")
        self.make(f"{SCRATCH}/live/agent.out")
        self.plan(acceptance=f"- [ ] AC1 live — `grep -q PASS {SCRATCH}/live.txt`")
        self.run_cli("--plan", PLAN)
        self.assertTrue(self.exists(f"{SCRATCH}/live.txt"))
        self.assertFalse(self.exists(f"{SCRATCH}/live"))

    def test_plan_without_section_still_cleans_scratch(self):
        self.make(f"{SCRATCH}/fetch.py")
        done = self.run_cli("--plan", PLAN)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(self.exists(SCRATCH))

    def test_refuses_what_is_not_the_plans_to_delete(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "victim.txt").write_text("x", encoding="utf-8")
        os.symlink(outside, self.root / "link-out")
        dirty, unmerged = self.base / "dirty-tree", self.base / "unmerged-tree"
        git(self.root, "worktree", "add", "-q", str(dirty), "-b", "dirty")
        (dirty / "draft.txt").write_text("x", encoding="utf-8")
        git(self.root, "worktree", "add", "-q", str(unmerged), "-b", "unmerged")
        (unmerged / "work.txt").write_text("x", encoding="utf-8")
        git(unmerged, "add", "work.txt")
        git(unmerged, "commit", "-qm", "not merged")
        cases = {
            str(dirty): dirty / "draft.txt",
            str(unmerged): unmerged / "work.txt",
            "src/app.py": self.root / "src/app.py",
            "src": self.root / "src/app.py",
            "../outside/victim.txt": outside / "victim.txt",
            str(outside): outside / "victim.txt",
            "link-out/victim.txt": outside / "victim.txt",
            ".": self.root / "README.md",
            ".git": self.root / ".git/HEAD",
            ".git/HEAD": self.root / ".git/HEAD",
        }
        for entry, survivor in cases.items():
            with self.subTest(entry=entry):
                self.make("generated.csv")
                self.plan(leftovers=[f"{entry} — delete", "generated.csv — delete"])
                done = self.run_cli("--plan", PLAN)
                self.assertNotEqual(done.returncode, 0, done.stdout)
                self.assertTrue(survivor.exists(), survivor)
                self.assertFalse(self.exists("generated.csv"))


class Report(Repo):
    def collect(self, min_bytes):
        sys.path.insert(0, str(CLEANUP_DIR))
        try:
            return importlib.import_module("report").collect(self.root, min_bytes)
        finally:
            sys.path.remove(str(CLEANUP_DIR))

    def test_report_sizes(self):
        self.make(f"{SCRATCH}/a.txt", size=3000)
        self.make("downloads/a.bin", size=5000)
        self.make("data/a.bin", size=7000)
        git(self.root, "worktree", "add", "-q", str(self.base / "tree"), "-b", "part")
        (self.base / "tree" / "big.txt").write_text("x" * 9000, encoding="utf-8")
        found = self.collect(50 * MB)
        self.assertEqual(found["scratch"], 3000)
        self.assertEqual([(rel, size, kind) for rel, size, kind in found["outside"]], [("data", 7000, "ignored"), ("downloads", 5000, "untracked")])
        trees = dict(found["worktrees"])
        self.assertGreaterEqual(trees[str(self.base / "tree")], 9000)

    def test_report_compressible_files_and_deletes_nothing(self):
        row = b"2026-01-01,AAPL,189.25,1200\n"
        self.make("data/raw.csv", data=row * (2 * MB // len(row)))
        self.make("data/packed.bin", data=os.urandom(2 * MB))
        self.make("data/small.csv", data=row * 1000)
        self.make("tracked.csv", data=row * (2 * MB // len(row)))
        git(self.root, "add", "tracked.csv")
        git(self.root, "commit", "-qm", "data")
        found = self.collect(MB)
        self.assertEqual([rel for rel, _, _ in found["compressible"]], ["data/raw.csv"])
        done = self.run_cli("--report", env={"GPT_CLEANUP_MIN_MB": "1"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for stays in ("data/raw.csv", "data/packed.bin", "data/small.csv", "tracked.csv"):
            self.assertTrue(self.exists(stays), stays)


if __name__ == "__main__":
    unittest.main()
