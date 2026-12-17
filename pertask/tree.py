# tree.py
from __future__ import annotations

import hashlib
import os
import pathlib
import subprocess

SERVICE_NAMES = frozenset(("labels.txt", "NOTES.md", "VERIFY.md", "BLOCKED.md", "TEST-AUDIT.md", "ATTACK.md"))
REPORT_PREFIX = "FULLRUN-"
SCRATCH = (".gpt-harness/scratch/", ".gpt-harness/worktrees/")


def git(root: pathlib.Path, *args: str, feed: bytes | None = None) -> bytes | None:
    done = subprocess.run(["git", "-C", str(root), *args], input=feed, capture_output=True)
    return done.stdout if done.returncode == 0 else None


def relative(root: pathlib.Path, path: str) -> str:
    base = os.path.realpath(root)
    return os.path.relpath(os.path.realpath(os.path.join(base, path)), base).replace(os.sep, "/")


def is_service(path: str, plan: str, ignored: tuple[str, ...]) -> bool:
    if path == plan or path.startswith(SCRATCH):
        return True
    folder, _, name = path.rpartition("/")
    if folder == plan.rpartition("/")[0] and (name in SERVICE_NAMES or name.startswith(REPORT_PREFIX)):
        return True
    return any(path == item or path.startswith(item.rstrip("/") + "/") for item in ignored)


def committed(root: pathlib.Path) -> dict[str, str]:
    listing = git(root, "ls-tree", "-r", "-z", "HEAD") or b""
    blobs: dict[str, str] = {}
    for entry in listing.split(b"\0"):
        meta, _, path = entry.partition(b"\t")
        if path:
            blobs[os.fsdecode(path)] = meta.split()[-1].decode()
    return blobs


def changed(root: pathlib.Path) -> tuple[list[str], list[str]]:
    listing = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=no") or b""
    tokens = [token for token in listing.split(b"\0") if token]
    present: list[str] = []
    dropped: list[str] = []
    at = 0
    while at < len(tokens):
        code, path = tokens[at][:2], os.fsdecode(tokens[at][3:])
        at += 1
        if b"R" in code or b"C" in code:
            if b"R" in code and at < len(tokens):
                dropped.append(os.fsdecode(tokens[at]))
            at += 1
        present.append(path)
    others = git(root, "ls-files", "-z", "--others", "--exclude-standard")
    if others is None:
        raise RuntimeError("Cannot enumerate untracked files")
    for item in others.split(b"\0"):
        path = os.fsdecode(item)
        if path.endswith((".py", ".pyi", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".sql", ".lock", ".sh", ".json", ".txt", "AGENTS.md")) and not path.startswith(SCRATCH):
            present.append(path)
    return present, dropped


def content_ids(root: pathlib.Path, paths: list[str]) -> dict[str, str]:
    files = [path for path in paths if (pathlib.Path(root) / path).is_file()]
    ids = dict.fromkeys(paths, "gone")
    for path in paths:
        if path not in files and (pathlib.Path(root) / path).exists():
            ids[path] = "special"
    if files:
        hashed = git(root, "hash-object", "--stdin-paths", feed="\n".join(files).encode() + b"\n") or b""
        for path, blob in zip(files, hashed.decode().split()):
            ids[path] = blob
    return ids


def fingerprint(root: pathlib.Path, plan: str, ignored: tuple[str, ...] = ()) -> str | None:
    if git(root, "rev-parse", "--is-inside-work-tree") is None:
        return None
    blobs = committed(root)
    present, dropped = changed(root)
    for path in dropped:
        blobs.pop(path, None)
    for path, blob in content_ids(root, present).items():
        if blob == "gone":
            blobs.pop(path, None)
        else:
            blobs[path] = blob
    digest = hashlib.sha256()
    for path in sorted(blobs):
        if not is_service(path, plan, ignored):
            digest.update(f"{blobs[path]} {path}\n".encode())
    return digest.hexdigest()
