# gpt-harness

gpt-harness configures Codex CLI for Python development. The main session manages the plan and writes code. Specialized agents can extract facts from large collections of sources, review changes, and help resolve conflicting evidence. Tasks and check results stay in your project so you can pick up where you left off in a new session.

## Balanced context trial

For a configured GPT-6.3 Astra root, run `./install.sh --no-checkpoint --balanced` and start a new Codex session. The trial sets automatic compaction to 180,000 tokens and limits individual tool outputs in history to 4,000 tokens. The root settings also apply if you switch models mid-session. The experimental Codex 0.180.0 feature `subagent_default_context_limits` keeps child agents on their models’ default context limits. An explicit false value blocks activation. Existing explicit limits prevent activation. Ordinary upgrades preserve the managed block. Use the printed backup with `python3 harness.py restore BACKUP_NAME` to roll back.

## Installation

You'll need Git, Python 3.11+, a POSIX shell, and a configured Codex CLI. We've tested the setup on macOS with Codex 0.179.0. Model availability depends on your account. Install pytest in your application's own environment to run its tests.

```sh
git clone https://github.com/alter/gpt-harness.git
cd gpt-harness
./install.sh
```

By default the installer checks [RTK](https://github.com/rtk-ai/rtk) with `--version` and `pipe --help`. It keeps existing binaries and settings. Use `./install.sh --no-rtk` to skip RTK setup, or add `--no-checkpoint` to skip both external tools. Dry runs only preview RTK setup.

| System | When RTK is missing |
|---|---|
| macOS | Homebrew runs `brew install rtk`. |
| Linux x86-64 and ARM64, including WSL | The installer verifies the official RTK OSS 1.4.0 musl archive against a pinned SHA-256 and installs the executable in `~/.local/bin`. Add this directory to PATH for direct shell use. |
| Windows with native Python and WinGet | Run `python harness.py install --no-checkpoint` with Python 3.11+. WinGet installs `rtk-ai.rtk`. You may need to reopen the terminal. |

If setup fails, the installer warns and the harness can use short plain-text excerpts. RTK telemetry is off by default. Installer probes disable it for their own process. No RTK hooks or shell profiles are added. Agents use stdin filters on saved logs and diff previews, retaining the original exit status and checking errors in the source. Restore leaves RTK installed.

The installer also installs [codex-checkpoint](#checkpoints-in-codex-cli) by default. Each run requires Git and access to GitHub. Installing a new revision also requires venv, pip, and access to PyPI. To make the `codex` command use the wrapper, run `./install.sh --checkpoint zsh` or `./install.sh --checkpoint bash`. To skip the wrapper, run `./install.sh --no-checkpoint`. The installer handles the checkout for you.

Open a new Codex session and review the five `gpt-harness-runtime` entries in `/hooks`. Codex skips each hook until you approve it. See [hook setup and live test results](docs/runtime.md) for details. The installation applies to all projects under your user account. Run `./install.sh --dry-run` to preview changes.

| Location | What changes |
|---|---|
| `$CODEX_HOME/config.toml` | The first installation sets the default model to `gpt-6.2-sol` and reasoning effort to `medium`. If the `agents` table is missing, the installer adds one with a limit of four concurrent child threads per session. It preserves an existing table and stops if agents are explicitly disabled. |
| `$CODEX_HOME/AGENTS.md` | The installer adds the [execution contract](examples/project/AGENTS.md) between the gpt-harness markers and preserves text outside the block. |
| `$CODEX_HOME/hooks.json` and `gpt-harness/runtime-<hash>.py` | Hooks enforce command and delegation limits and collect local statistics. Run `python3 harness.py report` to view them. |
| `$CODEX_HOME/gpt-harness/statusline.py` | A local provider displays [color-coded usage limits](#color-coded-usage-limits). |
| `$CODEX_HOME/agents/` | Four TOML files define the agent roles. |
| `~/.agents/skills/` | Five skills use the `harness-` prefix. |

`CODEX_HOME` defaults to `~/.codex`. The installer preserves permissions, trusted projects, existing MCP servers, authentication settings, and plugins. If an unrelated file already occupies an agent or skill path, installation stops before writing any changes.

After updating this repository, run `./install.sh` again. Upgrades preserve your model and reasoning effort and skip identical files. Use `./install.sh --reset-model` to switch back to Sol with medium effort. Project rules and session settings can override global settings.

## Color-coded usage limits

The footer stays on one line. Narrow terminals may clip trailing fields. Git runs in the background, so the branch can appear on a later refresh. The provider caches the result for three seconds.

The installer registers `$CODEX_HOME/gpt-harness/statusline.py` as a local MCP server named `local-limits`. Restart Codex CLI to see the new status line. It uses a fixed set of fields showing the model, reasoning effort, remaining context, tokens used, available limits, and Git branch.

Both `5h` and `weekly` show **how much of your allowance remains**.

| Remaining | Color |
|---|---|
| Above 20% | Green |
| 11–20% | Orange |
| 0–10% | Red |

The installer respects an explicit provider selection, including `default`. It skips registration if the server name is taken or status line extensions are disabled. To return to the built-in fields, choose **Default status line** in `/statusline`.

## Checkpoints in Codex CLI

[codex-checkpoint](https://github.com/alter/codex-checkpoint) helps you continue in the same chat after context compaction. The installer leaves shell profiles untouched unless you specify a shell.

| Command | Result |
|---|---|
| `./install.sh --checkpoint zsh` | Adds a `codex` function to `~/.zshrc` or to `$ZDOTDIR/.zshrc` if you export `ZDOTDIR`. |
| `./install.sh --checkpoint bash` | Adds a `codex` function to `~/.bashrc`. For login shells, check that your Bash profile sources this file. |
| `./install.sh` or `./install.sh --checkpoint` | Installs or updates the wrapper and leaves shell profiles unchanged. |
| `./install.sh --no-checkpoint` | Skips wrapper installation and updates. Preserves any existing installation and launch settings. |
| `./install.sh --checkpoint zsh --dry-run` | Previews changes without contacting GitHub or writing files. |

On each wrapper installation or update, the installer uses `git ls-remote` to find the latest commit on the default branch of codex-checkpoint on GitHub. If that commit has no local environment yet, pip installs it from Git. You'll need Python with venv and pip and a version of Codex CLI that supports `--remote`.

The installer reuses environments under `~/.local/share/gpt-harness/checkpoint/<commit>`. Run `./install.sh` again to pick up a newly published revision. If GitHub is unavailable, installation fails. Use `--no-checkpoint` to work offline.

The `current` symlink switches to the new revision only after the installer verifies that it starts. Existing working copies and previous environments stay in place. If an interrupted installation leaves an `Unmanaged or incomplete environment` error, make sure the installer has stopped, rename the directory named in the error, and try again.

Open a new terminal and run `type codex`. An existing alias or function takes precedence. Once the shell integration is active, `codex` and `codex resume --last` run the wrapper. Use `command codex` to run the original CLI. You can also launch the wrapper from any directory without editing your profile.

```sh
"$HOME/.local/share/gpt-harness/checkpoint/current/bin/codex-checkpoint" resume --last
```

The wrapper handles new interactive CLI sessions and forwards commands such as `codex exec` to the original CLI. The active agent saves progress and requests compaction. Recovery after manual `/compact` or automatic compaction requires [additional hooks](https://github.com/alter/codex-checkpoint#enable-recovery-for-manual-and-automatic-compaction). To enable them, run `~/.local/share/gpt-harness/checkpoint/current/bin/codex-checkpoint-hooks install` and review `/hooks`. Replace `install` with `uninstall` to disable them.

To disable the wrapper, remove the block from `# gpt-harness checkpoint begin` through `# gpt-harness checkpoint end`, including both markers, and open a new terminal. In the current Zsh or Bash session, run `unset -f codex`. The installer backs up an existing profile alongside the original before editing it. Shell profiles and wrapper environments are outside the scope of `harness.py restore`.

## Agent roles

| Role | Model | When to use it |
|---|---|---|
| Main session | Sol 6.2 medium | Everyday tasks, implementation, testing, and coordination |
| [implementer](examples/project/.codex/agents/implementer.toml) | Sol 6.2 medium | When you ask to delegate one task with a defined set of files the agent may edit |
| [extractor](examples/project/.codex/agents/extractor.toml) | Luna 6 low | Extracting facts from a large set of independent sources |
| [reviewer](examples/project/.codex/agents/reviewer.toml) | Sol 6.2 high | Reviewing a complete behavior change |
| [advisor](examples/project/.codex/agents/advisor.toml) | Astra 6.3 xhigh | Resolving conflicting evidence after diagnosis |

Run `python3 harness.py report --agents` from the clone to rank child agents by uncached input. Each row combines follow-ups and shows request count, peak input, cache hit percentage, output, and elapsed time including idle periods. Use `--since` with a Unix timestamp to narrow the window. See [report fields](docs/runtime.md#agent-usage) for incomplete records.

The model instructions describe when to delegate. They don't guarantee that an agent will run. Subagents inherit the parent's permissions. The advisor has shell access, apps, and plugins disabled but shares the parent's filesystem sandbox. Run `codex debug models` to list available models.

## Your first project

You can start with everyday tasks immediately. To set up a task tree, run this command once from the gpt-harness directory, passing the path to an existing project.

```sh
python3 harness.py init ../my-project
```

The command adds a `docs/PROJECT.md` template, missing documents and validators under `tasks/`, and scripts for project checks, changed files, coverage, and pytest summaries. It preserves existing files and skips the [sample tasks](examples/project/tasks/10-import).

If you initialized the project with an earlier version, `init` keeps the old validators. Compare them with the files in `examples/project/tasks` and `examples/project/scripts`. The overnight controller uses the checks from its own gpt-harness checkout.

Try these prompts in a new Codex session in the target project.

- `$harness-audit Review test duration and isolation using the latest reports. Write TEST-AUDIT.md.`
- `$harness-plan Plan the first CSV import milestone. Repeated imports must not create duplicates. Fill in GOAL, assign roles, and write the plan.`
- `$harness-run Execute the agreed plan in tasks/10-import/01-dedup/PLAN.md to completion.`
- `$harness-diagnose Find out why test_replay fails and suggest the smallest check that would test your hypothesis.`
- `$harness-verify Check tasks/10-import/01-dedup against the original requirements.` The project owner should start this check in a separate session that didn't write the code or tests.

The [protocol](examples/project/tasks/PROTOCOL.md) and [task format](examples/project/tasks/README.md) are based on cc-harness. Each phase, task, and subtask has its own `task.txt` and `labels.txt`. A label identifies the milestone. The same directory holds `PLAN.md`, `NOTES.md`, `BLOCKED.md`, `VERIFY.md`, and related artifacts. Run `python3 tasks/check.py` from the project root to validate the structure. The task tree tracks completion and independent verification separately.

## Stopping automatic goal continuations

Use `$harness-run` alone for a single plan run. An active Codex `/goal` can continue across turns even after the plan is marked done or paused. Check the current goal before switching milestones. To stop it, say “Pause the current Codex goal now” and verify the returned status in `/goal`.

For unattended work, specify the milestone and stopping conditions in the goal itself. For example, “Work only on M1. Pause this goal as soon as owner approval is required or the next task belongs to another milestone.”

### Set a token budget for new goals

To limit each new goal to **1,000,000 tokens**, add the following to `$CODEX_HOME/config.toml` (usually `~/.codex/config.toml`) and restart Codex CLI. If `[goals]` already exists, update the key in that section.

```toml
[goals]
max_goal_token_budget = 1000000
```

Codex uses this [setting](https://developers.openai.com/codex/config-schema.json) as both the default and the maximum budget for each new goal, including goals started with `/goal`. A goal can use a smaller budget. When the budget runs out, Codex stops the goal and reports `budget_limited`.

Existing goals and ordinary chat turns are unaffected. The gpt-harness installer preserves this setting and leaves it unset if absent.

## Testing

Prioritize regressions, complex state transitions, and critical operations. Use coverage as a diagnostic. For local checks, select a single test or file, for example `python scripts/pytest_summary.py tests/test_importer.py::test_replay`. The wrapper saves a log and XML report in a temporary directory and returns a short summary. Check the summary for sensitive information before sharing it.

When selecting a whole file, exclude heavy tests yourself. Run them at the end of the milestone. In format 2, the validator rejects the label combination `[fast, heavy]`.

## Unattended runs

From the gpt-harness directory, point the controller at an agreed plan in a trusted Git project. **This command starts real Codex sessions and consumes your account quota.**

```sh
python3 night.py ../my-project/tasks/10-import/01-dedup/PLAN.md --max-runs 4
```

You can also pass the directory containing `PLAN.md`. The [plan template](skills/harness-plan/SKILL.md) uses a status of `draft` or `running` and numbered entries with a `verify` field. Each process runs in `workspace-write` mode and receives only the selected plan as its assignment.

The agent records reversible assumptions, skips blocked tasks, and continues with independent work. If human input is required and no other work remains, the plan enters the `paused` state. After resolving the blocker, set the status back to `running` and rerun the command.

The controller records the requirements before the first run. Each `verify` entry can specify an artifact check or name a command from an external allowlist. The controller never executes arbitrary commands from Markdown. See [running the controller, recovery, and limitations](docs/operations.md).

## Backup and restore

Before making changes, the installer backs up affected files under `$CODEX_HOME/gpt-harness/backups/<ID>/`. The `manifest.json` file lists paths and checksums. Backup filenames correspond to zero-based positions in that list. **Keep this directory private.** It may contain local settings and secrets.

Replace `BACKUP_ID` with the ID printed during installation. To remove the harness after several upgrades, restore each backup in reverse chronological order, starting with the newest.

```sh
python3 harness.py restore BACKUP_ID
```

The restore command first backs up the current state. It removes files created by that installation and restores the originals it changed. Files that the installer backed up but left untouched stay as they are. This preserves later `/hooks` approvals when the installer left `config.toml` unchanged.

If a file changed again after the installer modified it, the restore command stops before writing anything. Save the newer changes separately and compare them with the backup before merging manually. Restoring a backup leaves project tasks intact. If CLI validation fails during installation, the installer attempts to restore the original state while preserving concurrent edits.

## Validation and design

`python3 selftest.py` checks installation and rollback in a temporary profile, role and skill discovery, project validators, budgets, reports, and overnight execution. `python3 agenttest.py` builds 16 test repositories and checks the review scoring rules. Both commands run without making model requests. Use `--live` to opt into live experiments.

[Changelog](CHANGELOG.md) · [Operations guide](docs/operations.md) · [Initial audit of revision 5810e69](docs/audit/README.md) · [Model and cost research](RESEARCH.md) · [Architecture and comparison with cc-harness](DESIGN.md) · [MIT license](LICENSE)
