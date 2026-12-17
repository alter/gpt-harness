"""Score isolated Codex CLI experiments against fixed Python fixtures."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import tomllib

from runtime import RATES

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "tests/agentcases"
PROJECT = ROOT / "examples/project"
HEAVY = {"bulk-default", "leftovers-default"}

def setup(case, work):
    shutil.copytree(case / "base", work)
    if (work / "tasks").is_dir():
        for path in (PROJECT / "tasks").glob("*.py"):
            shutil.copy(path, work / "tasks")
    git = ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid"]
    subprocess.run(git + ["init", "-q"], cwd=work, check=True)
    for revision in ("base", "change"):
        if revision == "change":
            if not (case / revision).is_dir():
                break
            shutil.copytree(case / revision, work, dirs_exist_ok=True)
        subprocess.run(git + ["add", "--all"], cwd=work, check=True)
        subprocess.run(git + ["commit", "-qm", revision], cwd=work, check=True)


def judge(case, work, answer, sandbox=True, result=None):
    gates = {}
    for name, wanted in (("expect", True), ("expect-not", False)):
        path = case / name
        if path.exists():
            gates.setdefault("report", True)
            for pattern in path.read_text().splitlines():
                if pattern:
                    rc = subprocess.run(["grep", "-qE", "--", pattern, str(answer)]).returncode
                    if rc != (0 if wanted else 1):
                        gates["report"] = False
    env = dict(os.environ, AGENT_OUT=str(answer), PYTHONDONTWRITEBYTECODE="1")
    for gate in ("behavior", "check"):
        script = case / (gate + ".sh")
        if script.exists():
            cmd = ["bash", str(script)]
            if sandbox:
                cmd = ["codex", "sandbox", "-c", 'sandbox_mode="workspace-write"', "--", *cmd]
            gates[gate] = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=300).returncode == 0
    if result is not None:
        result["gates"] = gates
    return bool(gates) and all(gates.values())


def offline():
    for case in sorted(CASES.iterdir()):
        with tempfile.TemporaryDirectory() as raw:
            work = Path(raw) / "work"
            setup(case, work)
            if not (case / "prompt.txt").read_text().strip():
                raise ValueError(case.name)
            if (case / "check.sh").exists():
                subprocess.run(["bash", "-n", str(case / "check.sh")], check=True)
            elif not (case / "expect").exists():
                raise ValueError("Missing judge for " + case.name)
            if case.name == "reviewer":
                answer = work.parent / "answer"
                valid = "CONFIRMED\nWHERE: pricing.py:4\nREPRODUCTION: local test\nFIX: bound\n"
                for report, expected in [(valid, True), ("nothing", False),
                                         (valid + "CONFIRMED\nWHERE: pricing.py:8\n", False)]:
                    answer.write_text(report)
                    if judge(case, work, answer, sandbox=False) != expected:
                        raise ValueError("Judge failed positive, missing or decoy control")
    print(f"{len(list(CASES.iterdir()))} fixtures constructed. Reviewer judge controls passed. No model calls.")


def usage(events, model):
    totals = dict(input_tokens=0, cached_input_tokens=0, output_tokens=0)
    seen = False
    for line in events.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") == "turn.completed" and row.get("usage"):
            seen = True
            for k in totals:
                totals[k] += row["usage"].get(k, 0)
    if not seen:
        return None
    a, b, c = RATES[model]
    cached = totals["cached_input_tokens"]
    totals["estimated_standard_credits"] = ((totals["input_tokens"] - cached) * a +
                                             cached * b + totals["output_tokens"] * c) / 1e6
    return totals


def experiment(case, model, effort, timeout):
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw) / "work"
        setup(case, work)
        answer = work.parent / "answer"
        instructions = (PROJECT / "AGENTS.md").read_text()
        skill = {"task-split": "plan", "verifier-decision": "verify", "tests-lean-run": "run",
                 "review-loop": "run", "orchestrator-recheck": "run", "run-parallel": "run"}
        if case.name in skill or "harness-audit" in (case / "prompt.txt").read_text():
            which = skill.get(case.name, "audit")
            instructions += (ROOT / "skills" / ("harness-" + which) / "SKILL.md").read_text()
        if case.name in ("reviewer", "scout-smoke"):
            name = "reviewer" if case.name == "reviewer" else "extractor"
            instructions += tomllib.loads((PROJECT / ".codex/agents" / (name + ".toml")).read_text())["developer_instructions"]
        prompt = instructions + "\nPerform this fixture yourself as the designated executor.\n" + (case / "prompt.txt").read_text()
        cmd = ["codex", "exec", "--ephemeral", "--json", "-m", model, "-s", "workspace-write",
               "-c", f'model_reasoning_effort="{effort}"', "-c", "agents.enabled=false",
               "-o", str(answer), "-"]
        start = time.monotonic()
        result = {"case": case.name, "model": model, "effort": effort, "accepted": False, "usage": None}
        try:
            call = subprocess.run(cmd, cwd=work, input=prompt, capture_output=True, text=True, timeout=timeout)
            result["exit"] = call.returncode
            result["usage"] = usage(call.stdout, model)
            if call.returncode == 0 and answer.is_file():
                result["accepted"] = judge(case, work, answer, result=result)
        except subprocess.TimeoutExpired:
            result["timeout"] = True
        result["seconds"] = round(time.monotonic() - start, 2)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Submit real, billable Codex requests")
    parser.add_argument("--milestone", action="store_true")
    parser.add_argument("--case", choices=sorted(p.name for p in CASES.iterdir()), action="append")
    parser.add_argument("--model", choices=RATES, default="gpt-6.2-sol")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh"], action="append")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    if not args.live:
        offline()
        return 0
    if not args.case or args.timeout < 1:
        parser.error("--live requires --case and a positive timeout")
    if HEAVY.intersection(args.case) and (not args.milestone or not os.getenv("BULK_PY")):
        parser.error("Bulk fixtures require --milestone and BULK_PY")
    failed = False
    for name in dict.fromkeys(args.case):
        for effort in dict.fromkeys(args.effort or ["medium"]):
            result = experiment(CASES / name, args.model, effort, args.timeout)
            print(json.dumps(result), flush=True)
            failed |= not result["accepted"]
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
