"""Best-effort RTK setup, separate from reversible Codex profile changes."""
import hashlib
from http.client import HTTPException
import io
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

# GitHub release asset SHA-256 digests for the static OSS binaries.
VERSION = "1.4.0"
LINUX = {
    "x86_64": "73a40ba6c7a1c4d2dc92f59976dfb043203e52d714d20efc906297a254a7a838",
    "aarch64": "0e36be83aaffe3e7d035547b5c7bd496c27c9b1d0956353ed47fcae39f9f3f08",
}
LIMIT = 64 * 1024 * 1024


def check(binary):
    env = dict(os.environ, RTK_TELEMETRY_DISABLED="1")

    def probe(*args):
        return subprocess.run([str(binary), *args], check=True, env=env, timeout=10,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout

    version = probe("--version").strip()
    if not re.fullmatch(r"rtk \d+\.\d+\.\d+[\w.+-]*", version, re.I):
        raise ValueError(f"Unrecognized rtk executable at {binary}, left untouched")
    if "--filter" not in probe("pipe", "--help"):
        raise ValueError(f"{version} does not support pipe filters")
    return version


def linux_arch():
    arch = platform.machine().lower()
    arch = {"arm64": "aarch64", "amd64": "x86_64"}.get(arch, arch)
    if arch not in LINUX:
        raise ValueError(f"No pinned RTK build for {arch}")
    return arch


def linux_install(target, arch):
    url = (f"https://github.com/rtk-ai/rtk/releases/download/v{VERSION}/"
           f"rtk-oss-{arch}-unknown-linux-musl.tar.gz")
    with urlopen(url, timeout=60) as response:
        archive = response.read(LIMIT + 1)
    if hashlib.sha256(archive).hexdigest() != LINUX[arch]:
        raise ValueError("RTK SHA-256 mismatch")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        candidate = Path(folder) / "rtk"
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as package:
            member = package.getmember("rtk")
            if not member.isfile() or not 0 < member.size <= LIMIT:
                raise ValueError("Invalid RTK archive member")
            with package.extractfile(member) as source, candidate.open("xb") as output:
                shutil.copyfileobj(source, output)
        candidate.chmod(0o755)
        version = check(candidate)
        os.link(candidate, target)  # Atomic publication without replacing a concurrent install.
    return version


def setup(dry=False):
    system = platform.system()
    local = Path.home() / ".local/bin/rtk"
    binary = shutil.which("rtk")
    if not binary and system == "Linux" and os.path.lexists(local):
        binary = str(local)
    if binary:
        if dry:
            print(f"RTK: would check {binary}")
            return
        version = check(binary)
    elif system == "Linux":
        arch = linux_arch()
        if dry:
            print(f"RTK: would install verified OSS {VERSION} for {arch} in {local}")
            return
        version = linux_install(local, arch)
        binary = str(local)
    else:
        env = os.environ.copy()
        if system == "Darwin":
            command = ["brew", "install", "rtk"]
            env["HOMEBREW_NO_INSTALL_UPGRADE"] = "1"
        elif system == "Windows":
            command = ["winget", "install", "--id", "rtk-ai.rtk", "--exact", "--source", "winget",
                       "--no-upgrade", "--disable-interactivity"]
        else:
            raise ValueError(f"Unsupported platform {system}")
        if dry:
            print("RTK: would run", *command)
            return
        subprocess.run(command, check=True, timeout=300, stdin=subprocess.DEVNULL, env=env)
        binary = shutil.which("rtk")
        if not binary:
            raise ValueError("rtk is not on PATH after installation. Reopen the terminal and check PATH")
        version = check(binary)
    print(f"RTK: {version} with pipe filters at {binary}")
    if system == "Linux" and not shutil.which("rtk"):
        print(f"RTK: add {local.parent} to PATH for direct shell use.")


def install(dry=False):
    try:
        setup(dry)
    except (OSError, HTTPException, ValueError, KeyError, EOFError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(f"Warning: RTK setup skipped ({exc}). Harness can use plain excerpts.", file=sys.stderr)
