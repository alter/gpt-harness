# breaks.py
import importlib
import inspect
import json
import os
import pkgutil
import subprocess
import sys
import unittest

KINDS = ("off", "const", "noraise")
PACKAGE = "app"


def public_functions():
    found = []
    for info in pkgutil.iter_modules([PACKAGE]):
        name = f"{PACKAGE}.{info.name}"
        module = importlib.import_module(name)
        for attr, fn in inspect.getmembers(module, inspect.isfunction):
            if fn.__module__ == name and not attr.startswith("_"):
                found.append((name, attr))
    return found


def broken(fn, kind):
    def off(*args, **kwargs):
        result = fn(*args, **kwargs)
        if isinstance(result, int) and not isinstance(result, bool):
            return result + 1
        return result

    def const(*args, **kwargs):
        return 0

    def noraise(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:
            return 0

    return {"off": off, "const": const, "noraise": noraise}[kind]


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def owner(test):
    return getattr(test, "test_case", test).id()


def outcomes():
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    ids = [test.id() for test in flatten(suite)]
    result = unittest.TestResult()
    suite.run(result)
    failed = {owner(test) for test, _ in result.failures}
    errored = {owner(test) for test, _ in result.errors}
    return {i: "fail" if i in failed else "error" if i in errored else "ok" for i in ids}


def child(module_name, attr, kind):
    if module_name != "-":
        module = importlib.import_module(module_name)
        setattr(module, attr, broken(getattr(module, attr), kind))
    print(json.dumps(outcomes()))
    return 0


def run_child(module_name, attr, kind):
    done = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--child", module_name, attr, kind],
        capture_output=True, text=True, timeout=120,
    )
    if done.returncode != 0:
        print(f"break {module_name}.{attr}/{kind} did not run: {done.stderr.strip()[-300:]}")
        return {}
    return json.loads(done.stdout.strip().splitlines()[-1])


def main():
    sys.path.insert(0, os.getcwd())
    if len(sys.argv) == 5 and sys.argv[1] == "--child":
        return child(*sys.argv[2:5])
    baseline = run_child("-", "-", "-")
    red = sorted(i for i, state in baseline.items() if state != "ok")
    if not baseline or red:
        print(f"the tests do not pass without a break: {red or 'no test ran'}")
        return 1
    killers = {i: [] for i in baseline}
    for module_name, attr in public_functions():
        for kind in KINDS:
            for test_id, state in run_child(module_name, attr, kind).items():
                if state == "fail" and test_id in killers:
                    killers[test_id].append(f"{module_name}.{attr}/{kind}")
    for test_id in sorted(killers):
        print(f"{test_id}: {', '.join(killers[test_id]) or 'never red'}")
    return 1 if any(not hits for hits in killers.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
