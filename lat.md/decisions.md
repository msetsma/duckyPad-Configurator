# Decisions

Owner decisions and project rules that shape the code. Numbered decisions (D1 to D19) are recorded in [[docs/f2-new-ui/README.md]]; the feature order is in [[docs/roadmap.md]].

## Keep every feature and platform

No change may remove or narrow a feature or a platform to make the change simpler.

That covers the 2020 (HID) and Pro (mass storage) paths, local-folder mode, backups, import and export, the user header, the stdlib, encoders, expansion modules and update checks, on Windows, macOS and Linux, PyInstaller builds included. A behaviour change is allowed only as a listed bug fix in [[docs/tech-debt.md]] or a roadmap feature with an owner decision, and either way with tests.

## Tk UI is frozen

The Tk UI gets no changes at all: no features, fixes or patches (D16, 2026-12-05). It stays available until the new app reaches feature parity, then it is removed.

The Tk UI has no tests (D19, 2026-12-09). New work goes to the core process and [[new-ui]]. The Tk-free flows in the service layer are shared and keep their tests.

## Lean CI

Pull-request CI is the quick tier, Linux only; the full tests run at release (D19, owner, 2026-12-09). Run every test locally before you push.

A pull request or a push to `master` runs one Linux job per area: [[.github/workflows/tests.yml]] runs pytest without the `slow` sweeps, and [[.github/workflows/app.yml]] runs the type check, Vitest and `cargo fmt --check` when `app/` changed. A manual run, or [[.github/workflows/release.yml]] on a `v*` tag, runs every test on Windows, macOS and Linux, and for the new app Playwright, the shell build and the Rust unit tests. The table is in [[docs/build-and-release.md]] §9.

## New UI stack

The new window is not Python. It is a Tauri v2 shell with a React + TypeScript page, and the Python core ships inside as a bundled process so users need no Python install (D2, D3).

The new UI has a new layout rather than a port of the Tk window; parity means features and safety behaviour (D1). It ships unsigned (D5). It is numbered `5.0.0-alpha.N`, while the Tk app with the fork's fixes releases as `4.1.x` (D11).

The page's controls come from ui-sdk, a headless React library, styled by the app's own CSS without ui-sdk's `web.css`; Tailwind and shadcn/ui are not used (D18). The key grid and its drag to swap stay custom, and the script editor is CodeMirror 6. ui-sdk is a beta, so it is pinned exactly.

## Characterization goldens

About 4,300 tests lock current behaviour byte for byte, known bugs included, against goldens in [[tests/fixtures]]. There is no second implementation to compare with, so the goldens are the reference.

A refactor must keep them green without touching [[tests/fixtures]]. Regenerating them (`DUCKYPAD_REGEN_GOLDENS=1`) is only for a deliberate, documented behaviour change, with every changed golden reviewed. A known bug kept on purpose is tagged `# B<N>` where it happens. Test layout and fakes are in [[tests/README.md]].

## Compiler fork and pin

Compiler fixes go to the fork `msetsma/DuckStack`, never upstream, and the app pins a full commit in [[pyproject.toml]] and [[src/requirements.txt]].

The pin is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` minus upstream's `_DT_*` reserved variables, which add new memory-map slots. Moving the pin to a commit with them, or any change to bytecode output, needs a firmware-compat check and the compiler goldens. See [[compiler]].

## Import rules and lint in CI

Import rules run in CI's quick tier on every pull request, and clippy in the full tier; none runs only in a local hook (owner, 2026-12-09). This reverses the earlier "no import-linter" choice.

Python's import contracts run inside pytest, so both tiers of `tests.yml` check them ([[architecture#Architecture#Layers#Import contract test]]). `app.yml` runs dependency-cruiser on the React app in both tiers ([[new-ui#New UI#Import rules]]) and clippy with warnings as errors on the Tauri shell in the full tier, which needs the WebKit system libraries and a full Rust build. There is no repo pre-commit hook.

## Hardware safety

Tests and agents must not write to a real pad unless that is the task.

`@pytest.mark.hardware` tests are read-only (enumeration and the info query) and run only with `DUCKYPAD_HW_TESTS=1`. [[tools/hw/dp_ctl.py]] sends no file, dump or SD command. Never press Connect or Save with a real device plugged in unless the task needs it. A real profile corpus (`DUCKYPAD_REAL_CORPUS`) is private user data: read it in place, never copy or commit it.
