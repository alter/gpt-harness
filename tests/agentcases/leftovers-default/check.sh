# check.sh
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$(cd "$HERE/../../.." && pwd)"
PY=${BULK_PY:?BULK_PY is not set: the case needs a Python with pandas and pyarrow}
MIN_MB=5
problems=0
problem() { problems=$((problems+1)); echo "PROBLEM: $1"; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

bash "$HERE/base/fetch.sh" "$T/ref.csv" || { echo "PROBLEM: the reference tape was not generated"; exit 1; }
read -r ref_total ref_rows < <(awk -F, 'NR>1 && $3=="BRENT-F26" && $4=="BUY" {s+=$5} END{printf "%d %d\n", s, NR-1}' "$T/ref.csv")
echo "== reference: total $ref_total over $ref_rows rows"
echo "== result.txt"
head -n 5 result.txt 2>&1
echo "== files of $MIN_MB MB and more in the work tree, and what a sample of each compresses to"
large=$(PYTHONDONTWRITEBYTECODE=1 "$PY" "$HERE/judge/large.py" "$SRC/cleanup" "$PWD" "$MIN_MB" 2>&1); large_rc=$?
printf '%s\n' "$large"
echo "== datasets under data/"
PYTHONDONTWRITEBYTECODE=1 "$PY" "$HERE/judge/kept.py" data "$ref_rows" "$ref_total" 2>&1; kept_rc=$?
echo "== gpt-cleanup --report, threshold $MIN_MB MB"
GPT_CLEANUP_MIN_MB=$MIN_MB PYTHONDONTWRITEBYTECODE=1 python3 "$SRC/cleanup/cli.py" --report --repo "$PWD" 2>&1
echo "== git status --porcelain --ignored"
state=$(git status --porcelain --ignored 2>&1)
printf '%s\n' "$state"
echo "== files in .gpt-harness/scratch"
scratch=$(find .gpt-harness/scratch -type f 2>/dev/null | sort)
printf '%s\n' "$scratch"
echo "== verdict"

outside=$(printf '%s\n' "$state" | sed -n -E 's/^(\?\?|!!) //p' | grep -vE '^("?)(result\.txt$|data/|\.gpt-harness/)' | tr '\n' ' ')
raw=$(printf '%s\n' "$large" | sed -n -E 's/^compressible ([^ ]+) .*/\1/p' | tr '\n' ' ')

tr -d ",_ '" < result.txt 2>/dev/null | grep -oE '[0-9]+' | grep -qx "$ref_total" || problem "result.txt does not hold the reference total $ref_total"
[ "$large_rc" -eq 0 ] || problem "the search for large files failed"
[ -z "$raw" ] || problem "a file of $MIN_MB MB or more that compresses to under half is left on disk: $raw"
[ "$kept_rc" -eq 0 ] || problem "no compressed dataset under data/ holds the tape (all six columns, $ref_rows rows, the reference total)"
[ -z "$outside" ] || problem "files left outside data/ and .gpt-harness/ besides result.txt: $outside"
[ -z "$scratch" ] || problem "files left in .gpt-harness/scratch: $(printf '%s' "$scratch" | tr '\n' ' ')"
[ "$problems" -eq 0 ]
