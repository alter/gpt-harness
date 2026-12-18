"""Optional interactive Codex wrapper, isolated from the harness runtime."""
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

REPO = "https://github.com/alter/codex-checkpoint.git"
BASE = Path(".local/share/gpt-harness/checkpoint")
LAUNCHER = f'"$HOME/{BASE}/current/bin/codex-checkpoint"'
PROFILE_BLOCK = """# gpt-harness checkpoint begin
if [ -x {launcher} ] &&
   ! alias codex >/dev/null 2>&1 && ! typeset -f codex >/dev/null 2>&1; then
    {command}
fi
# gpt-harness checkpoint end
"""
LEGACY_BLOCK = PROFILE_BLOCK.format(launcher=LAUNCHER, command=f"alias codex='{LAUNCHER}'").encode()
BLOCK = PROFILE_BLOCK.format(
    launcher=LAUNCHER, command=f'function codex {{ {LAUNCHER} "$@"; }}'
).encode()


def terminate(signum, frame):
    raise SystemExit(128 + signum)


def profile(shell):
    if shell == "bash":
        return Path.home() / ".bashrc"
    if shell == "zsh":
        return Path(os.environ.get("ZDOTDIR") or Path.home()).absolute() / ".zshrc"
    return None


def current_revision(current):
    if current.is_symlink():
        rev = os.readlink(current)
        if not re.fullmatch("[0-9a-f]{40}", rev):
            raise ValueError(f"Unmanaged link: {current}")
        return rev
    if current.exists():
        raise ValueError(f"Unmanaged path: {current}")
    return None


def prepare(shell, dry):
    rc = profile(shell)
    edit = None
    if rc:
        if rc.is_symlink():
            raise ValueError(f"Linked profile, install without shell selection: {rc}")
        old = rc.read_bytes() if rc.exists() else None
        text = old or b""
        if shell == "zsh" and LEGACY_BLOCK in text:
            edit = (rc, old, text.replace(LEGACY_BLOCK, BLOCK))
            print("Replace managed codex alias with a function in", rc)
        elif BLOCK not in text:
            if b"# gpt-harness checkpoint" in text:
                raise ValueError(f"Modified checkpoint block in {rc}")
            edit = (rc, old, text + (b"\n" if text and not text.endswith(b"\n") else b"") + BLOCK)
            print("Append guarded codex launcher to", rc)

    base = Path.home() / BASE
    current = base / "current"
    original = current_revision(current)
    print("Checkpoint launcher:", current / "bin/codex-checkpoint")
    if dry:
        print("Would check the latest codex-checkpoint commit from", REPO)
        return current, original, None, edit

    head = subprocess.check_output(["git", "ls-remote", "--exit-code", REPO, "HEAD"], text=True)
    match = re.fullmatch(r"([0-9a-f]{40})\tHEAD", head.strip())
    if not match:
        raise ValueError(f"Invalid HEAD from {REPO}")
    rev = match[1]
    env = base / rev
    ready = env / ".installed"
    if env.is_symlink() or (env.exists() and not ready.is_file()):
        raise ValueError(f"Unmanaged or incomplete environment: {env}")
    if not env.exists():
        print("Install", REPO, rev, "in", env, flush=True)
        env.mkdir(parents=True, mode=0o700)
        previous = signal.signal(signal.SIGTERM, terminate)
        try:
            subprocess.run([sys.executable, "-m", "venv", env], check=True)
            subprocess.run([env / "bin/python", "-m", "pip", "install",
                            f"git+{REPO}@{rev}"], check=True)
            subprocess.run([env / "bin/codex-checkpoint", "--version"], check=True,
                           stdout=subprocess.DEVNULL)
            ready.touch()
        except BaseException:
            shutil.rmtree(env)
            raise
        finally:
            signal.signal(signal.SIGTERM, previous)
    else:
        subprocess.run([env / "bin/codex-checkpoint", "--version"], check=True,
                       stdout=subprocess.DEVNULL)
    return current, original, rev, edit


def activate(current, original, rev, edit, read, write):
    if current_revision(current) != original:
        raise ValueError(f"Concurrent modification: {current}")
    if edit:
        rc, old, new = edit
        if read(rc) != old:
            raise ValueError(f"Concurrent modification: {rc}")
        if old is not None:
            with tempfile.NamedTemporaryFile(dir=rc.parent, prefix=rc.name + ".gpt-harness-",
                                             delete=False) as backup:
                backup.write(old)
                print("Profile backup:", backup.name)
        write(rc, new, rc.stat().st_mode & 0o777 if old is not None else 0o600)
    if original != rev:
        with tempfile.TemporaryDirectory(dir=current.parent) as tmp:
            link = Path(tmp) / "current"
            link.symlink_to(rev)
            if current_revision(current) != original:
                raise ValueError(f"Concurrent modification: {current}")
            link.replace(current)
        print("Activated codex-checkpoint", rev)
    else:
        print("codex-checkpoint is up to date at", rev)
    if edit:
        print("Open a new shell and check 'type codex'. Existing aliases and functions take precedence.")
