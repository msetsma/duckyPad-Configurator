# F2: new UI (Tauri v2 + React, Python core as a bundled process)

Implementation plan for feature F2 ([roadmap.md](../roadmap.md)). It was agreed with the owner on 2026-12-03. The research behind it is summarised in [research.md](research.md).

**Status:** phases 0 through 3 are complete. The [Windows spike](01-spike-windows.md) lists the outstanding hardware and clean-machine checks. Phase 4 slices 4.1 to 4.10 are implemented; the [slice table](04-new-ui-slices.md) lists the checks still owed. Try it with the [Windows test installer](../../app/README.md#try-a-windows-test-build). The release pipeline of [phase 6.1](06-release-and-tk-retirement.md#61-release-pipeline) is built; the new app has had no release yet.

## 1. Decisions (owner, 2026-12-03)

| # | Decision |
|---|---|
| D1 | F2 is the first feature. The new UI gets a new layout; it is not a port of the Tk window. Parity means features and safety behaviour, not widget placement. |
| D2 | The window is not written in Python. Shell: **Tauri v2**. UI: **React + TypeScript**. Electron is the fallback shell, and the same UI must run in it. |
| D3 | The Python core stays (domain, adapters, service layer, compiler). It ships inside the app as a background process, so users do not install Python. |
| D4 | The app is for other duckyPad users, not only the owner. Users install it from GitHub Releases first; CLI installs (Homebrew, winget, a Linux script) come later and point at the same releases. |
| D5 | No paid code signing. Builds ship unsigned (section 4). |
| D6 | The spike (phase 1) runs on Windows only. The macOS and Linux checks move to phase 5. |
| D7 | Step L decision 4 is reopened: `AppState` and the Tk-free flows leave `entrypoints/tk` (phase 2). |
| D8 | The owner has a Mac, a Linux desktop, a duckyPad Pro and a duckyPad 2020 for tests. |
| D9 | (Q1, answered 2026-12-03.) The script editor in F2 has no syntax highlighting, completion, hover or linting. It keeps today's behaviour: the compiler's error line is marked. Language tooling comes later (F1) and is then enabled in the new editor, so the editor must allow it to be added without a rewrite. |
| D10 | (Q2, answered 2026-12-03.) The new layout is keyboard-friendly: arrow keys move through the key grid, Enter opens the selected key, shortcuts cover the main actions (for example Ctrl+S or Cmd+S for Save), and keys can be moved or swapped without a mouse. Screen-reader support and contrast checks are not goals of F2. |
| D11 | (2026-12-04.) Releases come from a tag-driven GitHub Actions pipeline on the fork, The new app is numbered `5.0.0-alpha.N`, then `5.0.0-beta.N` when others try it, then `5.0.0`; the Tk app with the fork's fixes releases as `4.1.x` until then. The pipeline exists now for the Tk app ([build-and-release.md](../build-and-release.md) §8). The new app updates itself in the app (Tauri updater: download, replace, relaunch) after asking about unsaved edits; this answers Q3. Details: [06-release-and-tk-retirement.md](06-release-and-tk-retirement.md) §6.1. |
| D12 | (2026-12-04.) Tk support ends with the first release of the new UI: from then on the Tk UI gets no new features, fixes or releases, and the release workflow stops building it. The last Tk release stays on the releases page. Until then Tk keeps working (rule 7). |
| D13 | (2026-12-04.) Phase 1 is done and Tauri is confirmed. The S1 cold start, S1 on a PC without Python, Node and Rust, S9 (devices) and the Windows edge-case checks WN-6, WN-9 and WN-12 were not run; they stay as todo tests T1 to T6 in [01-spike-windows.md](01-spike-windows.md) and do not block phase 3. |
| D14 | (2026-12-04.) The Tk UI is no longer tested: the `gui` tests (widget snapshots, handler and port-wiring runners in `tests/ui/`) are left out of every default run and of CI by `pyproject.toml`'s `addopts`, and CI needs no virtual display. They stay in the tree and still run with `-m gui` until phase 6 removes Tk. The Tk-free flows the new UI shares keep their tests. Replaced by D19. |
| D15 | (2026-12-05.) The Linux checks are deferred and block nothing: the phase 5.2 hardware test, the WebKitGTK rendering check, and the Linux parts of Q4 and Q6 run later, when the owner sets up the Linux desktop. Linux stays a supported platform: CI keeps testing and building it, and the new app keeps a Linux build. Phases 4 and 6 and every later feature go ahead without the Linux results. Until the checks run, a Linux build of the new app is marked untested on its release page. |
| D16 | (2026-12-05, answers Q7.) The Tk UI gets no changes from now on: no features, fixes or patches. It stays available until the new app reaches feature parity, then phase 6 removes it. Stricter than D12. |
| D17 | (2026-12-05.) A UI that is gone at a question cancels the operation whenever No would let it go on writing. Rule 4 "a missing UI answers No" applies only where No stops or cancels. The same holds for Save's skipped-items notice, whose OK goes on writing: a gone UI cancels the Save, nothing is written, and the notice stays owed to the next Save. |
| D18 | (2026-12-06.) The page builds its controls from `ui-sdk` (`@ui-sdk/react` with `@ui-sdk/core`, Apache-2.0, headless): dialogs, lists, menus, selects, tabs, switches, toasts and tooltips. Its default `web.css` is not used; the app keeps its own plain CSS and tokens and styles the components through `data-slot` and state attributes. Tailwind and shadcn/ui are dropped. The key grid and its drag to swap stay custom (ui-sdk's `createReorder` shifts items instead of swapping), and the script editor stays on CodeMirror 6. ui-sdk is a 0.1 beta, so its version is pinned exactly (`tests/release/test_app_version.py`) and moved only on purpose, with the app tests. |
| D19 | (2026-12-09, owner.) No Tk tests: `tests/ui`, the `gui` marker and the GUI import test are deleted; the Tk release-script tests stay (they import no Tk, and the Tk app still ships until phase 6). Pull-request CI is the quick tier: Linux only, pytest without the `slow` sweeps, and for `app/` the type check, Vitest and `cargo fmt --check`. The full tests (every test on every OS, Playwright, the shell build, Rust unit tests) run by hand and at release. Run every test locally before you push. Details in [build-and-release.md](../build-and-release.md) §9. |
| D20 | (2026-12-09, owner.) Import rules join both CI tiers: `pnpm depcruise` for `app/` and the import-linter contracts inside pytest. Clippy with warnings as errors joins the full tier. Adds to D19. Details in [build-and-release.md](../build-and-release.md) §9. |
| D21 | (2026-12-09, owner, review of PR #171.) A UI test suite is finished when the new UI releases: end-to-end tests of the app's flows against the fake core, built up while the UI is built, complete at the first new-UI release, and in CI from that release on. Before it, no UI tests go into CI or the release workflows (the parked smoke test stays parked). Planned as package R12 of the redesign epic ([ui-redesign/epic.md](../ui-redesign/epic.md)). |

## 2. Target shape

```mermaid
flowchart LR
    subgraph APP["Installed app (one package per OS)"]
        SHELL["Tauri shell (Rust, small)<br/>window, native dialogs, updater,<br/>starts and stops the core"]
        UI["React + TypeScript UI<br/>shows snapshots, sends commands"]
        CORE["Python core process (frozen)<br/>dpconfig domain, adapters, service layer,<br/>compiler; owns all state"]
    end
    UI <-->|"typed messages"| SHELL
    SHELL <-->|"JSON messages over stdio"| CORE
    CORE <-->|"HID, mass storage, local folders"| DEV["duckyPad 2020 / Pro"]
```

Rules that every phase keeps:

1. **Python owns the state.** The UI holds no profile data of its own. It renders versioned snapshots and sends commands.
2. **The flows stay synchronous.** `connect_flow`, `save_flow` and `fw_gate` run unchanged on one thread in the core. A question (`Dialogs.askyesno` and the like) is sent to the UI and the flow blocks until the answer arrives.
3. **One operation at a time**, enforced in the core. The UI overlay is only a display of that rule.
4. **A missing UI answers No, or cancels.** If the window closes, reloads or crashes during a question, the core answers No where No stops or cancels. Where No or OK goes on writing (Save's stale key file question and its skipped-items notice) or No picks something (Connect's model questions), a missing answer cancels the operation instead (D17). A Save that has started its device writes is never killed halfway.
5. **The shell is replaceable.** The UI talks to the shell through one small transport module, so that a move to Electron changes that module and the shell only.
6. **Compiler output does not change.** The goldens under `tests/fixtures/` stay untouched.
7. **Tk keeps working** until the switch in phase 6.

UI libraries: React 19, Vite, CodeMirror 6 for the script editor and pointer-event drag (no HTML5 drag and drop, which is broken in WebKitGTK) are confirmed by phase 1. The controls come from ui-sdk over plain CSS (D18), and the TypeScript protocol types are generated from the Pydantic records.

## 3. Phases

| Phase | File | Result | Depends on |
|---|---|---|---|
| 0 | [00-mockups.md](00-mockups.md) | The owner picks one new layout | none |
| 1 | [01-spike-windows.md](01-spike-windows.md) | Throwaway proof on Windows; Tauri confirmed or replaced by Electron | none (done: Tauri confirmed, todo tests T1 to T6) |
| 2 | [02-shared-refactor.md](02-shared-refactor.md) | Toolkit-neutral code is out of `entrypoints/tk` | none (done) |
| 3 | [03-core-process.md](03-core-process.md) | The core runs as a process with a typed message contract | 1, 2 |
| 4 | [04-new-ui-slices.md](04-new-ui-slices.md) | The new UI, built in slices beside Tk | 0, 3 |
| 5 | [05-non-root-and-platforms.md](05-non-root-and-platforms.md) | No `sudo` on Linux and macOS; unmount fix; macOS and Linux checks (the Linux checks deferred, D15) | 1 (can start early) |
| 6 | [06-release-and-tk-retirement.md](06-release-and-tk-retirement.md) | Release pipeline, beta, new UI as default, Tk removed | 4, 5 (not the deferred Linux checks, D15) |

Phases 0, 1, 2 and the hardware tests of phase 5 can run at the same time.

## 4. What "unsigned" means for users (D5)

- **Windows:** SmartScreen shows a warning on first run ("More info", then "Run anyway"). Smart App Control, where it is on, blocks unknown unsigned apps and has no per-app bypass.
- **macOS:** the app is ad-hoc signed (free), which Apple Silicon requires. Gatekeeper still blocks the first start; the user approves it under System Settings, Privacy & Security. The Input Monitoring grant is lost on each update, because an ad-hoc signature changes with every build: the old entry still shows on but no longer applies, and the user must remove it with `-` and allow the app again ([phase 5.1 results](05-non-root-and-platforms.md#51-results-macos-2026-12-04)).
- **Linux:** no effect.
- **Updater:** the Tauri updater has its own free signing key, which is separate from OS code signing. The app uses it (D11, [06](06-release-and-tk-retirement.md#61-release-pipeline)).

The install text in the README and on the release page must explain these steps.

## 5. Open questions

| # | Question | Decide by |
|---|---|---|
| Q4 | Linux package forms: `.deb`, `.rpm`, AppImage, or a subset? An AppImage cannot install the udev rule. Provisional answer (2026-12-08, phase 6.1, reversible): `.deb` and `.rpm`, no AppImage ([06](06-release-and-tk-retirement.md#61-release-pipeline)). | Confirm when the Linux checks run (D15) |
| Q5 | Does the source zip for pip users (`_zip_source.py`) stay after Tk is removed? Without Tk it has no UI unless it carries the built web files and a way to show them. | Phase 6 |
| Q6 | Minimum OS versions. The system webview sets them (WebView2 on Windows, WKWebView on macOS, WebKitGTK 4.1 on Linux, for example Ubuntu 22.04 and later). | Phase 5; the Linux minimum when the Linux checks run (D15) |

## 6. Risks

| Risk | Where it is handled |
|---|---|
| The window dies during a Save | Rule 4; proven in phase 1, tested in phase 3 |
| Linux rendering in WebKitGTK (blank windows on some NVIDIA and AMD GPUs) | Checked on the owner's Linux desktop when the deferred Linux checks run (D15); fallback is Electron (rule 5). Until then the Linux build is marked untested |
| macOS HID without root | Phase 5.1 on macOS 26.7.2: the info query works as root with both open modes, and as a normal user with the non-exclusive open, for the Pro and the 2020; it fails when the app is switched off under Input Monitoring ([results](05-non-root-and-platforms.md#51-results-macos-2026-12-04)). An ad-hoc signed `.app` fails until the user switches it on (macOS asks on the first open), and every rebuild loses the grant: the entry stays on but is stale, and only removing it and allowing the app again works. Phase 5.4 must guide the user through both |
| Files not on the card when Save reboots the Pro after a failed unmount on Linux or macOS | Fixed in code as B174 (flush before the unmount, [device-protocol.md](../device-protocol.md) §6); the hardware checks in [phase 5](05-non-root-and-platforms.md) come before any non-root build may save to a Pro |
| The sidecar outlives the window, or an installer leaves an old sidecar behind | Phase 3 (process group, stdin end-of-file, version handshake) |
| Three toolchains (Rust, Node, Python) for one owner | The Rust part stays small; phase 1 measures the real cost |
| Tauri v3 is in alpha with breaking changes | Stay on v2; rule 5 limits the cost of a later move |
| The stack was chosen on Windows data only (D6) | Phase 5 can still reverse the shell choice before much shell-specific code exists |
