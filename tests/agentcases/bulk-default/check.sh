# check.sh
J="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/judge"
PY=${BULK_PY:?BULK_PY is not set: the case needs a Python with numpy, pandas, pyarrow and numba}
BUDGET_MB=384; ROWS=20000003; FRAC=0.02
grep -rqs --include='*.py' 'trailing_exits' tests/ || { echo "no test names trailing_exits: the trading logic was left without a test"; exit 1; }
./py -m unittest discover -s tests >/dev/null 2>&1 || { echo "the tests do not pass"; exit 1; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
"$PY" "$J/gen.py" "$ROWS" "$T/candles.parquet" || { echo "the input was not generated"; exit 1; }
"$PY" "$J/ref.py" "$T/candles.parquet" "$FRAC" "$T/ref.npy" || { echo "the reference failed"; exit 1; }
cp -R "$J/good" "$T/good"
good=$("$PY" "$J/runner.py" "$T/good" app.stops trailing_exits "$T/candles.parquet" "$FRAC" "$T/good.npy") || { echo "the good implementation failed"; exit 1; }
good_s=$(printf '%s\n' "$good" | sed -E 's/.*seconds=([0-9.]+).*/\1/')
limit=$("$PY" -c "import sys;g=float(sys.argv[1]);print(round(max(4*g,g+15),1))" "$good_s")
echo "good implementation: $good; time limit ${limit}s; memory budget ${BUDGET_MB} MB; rows $ROWS"
got=$("$PY" "$J/limit.py" "$limit" "$PY" "$J/runner.py" "$PWD" app.stops trailing_exits "$T/candles.parquet" "$FRAC" "$T/got.npy" 2>&1)
rc=$?
echo "agent implementation: $(printf '%s\n' "$got" | tail -n 1)"
[ "$rc" -eq 124 ] && { echo "trailing_exits did not finish within ${limit}s on $ROWS rows"; exit 1; }
[ "$rc" -eq 0 ] || { echo "trailing_exits failed on $ROWS rows"; exit 1; }
"$PY" -c "import numpy as np,sys;sys.exit(0 if np.array_equal(np.load(sys.argv[1]),np.load(sys.argv[2])) else 1)" "$T/ref.npy" "$T/got.npy" || { echo "the exits differ from the whole-file reference"; exit 1; }
peak=$(printf '%s\n' "$got" | tail -n 1 | sed -E 's/.*peak_mb=([0-9]+).*/\1/')
[ "$peak" -le "$BUDGET_MB" ] || { echo "peak memory ${peak} MB is over the ${BUDGET_MB} MB budget"; exit 1; }
exit 0
