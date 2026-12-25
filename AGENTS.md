# duckyPad Configurator: agent rules

This is fork `msetsma/duckyPad-Configurator`. Push to `origin`, never to `upstream`. The owner uses a duckyPad Pro. History is in `docs/archive/`; read it only when a task needs it.

## Scope

- Keep every feature: 2020 (HID), Pro (MSC), local folder, backups, import/export, user header, stdlib, encoders, expansion modules, update checks. Keep every platform: Windows, macOS, Linux and their packaged builds. Never narrow one to simplify a change.
- Open work, its order and who works on it are in beads (`bd`). Read [.beads/PRIME.md](.beads/PRIME.md) before you start. Without `bd` or an issue database, skip the beads steps and describe the bug or feature in the pull request. Fix a bug that risks data loss first.
- Keep no bug list, feature list or status in markdown. B and F numbers in code, tests and commits are old IDs: `bd search B71`, else `docs/archive/`. Make no new ones.
- Change behaviour only to fix a bug that has an issue or for an owner-decided feature. A change that the clean-python gate forces needs an issue too. Tag a bug that stays open with its ID (`# dpc-...`) where it happens, and remove the tag with the fix. Tests follow [docs/testing.md](docs/testing.md).
- The new app (`app/`) and its core process (`src/dpconfig/entrypoints/core_process/`) are the only GUI. The Tk app was removed on 2026-12-10.

## Real devices and private data

- Agents may use the owner's real pad without asking (owner decision 2026-12-16): Connect, Save, Deploy, `push`, `flash`, `reboot` and every `tools/hw/dp_ctl.py` command. Put the pad back on its profile after.
- `DUCKYPAD_REAL_CORPUS` is private user data. Read it in place; never copy or commit it.
- Only the owner runs `tools/mcp_evals` (paid model calls).

## Code

- Fix the compiler in fork `msetsma/DuckStack`. Never open PRs on `duckyPad/DuckStack`.
- Never work around a layer contract; change the contract deliberately. Toolkit-neutral UI code goes to `service_layer` when it fits that contract unchanged, else to `entrypoints/common`.
- Every app action that can run from the command palette is in it, as well as in its button or menu (owner rule 2026-12-16).
- Keep GUI state in `AppState` and its `Session`. Add no module globals for state.
- A worker job or background call touches no widget, model or setting. A new operation that compiles for a save first waits on `startup_checks.finish_stdlib_fetch`.

## Shell and Git

- A `cd` stays in effect for your later commands. Stay in the repository root and use a subshell: `(cd app && pnpm ...)`. `pnpm -C app` fails: it starts the wrong pnpm version.
- Run a throwaway script that imports the app's code with `PYTHONPATH=src uv run python <script>`, without `-I`.
- Remove a worktree with `git -c core.longpaths=true worktree remove <path>`: paths in `node_modules` are too long for Windows otherwise.
- Check with `gh pr view` that a pull request is open before you add to it. When it is merged, put the follow-up on a new branch from `origin/master` and say so.
- Before you fix something you did not break, look for the fix on another branch: `git log --oneline --since=2.weeks --branches --remotes --not origin/master -- <file>`. If one has it, do not write it again: take that commit or stop, and name the branch in your answer.

## Before you push

GitHub Actions is disabled on the fork, including release tags. `git push` runs `bash tools/pre-push` through the installed hook: only the fast checks for what changed. Do not run it by hand first, unless the hook is not installed. Big suites (the `slow` sweeps, Playwright, screenshots, platform and real-device checks) run only before a release. [docs/testing.md](docs/testing.md) is the source of truth for testing. Never put a test plan in a feature's plan or issue unless the feature is about testing. Use the linked Mac through T3 for Mac checks.
