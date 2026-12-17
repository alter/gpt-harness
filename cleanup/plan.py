# plan.py
from __future__ import annotations

import dataclasses
import os
import pathlib
import re
import shutil
import subprocess

from report import disk_size, git_list, worktrees

ENTRY = re.compile(r"^-\s+(?P<path>.+?)\s+(?:—|--)\s+(?P<fate>delete|keep|evidence)\b")
NAMED = r"\.gpt-harness/scratch/{slug}/[A-Za-z0-9_./@+-]+"


@dataclasses.dataclass
class Result:
    deleted: list[tuple[str, int]] = dataclasses.field(default_factory=list)
    kept: list[str] = dataclasses.field(default_factory=list)
    refused: list[tuple[str, str]] = dataclasses.field(default_factory=list)
    absent: list[str] = dataclasses.field(default_factory=list)


def section(text: str, heading: str) -> str:
    match = re.search(rf"(?ms)^{re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", text)
    return match.group(1) if match else ""


def slug(plan_path: pathlib.Path) -> str:
    return plan_path.parent.name if plan_path.name == "PLAN.md" else plan_path.stem


def entries(text: str) -> list[tuple[str, str]]:
    found = []
    for line in section(text, "## Leftovers").splitlines():
        match = ENTRY.match(line.strip())
        if match:
            found.append((match.group("path").strip().strip("`"), match.group("fate")))
    return found


def named_in_criteria(text: str, plan_slug: str) -> set[str]:
    pattern = NAMED.format(slug=re.escape(plan_slug))
    return {os.path.normpath(hit.rstrip("./")) for hit in re.findall(pattern, section(text, "## Acceptance criteria"))}


def located(root: pathlib.Path, entry: str) -> pathlib.Path:
    raw = os.path.expanduser(entry)
    return pathlib.Path(os.path.normpath(raw if os.path.isabs(raw) else os.path.join(root, raw)))


def refusal(root: pathlib.Path, path: pathlib.Path) -> str | None:
    if path == root:
        return "the repository root"
    if root not in path.parents:
        return "outside the repository"
    rel = path.relative_to(root)
    if rel.parts[0] == ".git":
        return "the git directory"
    if any(parent.is_symlink() for parent in path.parents if root in parent.parents):
        return "reached through a symlink"
    tracked = git_list(root, "ls-files", "-z", "--", rel.as_posix())
    if tracked is None:
        return "git could not say whether it is tracked"
    if tracked:
        return "tracked by git"
    return None


def discard(root: pathlib.Path, path: pathlib.Path, result: Result, dry_run: bool) -> None:
    shown = path.relative_to(root).as_posix() if root in path.parents else str(path)
    reason = refusal(root, path)
    if reason:
        result.refused.append((shown, reason))
        return
    size = disk_size(path)
    if not dry_run:
        try:
            if path.is_symlink() or not path.is_dir():
                path.unlink()
            else:
                shutil.rmtree(path)
        except OSError as error:
            result.refused.append((shown, f"could not be removed: {error.strerror or error}"))
            return
    result.deleted.append((shown, size))


def remove_worktree(root: pathlib.Path, path: pathlib.Path, result: Result, dry_run: bool) -> None:
    head = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    merged = head.returncode == 0 and subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", head.stdout.strip(), "HEAD"], capture_output=True,
    ).returncode == 0
    if not merged:
        result.refused.append((str(path), "a worktree whose commits are not merged"))
        return
    dirty = subprocess.run(["git", "-C", str(path), "status", "--porcelain"], capture_output=True, text=True)
    if dirty.returncode != 0 or dirty.stdout.strip():
        result.refused.append((str(path), "a worktree with uncommitted or untracked files"))
        return
    size = disk_size(path)
    if not dry_run:
        done = subprocess.run(["git", "-C", str(root), "worktree", "remove", str(path)], capture_output=True, text=True)
        if done.returncode != 0:
            result.refused.append((str(path), f"git worktree remove: {done.stderr.strip()}"))
            return
    result.deleted.append((str(path), size))


def sweep(root: pathlib.Path, directory: pathlib.Path, keep: set[str], result: Result, dry_run: bool) -> None:
    for child in sorted(directory.iterdir()):
        rel = child.relative_to(root).as_posix()
        if rel in keep:
            result.kept.append(rel)
        elif child.is_dir() and not child.is_symlink() and any(name.startswith(rel + "/") for name in keep):
            sweep(root, child, keep, result, dry_run)
        else:
            discard(root, child, result, dry_run)
    if not dry_run and not any(directory.iterdir()):
        directory.rmdir()


def close(root: pathlib.Path, plan_path: pathlib.Path, dry_run: bool = False) -> Result:
    root = pathlib.Path(os.path.realpath(root))
    text = plan_path.read_text(encoding="utf-8", errors="ignore")
    declared = entries(text)
    result = Result()
    keep = named_in_criteria(text, slug(plan_path))
    for entry, fate in declared:
        if fate != "delete":
            path = located(root, entry)
            if root in path.parents:
                keep.add(path.relative_to(root).as_posix())
    scratch = root / ".gpt-harness" / "scratch" / slug(plan_path)
    if scratch.is_symlink() or any(parent.is_symlink() for parent in scratch.parents if root in parent.parents):
        result.refused.append((scratch.relative_to(root).as_posix(), "reached through a symlink"))
    elif scratch.is_dir():
        sweep(root, scratch, keep, result, dry_run)
    trees = set(worktrees(root))
    for entry, fate in declared:
        path = located(root, entry)
        shown = path.relative_to(root).as_posix() if root in path.parents else str(path)
        if not os.path.lexists(path):
            if fate == "delete" or shown not in result.kept:
                result.absent.append(shown)
        elif fate != "delete":
            if shown not in result.kept:
                result.kept.append(shown)
        elif path in trees:
            remove_worktree(root, path, result, dry_run)
        else:
            discard(root, path, result, dry_run)
    return result
