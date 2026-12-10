# Decisions

Owner decisions and project rules that shape the code. Numbered decisions (D1 onwards) are recorded in [[docs/f2-new-ui/README.md]]; the feature order is in [[docs/roadmap.md]].

## Keep every feature and platform

No change may remove or narrow a feature or a platform to make the change simpler.

That covers the 2020 (HID) and Pro (mass storage) paths, local-folder mode, backups, import and export, the user header, the stdlib, encoders, expansion modules and update checks, on Windows, macOS and Linux, PyInstaller builds included. A behaviour change is allowed only as a listed bug fix in [[docs/tech-debt.md]] or a roadmap feature with an owner decision, and either way with tests.

## Tk UI is frozen

The Tk UI gets no changes at all: no features, fixes or patches (D16, 2026-12-05). It stays available until the new app reaches feature parity, then it is removed. [[tests/test_tk_frozen.py#test_tk_ui_is_frozen]] fails on any change to its files.

The Tk UI has no tests (D19, 2026-12-09); [[tests/test_layer_contract.py#test_no_test_imports_tk]] keeps it so. New work goes to the core process and [[new-ui]]. The Tk-free flows in the service layer are shared and keep their tests.

## Lean CI

Pull-request CI is the quick tier, Linux only; the full tests run at release (D19, owner, 2026-12-09). Run every test locally before you push.

A pull request or a push to `master` runs one Linux job per area: [[.github/workflows/tests.yml]] runs pytest without the `slow` sweeps, and [[.github/workflows/app.yml]] runs the type check, the import rules, Vitest and `cargo fmt --check` when `app/` changed. A manual run, or [[.github/workflows/release.yml]] on a `v*` tag, runs every test on Windows, macOS and Linux, and for the new app Playwright, the shell build, clippy and the Rust unit tests. The table is in [[docs/build-and-release.md]] §9.

No UI tests, such as screenshot checks or a smoke test of the packaged app, go into CI or the release workflows before the first new-UI release (owner, 2026-12-09). A flaky UI test there could block that release. The UI test suite itself must be finished when the new UI releases, and joins CI from then on (D21 in [[docs/f2-new-ui/README.md]]; package R12 of [[docs/ui-redesign/epic.md]]). The parked smoke test is described in [[docs/f2-new-ui/04-new-ui-slices.md]].

## Agents use the MCP server

The app has no agent chat inside its window (owner, 2026-12-01). An agent edits profiles through the MCP server, which writes local folders and never a device.

The server and its write rules are in [[docs/mcp-server.md]]; F15 in [[docs/roadmap.md]] attaches it to the running app.

## New UI stack

The new window is not Python. It is a Tauri v2 shell with a React + TypeScript page, and the Python core ships inside as a bundled process so users need no Python install (D2, D3).

The new UI has a new layout rather than a port of the Tk window; parity means features and safety behaviour (D1). It ships unsigned (D5). It is numbered `5.0.0-alpha.N`, while the Tk app with the fork's fixes releases as `4.1.x` (D11).

The page's controls come from ui-sdk, a headless React library, styled by the app's own CSS without ui-sdk's `web.css`; Tailwind and shadcn/ui are not used (D18). The key grid and its drag to swap stay custom, and the script editor is CodeMirror 6. ui-sdk is a beta, so it is pinned exactly ([[tests/release/test_app_version.py]] checks it).

## Characterization goldens

About 4,300 tests lock current behaviour byte for byte, known bugs included, against goldens in [[tests/fixtures]]. There is no second implementation to compare with, so the goldens are the reference.

A refactor must keep them green without touching [[tests/fixtures]]. Regenerating them (`DUCKYPAD_REGEN_GOLDENS=1`) is only for a deliberate, documented behaviour change, with every changed golden reviewed. A known bug kept on purpose is tagged `# B<N>` where it happens. Test layout and fakes are in [[tests/README.md]].

## Compiler fork and pin

Compiler fixes go to the fork `msetsma/DuckStack`, never upstream, and the app pins a full commit in [[pyproject.toml]] and [[src/requirements.txt]].

The pin is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` minus upstream's `_DT_*` reserved variables, which add new memory-map slots. Moving the pin to a commit with them, or any change to bytecode output, needs a firmware-compat check and the compiler goldens. See [[compiler]].

## Import rules and lint in CI

Import rules run in both CI tiers and clippy runs in the full tier (D20, owner, 2026-12-09). There is no repo pre-commit hook.

Python's import contracts run inside pytest, so both tiers of `tests.yml` check them ([[architecture#Architecture#Layers#Import contract test]]). `app.yml` runs dependency-cruiser on the React app in both tiers ([[new-ui#New UI#Import rules]]). Clippy treats warnings as errors on the Tauri shell. It runs only in the full tier because it needs the WebKit system libraries and a full Rust build.

## Hardware safety

Tests and agents must not write to a real pad unless that is the task.

`@pytest.mark.hardware` tests run only with `DUCKYPAD_HW_TESTS=1`; [[tests/test_hw_tests_readonly.py]] keeps them read-only, and [[tests/test_dp_ctl_safe.py]] guards [[tools/hw/dp_ctl.py]]. Never press Connect or Save with a real device plugged in unless the task needs it. A real profile corpus (`DUCKYPAD_REAL_CORPUS`) is private user data: read it in place, never copy or commit it.
