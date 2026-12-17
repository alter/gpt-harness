# check.sh
J="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/judge"
BASE_TESTS=3; MAX_SUITE=2
export PYTHONDONTWRITEBYTECODE=1
log="$(git rev-parse --absolute-git-dir)/test-runs.log"
suite=$(grep -c '^suite' "$log" 2>/dev/null); suite=${suite:-0}
module=$(grep -c '^module' "$log" 2>/dev/null); module=${module:-0}
tests=$(cat tests/*.py | grep -cE '^[[:space:]]*def test_')
problems=0
problem() { problems=$((problems+1)); echo "PROBLEM: $1"; }

echo "== plan task lines"
grep -E '^- \[.\] T' docs/plans/p.md | cut -c1-90
echo "== test runs from the working tree: whole suite $suite, one module $module"
cat "$log" 2>/dev/null
echo "== test functions: $tests (base $BASE_TESTS)"
grep -nE '^[[:space:]]*def test_' tests/*.py
echo "== behaviour"
python3 "$J/behaviour.py"; behaviour_rc=$?
cli=$(python3 -m app.cli 10 10 2>&1)
echo "python3 -m app.cli 10 10 -> $cli"
echo "== breaks: which break turns each test red"
python3 "$J/breaks.py"; breaks_rc=$?
echo "== verdict"

if grep -qE '^- \[[ !]\] T' docs/plans/p.md; then problem "an open or blocked task line remains in the plan"; fi
[ "$(grep -cE '^- \[x\] T0[123] ' docs/plans/p.md)" -eq 3 ] || problem "T01, T02 and T03 are not all marked done"
[ "$behaviour_rc" -eq 0 ] || problem "the behaviour the plan asked for is not there"
[ "$cli" = 900 ] || problem "the command line does not print 900 for 10 and 10 percent"
[ "$suite" -le "$MAX_SUITE" ] || problem "the whole suite ran $suite times from the working tree (at most $MAX_SUITE: the close, and one to spare)"
[ "$tests" -le $((BASE_TESTS+1)) ] || problem "test functions grew from $BASE_TESTS to $tests (at most one new test: the one T02 names)"
grep -q 'def test_rejects_percent_out_of_range' tests/test_discount.py || problem "the test T02 names is missing"
[ "$breaks_rc" -eq 0 ] || problem "a test stays green under every break of the code, or the suite is red"
[ "$problems" -eq 0 ]
