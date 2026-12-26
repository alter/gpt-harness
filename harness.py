"""Portable installer and project bootstrap for Codex CLI."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sqlite3
from contextlib import closing
from itertools import groupby
import subprocess
import sys
import tempfile
import tomllib

from runtime import EVENTS

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "examples/project"
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().absolute()
SKILLS = Path.home() / ".agents/skills"
BACKUPS = HOME / "gpt-harness/backups"
START = "<!-- gpt-harness begin -->"
END = "<!-- gpt-harness end -->"


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def read(path):
    if path.is_symlink():
        raise ValueError(f"Refusing symlink: {path}")
    return path.read_bytes() if path.exists() else None


def write(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if data is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        tmp.write(data)
    try:
        name.chmod(mode)
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


def statusline_config(text, expected):
    # Leave explicit selections, disabled extensions and name collisions alone.
    if ("status_line_provider" in expected.get("tui", {})
            or "local-limits" in expected.get("mcp_servers", {})
            or expected.get("features", {}).get("tui_extensions_statusline") is False):
        return text
    selection = 'status_line_provider = { server = "local-limits", tool = "statusline" }'
    if "tui" in expected:
        header = re.search(r"""(?m)^[ \t]*\[[ \t]*(?:tui|"tui"|'tui')[ \t]*\][ \t]*(?:#[^\r\n]*)?(?=\r?$)""", text)
        if not header:
            return text
        text = text[:header.end()] + "\n" + selection + text[header.end():]
    else:
        text += "\n[tui]\n" + selection + "\n"
    expected.setdefault("tui", {})["status_line_provider"] = {"server": "local-limits", "tool": "statusline"}
    args = ["-I", str(HOME / "gpt-harness/statusline.py")]
    servers = expected.setdefault("mcp_servers", {})
    command = json.dumps(sys.executable, ensure_ascii=False)
    arguments = json.dumps(args, ensure_ascii=False)
    # TOML inline tables cannot be extended with a separate section.
    inline = re.search(r"""(?m)^[ \t]*(?:mcp_servers|"mcp_servers"|'mcp_servers')[ \t]*=[ \t]*\{""", text)
    if inline and "mcp_servers" in tomllib.loads(text[:inline.end()] + "}"):
        entry = f"local-limits = {{ command = {command}, args = {arguments} }}"
        text = text[:inline.end()] + entry + (", " if servers else "") + text[inline.end():]
    else:
        text += f"\n[mcp_servers.local-limits]\ncommand = {command}\nargs = {arguments}\n"
    servers["local-limits"] = {"command": sys.executable, "args": args}
    return text


def config(data, preserve_model=False):
    text = (data or b"").decode()
    expected = tomllib.loads(text)
    for key, value in (("model", "gpt-6.2-sol"), ("model_reasoning_effort", "medium")):
        if preserve_model and key in expected:
            continue
        if key in expected:
            text, count = re.subn(rf'(?m)^(\s*{key}[ \t]*=[ \t]*)("[^"\n]*"|\x27[^\x27\n]*\x27)',
                                  lambda m: m[1] + json.dumps(value), text, count=1)
            if not count:
                raise ValueError(f"Unsupported setting syntax for {key}")
        else:
            text = f'{key} = "{value}"\n' + text
        expected[key] = value
    if expected.get("agents", {}).get("enabled") is False:
        raise ValueError("agents.enabled is false. Resolve this setting before installing roles.")
    if "agents" not in expected:
        text = text.rstrip() + "\n\n[agents]\nenabled = true\nmax_concurrent_threads_per_session = 2\n"
        expected["agents"] = {"enabled": True, "max_concurrent_threads_per_session": 2}
    text = statusline_config(text, expected)
    if tomllib.loads(text) != expected:
        raise ValueError("Unexpected configuration change")
    return text.encode()


def contract(old):
    text = (old or b"").decode()
    if text.count(START) != text.count(END) or text.count(START) > 1:
        raise ValueError("Malformed AGENTS.md markers")
    block = START + "\n" + (PROJECT / "AGENTS.md").read_text().strip() + "\n" + END
    if START in text:
        if text.index(START) > text.index(END):
            raise ValueError("Reversed AGENTS.md markers")
        return (text.split(START)[0] + block + text.split(END)[1]).encode()
    return (text + ("\n\n" if text else "") + block + "\n").encode()


def hook_config(script, data):
    cfg = json.loads(data) if data is not None else {}
    hooks = cfg.setdefault("hooks", {})
    marker = " # gpt-harness-runtime"
    version = digest((ROOT / "runtime.py").read_bytes())
    command = shlex.join([sys.executable, "-I", str(script), version]) + marker
    for event in EVENTS:
        groups = hooks.setdefault(event, [])
        for group in groups[:]:
            entries = group["hooks"]
            kept = [entry for entry in entries if not entry.get("command", "").endswith(marker)]
            if kept:
                group["hooks"] = kept
            elif entries:
                groups.remove(group)
        groups.append({"hooks": [{"type": "command", "command": command, "timeout": 5}]})
    return (json.dumps(cfg, indent=2) + "\n").encode()


BALANCED = b"""# gpt-harness balanced
model_auto_compact_token_limit = 180000
tool_output_token_limit = 4000
"""
CHILD_DEFAULTS = "subagent_default_context_limits"
CHILD_LINE = CHILD_DEFAULTS + " = true # gpt-harness balanced"


def child_defaults(data, enable):
    text = data.decode()
    expected = tomllib.loads(text)
    features = expected.setdefault("features", {})
    if enable:
        if features.get(CHILD_DEFAULTS) is False:
            raise ValueError(f"--balanced conflicts with disabled {CHILD_DEFAULTS}")
        if CHILD_DEFAULTS in features:
            return data
        header = re.search(r"(?m)^[ \t]*\[features\][ \t]*(?:#[^\r\n]*)?(?=\r?$)", text)
        if header:
            text = text[:header.end()] + "\n" + CHILD_LINE + text[header.end():]
        elif "features" not in tomllib.loads(text):
            text += "\n[features]\n" + CHILD_LINE + "\n"
        else:
            raise ValueError("Use a [features] table to enable --balanced")
        features[CHILD_DEFAULTS] = True
    else:
        if CHILD_LINE not in text.splitlines():
            return data
        text = text.replace(CHILD_LINE, "", 1)
        features.pop(CHILD_DEFAULTS, None)
    if tomllib.loads(text) != expected:
        raise ValueError("Unexpected features change")
    return text.encode()


def targets(reset_model=False, balanced=False):
    old = read(HOME / "AGENTS.md")
    path = HOME / "config.toml"
    current = read(path) or b""
    settings = tomllib.loads(current.decode())
    limits = tomllib.loads(BALANCED.decode())
    block = re.search(rb"(?m)^" + BALANCED.replace(b"\n", rb"\r?\n"), current)
    managed = False
    if block and all(settings.get(k) == v for k, v in limits.items()):
        stripped = current[:block.start()] + current[block.end():]
        # A matching example inside a TOML string or table is not our block.
        managed = tomllib.loads(stripped.decode()) == {k: v for k, v in settings.items() if k not in limits}
    astra = not reset_model and settings.get("model") == "gpt-6.3-astra"
    if balanced:
        if not astra:
            raise ValueError("--balanced requires GPT-6.3 Astra as the configured root model")
        if not managed and limits.keys() & settings.keys():
            raise ValueError("Existing context limits found. Resolve them before enabling --balanced.")
    active = balanced or (managed and astra)
    if managed and not active:
        current = stripped
    preserve = active or bool(old and START.encode() in old and not reset_model)
    data = config(current, preserve)
    if active and not managed:
        data = BALANCED + data
    if active or managed:
        data = child_defaults(data, active)
    files = {path: data, HOME / "AGENTS.md": contract(old)}
    # Open sessions may still have the previous command and its pinned hash.
    code = (ROOT / "runtime.py").read_bytes()
    script = HOME / "gpt-harness" / f"runtime-{digest(code)}.py"
    files[script] = code
    files[HOME / "gpt-harness/statusline.py"] = (ROOT / "statusline.py").read_bytes()
    files[HOME / "hooks.json"] = hook_config(script, read(HOME / "hooks.json"))
    for src in sorted((PROJECT / ".codex/agents").glob("*.toml")):
        tomllib.loads(src.read_text())
        files[HOME / "agents" / src.name] = src.read_bytes()
    for src in sorted((ROOT / "skills").glob("harness-*/SKILL.md")):
        files[SKILLS / src.parent.name / src.name] = src.read_bytes()
    return files


def apply(files, dry=False, restoring=False, checkpoint=None):
    before = {p: read(p) for p in files}
    changed = [p for p in files if files[p] != before[p]]
    if not restoring:
        for p in changed:
            if before[p] is not None and p not in (HOME / "config.toml", HOME / "AGENTS.md", HOME / "hooks.json"):
                previous = [json.loads(f.read_text()) for f in BACKUPS.glob("*/manifest.json")]
                if not any(row["path"] == str(p) and row["after"] == digest(before[p])
                           for rows in previous for row in rows):
                    raise ValueError(f"Existing unmanaged file: {p}")
    activate = None
    if checkpoint:
        from functools import partial
        import checkpoint_install
        pending = checkpoint_install.prepare(checkpoint, dry)
        if not dry:
            activate = partial(checkpoint_install.activate, *pending, read, write)
    apply_changes(files, before, changed, dry, restoring, activate)


def apply_changes(files, before, changed, dry, restoring, activate):
    if not changed:
        if activate:
            activate()
        print("gpt-harness files: Already up to date.")
        return
    for p in changed:
        print("Update", p)
    if dry:
        return
    backup = BACKUPS / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup.mkdir(mode=0o700, parents=True)
    rows = []
    for idx, p in enumerate(files):
        old = before[p]
        mode = p.stat().st_mode & 0o777 if old is not None else 0o600
        if old is not None:
            write(backup / str(idx), old)
        rows.append(dict(path=str(p), mode=mode, before=digest(old), after=digest(files[p])))
    write(backup / "manifest.json", json.dumps(rows, indent=2).encode())
    print("Backup:", backup)
    done = []
    try:
        for row in rows:
            p = Path(row["path"])
            if p not in changed:
                continue
            if read(p) != before[p]:
                raise ValueError(f"Concurrent modification: {p}")
            write(p, files[p], row["mode"])
            done.append(row)
        if not restoring:
            subprocess.run(["codex", "features", "list"], check=True, stdout=subprocess.DEVNULL, cwd=HOME)
        if activate:
            activate()
    except BaseException:
        for row in reversed(done):
            p = Path(row["path"])
            try:
                if digest(read(p)) != row["after"]:
                    print(f"Preserved concurrent edit: {p}", file=sys.stderr)
                    continue
                write(p, before[p], row["mode"])
            except (OSError, ValueError) as exc:
                print(f"Rollback failed for {p}: {exc}", file=sys.stderr)
        raise


def restore(name):
    if not re.fullmatch(r"\d{8}T\d{12}Z", name):
        raise ValueError("Expected backup directory name")
    folder = BACKUPS / name
    files = {}
    allowed = {HOME / "config.toml", HOME / "AGENTS.md", HOME / "hooks.json", HOME / "gpt-harness/runtime.py"}
    allowed.add(HOME / "gpt-harness/statusline.py")
    allowed.update(HOME / "agents" / src.name for src in (PROJECT / ".codex/agents").glob("*.toml"))
    allowed.update(SKILLS / src.parent.name / src.name for src in (ROOT / "skills").glob("harness-*/SKILL.md"))
    for idx, row in enumerate(json.loads((folder / "manifest.json").read_text())):
        p = Path(row["path"])
        if p.parent == HOME / "gpt-harness" and re.fullmatch(r"runtime-[0-9a-f]{64}\.py", p.name):
            allowed.add(p)
        if p not in allowed:
            raise ValueError(f"Unknown backup target: {p}")
        # A full snapshot includes files this installation never wrote.
        # Later Codex trust decisions in those files belong to the user.
        if row["before"] == row["after"]:
            continue
        if digest(read(p)) != row["after"]:
            raise ValueError(f"Unknown or modified since backup: {p}")
        data = read(folder / str(idx))
        if digest(data) != row["before"]:
            raise ValueError("Invalid backup checksum")
        files[p] = data
    apply(files, restoring=True)


def init(root):
    root = root.resolve(strict=True)
    items = {p.relative_to(PROJECT): p.read_bytes() for p in (PROJECT / "tasks").iterdir()
             if p.is_file() and p.name != "GOAL.md"}
    items[Path("tasks/README.md")] = items[Path("tasks/README.md")].replace(
        b"10-import \xe2\x80\x94 import records from CSV.", b"List project phases here.").replace(
        b"phase:      import\n", b"phase:      <PHASE>\n")
    items[Path("tasks/GOAL.md")] = b"# Goal\n\nDescribe the user outcome and define milestones and gates before execution.\n"
    for source in [PROJECT / "docs/PROJECT.md", *(PROJECT / "scripts").glob("*.py")]:
        items[source.relative_to(PROJECT)] = source.read_bytes()
    for rel, data in items.items():
        path = root / rel
        if path.parent.is_symlink():
            raise ValueError("Refusing linked project directory")
        if not path.exists() and not path.is_symlink():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
            print("Created", rel)


def summarize_agent(rows):
    """Rows are chronological. Keep token sums exact beyond SQLite integer limits."""
    requests = missing = inputs = hits = outputs = 0
    peak = first = None
    role = ""
    started = False
    for session, agent, ts, kind, label, model, status, inp, cached, out in rows:
        if first is None:
            first = ts
        role = label or role
        started |= kind == "SubagentStart"
        if kind != "PostModelRequest":
            continue
        requests += 1
        if None in (inp, cached, out):
            missing += 1
            continue
        inputs += inp
        hits += cached
        outputs += out
        peak = max(peak or 0, inp)
    return dict(
        session=session, agent=agent, role=role, last_model=model,
        requests=requests, missing_usage=missing, peak_input_tokens=peak,
        input_tokens=inputs, uncached_input_tokens=inputs - hits, output_tokens=outputs,
        cache_hit_pct=round(100 * hits / inputs, 2) if inputs else None,
        observed_seconds=round(ts - first, 2), saw_start=started,
        ended_with_stop=kind == "SubagentStop" and status != "missing_evidence",
    )


def agent_report(path, since):
    """One row per child across follow-ups, using only events in the requested window."""
    query = """
        SELECT session, agent, ts, kind, role, model, status, inp, cached, out
        FROM events WHERE ts >= ? AND agent <> ''
        ORDER BY session, agent, ts, rowid
    """
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            groups = groupby(db.execute(query, (since,)), key=lambda row: row[:2])
            agents = [summarize_agent(rows) for _, rows in groups]
            return sorted(agents, key=lambda item: -item["uncached_input_tokens"])
    except sqlite3.Error as exc:
        raise SystemExit(f"Activity database unavailable: {exc}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    install = sub.add_parser("install")
    wrapper = install.add_mutually_exclusive_group()
    wrapper.add_argument("--checkpoint", nargs="?", const="standalone", default="standalone",
                         choices=("standalone", "bash", "zsh"),
                         help="Install codex-checkpoint (default), optionally configure Bash or Zsh")
    wrapper.add_argument("--no-checkpoint", dest="checkpoint", action="store_const", const=None,
                         help="Skip codex-checkpoint without removing an existing installation")
    install.add_argument("--no-rtk", action="store_true", help="Skip RTK installation and checks")
    install.add_argument("--dry-run", action="store_true")
    install.add_argument("--balanced", action="store_true", help="Use 180k Astra compaction and 4k tool outputs")
    install.add_argument("--reset-model", action="store_true", help="Restore Sol medium on upgrade")
    sub.add_parser("restore").add_argument("backup")
    sub.add_parser("init").add_argument("directory", type=Path)
    report = sub.add_parser("report")
    report.add_argument("--agents", action="store_true", help="Rank child agents by uncached input")
    report.add_argument("--since", type=int, default=0, help="Unix timestamp")
    args = parser.parse_args()
    if args.action == "report":
        from runtime import read_report
        path = HOME / "gpt-harness/activity.sqlite"
        if args.agents:
            print(json.dumps(agent_report(path, args.since), indent=2))
        else:
            print(json.dumps(read_report(args.since, path)))
        return
    if args.action == "install":
        if not shutil.which("codex"):
            parser.error("Install Codex CLI first")
        subprocess.run(["codex", "--version"], check=True)
        apply(targets(args.reset_model, args.balanced), args.dry_run, checkpoint=args.checkpoint)
        if not args.no_rtk:
            import rtk_install
            rtk_install.install(args.dry_run)
        if not args.dry_run:
            print("Review the five gpt-harness-runtime hooks in Codex /hooks. Untrusted hooks are skipped.")
    elif args.action == "init":
        init(args.directory)
    else:
        restore(args.backup)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
