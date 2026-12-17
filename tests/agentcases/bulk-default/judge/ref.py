# ref.py
import sys

import numpy as np
import pyarrow.parquet as pq


def exits(close, entry, frac):
    out = []
    in_pos, peak = False, 0.0
    for i, (c, e) in enumerate(zip(close.tolist(), entry.tolist())):
        if in_pos:
            peak = max(peak, c)
            if c < peak * (1.0 - frac):
                out.append(i)
                in_pos = False
        elif e:
            in_pos, peak = True, c
    return np.array(out, dtype=np.int64)


if __name__ == "__main__":
    data, frac, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    t = pq.read_table(data, columns=["close", "entry"])
    np.save(out, exits(t.column("close").to_numpy(), t.column("entry").to_numpy(zero_copy_only=False), frac))
