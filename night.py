"""Run an agreed plan in the current Git working tree, with bounded restarts."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time


def state(path):
    text = path.read_text()
    front = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    status = re.findall(r"^status:[ \t]*(\w+)[ \t]*$", front[1] if front else "", re.M)
    tasks = re.findall(r"^- \[([ x!])\] (T\d+[a-z]?)\s+[^\n]+verify:[ \t]*\S", text, re.M)
    count = len(re.findall(r"^- \[[^\n]\] T", text, re.M))
    if len(status) != 1 or not tasks or count != len(tasks) or len(dict((t, s) for s, t in tasks)) != count:
        raise ValueError("Expected a plan with one status and unique T-numbered tasks with verify commands")
    return status[0], {t: s for s, t in tasks}


def run(plan, limit):
    status, previous = state(plan)
    if status not in ("running", "draft") or " " not in previous.values():
        raise ValueError("Plan must be draft or running with open tasks")
    stalled = 0
    for attempt in range(limit):
        print(f"Run {attempt + 1}/{limit}", flush=True)
        command = ["codex", "exec", "--sandbox", "workspace-write",
                   "$harness-run Execute only this approved plan in the current repository: "
                   + json.dumps(str(plan)) + ". Record progress on disk. Respect explicit stops."]
        result = subprocess.run(command, stdin=subprocess.DEVNULL)
        if result.returncode:
            return result.returncode
        status, latest = state(plan)
        if not previous.keys() <= latest.keys():
            raise ValueError("Tasks removed from plan")
        if status == "paused":
            return 2
        if status == "done":
            if set(latest.values()) != {"x"}:
                raise ValueError("Plan marked done with unfinished tasks")
            if Path("tasks/check.py").exists():
                return subprocess.run(["python3", "tasks/check.py"]).returncode
            return 0
        if status != "running":
            raise ValueError("Expected running, paused or done after execution")
        progress = any(s == " " and latest[t] == "x" for t, s in previous.items())
        stalled = 0 if progress else stalled + 1
        if stalled >= 2:
            break
        previous = latest
        if attempt + 1 < limit:
            time.sleep(2)
    raise ValueError("Plan incomplete. Restart budget exhausted or no progress twice.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--max-runs", type=int, default=4)
    args = parser.parse_args()
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()).resolve()
    plan = args.plan.resolve(strict=True).relative_to(root)
    if (root / plan).is_dir():
        plan = (root / plan / "PLAN.md").resolve(strict=True).relative_to(root)
    if args.max_runs < 1 or plan.suffix != ".md":
        parser.error("Specify a Markdown plan and a positive run count")
    os.chdir(root)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    folder = home / "gpt-harness/locks"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / hashlib.sha256(bytes(root)).hexdigest()).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return run(plan, args.max_runs)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
