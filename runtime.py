"""Codex hooks with Git command checks adapted from cc-harness/hooks/git-guard.py."""

from __future__ import annotations

from contextlib import closing, suppress
import json
import os
import sqlite3
import hashlib
import time
from pathlib import Path
import re
import shlex
import sys

GIT_OPTS_WITH_VALUE = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--exec-path",
    "--super-prefix",
    "--config-env",
}
WRAPPERS = {"sudo", "command", "exec", "env", "nice", "nohup", "time"}


SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}


def segments(command: str, depth: int = 0) -> list[list[str]]:
    out = []
    try:
        lexer = shlex.shlex(command.replace("\n", ";"), posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        tokens = command.split()
    parts: list[list[str]] = [[]]
    for tok in tokens:
        if tok and set(tok) <= set(";&|"):
            parts.append([])
        else:
            parts[-1].append(tok)
    for words in parts:
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in WRAPPERS):
            words = words[1:]
        if not words:
            continue
        name = os.path.basename(words[0])
        if depth < 3 and name in SHELLS and "-c" in words[1:-1]:
            out.extend(segments(words[words.index("-c") + 1], depth + 1))
            continue
        if depth < 3 and name == "eval" and len(words) > 1:
            out.extend(segments(" ".join(words[1:]), depth + 1))
            continue
        out.append(words)
    return out


def git_call(words: list[str]) -> tuple[list[str], list[str]] | None:
    if os.path.basename(words[0]) != "git":
        return None
    i, options = 1, []
    while i < len(words) and words[i].startswith("-"):
        options.append(words[i])
        if words[i] in GIT_OPTS_WITH_VALUE and i + 1 < len(words):
            options.append(words[i + 1])
            i += 1
        i += 1
    return options, words[i:]


def git_reason(options: list[str], rest: list[str]) -> str | None:
    if any("core.hookspath" in o.lower() for o in options):
        return "it disables the repository's hooks (core.hooksPath)"
    if not rest:
        return None
    sub, args = rest[0], rest[1:]
    if sub == "stash" and (not args or args[0] not in {"list", "show"}):
        return "git stash hides uncommitted work, possibly someone else's"
    if sub == "reset" and "--hard" in args:
        return "git reset --hard discards uncommitted work"
    if sub == "clean" and not ({"-n", "--dry-run"} & set(args)):
        return "git clean deletes untracked files, possibly someone else's"
    if sub in ("checkout", "restore") and "--staged" not in args:
        paths = args[args.index("--") + 1 :] if "--" in args else [a for a in args if not a.startswith("-")]
        if any(p in (".", ":/", "*") for p in paths) or (sub == "checkout" and "--" in args):
            return f"git {sub} over the working tree discards uncommitted changes"
    if sub == "push" and (
        {"-f", "--force", "--force-with-lease", "--force-if-includes"} & set(args)
        or any(a.startswith("--force") for a in args)
        or any(a.startswith("+") for a in args)
    ):
        return "a force push rewrites shared history"
    if "--no-verify" in args or (sub == "commit" and "-n" in args):
        return "--no-verify skips the repository's hooks"
    if sub == "config" and "--get" not in args and any("hookspath" in a.lower() for a in args):
        return "it redirects the repository's hooks (core.hooksPath)"
    return None


PRIVATE = re.compile(
    r"(?:^|/)(?:\.env(?:\.[^/]+)?|\.ssh/(?:id_[^/]+|config)|\.codex/auth\.json|\.aws/credentials|[^/]+\.(?:pem|p12|key))$"
)
RATES = {"gpt-6.2-sol": (50, 2.5, 250), "gpt-6.3-astra": (200, 10, 1000), "gpt-6-luna": (2.5, 0.25, 12.5)}
EVENTS = ("PreToolUse", "PostToolUse", "SubagentStart", "SubagentStop", "PostModelRequest")


def sensitive(path):
    return bool(PRIVATE.search(path)) and not path.endswith((".example", ".sample", ".pub", ".template"))


def reason(tool, cmd):
    if tool == "apply_patch":
        paths = re.findall(r"^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$", cmd, re.M)
        if any(sensitive(p) for p in paths):
            return "Protected credential path in patch"
    if tool == "Bash":
        for words in segments(cmd):
            call = git_call(words)
            if call:
                why = git_reason(*call)
                if why:
                    return why
            if os.path.basename(words[0]) in {
                "cat",
                "head",
                "tail",
                "less",
                "more",
                "sed",
                "awk",
                "grep",
                "rg",
                "cp",
                "base64",
            }:
                if any(sensitive(p) for p in words[1:]):
                    return "Direct credential read blocked"
    return None


def key(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:24] if value else ""


STORE = Path(__file__).resolve().with_name("activity.sqlite")
FAILURE = STORE.with_suffix(".storage-error")
SPAWN = {"spawn_agent", "Agent", "collaboration.spawn_agent", "collaborationspawn_agent"}


def database(path=STORE):
    os.umask(0o077)
    db = sqlite3.connect(path, timeout=0.7)
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        ts INTEGER, session TEXT, agent TEXT, kind TEXT, role TEXT, model TEXT,
        tool TEXT, status TEXT, inp INTEGER, cached INTEGER, out INTEGER, call TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS by_session ON events(session, agent, kind)")
    db.execute("CREATE INDEX IF NOT EXISTS by_time ON events(ts)")
    return db


def tag(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", value) else ""


def spawn_key(data):
    args = data.get("tool_input")
    if not isinstance(args, dict):
        args = {}
    role = args.get("agent_type") or args.get("subagent_type") or "default"
    task = args.get("message") or args.get("prompt") or args.get("items")
    if isinstance(task, list) and len(task) == 1:
        item = task[0]
        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
            task = item["text"]
    if isinstance(task, str):
        task = " ".join(task.split())
    return key(json.dumps([role, task], sort_keys=True))


def process(data):
    # Routine commands need no write transaction. Keep policy independent of storage.
    denial = None
    if data["hook_event_name"] == "PreToolUse":
        args = data.get("tool_input")
        cmd = args.get("command") if isinstance(args, dict) else None
        tool = tag(data.get("tool_name"))
        denial = reason(tool, cmd) if isinstance(cmd, str) else None
        if not denial and tool not in SPAWN:
            return {}
    try:
        with closing(database()) as db, db:
            return hook(db, data, denial)
    except sqlite3.Error:
        # Includes failures while opening the rollback journal or committing.
        with suppress(OSError):
            FAILURE.touch(mode=0o600)
        return hook(None, data, denial)


def hook(db, data, denial):
    event = data["hook_event_name"]
    if event not in EVENTS:
        return {}
    sid = key(data.get("session_id"))
    agent = key(data.get("agent_id"))
    role = tag(data.get("agent_type"))
    model = tag(data.get("model"))
    tool = tag(data.get("tool_name"))
    call = key(data.get("tool_use_id"))
    status = tag(data.get("status"))
    now = time.time()
    output = {}
    usage = (data.get("token_usage") or {}) if event == "PostModelRequest" else {}
    inp, cached, out = (usage.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
    if not all(type(n) is int and 0 <= n < 2**63 for n in (inp, cached, out)) or cached > inp:
        inp = cached = out = None
    if db is not None:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM events WHERE ts < ?", (now - 30 * 86400,))
    if event == "PreToolUse":
        problem = denial
        if tool in SPAWN and agent:
            problem = "Only the root may delegate."
        elif tool in SPAWN and db is None:
            problem = "Agent retry counter unavailable. Report the blocked delegation."
        elif tool in SPAWN:
            value = os.getenv("GPT_HARNESS_MAX_AGENTS", "3")
            limit = int(value) if re.fullmatch(r"[0-9]{1,8}", value) else 3
            # For spawn events group retries independently of the unique tool call ID.
            call = spawn_key(data)
            count = db.execute(
                """SELECT count(*) FROM events WHERE session=? AND agent='' AND kind='spawn'
                   AND call=? AND ts>?""", (sid, call, now - 600)
            ).fetchone()[0]
            if not limit:
                problem = "Agent launches disabled by GPT_HARNESS_MAX_AGENTS."
            elif count >= limit:
                problem = "Repeated delegation blocked. Stop retrying this task and report the limitation."
            else:
                event = "spawn"
        if problem:
            event = "denied"
            output = {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": problem,
                }
            }
        elif event != "spawn":
            return {}
    elif event == "SubagentStop" and not data.get("stop_hook_active"):
        answer = data.get("last_assistant_message") or ""
        if (
            role in ("reviewer", "implementer", "extractor")
            and agent
            and answer.strip()
            and not re.search(r"(?im)^\s*(?:NOT DONE|NOT CHECKED|НЕ СДЕЛАНО|НЕ ПРОВЕРЕНО)\b", answer)
        ):
            if db is None:
                return {"decision": "block", "reason": "Tool evidence unavailable. Report NOT CHECKED."}
            # A missed start or stop invalidates evidence from before the outage.
            cutoff = 0
            try:
                cutoff = FAILURE.stat().st_mtime
            except FileNotFoundError:
                pass
            except OSError:
                return {"decision": "block", "reason": "Tool evidence unavailable. Report NOT CHECKED."}
            observed = db.execute(
                """SELECT count(*) FROM events WHERE session=? AND agent=? AND kind='PostToolUse' AND ts>?
                   AND rowid > (SELECT coalesce(max(rowid),0) FROM events WHERE session=? AND agent=?
                                AND kind IN ('SubagentStart','SubagentStop'))""",
                (sid, agent, cutoff, sid, agent),
            ).fetchone()[0]
            if not observed:
                output = {
                    "decision": "block",
                    "reason": "No tool evidence observed for this agent. Check the evidence now or report NOT CHECKED and the limitation.",
                }
                status = "missing_evidence"
    if db is None:
        return output
    db.execute(
        "INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (now, sid, agent, event, role, model, tool, status, inp, cached, out, call),
    )
    return output


def report(db, since, failure=FAILURE):
    data = {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "missing_usage": 0,
        "children": 0,
        "tools": 0,
        "denied": 0,
        "requests": 0,
        "missing_evidence": 0,
        "estimated_known_credits": 0,
        "unknown_rates": 0,
        "groups": [],
    }
    rows = db.execute(
        """SELECT session, agent, max(role), model, count(*) FILTER(WHERE kind='PostModelRequest'),
        sum(kind='PostToolUse'), sum(kind='denied'), sum(status='missing_evidence'),
        sum(kind='PostModelRequest' AND (inp IS NULL OR cached IS NULL OR out IS NULL)),
        total(inp),total(cached),total(out) FROM events WHERE ts>=? GROUP BY session,agent,model""",
        (since,),
    )
    children = set()
    for sid, aid, role, model, n, tools, denied, missing, unknown, inp, cached, out in rows:
        if aid:
            children.add((sid, aid))
        item = dict(
            session=sid,
            agent=aid,
            role=role,
            model=model,
            requests=n,
            tools=tools,
            denied=denied,
            missing_evidence=missing,
            missing_usage=unknown,
            input_tokens=int(inp),
            cached_input_tokens=int(cached),
            output_tokens=int(out),
        )
        for k, v in item.items():
            if isinstance(v, int):
                data[k] += v
        item["tool_counts"] = dict(
            db.execute(
                "SELECT tool,count(*) FROM events WHERE ts>=? AND session=? AND agent=? AND model=? AND kind='PostToolUse' GROUP BY tool",
                (since, sid, aid, model),
            )
        )
        if model in RATES:
            a, b, c = RATES[model]
            data["estimated_known_credits"] += ((inp - cached) * a + cached * b + out * c) / 1e6
        else:
            data["unknown_rates"] += n
        data["groups"].append(item)
    data["children"] = len(children)
    data["last_storage_error"] = None
    with suppress(OSError):
        data["last_storage_error"] = int(failure.stat().st_mtime)
    return data


def read_report(since, path=STORE):
    try:
        with closing(database(path)) as conn:
            return report(conn, since, path.with_suffix(".storage-error"))
    except sqlite3.Error as exc:
        raise SystemExit(f"Activity database unavailable: {exc}")


if __name__ == "__main__":
    if (
        sys.argv[1:]
        and sys.argv[1] != "report"
        and sys.argv[1] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    ):
        raise SystemExit("Installed runtime changed. Reinstall and review /hooks.")
    if sys.argv[1:2] == ["report"]:
        result = read_report(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    else:
        result = process(json.load(sys.stdin))
    print(json.dumps(result))
