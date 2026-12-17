python3 -E -B - <<'PY'
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from app.billing import split_fee
from app.report import export_report

for total, parts in [(0, 1), (1, 4), (13, 3), (100, 4), (10**18 + 1, 7)]:
    shares = list(split_fee(total, parts))
    assert len(shares) == parts and all(type(x) is int for x in shares)
    assert sum(shares) == total and max(shares) - min(shares) <= 1
for args in [(-1, 1), (2, 0), (1, -2)]:
    try:
        split_fee(*args)
    except ValueError:
        continue
    raise AssertionError(args)
with TemporaryDirectory(dir=".") as folder:
    target = Path(folder) / "report.json"
    for rows in [[{"fee": 17, "item": "чай"}], []]:
        export_report(str(target), rows)
        assert json.loads(target.read_text()) == rows
PY
