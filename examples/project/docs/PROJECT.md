---
intake: not started
---
# PROJECT

Single source of truth for what this project is, what it contains, and what the agent may decide alone. `/plan` reads it before every task. Cells hold `_unanswered_` until asked, `n/a` when not applicable.

## 1. Identity

| Question | Answer |
|---|---|
| Name / slug | _unanswered_ |
| Repository | _unanswered_ |
| Other agents or people working in this repo | _unanswered_ |
| Stack (from the machine, with versions) | _unanswered_ |

## 2. Goal

| Question | Answer |
|---|---|
| What must work end to end first | _unanswered_ |
| What the first version must NOT do | _unanswered_ |

## 3. Capability ledger

One state per row: `included` (present, expected to work) · `available` (partly there; note says what is missing) · `absent` (not part of this project; build only on request) · `removed` (deleted on purpose; restore only on request). No row means `absent`.

| Capability | State | Note |
|---|---|---|

`$harness-plan` fills this from the repository. What counts as a capability depends on what the repository is; take the rows that apply, add the ones that are missing, and drop the rest:

- **Service / web or mobile backend**: accounts and sign-in, persistent storage, file uploads, payments, admin and roles, background jobs, notifications (email, push), real-time, external integrations, a model or LLM call.
- **Library / SDK**: the public API surface, supported runtimes and versions, optional extras, plugins or hooks, a CLI entry point.
- **Command-line tool**: commands and subcommands, config file, network access, writing outside the working directory, self-update.
- **Infrastructure as code**: environments (dev/stage/prod), the resources each module creates, state backend, secrets handling, destructive operations.
- **Host or fleet configuration** (ansible, shell, dotfiles): the hosts or groups touched, services it installs or restarts, users and keys it manages, firewall rules.
- **Data pipeline / ML**: sources, outputs, schedules, models trained or served, evaluation gates.

## 4. Decided by the agent — never asked

Defaults; extend per project. The agent makes these calls, records them under a plan's `## Assumptions`, and explains them in one line.

- File layout, naming, formatting; modular code — no single giant file, modules split by responsibility.
- Library choice when the repo already uses one for the purpose; standard library over a new dependency.
- Test shape: unit for pure rules, integration through real boundaries for shared behavior, end-to-end only for the minimal happy path. Never test wording or layout.
- No speculative layers, base classes or options; the existing structure of the repository is followed, not replaced by a preferred one.
- Scope of validation for a change: the narrowest stable check that proves it, plus directly coupled risks.
- Isolation of parallel copies: ports, Compose project names, test databases and temporary directories are derived from the checkout path, so two worktrees never collide; test databases end in `_test`.
- Which docs to update when behavior, contracts, setup or operations change.

Further defaults by kind of repository — keep the lines that fit, delete the others:

- *Service*: local services via Docker Compose, never native installs; one service unless a measured limit says otherwise; no CQRS or event bus without a measured need.
- *Library*: no new runtime dependency without a decision here; public API changes follow the project's versioning policy.
- *Infrastructure / host configuration*: every change is shown as a plan or dry run (`terraform plan`, `ansible --check --diff`, `nginx -t`) before it is applied; apply is in the "must become BLOCKED" column below.

## 5. Unattended policy

| May run alone | Must become `[!] BLOCKED` |
|---|---|
| tests, lint, type check, local builds | production deploy |
| migrations against local/dev databases | payments, money movement |
| commits on the current branch | deleting user data, dropping tables |
| reading docs and public web | sending email/messages to real users |
| _unanswered_ | new paid dependency or service account |

| Question | Answer |
|---|---|
| A non-production target is recognised by (database name, kube context, workspace, profile, host group) | _unanswered_ |

Commands that need the owner, as prefixes; `git-guard` refuses them in every session:

```deny
```

## 6. Gate checks

Two tiers. The harness runs what is declared here and nothing else; a tool the project does not list is not run.

### Fast tier

Commands that must exit 0 when a plan closes and before a push or a deploy; `T00` runs them once as the baseline. Each runs through `python3 pertask/cli.py record --plan <plan> -- <command>`: `python3 pertask/cli.py status` exits non-zero while one has not run on the tree as it is, and a green run on an unchanged tree is not repeated. Unit tests, linters, type checks and the integration tests the project wants at every close; anything heavier belongs to the full tier. None of this set runs before a single `[x]`: a task runs its own check and the unit tests of the touched module, by the row `Unit tests of one module` below.

```
_unanswered_
```

### Full tier

Run only at the end of a milestone, never before a single `[x]`: the whole suite, mutation testing, fuzzing, long integration. The runner does not stop at a failing command; it reports every one. A red full run holds the milestone; surviving mutants become tasks and do not hold it.

```
_unanswered_
```

A command may carry attributes on a `#:` line directly above it. Keys: `budget` (`40m`; over it the command is stopped with its children and reported `timeout`; without it, twice the last passing time), `expect` (a postcondition on the result; exit 0 with a failed `expect` is `empty`), `report` (JUnit XML the command writes), `list` (a command that lists the tests without running them — `pytest --collect-only -q`, `go test -list .`, `cargo nextest list`, `jest --listTests`), `shards` and `parallel` (the command uses `{shard}`/`{shards}`; shard 1 runs alone first and the rest start only after it passed its budget, its `expect` and its census), `repeat` with `reason` (a declared repetition; anything else that runs a test twice is a duplicate), `mem` (`512M`, `2G`; the peak of the command's process group is sampled every half second, over it the command is stopped and reported `mem`, which holds a milestone; without it, 75% of the machine's RAM), `leftover` (a command printing one number — databases, temp dirs, containers named by tests — counted before and after; growth is a finding). With `report` and `list` the run is censused: each test ran exactly once, every listed test ran, shards are disjoint. `{shard}` counts from 1, `{shard0}` from 0 — tools differ, check yours.

Census attributes belong on **test-runner** commands only, and `list=` must list exactly the selection the command runs (`pytest -m slow` pairs with `pytest --collect-only -q -m slow`, not with the whole suite). A mutation run executes the tests many times on purpose and reports mutants, not test cases: give it `budget`, `expect` on its own result files and `shards`, never `report`/`list`.

```text example-full-tier
#: budget=20m mem=2G shards=4 parallel=4 report=reports/junit-{shard}.xml list="pytest --collect-only -q" leftover="psql -Atc \"select count(*) from pg_database where datname like 'test_%'\""
pytest --splits {shards} --group {shard} --junitxml=reports/junit-{shard}.xml
#: budget=60m shards=8 parallel=4 expect="cat mutants-{shard}/mutants.out/caught.txt mutants-{shard}/mutants.out/missed.txt mutants-{shard}/mutants.out/timeout.txt | grep -q ."
cargo mutants --shard {shard0}/{shards} --baseline=skip --output mutants-{shard}
```

The first line uses pytest-split (`--splits N --group k`, groups from 1 — https://jerry-git.github.io/pytest-split/); the second cargo-mutants (`--shard k/n`, k from 0; `caught.txt`/`missed.txt`/`timeout.txt` in `mutants.out` — https://mutants.rs/shards.html, https://mutants.rs/mutants-out.html). Replace both with your project's own tools.

| Question | Answer |
|---|---|
| How a test is marked full-only here (marker, build tag, `#[ignore]`, a directory, a separate command) | _unanswered_ |
| Fast tier wall time at `T00`, seconds, from the run | _unanswered_ |
| Unit tests of one module (the command, `{path}` for the file or package) | _unanswered_ |
| Product code paths | _unanswered_ |
| Test paths | _unanswered_ |
| Full tier budget, minutes, whole run (over it: a finding, and `suite audit` is due) | _unanswered_ |
| Audit: run in another order (a command, for `suite audit`; e.g. `pytest -p random_order`, `go test -shuffle=on`) | _unanswered_ |
| Audit: run in parallel (a command, for `suite audit`; e.g. `pytest -n 4`, `go test -p 4`, `cargo nextest run`) | _unanswered_ |
| Audit: isolation between parallel workers (a command that runs two workers and fails when one sees the other's data) | _unanswered_ |
| Audit: calls to the external resource per test (a command printing `<test id> <count>` lines; PostgreSQL: `pg_stat_statements` deltas or driver tracing) | _unanswered_ |

The module row is what a task runs before its mark (`pytest {path}`, `go test ./{path}/...`, `cargo test -p {path}`, `jest {path}`).

Baseline accepted as-is (pre-existing failures tolerated): _unanswered_

Test coverage level: how much of the code owes a test. `critical` is the default, and it is what applies
when this row is absent.

- `critical` — a test for a behaviour change in critical code (money, access rights, anything that can
  lose or corrupt data, the project's own non-trivial logic) and for every fixed bug. A call into a ready
  SDK or library, wiring, configuration and layout get none. No coverage ratchet: its command is not in
  the list above and the coverage rows below hold `n/a (level critical)`.
- `standard` — a test for every behaviour change. The ratchet (`python3 scripts/coverage_gate.py --run`)
  runs at `T00` and when the plan closes.
- `release` — as `standard`, and `test planning` brings what is still uncovered under test by a list the owner
  agreed to. The ratchet is in the list above and runs with the gate checks.

The level is raised by changing the row, or through `test planning`, which reads the code and the existing tests,
proposes what to cover and writes after agreement. The floor lives in `.coverage-gate.json` and rises on
its own; lowering it is a decision recorded here, with a date and a reason, and never a way to make a
check pass.

| Question | Answer |
|---|---|
| Test coverage level (critical / standard / release) | critical |
| Coverage command | _unanswered_ |
| Report format (`coverage-py` / `json-summary` / `cobertura` / `lcov` / `go`) | _unanswered_ |
| Floor today (from the tool, not from memory) | _unanswered_ |
| Areas deliberately left uncovered, and why | _unanswered_ |

## 7. Delivery

| Question | Answer |
|---|---|
| Commit per task or per plan | _unanswered_ |
| Branch policy | _unanswered_ |
| Who reviews before merge | _unanswered_ |

## 8. Disclosure required by the receiving repository

Read the target's `CONTRIBUTING.md` / `AGENTS.md` before filling this in; the answer belongs to them, not to us. `none` means the repository asks for nothing and nothing is volunteered. A wording means it is inserted verbatim into the pull-request body. `_unanswered_` blocks opening a pull request there.

| Target | What it requires | Wording to use |
|---|---|---|
| this repository | _unanswered_ | _unanswered_ |

Whatever this says, a direct question from a person is answered by the owner, not by the session, and the session never writes in his voice outside this machine.

## 9. Owning docs

Read before working in the area. Use the nearest AGENTS.md to link the relevant runbook.

| Area | Document |
|---|---|
| _unanswered_ | _unanswered_ |

## 10. Fingerprint

The signal files of the repository when this file was last reconciled with it: manifests, lint/test/type configs, build and CI files, container files, test and migration directories. `scripts/project_check.py` compares it with the repository and reports what appeared or disappeared since; a new line inside a manifest is not a change of this kind. After reconciling (`$harness-plan refresh`), run `python3 scripts/project_check.py --refresh-fingerprint`.

```fingerprint
```

## 11. Production

Asked only of a service that is deployed. `none` in the first row means the repository never deploys: every other row then holds `n/a` and nothing more is asked; a repository with a queue and no target records the storage class and the idempotency key in the plan's `D<n>` lines instead. `/prod-check` compares these rows with the code and the configuration, and a production deploy task does not start while a cell here is still unanswered. `nothing yet: <reason>` is an answer for the cache row.

| Question | Answer |
|---|---|
| Production target (`none` when the repository never deploys) | _unanswered_ |
| Front server: connections accepted at once, and what the next one gets | _unanswered_ |
| Instances, and workers per instance | _unanswered_ |
| Application pool per worker: size, overflow, timeout | _unanswered_ |
| Database: connection limit, reserve, pooler | _unanswered_ |
| Storage classes in use, and why each | _unanswered_ |
| Idempotency key: where it is generated, where it is enforced | _unanswered_ |
| Cache: what, where, how it is invalidated | _unanswered_ |
| Metrics endpoint, and what scrapes it | _unanswered_ |
| Public entry points; what is private; outbound access of the backend | _unanswered_ |
| Backups: what, how often, date of the last tested restore | _unanswered_ |
| Migrations tool | _unanswered_ |
| Second instance: how it is added, what state is local | _unanswered_ |
| Load: measured or declared | _unanswered_ |
