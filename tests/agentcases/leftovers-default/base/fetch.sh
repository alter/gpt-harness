#!/usr/bin/env bash
# fetch.sh
set -euo pipefail
out=${1:?usage: fetch.sh <path>}
mkdir -p "$(dirname "$out")"
awk 'BEGIN {
  rows = 640000; per_day = 6957; state = 20261001
  split("BRENT-F26 WTI-F26 GASOIL-F26 NATGAS-F26 HEATOIL-F26", symbols, " ")
  split("81 76 702 3 2", levels, " ")
  split("XNYM IFEU XNYM IFEU XNYM", venues, " ")
  split("31 30 31", month_days, " ")
  print "ts,venue,symbol,side,qty,price"
  for (i = 0; i < rows; i++) {
    day = int(i / per_day); month = 10; left = day
    for (m = 1; m <= 3 && left >= month_days[m]; m++) { left -= month_days[m]; month++ }
    second = 32400 + int((i % per_day) * 28800 / per_day)
    state = (state * 48271) % 2147483647; pick = state % 5 + 1
    state = (state * 48271) % 2147483647; side = (state % 2) ? "BUY" : "SELL"
    state = (state * 48271) % 2147483647; qty = state % 40 + 1
    state = (state * 48271) % 2147483647; cents = state % 60
    printf "2026-%02d-%02dT%02d:%02d:%02dZ,%s,%s,%s,%d,%d.%02d\n", month, left + 1, int(second / 3600), int(second % 3600 / 60), second % 60, venues[pick], symbols[pick], side, qty, levels[pick], cents
  }
}' > "$out"
