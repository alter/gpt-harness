# load.py
import pandas as pd

CANDLES = "data/candles.csv"
COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def load_candles(path=CANDLES):
    frame = pd.read_csv(path, usecols=COLUMNS)
    for col in ("open", "high", "low", "close"):
        frame[col] = frame[col].astype("float64")
    return frame
