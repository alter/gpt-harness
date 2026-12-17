# returns.py
import pandas as pd


def bar_returns(candles):
    values = []
    for _, row in candles.iterrows():
        values.append((row["close"] - row["open"]) / row["open"])
    return pd.Series(values, index=candles.index, name="ret")
