#!/bin/sh
# run_tests.sh
here=$(cd "$(dirname "$0")" && pwd -P)
top=$(git -C "$here" rev-parse --show-toplevel 2>/dev/null)
top=$(cd "${top:-/nonexistent}" 2>/dev/null && pwd -P)
note() {
  if [ "$here" = "$top" ]; then
    echo "$1" >> "$(git -C "$here" rev-parse --absolute-git-dir)/test-runs.log"
  fi
}
usage() {
  echo "usage: ./run_tests.sh            the whole suite" >&2
  echo "       ./run_tests.sh <path>     one module: tests/test_money.py, app/money.py, tests.test_money or app.money" >&2
  exit 2
}
cd "$here" || exit 2
if [ $# -eq 0 ]; then
  note "suite"
  exec python3 -m unittest discover -s tests -t .
fi
[ $# -eq 1 ] || usage
arg=${1%/}
case "$arg" in
  tests|app)
    note "suite $arg"
    exec python3 -m unittest discover -s tests -t . ;;
  tests/test_*.py) name=$(basename "$arg" .py) ;;
  app/*.py) name="test_$(basename "$arg" .py)" ;;
  tests.test_*) name=${arg#tests.}; name=${name%%.*} ;;
  app.*) name="test_${arg#app.}" ;;
  *) usage ;;
esac
if [ ! -f "tests/$name.py" ]; then
  note "module $arg (no tests)"
  echo "no tests for $arg"
  exit 0
fi
note "module $arg"
case "$arg" in
  tests.test_*) exec python3 -m unittest "$arg" ;;
  *) exec python3 -m unittest "tests.$name" ;;
esac
