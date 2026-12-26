# gpt-harness changelog

## Unreleased

### Changed

- New installations allow four concurrent subagents per session, up from two. Existing agent settings are preserved. To raise the limit, set `max_concurrent_threads_per_session = 4` under `[agents]` in `$CODEX_HOME/config.toml` and start a new session.

## [0.3.0](https://github.com/alter/gpt-harness/releases/tag/v0.3.0) — 2026-12-26

### Added

- The installer now checks for RTK and installs it when missing. It uses Homebrew on macOS, a SHA-256-verified archive on x86-64 and ARM64 Linux, and WinGet on Windows. It preserves existing settings and warns if RTK setup fails. Use `--no-rtk` to skip setup. Restoring a harness backup leaves RTK installed.
- Run `./install.sh --no-checkpoint --balanced` to try earlier context compaction with GPT-6.3 Astra as the main model. The trial sets a 180,000-token compaction threshold and a 4,000-token history budget per tool result. The experimental `subagent_default_context_limits` feature in Codex CLI 0.180.0 keeps child agents on their models’ default context limits.
- Run `python3 harness.py report --agents` to rank agents by uncached input using the existing activity log. The report includes cache hit percentage, peak input, output tokens, request counts, missing usage records, and elapsed time including pauses.

### Changed

- The main agent handles small fixes by default. Sol reads targeted excerpts, stops at acceptance, and reports a blocker after two attempts without progress. Follow-up checks focus on reported defects. Agents can use `rtk pipe` for large logs and diff previews and check failures against the original output. To update the instructions, run `./install.sh --no-checkpoint` and open a new Codex session.
- The full changelog and the project rules for future entries are now in English. The README links to the agent report fields using an English anchor.

## [0.2.2](https://github.com/alter/gpt-harness/releases/tag/v0.2.2) — 2026-12-25

### Added

- The README explains how to set a 1,000,000-token budget for each new Codex goal, including goals created with `/goal`. To opt in, set `max_goal_token_budget = 1000000` under `[goals]` in `config.toml` and restart Codex CLI. The installer leaves this setting unchanged. Existing goals keep their budgets.

## [0.2.1](https://github.com/alter/gpt-harness/releases/tag/v0.2.1) — 2026-12-25

### Changed

- Translated the root README into English. Installation and upgrade commands stayed the same.

### Fixed

- The harness checks the active Codex goal when a milestone resumes automatically. Completing a plan leaves the goal active. Before switching milestones, check `/goal` and explicitly ask Codex to pause the previous goal.
- The status line no longer waits for Git and handles incomplete startup data. The branch appears on the next refresh. Narrow screens may truncate the last fields. To apply both fixes, run `./install.sh --no-checkpoint` and open a new Codex session.

## [0.2.0](https://github.com/alter/gpt-harness/releases/tag/v0.2.0) — 2026-12-20

### Added

- Codex CLI colors the remaining five-hour and weekly allowances green above 20%, orange from 11% through 20%, and red at 10% or below. Run `./install.sh` and restart Codex CLI. The installer preserves an explicitly selected provider. Tests cover the thresholds, reinstallation, and rollback.
- By default, `./install.sh` installs codex-checkpoint in an isolated environment. Each run checks the latest commit on the default branch via GitHub and prints the wrapper revision. New revisions require venv, pip, and access to PyPI. Use `--no-checkpoint` to skip setup. To enable the wrapper for `codex` in new terminals, use `--checkpoint bash` or `--checkpoint zsh`. The installer backs up the existing profile and leaves shell settings unchanged by default.

### Changed

- Removed the limit of 12 agent launches per session. By default, the same role can receive the same assignment three times in 10 minutes. Tests cover long sessions, retries, and expiration of the window. `GPT_HARNESS_MAX_AGENTS` now controls this retry limit. Zero still disables launches. Run `./install.sh`, start a new Codex process, and review hook trust in `/hooks`.

## [0.1.0](https://github.com/alter/gpt-harness/releases/tag/v0.1.0) — 2026-12-17

Initial release for Codex CLI 0.178.0. To install or upgrade, run `./install.sh`, start a new Codex process, and review all five hooks in `/hooks`.

### Added

- An installer with dry runs, backups, and rollback. The `harness.py init` command creates the project structure.
- Four agent roles and five skills for planning, execution, diagnosis, auditing, and independent verification.
- A task tree with dependencies, labels, artifacts, and separate execution and verification states.
- An overnight controller with worktree locking, checkpoints, bounded retries, and external acceptance checks.
- Pytest summaries, test timing, full milestone runs, integrity checks, and temporary file cleanup.
- Five Codex hooks for command protection, agent launch limits, and tool usage tracking. Run `python3 harness.py report` to see token usage for the main session and its agents.
- Offline installer and workflow tests, separate live model experiments, and guidance on choosing a model for Python.
- A changelog and a requirement to update it in every project commit.

### Changed

- Upgrades preserve the selected model and reasoning effort. Run `./install.sh --reset-model` to return to Sol 6.2 medium.
- The `lean-default` scenario scores behavior, test quality, and reporting separately. Tests must detect a lost cent when splitting an amount.

### Fixed

- The overnight controller rejects completion without a result, changes to acceptance criteria, and attempts to close unfinished tasks. After an interruption during acceptance, the controller checks the result again without another model call.
- Restore skips files the installer backed up but left unchanged. This preserves later trust approvals in an untouched `config.toml`.
- If SQLite fails, ordinary commands continue to run and command restrictions remain active. Agent launches are blocked when the counter is unavailable. The report exposes `last_storage_error`. Missing events cannot be recovered.
- The installer keeps previous hook versions available to open sessions. Resume in a new Codex process to use the updated hooks.
