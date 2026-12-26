"""Exercise the real CLI and installer without touching the user's profile."""
import argparse
import json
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


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--install-only", action="store_true")
args = parser.parse_args()
if not __debug__:
    raise SystemExit("Run selftest without -O")
with tempfile.TemporaryDirectory(prefix="harness test ") as folder:
    root = Path(folder)
    home = root / ".codex"
    home.mkdir()
    env = dict(os.environ, HOME=str(root), CODEX_HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
    env.update(GIT_AUTHOR_NAME="test", GIT_COMMITTER_NAME="test",
               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
    original = b'model = "previous" # keep\n[features]\nhooks = true\n'
    config = home / "config.toml"
    config.write_bytes(original)
    hooks = home / "hooks.json"
    existing = b'{"hooks":{"PreToolUse":[{"hooks":[{"type":"command","command":"true"}]}]}}'
    hooks.write_bytes(existing)
    rules = home / "AGENTS.md"
    rules.write_text("# Existing contract")
    config.write_bytes(b"[agents]\nenabled = false\n")
    run("./install.sh", "--no-rtk", "--no-checkpoint", fail=True)
    config.write_bytes(original)
    assert "Checkpoint launcher:" in run("./install.sh", "--dry-run")
    assert config.read_bytes() == original
    run("./install.sh", "--no-rtk", "--no-checkpoint")
    assert tomllib.loads(config.read_text())["model"] == "gpt-6.2-sol"
    registered = json.loads(hooks.read_bytes())["hooks"]
    assert len(registered) == 5 and len(registered["PreToolUse"]) == 2
    assert registered["PreToolUse"][0]["hooks"][0]["command"] == "true"
    import shlex
    command = registered["PreToolUse"][1]["hooks"][0]["command"]
    script = Path(shlex.split(command)[2])
    assert script.name.startswith("runtime-") and script.exists()
    payload = dict(hook_event_name="PreToolUse", session_id="test", tool_name="Bash",
                   tool_input={"command":"git reset --hard"})
    response = subprocess.check_output(["sh", "-c", command], env=env, text=True, input=json.dumps(payload))
    assert json.loads(response)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert json.loads(run("python3", "harness.py", "report"))["denied"] == 1
    assert rules.read_text().startswith("# Existing contract")
    backup, = (home / "gpt-harness/backups").iterdir()
    assert (backup / "0").read_bytes() == original
    assert "Already up to date" in run("./install.sh", "--no-rtk", "--no-checkpoint")
    prompt = run("codex", "debug", "prompt-input")
    for name in ("advisor: {", "extractor: {", "harness-plan", "harness-run"):
        assert name in prompt, name
    active = config.read_bytes()
    custom = active.replace(b'gpt-6.2-sol', b'gpt-6.3-astra').replace(b'medium', b'high')
    config.write_bytes(custom)
    run("./install.sh", "--no-rtk", "--no-checkpoint")
    assert config.read_bytes() == custom
    run("./install.sh", "--no-rtk", "--no-checkpoint", "--reset-model")
    assert config.read_bytes() == active
    config.write_bytes(active + b"# local edit\n")
    run("python3", "harness.py", "restore", backup.name, fail=True)
    config.write_bytes(active)
    run("python3", "harness.py", "restore", backup.name)
    assert config.read_bytes() == original and rules.read_text() == "# Existing contract"
    assert hooks.read_bytes() == existing and not script.exists()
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
    plan.write_text("---\nstatus: draft\n---\n- [ ] T01 outcome — verify: test -f PLAN.md\n")
    if args.install_only:
        raise SystemExit(0)
    run("python3", "agenttest.py")
    print("Agent fixture construction and judge self-check passed.")
    subprocess.run(["python3", "-m", "unittest", "discover", "-s", "tests"],
                   cwd=ROOT, env=env, check=True)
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
    plan.write_text(plan.read_text().replace("running", "draft"))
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
    run("./install.sh", "--no-rtk", "--no-checkpoint", fail=True)
    assert config.read_text().endswith("# concurrent change\n")
    assert rules.read_text() == "# Existing contract"
    import runpy
    fmt = runpy.run_path(str(project / "tasks/format2.py"))
    assert fmt["overlaps"](("src/sub/", None), ("src/", None))
    print("Concurrent edits and nested write sets protected.")
