# duckyPad Configurator: agent rules

This is fork `msetsma/duckyPad-Configurator`. Push to `origin`, never to `upstream`. The owner uses a duckyPad Pro. History is in `docs/archive/`; read it only when a task needs it.

## Scope

- Keep every feature: 2020 (HID), Pro (MSC), local folder, backups, import/export, user header, stdlib, encoders, expansion modules, update checks. Keep every platform: Windows, macOS, Linux and their packaged builds. Never narrow one to simplify a change.
- Work on features in `docs/roadmap.md` order. Fix a bug that risks data loss first.
- Change behaviour only to fix a bug in `docs/tech-debt.md` or for an owner-decided roadmap feature, and cover it with tests.
- The new app (`app/`) and its core process (`src/dpconfig/entrypoints/core_process/`) are the only GUI. The Tk app was removed on 2026-12-10.

## Data safety

- Save makes the device equal to the in-memory model and deletes extras. Treat every load or save change as a data-loss risk.
- A refactor never changes `tests/fixtures/`. Set `DUCKYPAD_REGEN_GOLDENS=1` only for a documented behaviour change, and review every changed golden.
- Fix a `# B<N>`-tagged bug only as a deliberate, documented change.
- Never change bytecode output or move the compiler pin without a firmware-compat check. Fix the compiler in fork `msetsma/DuckStack`. Never open PRs on `duckyPad/DuckStack`.

## Real devices and private data

- Never Connect, Save, `push` or `flash` to a real pad unless that is the task. `flash --dry-run` is free. The `tools/hw/dp_ctl.py` commands info, goto, next, prev, sleep, wake and led are free; put the pad back on its profile after. Run `reboot` only when the task needs it.
- `DUCKYPAD_REAL_CORPUS` is private user data. Read it in place; never copy or commit it.
- Only the owner runs `tools/mcp_evals` (paid model calls).

## Code

- Never work around a layer contract; change the contract deliberately. Toolkit-neutral UI code goes to `service_layer` when it fits that contract unchanged, else to `entrypoints/common`.
- Keep GUI state in `AppState` and its `Session`. Add no module globals for state.
- A worker job or background call touches no widget, model or setting. A new operation that compiles for a save first waits on `startup_checks.finish_stdlib_fetch`.

## Before you push

GitHub Actions is disabled on the fork, including release tags. Run `bash tools/pre-push` locally before pushing, or let the installed pre-push hook run it. It runs only the checks for what changed since `origin/master`: the docs checks for docs, Python without the `slow` sweeps, the app's typecheck, import rules and Vitest, and Rust. `bash tools/pre-push --full` adds the `slow` sweeps, Playwright with the fake backend and the light and dark screenshots; run it before a release and when a change needs them. See `tests/README.md` for setup. Keep release builds and platform checks local. Use the linked Mac through T3 for Mac checks.

## Records

A shipped feature: move its row from `docs/roadmap.md` to `docs/archive/`. A fixed bug: move its row from `docs/tech-debt.md` to `docs/archive/tech-debt-fixed.md`.
