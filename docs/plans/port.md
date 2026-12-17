---
status: done
---
## Decisions
Keep user configuration and previous backups. Keep expensive suites at milestone close only.
## Assumptions
No automatic publication, paid model benchmark or deletion of user files.
## Tasks
- [x] T01 Reject false completion, validate outcomes and task evidence — verify: python3 -m unittest tests.test_night
- [x] T02 Restore project checks, test budgets, milestone runner and integrity controls — verify: python3 -m unittest discover -s tests
- [x] T03 Bound retries and preserve night checkpoints — verify: python3 -m unittest tests.test_night
- [x] T04 Exercise agent behavior, scoring and install — verify: python3 selftest.py
## Log
Baseline in docs/audit. Three false completions and a gate with missing evidence.
- T01. All three audit probes now return nonzero. Both missing evidence sections, missing gate report and unfinished dependency are rejected.
- T02. The isolated checkout passed all 179 tests under python3 selftest.py including all 84 adapted task-tree tests. Retained the stricter heavy-test rule. Added regression cases for stale XML, red test reports and untracked Python inputs.
- T03. Tested timeout, competing process, transient exit, paused state, retry cap, pending work, altered criteria and restart with a changed contract. Independent review found three more edge cases, reproduced before fixes and checked again.
- T04. Assembled 16 fixture repositories offline. Checked positive, missing and decoy judgments plus simulated CLI usage. No live model comparison or overnight workload was executed. After the full run, tested installer-only update preserving manually selected model and effort. Five skills and four roles discovered by Codex CLI 0.178.0.
## Leftovers
