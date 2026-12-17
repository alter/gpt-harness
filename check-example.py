"""Inspect role discovery without submitting a model request."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def inspect_roles():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        home = root / "home"
        home.mkdir()
        project = root / "project"
        shutil.copytree(Path(__file__).resolve().parent / "examples/project", project)
        subprocess.run(["git", "init", "-q", project], check=True)
        (home / "config.toml").write_text(
            f'[projects.{json.dumps(str(project))}]\ntrust_level = "trusted"\n'
        )
        prompt = subprocess.check_output(
            ["codex", "debug", "prompt-input"], cwd=project,
            env={**os.environ, "CODEX_HOME": str(home)}, text=True,
        )
        if "Only the root may delegate" not in prompt:
            raise SystemExit("Project AGENTS.md missing from prompt")
        for item in json.loads(prompt):
            for namespace in item.get("tools", []):
                for tool in namespace.get("tools", []):
                    if tool.get("name") == "spawn_agent":
                        fields = tool["parameters"]["properties"]
                        if "agent_type" in fields:
                            return fields["agent_type"]["description"]
        raise SystemExit("No custom role selector found")


if __name__ == "__main__":
    subprocess.run(["codex", "--version"], check=True)
    roles = inspect_roles()
    for role, model, effort in [
        ("extractor", "gpt-6-luna", "low"),
        ("advisor", "gpt-6.3-astra", "xhigh"),
        ("implementer", "gpt-6.2-sol", "medium"),
        ("reviewer", "gpt-6.2-sol", "high"),
    ]:
        section = roles.partition(f"\n{role}: {{")[2].partition("\n}")[0]
        if f"`{model}`" not in section or f"`{effort}`" not in section:
            raise SystemExit(f"Unexpected role definition: {role} {section}")
        print(role, model, effort)
