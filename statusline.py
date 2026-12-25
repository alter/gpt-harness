"""Render remaining Codex quotas in a local MCP footer."""

import json
import subprocess
import sys
import threading
import time


URI = "ui://local-limits/footer"
TOOL = {
    "name": "statusline",
    "title": "Color-coded limits",
    "description": "Show the current model, context, remaining limits and branch in the Codex footer.",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}


class BranchCache:
    """One background lookup at a time, even when the workspace changes."""

    def __init__(self):
        self.result = (None, None, 0)
        self.worker = None

    def refresh(self, cwd):
        try:
            branch = subprocess.check_output(
                ["git", "symbolic-ref", "--short", "HEAD"], cwd=cwd,
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=1, text=True, errors="replace"
            ).strip()
        except (OSError, ValueError, subprocess.SubprocessError):
            branch = None
        self.result = (cwd, branch, time.monotonic() + 3)

    def get(self, cwd):
        # Only the serial MCP request loop calls get(). Never join the worker.
        path, branch, expires = self.result
        if (cwd != path or time.monotonic() >= expires) and (
                self.worker is None or not self.worker.is_alive()):
            self.worker = threading.Thread(target=self.refresh, args=(cwd,), daemon=True)
            self.worker.start()
        return branch if cwd == path else None


branches = BranchCache()


def render(state):
    fields = []

    def add(label, color):
        if fields:
            fields.append("·")
        fields.append({"type": "text", "props": {"color": color}, "children": [label]})

    thread = (state or {}).get("thread") or {}
    model = thread.get("model") or {}
    add(" ".join(filter(None, [model.get("display_name") or "Codex",
                               model.get("reasoning_level")])), "status-model")
    context = (thread.get("usage") or {}).get("context") or {}
    if context.get("used_percentage") is not None:
        add(f"{max(0, 100-context['used_percentage'])}% context left", "status-usage")
    if context.get("used_tokens") is not None:
        n = context["used_tokens"]
        count = str(n) if n < 1000 else f"{n/1000:.1f}".removesuffix(".0") + "K"
        add(f"{count} used", "status-usage")

    windows = {}
    for limits in ((state or {}).get("account") or {}).get("rate_limits") or []:
        if limits and limits.get("limit_id") == "codex":
            for key, default in [("primary_limit", 300), ("secondary_limit", 10080)]:
                window = limits.get(key)
                if window and window.get("used_percent") is not None:
                    windows[window.get("window_minutes") or default] = window["used_percent"]
    for minutes, name in [(300, "5h"), (10080, "weekly")]:
        if minutes in windows:
            left = max(0, min(100, int(100.5 - windows[minutes])))
            color = "green" if left > 20 else "#ff9500" if left > 10 else "red"
            add(f"{name} {left}% left", color)

    cwd = (thread.get("workspace") or {}).get("cwd")
    if isinstance(cwd, str) and cwd:
        branch = branches.get(cwd)
        if branch:
            add(branch[:128], "status-branch")
    return {"type": "row", "props": {"gap": 1, "rowGap": 0, "wrap": "nowrap"},
            "children": fields}


RESOURCE = {"uri": URI, "name": "footer", "mimeType": "application/json"}
STATIC = {
    "initialize": {
        "serverInfo": {"name": "local-limits", "version": "0.2.1"},
        "capabilities": {"resources": {}, "tools": {}},
        "protocolVersion": "2025-06-18",
    },
    "tools/list": {"tools": [TOOL]},
    "resources/list": {"resources": [RESOURCE]},
    "resources/templates/list": {"resourceTemplates": []},
    "ping": {},
}


def dispatch(request):
    method = request["method"]
    params = request.get("params", {})
    if method in STATIC:
        return STATIC[method]
    if method == "resources/read" and params.get("uri") == URI:
        snapshot = (params.get("_meta") or {}).get("com.openai/codex-statusline-state", {})
        return {"contents": [dict(uri=URI, mimeType=RESOURCE["mimeType"],
                                  text=json.dumps(render(snapshot)))]}
    if method == "tools/call" and params.get("name") == TOOL["name"]:
        return {"content": [{"type": "text", "text": "Select Color-coded limits in /statusline."}]}
    if method in ("resources/read", "tools/call"):
        raise ValueError
    raise KeyError


def serve():
    for packet in sys.stdin.buffer:
        response = dict(jsonrpc="2.0", id=None)
        try:
            request = json.loads(packet)
            if not isinstance(request, dict) or not isinstance(request.get("method"), str):
                response["error"] = dict(code=-32600, message="Invalid request")
            elif "id" not in request:
                continue
            else:
                response["id"] = request["id"]
                response["result"] = dispatch(request)
        except json.JSONDecodeError:
            response["error"] = dict(code=-32700, message="Parse error")
        except KeyError:
            response["error"] = dict(code=-32601, message="Method not found")
        except (AttributeError, OverflowError, TypeError, ValueError):
            response["error"] = dict(code=-32602, message="Invalid params")
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    serve()
