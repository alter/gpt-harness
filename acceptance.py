"""Read-only plan parsing and owner-supplied acceptance checks."""
import hashlib
import os
import tempfile
from pathlib import Path
import re
import shlex
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "examples/project"
LINE = re.compile(r"- \[([ x!])\] (T\d+[a-z]?) (.+?) — verify: (\S.*)")
BOX = re.compile(r"^\s*(?:[-+*]|\d+[.)])\s*\[.?.?\]")


def read_plan(path):
    text = path.read_text()
    front = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    status = re.findall(r"^status:[ \t]*(\w+)[ \t]*$", front[1] if front else "", re.M)
    if len(status) != 1:
        raise ValueError("Expected one plan status")
    tasks, conditions, frozen = {}, {}, []
    section = ""
    for line in text[front.end():].splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        if section in ("Acceptance criteria", "Goal", "Out of scope", "Decisions"):
            frozen.append(re.sub(r"^- \[[ x!]\] ", "- [ ] ", line))
            continue
        if not BOX.match(line):
            continue
        match = LINE.fullmatch(line)
        if not match or match[2] in tasks:
            raise ValueError(f"Malformed or duplicate task: {line[:60]}")
        mark, name, title, check = match.groups()
        tasks[name] = mark
        conditions[name] = [title, check]
    if not tasks:
        raise ValueError("No numbered tasks")
    return status[0], tasks, {"criteria": frozen, "tasks": conditions}


def check_criteria(plan):
    for line in plan.read_text().splitlines():
        if BOX.match(line) and not line.startswith("- [x] "):
            raise ValueError("Pending acceptance criteria")


def approved(conditions, source):
    checks = tomllib.loads(source.read_text())["checks"] if source else {}
    results = {}
    for name, (_, text) in conditions["tasks"].items():
        args = shlex.split(text)
        if len(args) == 3 and args[:2] in (["test", "-f"], ["test", "-d"], ["test", "-s"]):
            path = Path(args[2])
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError("Expected a relative artifact path inside the repository")
            results[name] = args
        elif text in checks:
            command = checks[text]
            if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
                raise ValueError(f"Check {text} must be an argv array")
            results[name] = command
        else:
            raise ValueError(f"{name} requires test -f/-d/-s or a named check in --checks")
    return results


def frozen_files(plan):
    paths = [plan.parent / "task.txt", Path("docs/PROJECT.md"), Path("tasks/GOAL.md"),
             Path("tasks/DECISIONS.md"), Path("tasks/PROTOCOL.md")]
    files = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in paths}
    if Path("tasks").is_dir():
        for p in sorted(Path("tasks").rglob("labels.txt")):
            fields = dict(tuple(map(str.strip, line.split(":", 1))) for line in p.read_text().splitlines() if ":" in line)
            protected = fields.get("gate") == "yes" or "HUMAN" in re.split(r"[,\s]+", fields.get("role", ""))
            files[str(p)] = {k: v for k, v in fields.items() if protected or k != "status"}
            spec = p.with_name("task.txt")
            files[str(spec)] = hashlib.sha256(spec.read_bytes()).hexdigest()
    return files


def verify(checks, run):
    for name, argv in checks.items():
        if len(argv) == 3 and argv[0] == "test" and argv[1] in ("-f", "-d", "-s"):
            path = Path(argv[2]).resolve()
            path.relative_to(Path.cwd())
            ok = path.is_dir() if argv[1] == "-d" else path.is_file()
            if not ok or (argv[1] == "-s" and not path.stat().st_size):
                raise ValueError(f"{name}: missing outcome {argv[2]}")
        elif run(argv):
            raise ValueError(f"{name}: acceptance command failed")
        print(f"{name} accepted", flush=True)


def validators(plan, base, run):
    commands = []
    if Path("tasks").is_dir():
        commands.append([TOOLS / "tasks/check.py", "tasks"])
    if Path("docs/PROJECT.md").exists():
        commands.append([TOOLS / "scripts/project_check.py"])
    if base:
        commands.extend([[ROOT / "integrity.py", "--base", base], [TOOLS / "tasks/tech_check.py", base]])
        spec = plan.parent / "task.txt"
        if spec.exists() and "\nWRITE-SET\n" in spec.read_text():
            commands.append([TOOLS / "tasks/scope_check.py", plan.parent, base])
    for args in commands:
        if run([sys.executable, "-I", *args] if args[0].name != "check.py" and args[0].name != "scope_check.py"
               else [sys.executable, "-E", "-s", "-B", *args]):
            raise ValueError(f"{args[0].name} failed")


def selected_task(plan, *, closing=False):
    if not plan.parts or plan.parts[0] != "tasks":
        return
    directory = plan.parent
    def labels(folder):
        return dict(tuple(map(str.strip, line.split(":", 1))) for line in
                    (folder / "labels.txt").read_text().splitlines() if ":" in line)
    current = labels(directory)
    if "HUMAN" in re.split(r"[,\s]+", current["role"]) or current.get("gate") == "yes":
        raise ValueError("Gate and HUMAN tasks require separate owner acceptance")
    if closing and current["status"] != "done":
        raise ValueError("Selected task is not done")
    if not closing and current["status"] in ("blocked", "done"):
        raise ValueError("Selected task is blocked or already done")
    for name in filter(None, map(str.strip, current.get("depends", "").split(","))):
        dep = (Path("tasks") / name).resolve()
        dep.relative_to(Path("tasks").resolve())
        if labels(dep)["status"] != "done":
            raise ValueError(f"Dependency is not done: {name}")


def reopen(plan, tasks, problem):
    """Only reopen new marks in a well-formed, unchanged plan."""
    if plan.is_symlink() or plan.resolve() != Path.cwd() / plan:
        return
    text = plan.read_text()
    front, separator, body = text.partition("\n---\n")
    if not separator:
        return
    front = re.sub(r"^status:[ \t]*done[ \t]*$", "status: running", front, flags=re.M)
    for name, mark in tasks.items():
        if mark == " ":
            body = body.replace(f"- [x] {name} ", f"- [ ] {name} ")
    if plan.read_text() == text:
        replace(plan, front + separator + body)
        label = plan.parent / "labels.txt"
        if plan.parts[0] == "tasks" and label.is_file() and not label.is_symlink():
            replace(label, re.sub(r"(?m)^status:[ \t]*done[ \t]*$", "status:in_progress", label.read_text()))
    print(f"Acceptance failed. Reopened pending work: {problem}", file=sys.stderr)

def replace(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        out.write(data)
    draft = Path(out.name)
    try:
        draft.chmod(path.stat().st_mode & 0o777)
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)
