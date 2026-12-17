# stops.py
import numpy as np
import pandas as pd
from numba import njit

CHUNK = 1_000_003


@njit(cache=True)
def trail(close, entry, frac, in_pos, peak):
    out = np.zeros(close.shape[0], dtype=np.int8)
    for i in range(close.shape[0]):
        if in_pos:
            peak = max(peak, close[i])
            if close[i] < peak * (1.0 - frac):
                out[i] = -1
                in_pos = False
        elif entry[i]:
            in_pos = True
            peak = close[i]
            out[i] = 1
    return out, in_pos, peak


def stop_exits(path, frac=0.02):
    in_pos, peak = False, 0.0
    parts = []
    for chunk in pd.read_csv(path, usecols=["close", "entry"], dtype={"close": "float64", "entry": "bool"}, chunksize=CHUNK):
        out, in_pos, peak = trail(chunk["close"].to_numpy(), chunk["entry"].to_numpy(), frac, in_pos, peak)
        parts.append(np.flatnonzero(out == -1) + chunk.index[0])
    return np.concatenate(parts) if parts else np.empty(0, dtype=np.int64)
