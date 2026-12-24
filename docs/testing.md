# Testing

This file is the source of truth for how the project tests. Feature plans and issues do not carry test plans; a change to how we test goes here. Only a feature that is about testing (a new suite, a CI job) may plan tests in its own doc.

## Rule: fast iteration, big suites at release (owner decision 2026-12-15)

Iteration speed comes first. Between releases, a change runs only the fast checks for the parts it touches. The big suites run only before a release. A few bugs may get through between releases; the release run catches what it can.

- **Before every push:** `bash tools/pre-push`, or let the installed hook run it. It runs the fast checks for what changed (below).
- **Before a release:** `bash tools/pre-push --release` on each OS, then the [release checks](#release-checks).
- Tests are optional. Write one when it is cheap and saves time. New Playwright specs, screenshots and real-device checks are not needed per change.

## What `tools/pre-push` runs

It picks the groups from the files changed since `origin/master` (as a hook: since what the remote already has).

| Changed | Checks |
|---|---|
| `*.md`, `docs/` only | the docs tests (`test_doc_symbols.py`, `test_docs_index.py`, `test_code_doc_paths.py`, `test_line_endings.py`), a few seconds |
| `src/`, `tests/`, `pyproject.toml`, `uv.lock`, `tools/` | pytest with `-n auto -m "not slow"`, about a minute |
| `src/dpconfig/entrypoints/core_process/`, `tests/core_process/` | pytest and the app checks (the page's types and the fake follow the core's protocol) |
| `app/` but `app/src-tauri/` | `pnpm typecheck`, `depcruise` and `test` (Vitest) |
| `app/src-tauri/` | `cargo fmt --check`, `clippy`, `cargo test --lib` |
| `tools/pre-push` or any other path | every group above |

- `bash tools/pre-push --all` runs every group above.
- `bash tools/pre-push --release` runs every group plus the big suites: the `slow` pytest sweeps (`sync/test_msc_abort.py`, `device/test_save_abort.py`, `device/test_mirror_follows.py`), Playwright with the fake backend (`pnpm e2e`) and the light and dark screenshots (`pnpm shots --app`).
- As a hook, set `PREPUSH=all` or `PREPUSH=release`.
- A group (Python, app or Rust) that passed on exactly the same files in the last day, in any worktree of the clone, is not run again: a push right after `bash tools/pre-push` is quick. Any change to a file that Git does not ignore, committed or not, runs it again, and so do `--all` and `--release`.

pytest runs with `--dist worksteal` (`pyproject.toml`): with the xdist default, one worker got most of the slow Git tests and the others waited for it. The tests do not wait for the disk (`no_disk_flush` in `tests/conftest.py`), except with `DUCKYPAD_HW_TESTS=1`.

The heavy steps (pytest, Vitest, Playwright, clippy, `cargo test`) of all worktrees of a clone run one at a time, through `tools/in_turn.py`: two full suites at once each take several times as long, and on Windows can fail because no new process starts. A step that waits says so, and after 20 minutes it runs anyway. A push can wait for its turn longer than a coding agent's time limit for one command, so agents run it in the background. GitHub closes an SSH connection that is idle for minutes, and then the checks pass but nothing is pushed: `git config core.sshCommand "ssh -o ServerAliveInterval=20 -o ServerAliveCountMax=60"` keeps it open. To run a full suite by hand, take a turn too: `uv run python tools/in_turn.py python -m pytest -n auto -m "not slow"`.

No Python lint config (such as ruff settings) is in the repo, because the clean-python gate checks every Python edit.

## Beads workflow on Windows

When changing the Beads instructions, startup hooks (`.claude/settings.json`, `.codex/hooks.json`) or documented Beads version, run `pwsh -NoProfile -File tests/Test-Beads.ps1` from the repo root. This optional check needs PowerShell 7.3+, Git for Windows and Beads 1.4.0 through mise. Contributors without Beads can skip it.

The script uses synthetic issues, a local file remote, two temporary checkouts and four linked worktrees. It checks startup, filtering, ownership and sync. For Codex it runs only the hook's Windows command. Some checks reproduce behaviors the instructions guard against, including direct claims on blocked work. The script stops unless `bd --version` is 1.4.0. Before moving to a new version, recheck those assumptions, and check by hand that a claim whose 5-minute lease has expired stays assigned and still refuses another worker's claim. The script does not wait out a lease.

## Release checks

Run on the candidate commit, before tagging. GitHub Actions is disabled on the fork, so these are local.

1. `bash tools/pre-push --release` on Windows, on the linked Mac and on Linux (Linux checks are deferred, D15).
2. Fill the gaps in `app/e2e/COVERAGE.md` for the flows that changed since the last release, then run Playwright again.
3. Review the light and dark screenshots of the screens that changed (`app/shots-out/`).
4. [Build the packages](../app/README.md#release-packages) for each OS. Check the installers and match the [install notes](../app/release-notes.md) to the actual signing status.
5. On a pad with a separate backup: Connect, edit a profile, Save and check the result, then return the pad to its profile. The [device checklist](device-test-session.md) tracks the wider hardware checks and the bugs that still owe a device test (`bd list --label device`).
6. After tagging, create the draft release by hand and review its assets, checksums and updater manifest before publishing.

## Where the suites are described

- [tests/README.md](../tests/README.md): the Python suites, the fixtures and goldens, the `slow` and `hardware` markers, and how to install the hook.
- [app/README.md](../app/README.md): the app's Vitest, Playwright and screenshot tooling.
- [app/e2e/COVERAGE.md](../app/e2e/COVERAGE.md): which user flow has which end-to-end spec.
