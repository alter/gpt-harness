# report.py
from __future__ import annotations

import os
import pathlib
import subprocess
import zlib

SERVICE = (".gpt-harness/scratch", ".gpt-harness/worktrees")
WINDOW = 4 * 1024 * 1024
WINDOWS = 3
TOP = 10


def git_list(root: pathlib.Path, *args: str) -> list[str] | None:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if done.returncode != 0:
        return None
    return [item for item in done.stdout.split("\0") if item]


def files_under(path: pathlib.Path, skip: frozenset[str] = frozenset()):
    if path.is_symlink() or not path.is_dir():
        if os.path.lexists(path):
            yield path
        return
    for folder, names, files in os.walk(path):
        names[:] = [name for name in names if os.path.join(folder, name) not in skip]
        for name in files:
            yield pathlib.Path(folder, name)


def disk_size(path: pathlib.Path, skip: frozenset[str] = frozenset()) -> int:
    total = 0
    for item in files_under(path, skip):
        try:
            total += os.lstat(item).st_size
        except OSError:
            continue
    return total


def worktrees(root: pathlib.Path) -> list[pathlib.Path]:
    done = subprocess.run(["git", "-C", str(root), "worktree", "list", "--porcelain"], capture_output=True, text=True)
    if done.returncode != 0:
        return []
    paths = [pathlib.Path(line.partition(" ")[2]) for line in done.stdout.splitlines() if line.startswith("worktree ")]
    return paths[1:]


def unclaimed(root: pathlib.Path) -> list[tuple[str, str]]:
    found = []
    for kind, flags in (("untracked", ()), ("ignored", ("--ignored",))):
        listed = git_list(root, "ls-files", "-z", "--others", "--exclude-standard", "--directory", "--no-empty-directory", *flags)
        for item in listed or []:
            rel = item.rstrip("/")
            if rel and not any(rel == service or rel.startswith(service + "/") for service in SERVICE):
                found.append((rel, kind))
    return found


def sample_ratio(path: pathlib.Path, size: int) -> float:
    if size <= WINDOW * WINDOWS:
        offsets, length = [0], size
    else:
        offsets, length = [0, (size - WINDOW) // 2, size - WINDOW], WINDOW
    raw = packed = 0
    with open(path, "rb") as source:
        for offset in offsets:
            source.seek(offset)
            chunk = source.read(length)
            raw += len(chunk)
            packed += len(zlib.compress(chunk, 1))
    return packed / raw if raw else 1.0


def collect(root: pathlib.Path, min_bytes: int) -> dict:
    root = pathlib.Path(os.path.realpath(root))
    skip = frozenset(str(root / service) for service in SERVICE)
    outside, compressible = [], []
    for rel, kind in unclaimed(root):
        size = 0
        for item in files_under(root / rel, skip):
            try:
                info = os.lstat(item)
            except OSError:
                continue
            size += info.st_size
            if info.st_size >= min_bytes and not item.is_symlink():
                try:
                    ratio = sample_ratio(item, info.st_size)
                except OSError:
                    continue
                if ratio < 0.5:
                    compressible.append((item.relative_to(root).as_posix(), info.st_size, ratio))
        if size:
            outside.append((rel, size, kind))
    outside.sort(key=lambda entry: (-entry[1], entry[0]))
    compressible.sort(key=lambda entry: (-entry[1], entry[0]))
    return {
        "scratch": disk_size(root / SERVICE[0]),
        "worktrees": [(str(path), disk_size(path)) for path in worktrees(root)],
        "outside": outside[:TOP],
        "outside_total": sum(size for _, size, _ in outside),
        "compressible": compressible,
    }
