# Goal

An import can be retried after interruption without duplicating records.

**Gate 1 — `10-import/02-replay` (milestone M1).** Import twice against a real test database and confirm one row per external id.

| Milestone | Outcome | Entry |
|---|---|---|
| **M1** | Safe replay | now |

## Signs that we are getting closer

- A closed task removes uncertainty about one of the gate questions, rather than
  increasing the amount of work done.
- Every number in the documents came from a measurement and carries its source.
- Rejected decisions are recorded together with the reason.

## Signs that we are NOT getting closer

- "N tasks closed" reported as progress.
- A report ahead of its check: something declared done that does not reproduce
  from a clean state.
- A run that has never been red.
- A check that is green by construction: the data is chosen so the defect cannot
  appear.
- Work on a later milestone before an earlier one.
