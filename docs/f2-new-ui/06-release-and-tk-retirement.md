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
- One core per device: built 2026-12-08 (rules in [core-protocol.md](core-protocol.md#one-core-per-app-data-folder)). The close button can no longer orphan a Save (the shell asks `close_request`, refused during an operation), but a crashed or killed shell still leaves its core finishing a Save. Each core now holds an exclusive lock on `core.lock` in the app-data folder for its whole life (`adapters.session_lock`: `fcntl.flock` on macOS and Linux, `msvcrt.locking` on Windows). A core that finds it taken starts behind the `other_session` gate: it refuses every edit and operation, lets the window close at once, tries the lock every half second and opens the gate when it gets it. The page shows "Waiting for the last session to finish its Save..." meanwhile. A Tauri single-instance plugin would not be enough on its own, since the orphaned core outlives its shell. The owner's phase 3 PR 5 question ("agree to defer it?") was answered: defer to phase 6. The choices left open then were made on 2026-12-08 with the owner away, each the safer and reversible option:
  - One lock for the whole app-data folder, not one per device: a core behind the gate cannot know which duckyPad it would open, and a per-device lock would let a second core write a device the orphan is still saving. A second window waits until the first closes, which also keeps two windows from editing one device (DV-46).
  - `close_request` behind the gate is `ok` at once: the gated core never loaded or edited anything, so a user is never trapped in a window that cannot close while the orphan runs.
  - Every other edit and operation is refused, the links and the app-data folders included, as the plan said. The startup stdlib fetch and the update check still run, since they touch no device.
  - The gate is an operation name (`State.operation` = `other_session`) and `PROTOCOL` stays 3: no record changed, and an older page would show it as a running operation with its controls off.
  - When locking cannot work (a file system without locks, a folder that cannot be written), the core runs without the lock and logs a warning, as before the lock existed: a broken lock must not keep the app from starting.
  - The Tk app (D16) and the `push` command take no lock: either can still run beside a core. Adding the lock to `push` is a small later change if wanted.
  - Owed: the lock is tested for real on Windows only (two processes, a killed holder); the POSIX branch ran over a fake `fcntl` here, and the same real tests run on the macOS and Linux CI runners. A crashed shell during a real device Save, followed by a relaunch, has not been tried on a duckyPad.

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
