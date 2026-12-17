---
name: harness-verify
description: Independently verify a completed gpt-harness task only on explicit user request in a fresh session.
---
If this context wrote the implementation or tests, leave verify untouched and explain that verification
needs a fresh session. Read the original requirements, scoped exclusions, dependencies, outcome and
checks. Reproduce the relevant acceptance commands. Run reverse controls in a disposable copy.
For every numbered requirement include a path and line or command with exit status under
"## Requirement evidence" in VERIFY.md. Include "Verifier:", "## How to reproduce" and
"## What was not checked". Do not repair code or change thresholds. Only set verify:passed when
all required checks are evidenced. Defer heavy checks to milestone close and leave pending while
required evidence is missing. Record failures and validate tasks/check.py. Human acceptance stays human.
