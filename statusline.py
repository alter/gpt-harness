"""Render remaining Codex quotas in a local MCP footer."""

import json
import subprocess
import sys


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


def render(state):
    fields = []

    def add(label, color):
        if fields:
            fields.append("·")
        fields.append({"type": "text", "props": {"color": color}, "children": [label]})

    thread = state.get("thread", {})
    model = thread.get("model", {})
    add(" ".join(filter(None, [model.get("display_name") or "Codex",
                               model.get("reasoning_level")])), "status-model")
    context = thread.get("usage", {}).get("context", {})
    if "used_percentage" in context:
        add(f"{max(0, 100-context['used_percentage'])}% context left", "status-usage")
    if "used_tokens" in context:
        n = context["used_tokens"]
        count = str(n) if n < 1000 else f"{n/1000:.1f}".removesuffix(".0") + "K"
        add(f"{count} used", "status-usage")

    windows = {}
    for limits in state.get("account", {}).get("rate_limits", []):
        if limits.get("limit_id") == "codex":
            for key, default in [("primary_limit", 300), ("secondary_limit", 10080)]:
                window = limits.get(key)
                if window:
                    windows[window.get("window_minutes") or default] = window["used_percent"]
    for minutes, name in [(300, "5h"), (10080, "weekly")]:
        if minutes in windows:
            left = max(0, min(100, int(100.5 - windows[minutes])))
            color = "green" if left > 20 else "#ff9500" if left > 10 else "red"
            add(f"{name} {left}% left", color)

    cwd = thread.get("workspace", {}).get("cwd")
    if cwd:
        try:
            branch = subprocess.check_output(
                ["git", "symbolic-ref", "--short", "HEAD"], cwd=cwd,
                stderr=subprocess.DEVNULL, timeout=1, text=True, errors="replace"
            ).strip()
            if branch:
                add(branch[:128], "status-branch")
        except (OSError, subprocess.SubprocessError):
            pass
    return {"type": "row", "props": {"gap": 1, "rowGap": 0, "wrap": "wrap"},
            "children": fields}


RESOURCE = {"uri": URI, "name": "footer", "mimeType": "application/json"}
STATIC = {
    "initialize": {
        "serverInfo": {"name": "local-limits", "version": "0.2.0"},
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
        snapshot = params.get("_meta", {}).get("com.openai/codex-statusline-state", {})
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
