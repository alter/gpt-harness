"""Observe completion semantics of both checkouts without running a model."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

GPT = Path(__file__).resolve().parents[2]
CC = Path(sys.argv[1]).resolve(strict=True)


def invoke(*args):
    return subprocess.run(args, cwd=work, env=env, capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    work = home / "repo"
    work.mkdir()
    env = dict(os.environ, HOME=tmp, CODEX_HOME=str(home / ".codex"), PYTHONDONTWRITEBYTECODE="1",
               PATH=tmp + os.pathsep + os.environ["PATH"])
    invoke("git", "init", "-q").check_returncode()
    plan = work / "PLAN.md"
    template = "---\nstatus: draft\n---\n- [ ] T01 deliver output — verify: test -f output\n"
    plan.write_text(template)
    invoke("git", "add", "PLAN.md").check_returncode()
    invoke("git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
           "commit", "-qm", "base").check_returncode()
    for action in ("record", "status"):
        cmd = ["bash", CC / "pertask.sh", action, "--plan", "PLAN.md"]
        result = invoke(*(cmd + (["--", "false"] if action == "record" else [])))
        print("cc-pertask", action, result.returncode, result.stdout.strip(), result.stderr.strip())
    fake = home / "codex"
    fake.write_text("""#!/usr/bin/env python3
from pathlib import Path
import os
p = Path('PLAN.md')
s = p.read_text().replace('draft', 'done').replace('[ ]', '[x]')
if os.environ['CASE'] == 'replace':
    s = s.replace('test -f output', 'true')
if os.environ['CASE'] == 'malformed':
    s += '- [ ] No identifier or verification command\\n'
p.write_text(s)
""")
    fake.chmod(0o700)
    for case in ("missing", "replace", "malformed"):
        env["CASE"] = case
        plan.write_text(template)
        result = invoke(sys.executable, GPT / "night.py", plan, "--max-runs", "1")
        print("night", case, result.returncode, "output exists", (work / "output").exists(),
              result.stderr.strip())
    tree = work / "tasks"
    shutil.copytree(GPT / "examples/project/tasks", tree)
    gate = tree / "10-import/02-replay"
    labels = gate / "labels.txt"
    labels.write_text(labels.read_text().replace("status:todo", "status:done")
                      .replace("verify:pending", "verify:passed"))
    (gate / "VERIFY.md").write_text("Verifier: test\n## How to reproduce\n## What was not checked\n")
    for checker in (tree / "check.py", CC / "project-template/tasks/check.py"):
        result = invoke(sys.executable, checker, tree)
        print("validator", checker.parent.parent.name, result.returncode, result.stdout.strip())
