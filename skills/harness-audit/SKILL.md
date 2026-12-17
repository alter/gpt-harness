---
name: harness-audit
description: Review project evidence for test cost, Python data processing, PostgreSQL, production readiness or output safety on request.
---
Use the requested scope. Inspect callers and existing guards. No production access or modifications.
A confirmed finding needs direct evidence. Print one header "Q1 BLOCK CONFIRMED" (or WARN,
PLAUSIBLE and the appropriate number) followed by "WHERE: file:line", evidence, impact and
a small fix. Report counterexamples and limits. For test and output safety audits write only
the specified report and requested labels.

- PostgreSQL. Q1 trace transaction lifetime, including implicit starts, waits, rollback and
  pool release. Q2 trace filter, order and join columns through migrations. Confirm estimates
  against declared scale. Distinguish an existing prefix index from an unrelated one.
- Bulk Python. Q1 identify interpreted loops over rows, distinguishing compiled kernels.
  Q2 compare peak live allocations with declared sizes, including copies and whole-file reads.
  Q3 check batch boundaries, stable order and memory under skew. Prefer bounded streaming.
- Production. Q1 inspect atomic deduplication and stable business keys for retries. Q2 multiply
  connection limits across replicas and workers against the shared database budget. Q3 check
  metrics and operating signals. Q4 trace client-visible secrets without printing values.
  Q5 check shutdown and recovery. Use declared facts rather than assumed deployment sizes.
- Output safety. In the selected task follow each DATA field from validation to consumers and
  inspect encoding and allowed URL schemes. Use harmless local unit tests only. No network,
  credentials, external targets or exploitation. Record findings and limits in ATTACK.md and
  set attack:failed for a confirmed defect. Never change verify or mark an incomplete audit passed.
- Test cost. Use available JUnit, timing and run history. Inspect duplicate behavior and
  assertions, isolation, order, real waits, resource count and cleanup. Confirm order dependence in
  disposable copies with focused probes. Record the exact measurements and unchecked risks
  in TEST-AUDIT.md in the requested reports directory. Do not remove tests or run a heavy suite.
