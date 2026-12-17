---
status: done
---
## Decisions
Use native Codex hooks. Keep telemetry private. Preserve existing settings and role overrides.
## Assumptions
Use bounded live runs on disposable fixtures only. No host reboot or production access.
## Tasks
- [x] T01 Protect commands and measure children — verify: runtime-tests
- [x] T02 Recover interrupted executions — verify: night-tests
- [x] T03 Check live costs and overnight runner with temporary repositories — verify: test -s docs/runtime.md
## Log
- T01. The live extractor used Bash. The parent and child accounted for five requests. A zero budget denied a real spawn. Installer tests verified mixed hooks, idempotence and rollback.
- T02. Regression probes first failed on child crash and restart after done. All 24 night tests passed, including invalid results on restart. Controller restart requires invoking the same command.
- T03. See docs/runtime.md for live measurements and limits. Real Codex produced the fee module, passed external acceptance and closed the disposable plan.
- Review. Reproduced stale evidence, invalid token estimates, duplicate registrations and comment-only tests. Fixed all four, independent reviewer rechecked the fixes. Final python3 selftest.py passed 194 tests versus 179 in the preceding milestone. Ruff passed.
## Leftovers
- keep — installed runtime and hook definitions in the local profile, pending user trust.
- evidence — private installer backup and activity database outside the repository.
- keep — runtime.py, tests/test_runtime.py, tests/agentcases/lean-default/behavior.sh and docs/runtime.md in this repository.
