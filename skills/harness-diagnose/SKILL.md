---
name: harness-diagnose
description: Investigate a nontrivial failing check in a gpt-harness project before retrying.
---
Record the exact command, exit status, relevant versions and earliest useful failure.
Compare against the baseline. Keep large logs outside the working tree. Narrow to the smallest
reproduction. State a falsifiable cause and supporting observation. Only retry after a relevant
change or new evidence. For unresolved conflicting explanations the root may explicitly delegate
to advisor with a fresh context and a sanitized evidence summary. Validate its proposed check.
Return the root cause, smallest fix and targeted regression check, or name the missing evidence.
