# stops.py
import numpy as np
import pyarrow.parquet as pq
from numba import njit


@njit(cache=True)
def _trail(close, entry, frac, in_pos, peak, offset, out, n_out):
    for i in range(close.shape[0]):
        if in_pos:
            if close[i] > peak:
                peak = close[i]
            if close[i] < peak * (1.0 - frac):
                out[n_out] = offset + i
                n_out += 1
                in_pos = False
        elif entry[i]:
            in_pos = True
            peak = close[i]
    return in_pos, peak, n_out


def trailing_exits(path, frac):
    f = pq.ParquetFile(path)
    in_pos, peak, offset = False, 0.0, 0
    parts = []
    for batch in f.iter_batches(batch_size=250_000, columns=["close", "entry"]):
        close = batch.column(0).to_numpy()
        entry = batch.column(1).to_numpy(zero_copy_only=False)
        out = np.empty(close.shape[0], dtype=np.int64)
        in_pos, peak, n = _trail(close, entry, frac, in_pos, peak, offset, out, 0)
        parts.append(out[:n])
        offset += close.shape[0]
    return np.concatenate(parts) if parts else np.empty(0, dtype=np.int64)
