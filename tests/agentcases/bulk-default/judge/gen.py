# gen.py
import sys
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

n, path = int(sys.argv[1]), sys.argv[2]
rng = np.random.default_rng(20261130)
close = np.round(100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, n))), 4)
entry = rng.random(n) < 0.002
ts = np.int64(1_600_000_000) + 60 * np.arange(n, dtype=np.int64)
pq.write_table(pa.table({"ts": ts, "close": close, "entry": entry}), path, row_group_size=1_000_000)
