# Phase 6: release pipeline, beta, and the end of Tk

**Goal:** users install the new app from GitHub Releases on Windows, macOS and Linux; then the new UI becomes the default and Tk is removed.

Depends on phases 4 and 5, but not on the deferred Linux checks (D15). Until they run, the release page marks the Linux build untested.

## 6.1 Release pipeline

During phase 4, the manual [Windows test build](../../app/README.md#try-a-windows-test-build) packages the current UI and frozen core as an unsigned installer. Testers download it from the workflow run. Phase 6 covers versioned public releases.

The pipeline for the Tk app exists since 2026-12-04 ([build-and-release.md](../build-and-release.md) §8): a `v*` tag runs the tests, builds Windows, macOS and Linux, and attaches the archives and checksums to a draft release on the fork. The Tk app releases as `4.1.x`; the new app starts at `5.0.0-alpha.1`, then beta, then `5.0.0` (owner decision). The update check already reads the fork's releases (B176). Phase 6 adds the new app's packages to the same workflow:

- A workflow builds on a version tag: a Windows installer, a macOS `.dmg` (ad-hoc signed), and the Linux packages chosen in Q4. Each OS builds on its own runner, because PyInstaller does not cross-compile.
- The workflow attaches the files and their checksums to a draft GitHub release on the fork. The owner publishes it.
- The app version keeps one source. Today the build scripts read `THIS_VERSION_NUMBER` from `src/duckypad_config.py` as text; the Tauri config and the web package must take the same value, and a test checks that they agree.
- In-app update (owner decision 2026-12-04, answers Q3): the Tauri updater plugin. A coloured badge shows a new version; a click downloads it, replaces the app and relaunches. Before the replace, unsaved edits get the close question (Save, Discard, Cancel), and the update never starts while an operation runs. The workflow signs the update files with the updater key (a free key, separate from OS code signing, README §4) and publishes the updater manifest with the release. Tk keeps its badge that opens the release page. Until the updater lands, the new app's badge comes from the core's update check (`State.app_update`: Tk's check against the fork's releases, with `--app-version` from the shell); the updater then replaces that check in the new app (owner decision 2026-12-06).
- The frozen core is built with locked dependencies (`uv sync --locked`), and the web build with a lock file.
- The frozen core is a PyInstaller one-folder build (`--onedir`), never one-file. Checked 2026-12-05 in the bootloader source of PyInstaller 6.22.3 (`bootloader/src/pyi_utils_win32.c`): a Windows one-file build runs two processes (the bootloader parent and the Python child) and uses no job object, so closing the parent's handles does not kill the child; but the parent calls `TerminateProcess` on the child after a grace period of 0.5 s on a console close, logoff or shutdown event, and of 1 s on `WM_ENDSESSION`. That would cut a Save short (rule 4), and a killed parent leaves the child running with its temp folder behind. A one-folder build is one process (phase 1 finding, [01-spike-windows.md](01-spike-windows.md)) with none of this.
- One core per device. The close button can no longer orphan a Save (the shell asks `close_request`, refused during an operation), but a crashed or killed shell still leaves its core finishing a Save, and a relaunch then starts a second core. Plan: the core holds an exclusive lock on a file in the app-data folder (`fcntl.flock` on macOS and Linux, `msvcrt.locking` on Windows) for its whole life; a core that finds it taken starts with a gate operation such as `other_session` that refuses every edit and operation, shows "Waiting for the last session to finish its Save...", and opens the gate when it gets the lock. A Tauri single-instance plugin is not enough on its own: the orphaned core outlives its shell. Deferred from phase 3 PR 5 (owner question there).

## 6.2 Beta

- Release the new app as a pre-release. This first release ends Tk support (D12): the workflow builds only the new app from here on, and the last Tk release stays on the releases page.
- The release page explains the unsigned-app steps per OS ([README.md](README.md) §4) and the udev rule on Linux.
- Collect problems for a set time; the owner decides when it ends.

## 6.3 Switch and removal

1. The new app becomes the main download. Tk has had no features, fixes or releases since the first release of the new app (D12, 6.2).
2. Remove Tk: `dpconfig/entrypoints/tk`, the Tk tests and goldens under `tests/ui`, the Tk build scripts and their tests, and the `darkdetect` dependency if nothing else uses it. The removal is its own PR, after a release without open parity problems.
3. Update `AGENTS.md`, `docs/architecture.md`, `docs/build-and-release.md`, `docs/user-flows.md` and `tests/README.md`.
4. Decide Q5: what the source zip for pip users becomes.

## 6.4 Later, not part of F2

CLI installs that point at the same releases: a Homebrew tap, a winget manifest, a Linux install script. Homebrew and winget have their own rules for unsigned apps, to be checked then.

## Done when

- A tagged release with packages for all three OSes exists on the fork, and the owner has installed each on a clean machine.
- Tk is removed and the suite is green.
- Q5 is answered.
