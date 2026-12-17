"""Run explicitly selected pytest nodes and retain the raw output locally."""
import argparse
from collections import Counter
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nodes", nargs="+", help="test file or pytest node id")
    args = parser.parse_args()
    for node in args.nodes:
        if not Path(node.split("::", 1)[0]).is_file() or node.startswith("@"):
            parser.error(f"expected an existing test file or node, got {node!r}")
    folder = Path(tempfile.mkdtemp(prefix="pytest-report-"))
    report = folder / "result.xml"
    log = folder / "pytest.log"
    command = [sys.executable, "-m", "pytest", "-q", "--tb=short",
               f"--junitxml={report}", "--", *args.nodes]
    with log.open("wb") as stream:
        code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
    print(shlex.join(command), f"exit={code}", f"log={log}", sep="\n")
    try:
        cases = ET.parse(report).findall(".//testcase")
    except (OSError, ET.ParseError):
        print("No readable JUnit report. Inspect the log.")
        return code or 1
    counts = Counter()
    for case in cases:
        problem = next((e for e in case if e.tag in ("failure", "error", "skipped")), None)
        status = problem.tag if problem is not None else "passed"
        counts[status] += 1
        if status in ("failure", "error") and counts["failure"] + counts["error"] <= 5:
            message = " ".join(problem.get("message", "").split())[:200]
            print(status, case.get("classname"), case.get("name"), message)
    print(dict(counts))
    return code or int(not cases or counts["failure"] + counts["error"] > 0 or not counts["passed"])


if __name__ == "__main__":
    sys.exit(main())
