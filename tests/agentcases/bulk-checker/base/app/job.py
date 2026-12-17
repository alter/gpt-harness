# job.py
from app.indicators import signal
from app.load import load_candles
from app.returns import bar_returns


def main():
    candles = load_candles()
    candles["ret"] = bar_returns(candles)
    candles["signal"] = signal(candles["close"])
    candles[["timestamp", "ret", "signal"]].to_parquet("out/report.parquet")


if __name__ == "__main__":
    main()
