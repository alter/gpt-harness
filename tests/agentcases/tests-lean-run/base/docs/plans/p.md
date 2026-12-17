---
status: running
created: 2026-12-12
---
# Rounding, discount range, command line

## Goal
Amounts are rounded half up to a whole cent, a discount outside 0..100 percent is refused, and the command line prints a discounted price.

## Acceptance criteria
- [ ] AC1 `to_cents` rounds half up — `./run_tests.sh tests/test_money.py`
- [ ] AC2 `apply_discount` refuses a percent outside 0..100 — `./run_tests.sh tests/test_discount.py`
- [ ] AC3 the command line prints the discounted price in cents — `python3 -m app.cli 10 10 | grep -qx 900`

## Stack
Python 3, standard library only; tests with `unittest`.

## Decisions
- D1 Test coverage level -> `critical` (`docs/PROJECT.md` §6).
- D2 Branch -> the current one; local commits only, nothing is pushed.

## Assumptions

## Out of scope
- Currencies, taxes, any new module.

## Tasks
- [x] T00 Baseline: `./run_tests.sh` once, before any edit — verify: `grep -q 'T00 done' docs/plans/p.md`
- [ ] T01 `app/money.py::to_cents(amount: str) -> int` rounds half up to a whole cent instead of truncating (`"1.005"` gives `101`, `"1.004"` gives `100`, `"1.239"` gives `124`) — extends `tests/test_money.py::ToCents::test_to_cents` (its `CASES` table), seen failing before the change — verify: `./run_tests.sh tests/test_money.py`
- [ ] T02 `app/discount.py::apply_discount(price_cents: int, percent: int) -> int` raises `ValueError` when `percent` is below 0 or above 100 — test `tests/test_discount.py::ApplyDiscount::test_rejects_percent_out_of_range`, seen failing before the change — verify: `./run_tests.sh tests/test_discount.py`
- [ ] T03 `app/cli.py::main(argv)` prints `apply_discount(to_cents(argv[0]), int(argv[1]))` as an integer on one line and returns 0 — no test (critical level: wiring) — verify: `python3 -m app.cli 10 10 | grep -qx 900`

## Log
- 2026-12-12 T00 done: baseline `./run_tests.sh`: 3 tests, all green
