"""Exercise the real CLI and installer without touching the user's profile."""
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent


def run(*args, fail=False):
    p = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
    if bool(p.returncode) != fail:
        raise RuntimeError(p.stdout + p.stderr)
    return p.stdout


with tempfile.TemporaryDirectory(prefix="harness test ") as folder:
    root = Path(folder)
    home = root / ".codex"
    home.mkdir()
    env = dict(os.environ, HOME=str(root), CODEX_HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
    original = b'model = "previous" # keep\n[features]\nhooks = true\n'
    config = home / "config.toml"
    config.write_bytes(original)
    rules = home / "AGENTS.md"
    rules.write_text("# Existing contract")
    config.write_bytes(b"[agents]\nenabled = false\n")
    run("./install.sh", fail=True)
    config.write_bytes(original)
    run("./install.sh", "--dry-run")
    assert config.read_bytes() == original
    run("./install.sh")
    assert tomllib.loads(config.read_text())["model"] == "gpt-6.2-sol"
    assert rules.read_text().startswith("# Existing contract")
    backup, = (home / "gpt-harness/backups").iterdir()
    assert (backup / "0").read_bytes() == original
    assert "Already up to date" in run("./install.sh")
    prompt = run("codex", "debug", "prompt-input")
    for name in ("advisor: {", "extractor: {", "harness-plan", "harness-run"):
        assert name in prompt, name
    active = config.read_bytes()
    config.write_bytes(active + b"# local edit\n")
    run("python3", "harness.py", "restore", backup.name, fail=True)
    config.write_bytes(active)
    run("python3", "harness.py", "restore", backup.name)
    assert config.read_bytes() == original and rules.read_text() == "# Existing contract"
    assert not (home / "agents/advisor.toml").exists()
    assert not (root / ".agents/skills/harness-run/SKILL.md").exists()
    project = root / "example"
    project.mkdir()
    run("python3", "harness.py", "init", project)
    assert not list(project.rglob("task.txt"))
    assert not run("python3", "harness.py", "init", project)
    run("python3", str(project / "tasks/check.py"))
    run("python3", "examples/project/tasks/check.py")
    print(run("python3", "check-example.py"))
    print("Install, idempotence, conflict detection, restore and task checks passed.")
    run("git", "init", "-q", str(project))
    plan = project / "PLAN.md"
    plan.write_text("---\nstatus: draft\n---\n- [ ] T01 outcome — verify: check\n")
    fake = root / "codex"
    fake.write_text("""#!/usr/bin/env python3
from pathlib import Path
p = Path('PLAN.md')
p.write_text(p.read_text().replace('draft', 'done'))
""")
    fake.chmod(0o700)
    env["PATH"] = str(root) + os.pathsep + env["PATH"]
    def launch():
        return subprocess.run(["python3", str(ROOT / "night.py"), ".", "--max-runs", "1"],
                              env=env, cwd=project, capture_output=True, text=True)
    assert "unfinished tasks" in launch().stderr
    plan.write_text(plan.read_text().replace("done", "draft"))
    fake.write_text(fake.read_text().replace("replace('draft', 'done')",
                                              "replace('draft', 'done').replace('[ ]', '[x]')"))
    assert launch().returncode == 0
    assert launch().returncode != 0
    print("Night runner rejects false completion and closed plans.")

    fake.write_text("""#!/bin/sh
if [ "$1" = "features" ]; then
    echo '# concurrent change' >> "$CODEX_HOME/config.toml"
    exit 1
fi
""")
    run("./install.sh", fail=True)
    assert config.read_text().endswith("# concurrent change\n")
    assert rules.read_text() == "# Existing contract"
    import runpy
    fmt = runpy.run_path(str(project / "tasks/format2.py"))
    assert fmt["overlaps"](("src/sub/", None), ("src/", None))
    print("Concurrent edits and nested write sets protected.")
