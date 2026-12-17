# cli.py
from __future__ import annotations

import argparse
import functools
import importlib
import os
import pathlib
import shlex
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
budget = importlib.import_module("budget")
tree = importlib.import_module("tree")


def project_root() -> pathlib.Path:
    found = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if found.returncode == 0 and found.stdout.strip():
        return pathlib.Path(found.stdout.strip())
    return pathlib.Path.cwd()


def split(argv: list[str]) -> tuple[list[str], str]:
    if "--" not in argv:
        return argv, ""
    at = argv.index("--")
    words = argv[at + 1:]
    command = words[0] if len(words) == 1 else shlex.join(words)
    return argv[:at], command.strip()


def seconds(value: float) -> str:
    return f"{value:.0f}s" if value >= 10 else f"{value:.1f}s"


def execute(command: str) -> tuple[int, float]:
    started = time.monotonic()
    code = subprocess.run(["bash", "-c", command]).returncode
    return (128 - code if code < 0 else code), time.monotonic() - started


def run_and_note(path: pathlib.Path, command: str, tree_now=None, ignore: tuple[str, ...] = ()) -> int:
    code, elapsed = execute(command)
    state = budget.load(path)
    budget.note_run(state, command, elapsed, code, tree_now(ignore) if tree_now else None, ignore)
    budget.save(path, state)
    print(f"pertask: ran in {seconds(elapsed)}, exit {code}: {command}", file=sys.stderr)
    return code


def record(path: pathlib.Path, command: str, tree_now, ignore: tuple[str, ...], force: bool) -> int:
    known = budget.load(path)["commands"].get(command)
    if not force and budget.fresh(known, tree_now(ignore)):
        print(f"FRESH: {command} — ran green on this tree, not repeated (--force runs it anyway)")
        return 0
    return run_and_note(path, command, tree_now, ignore)


def run(path: pathlib.Path, plan: str, command: str, limit: float) -> int:
    state = budget.load(path)
    if budget.runs_now(state, command, limit):
        return run_and_note(path, command)
    measured = state["commands"][command]["seconds"]
    budget.note_skip(state, command)
    budget.save(path, state)
    print(
        f"SKIPPED (per-plan): {command} — measured {seconds(measured)}, the per-task limit is {seconds(limit)}; "
        f"it runs before a push or a deploy and when the plan closes: gpt-pertask record --plan {plan} -- {shlex.quote(command)}"
    )
    return 0


def status(path: pathlib.Path, plan: str, limit: float, tree_now) -> int:
    state = budget.load(path)
    owed = budget.deferred(state, functools.cache(tree_now))
    failed = {cmd for cmd, row in state["commands"].items() if row["exit"] not in (0, None)}
    fits = set(budget.fitting(state, limit))
    print(f"pertask: {plan}: per-task limit {seconds(limit)}, {len(state['commands'])} command(s), {len(owed)} deferred")
    if tree_now(()) is None:
        print("pertask: not a git repository: a change of the tree after a run is not tracked")
    for command, record in sorted(state["commands"].items(), key=lambda item: (item[1]["seconds"] or 0, item[0])):
        if record["seconds"] is None:
            where, cost = "unmeasured", "-"
        else:
            where, cost = ("per-task" if command in fits else "per-plan"), seconds(record["seconds"])
        last = "never ran" if record["exit"] is None else f"last exit {record['exit']}"
        mark = "FAILED" if command in failed else "DEFERRED" if command in owed else "ok"
        print(f"  {mark:<8}  {where:<10}  {cost:>6}  {last}  {command}")
    return 1 if owed or failed else 0


def main(argv: list[str]) -> int:
    options, command = split(argv)
    parser = argparse.ArgumentParser(prog="gpt-pertask", description="Hold the gate checks run before a task mark to a time limit.")
    parser.add_argument("action", choices=("run", "record", "status"))
    parser.add_argument("--plan", required=True)
    parser.add_argument("--limit", type=float)
    parser.add_argument("--ignore", action="append", default=[])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(options)
    if args.action != "status" and not command:
        parser.error(f"{args.action} needs a command after --")
    root = project_root()
    path = budget.state_path(root, os.path.abspath(args.plan))
    limit = budget.limit(root, args.limit)
    plan = tree.relative(root, os.path.abspath(args.plan))
    ignore = tuple(sorted(tree.relative(root, os.path.abspath(item)) for item in args.ignore))

    def tree_now(ignored: tuple[str, ...]) -> str | None:
        return tree.fingerprint(root, plan, ignored)

    if args.action == "status":
        return status(path, args.plan, limit, tree_now)
    if args.action == "record":
        return record(path, command, tree_now, ignore, args.force)
    return run(path, args.plan, command, limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
