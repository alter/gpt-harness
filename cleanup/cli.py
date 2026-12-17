# cli.py
from __future__ import annotations

import argparse
import importlib
import os
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
report = importlib.import_module("report")
plan = importlib.import_module("plan")

MB = 1024 * 1024


def project_root(given: str | None) -> pathlib.Path | None:
    start = given or os.getcwd()
    found = subprocess.run(["git", "-C", start, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if found.returncode != 0 or not found.stdout.strip():
        return None
    return pathlib.Path(os.path.realpath(found.stdout.strip()))


def threshold() -> int:
    try:
        value = float(os.environ.get("GPT_CLEANUP_MIN_MB", "50"))
    except ValueError:
        value = 50.0
    return int(max(value, 0) * MB)


def human(size: int) -> str:
    return f"{size / MB:.1f} MB"


def print_close(shown: str, result, dry_run: bool) -> None:
    verb = "would delete" if dry_run else "deleted"
    freed = sum(size for _, size in result.deleted)
    print(f"cleanup: {shown}: {verb} {len(result.deleted)} path(s), {human(freed)}; kept {len(result.kept)}; refused {len(result.refused)}")
    for path, size in result.deleted:
        print(f"  {verb:<12} {human(size):>10}  {path}")
    for path in result.kept:
        print(f"  {'kept':<12} {'':>10}  {path}")
    for path in result.absent:
        print(f"  {'absent':<12} {'':>10}  {path}")
    for path, reason in result.refused:
        print(f"  {'refused':<12} {'':>10}  {path}: {reason}")


def print_report(found: dict, min_bytes: int) -> None:
    trees = found["worktrees"]
    print(
        f"cleanup report: scratch {human(found['scratch'])}; {len(trees)} worktree(s) {human(sum(size for _, size in trees))}; "
        f"untracked and ignored outside scratch {human(found['outside_total'])}; "
        f"{len(found['compressible'])} compressible file(s) over {min_bytes / MB:g} MB"
    )
    for path, size in trees:
        print(f"  {'worktree':<12} {human(size):>10}  {path}")
    for path, size, kind in found["outside"]:
        print(f"  {kind:<12} {human(size):>10}  {path}")
    for path, size, ratio in found["compressible"]:
        print(f"  {'compressible':<12} {human(size):>10}  {path} (a sample compresses to {ratio:.0%})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gpt-cleanup",
        description="Deletes what a plan declared as its own (its scratch directory and the delete entries of ## Leftovers) and reports the rest with sizes; the report deletes nothing.",
    )
    parser.add_argument("--plan", help="plan file: delete its scratch and the delete entries of its ## Leftovers")
    parser.add_argument("--report", action="store_true", help="sizes of scratch, worktrees, untracked and ignored paths, compressible files")
    parser.add_argument("--dry-run", action="store_true", help="with --plan: show what would be deleted")
    parser.add_argument("--repo", help="repository to act on; the current one by default")
    args = parser.parse_args(argv)
    root = project_root(args.repo)
    if root is None:
        print("gpt-cleanup: not inside a git repository; nothing is deleted or measured without one", file=sys.stderr)
        return 2
    code = 0
    if args.plan:
        plan_path = pathlib.Path(args.plan)
        if not plan_path.is_absolute() and (root / plan_path).is_file():
            plan_path = root / plan_path
        if not plan_path.is_file():
            print(f"gpt-cleanup: no plan file at {args.plan}", file=sys.stderr)
            return 2
        result = plan.close(root, plan_path, args.dry_run)
        print_close(args.plan, result, args.dry_run)
        code = 1 if result.refused else 0
    if args.report or not args.plan:
        min_bytes = threshold()
        print_report(report.collect(root, min_bytes), min_bytes)
    return code


if __name__ == "__main__":
    sys.exit(main())
