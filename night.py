"""Bounded Codex sessions with persistent acceptance conditions and a worktree lock."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from acceptance import check_criteria, approved, frozen_files, read_plan, validators, verify, selected_task, reopen


def execute(argv, timeout, lock_fd):
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True, pass_fds=(lock_fd,)) as child:
        try:
            return child.wait(timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(child.pid, signal.SIGTERM)
                time.sleep(0.2)
                os.killpg(child.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                if child.poll() is None:
                    child.kill()
            raise


def run(plan, args, checkpoint, lock_fd):
    status, previous, contract = read_plan(plan)
    resume = checkpoint.exists() and not args.new_plan
    closing = resume and status == "done"
    if resume and status == "paused":
        return 2
    if not closing:
        if status not in ("running", "draft") or (" " not in previous.values() and not resume):
            raise ValueError("Plan must be draft or running with open tasks")
        selected_task(plan)
    checks = approved(contract, args.checks)
    if resume:
        saved = json.loads(checkpoint.read_text())
        base = saved["base"]
        initial = saved.pop("initial", previous.copy())
    else:
        head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], capture_output=True, text=True)
        base = head.stdout.strip() if not head.returncode else None
        saved = None
        initial = previous.copy()
    snapshot = dict(contract=contract, checks=checks, files=frozen_files(plan), base=base)
    if saved is not None and saved != snapshot:
        raise ValueError("Plan or project changed since checkpoint. Review before --new-plan.")
    tmp = checkpoint.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(snapshot, initial=initial)))
    tmp.replace(checkpoint)
    stalled = 0
    deadline = time.monotonic() + args.timeout

    def bounded(cmd):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(cmd, args.timeout)
        return execute(cmd, remaining, lock_fd)

    def inspect():
        state, marks, latest = read_plan(plan)
        if latest != contract or frozen_files(plan) != snapshot["files"]:
            raise ValueError("Acceptance conditions changed. Restore the approved plan and requirements.")
        return state, marks

    for attempt in range(args.max_runs):
        if inspect()[0] == "paused":
            return 2
        result = 0
        if not closing:
            selected_task(plan)
            print(f"Run {attempt + 1}/{args.max_runs}", flush=True)
            result = bounded(["codex", "exec", "--sandbox", "workspace-write",
                              "$harness-run Execute the approved plan " + json.dumps(str(plan)) +
                              ". Keep all task descriptions, conditions and verification labels unchanged. "
                              "Record progress on disk. Do not repeat external actions. Respect explicit stops."])
        status, latest = inspect()
        if status == "paused":
            return 2
        if result:
            if status == "done":
                reopen(plan, initial, f"CLI exit {result}")
                return result
            if result in (75, -signal.SIGKILL, -signal.SIGSEGV, -signal.SIGABRT, 137, 139, 134) and attempt + 1 < args.max_runs and status in ("running", "draft"):
                time.sleep(min(2 ** attempt, 30, max(0, deadline - time.monotonic())))
                continue
            return result
        if closing and status != "done":
            raise ValueError("Status changed during recovery")
        if status == "done":
            try:
                if set(latest.values()) != {"x"}:
                    raise ValueError("Plan marked done with unfinished tasks")
                check_criteria(plan)
                selected_task(plan, closing=True)
                validators(plan, base, bounded)
                verify(checks, bounded)
                if inspect() != (status, latest):
                    raise ValueError("Plan changed during verification")
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                if read_plan(plan) == (status, latest, contract):
                    reopen(plan, initial, error)
                raise
            checkpoint.unlink()
            return 0
        if status != "running":
            raise ValueError("Expected running, paused or done after execution")
        progress = any(s == " " and latest[t] == "x" for t, s in previous.items())
        stalled = 0 if progress else stalled + 1
        if stalled >= 2:
            break
        previous = latest
    raise ValueError("Plan incomplete. Restart budget exhausted or no progress twice.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--checks", type=Path, help="Owner-reviewed TOML with named argv arrays")
    parser.add_argument("--new-plan", action="store_true", help="Replace stored conditions after explicit review")
    parser.add_argument("--max-runs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=36000, help="Total seconds for all subprocesses")
    args = parser.parse_args()
    def terminate(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()).resolve()
    plan = args.plan.resolve(strict=True).relative_to(root)
    if (root / plan).is_dir():
        plan = (root / plan / "PLAN.md").resolve(strict=True).relative_to(root)
    if min(args.max_runs, args.timeout) < 1 or plan.suffix != ".md":
        parser.error("Specify a Markdown plan and positive limits")
    if args.checks:
        args.checks = args.checks.resolve(strict=True)
        if args.checks.is_relative_to(root):
            parser.error("Keep owner-approved checks outside the writable repository")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    os.chdir(root)
    folder = home / "gpt-harness/locks"
    if folder.resolve().is_relative_to(root):
        parser.error("Checkpoints must be outside the workspace")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    checkpoint = folder / (hashlib.sha256(bytes(root / plan)).hexdigest() + ".json")
    with (folder / hashlib.sha256(bytes(root)).hexdigest()).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return run(plan, args, checkpoint, lock.fileno())


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except subprocess.TimeoutExpired:
        raise SystemExit(124)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
