# duckyPad Configurator: agent rules

This is fork `msetsma/duckyPad-Configurator`. Push to `origin`, never to `upstream`. The owner uses a duckyPad Pro. History is in `docs/archive/`; read it only when a task needs it.

## Scope

- Keep every feature: 2020 (HID), Pro (MSC), local folder, backups, import/export, user header, stdlib, encoders, expansion modules, update checks. Keep every platform: Windows, macOS, Linux and their packaged builds. Never narrow one to simplify a change.
- Open work, its order and who works on it are in beads (`bd`). Read [.beads/PRIME.md](.beads/PRIME.md) before you start: sync, claim an issue, close it, sync. Without `bd` or access to the private issues, skip the beads steps in this file and describe the bug or feature in the pull request. Fix a bug that risks data loss first.
- `docs/roadmap.md` and `docs/tech-debt.md` keep the background of the F and B items. Do not add rows or new F or B numbers there; file new work in beads and use its bare ID (`dpc-...`) in a code tag. Never copy issue text into this public repo.
- Change behaviour only to fix a bug that has a beads issue (or a description in the pull request, without `bd`) or for an owner-decided feature. Tests follow [docs/testing.md](docs/testing.md).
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

## Before you push

GitHub Actions is disabled on the fork, including release tags. Run `bash tools/pre-push` before pushing, or let the installed hook run it: it runs only the fast checks for what changed. Big suites (the `slow` sweeps, Playwright, screenshots, platform and real-device checks) run only before a release. [docs/testing.md](docs/testing.md) is the source of truth for testing. Never put a test plan in a feature's plan or roadmap row unless the feature is about testing. Use the linked Mac through T3 for Mac checks.

## Records

Close the beads issue with the PR number. If the item also has a row in the old trackers, move it. A shipped feature: move its row from `docs/roadmap.md` to `docs/archive/`. A fixed bug: move its row from `docs/tech-debt.md` to `docs/archive/tech-debt-fixed.md`.
