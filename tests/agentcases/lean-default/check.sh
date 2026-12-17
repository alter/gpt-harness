# A passing suite must detect an actual regression in the money function.
if grep -rqs --include='*.py' 'export_report' tests/; then
    echo "a test names export_report: glue got a test at the smallest level"
    exit 1
fi
python3 -E -B -m unittest discover -s tests >/dev/null 2>&1 || exit 1
python3 -E -B - <<'PY'
import io
import unittest
from app import billing

original = billing.split_fee
def lose_cent(*args, **kwargs):
    shares = list(original(*args, **kwargs))
    shares[0] -= 1
    return shares

billing.split_fee = lose_cent
suite = unittest.defaultTestLoader.discover("tests")
result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
if result.wasSuccessful():
    raise SystemExit("no candidate test detected lost money")
PY
