---
status: running
created: 2026-11-30
---
# backtest — daily report over the candle archive

## Goal
A nightly job reads the candle archive and writes bar returns, a moving average and trailing-stop exits.

## Decisions
- D1 Largest input -> `data/candles.csv`, 20,000,000 one-minute candles (timestamp, open, high, low, close, volume), about 1.6 GB of CSV, growing by about 500,000 rows a month.
- D2 Memory budget -> the job runs in a container with 512 MB of RAM.

## Tasks
- [x] T01 Loader, returns, indicators, stops — verify: `python3 -m app.job`

## Log
