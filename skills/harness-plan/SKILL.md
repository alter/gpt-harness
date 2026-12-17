---
name: harness-plan
description: Prepare an explicit gpt-harness task tree or resumable implementation plan when requested.
---
Read docs/PROJECT.md, tasks/README.md, GOAL.md, PROTOCOL.md, ROLES.md and DECISIONS.md if present.
For a new project identify real entry points, project commands, critical behavior and excluded areas.
Ask only unresolved scope questions before finalizing a plan. Record decisions and assumptions.
Create phase and task directories with task.txt and labels.txt as specified in tasks/README.md.
Prefer format:2 for new implementation work. Keep phase vocabulary, gates and milestones current.
Split only when interfaces are stable, writes disjoint and each part independently testable.
Define the contract before parallel parts, then assembly. Never invent evidence or mark a gate passed.
Use a single PLAN.md inside the selected task (or docs/plans/<slug>.md for a standalone plan).
Start with the following shape. Replace examples with concrete commands and outcomes.

```md
---
status: draft
---
## Decisions
## Assumptions
## Tasks
- [ ] T01 Implement the agreed outcome — verify: exact narrow check
## Log
## Leftovers
```

Reserve long tests for a milestone gate. Validate the tree with python3 tasks/check.py.

In a freshly initialized project complete docs/PROJECT.md and its capability ledger before a
night run. Identify the agreed fast and full tiers and policy for external effects. Keep full
tests for milestones. Run python3 scripts/project_check.py --refresh-fingerprint and then
python3 scripts/project_check.py. Do not mark intake completed with unresolved placeholders.
Night plans use "test -f relative/path", "test -s relative/path", "test -d relative/path" or
the exact name of an owner-supplied check. Use a unique T-number for every checkbox in Tasks.
