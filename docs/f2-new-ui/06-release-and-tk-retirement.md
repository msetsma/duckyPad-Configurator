# Phase 6: release pipeline, beta, and the end of Tk

**Goal:** users install the new app from GitHub Releases on Windows, macOS and Linux; then the new UI becomes the default and Tk is removed.

Depends on phases 4 and 5, but not on the deferred Linux checks (D15). Until they run, the release page marks the Linux build untested.

## 6.1 Release pipeline

During phase 4, the manual [Windows test build](../../app/README.md#try-a-windows-test-build) packages the current UI and frozen core as an unsigned installer. Testers download it from the workflow run. Phase 6 covers versioned public releases.

The pipeline for the Tk app exists since 2026-12-04 ([build-and-release.md](../build-and-release.md) §8). The Tk app releases as `4.1.x`; the new app starts at `5.0.0-alpha.1`, then beta, then `5.0.0` (owner decision). The update check already reads the fork's releases (B176).

**Built 2026-12-08** (the release itself, a pushed tag and an install on a clean machine are still owed):

- **Tag scheme.** Both apps release from tags `v<version>`, and the version tells them apart (D11): `v4.1.x` is the Tk app, `v5.*` the new app. `tools/release/release_tag.py` reads `THIS_VERSION_NUMBER` and `version` in `app/package.json`, picks the app whose version equals the tag, and refuses any other tag. One tag namespace keeps the update check of both apps working unchanged: it compares tags with `version_key`, and every new-app tag sorts above every Tk tag. The rejected alternative, an `app-v5.0.0` prefix, would need a second parse in the update check.
- **D12 in code.** `5.0.0-alpha.0` in `app/package.json` means "no new-app release yet"; its tag is refused. Once the version moves on for the first release, a Tk tag is refused, so the workflow builds only the new app from then on. The Tk path (`frozen-build.yml`) stays in the workflow until Tk is removed (6.3).
- **Packages.** [`app-package.yml`](../../.github/workflows/app-package.yml) builds each OS on its own runner, because PyInstaller does not cross-compile: a Windows NSIS installer (per-user, no MSI, since WiX rejects a version such as `5.0.0-alpha.1`), a macOS `.dmg` for Apple Silicon signed ad hoc (`signingIdentity` `-` in `app/src-tauri/release.conf.json`; Intel Macs get no build, as with Tk), and Linux `.deb` and `.rpm` (Q4, below), which install the udev rule and reload udev ([05-non-root-and-platforms.md](05-non-root-and-platforms.md) §5.4). It runs the app's type check and Vitest first. Files are renamed to `duckypad-configurator_<version>_<os>_<arch>` plus the package's extension.
- **Locked inputs.** The core is frozen with PyInstaller one-folder (`--onedir`, never one-file, see below) after `uv sync --locked --no-dev`; the web build installs with `pnpm install --frozen-lockfile`; the shell builds with `cargo --locked`.
- **Checks.** `tools/release/core_hello.py` sends `hello` to the frozen core before packaging, and again to the copy inside each package: the installed Windows app, the core inside the mounted `.dmg` (after `codesign --verify` and a check that the signature is ad hoc), and the cores unpacked from the `.deb` and the `.rpm`. It requires the reply to say the core is frozen. On Linux the workflow also checks that both packages install `tools/hw/41-duckypad.rules` byte for byte as a `0644` `/usr/lib/udev/rules.d/41-duckypad.rules` and run `app/src-tauri/linux/udev-reload.sh` after install and removal. Then `tools/release/app_smoke.py` launches the packaged app (the installed Windows app, the app copied from the `.dmg` to `/Applications`, the installed `.deb` under Xvfb) and checks screenshots until it shows its ready main screen with no error ([build-and-release.md](../build-and-release.md) §8.2, smoke test).
- **Draft release.** For a new-app tag, `release.yml` runs the Python suite, calls `app-package.yml`, and attaches the packages and `SHA256SUMS.txt` to a draft release; a tag with a `-` makes it a pre-release. The owner publishes it.
- **Release page text.** [`app/release-notes.md`](../../app/release-notes.md) comes first on the page, before GitHub's generated notes: the unsigned-app steps per OS (README §4), the Input Monitoring grant on macOS, "Linux (untested)" (D15) with the install commands, and the udev rule the Linux packages install, linked at the release's tag. It lives in the repo, so a change to it is reviewed like code; `tests/release/test_release_notes.py` keeps the sections and the link.
- **One version source.** `version` in `app/package.json`. `tauri.conf.json` reads it, `Cargo.toml` and `Cargo.lock` repeat it, the shell passes its own version to the core as `--app-version`, and `release_tag.py` reads it for the tag. `tests/release/test_app_version.py` checks every copy.
- **Dry run.** A manual run of [`app.yml`](../../.github/workflows/app.yml) also calls `app-package.yml`: the packages of all three OSes land in the run's artifacts (`app-<os>`), and nothing is released.
- **Q4, decided provisionally 2026-12-08** (reversible; confirm when the Linux checks run, D15): `.deb` and `.rpm`, no AppImage. They cover the Debian and Fedora families and install the udev rule (5.4); an AppImage cannot, and it bundles its own copy of the libraries the WebKitGTK check is meant to test. Adding a form is one word in the workflow's `bundles`.

Still open in 6.1: the in-app updater with its signing key and one core per device (both below). The reason for the one-folder build is kept below.

- In-app update (owner decision 2026-12-04, answers Q3): the Tauri updater plugin. A coloured badge shows a new version; a click downloads it, replaces the app and relaunches. Before the replace, unsaved edits get the close question (Save, Discard, Cancel), and the update never starts while an operation runs. The workflow signs the update files with the updater key (a free key, separate from OS code signing, README §4) and publishes the updater manifest with the release. Tk keeps its badge that opens the release page. Until the updater lands, the new app's badge comes from the core's update check (`State.app_update`: Tk's check against the fork's releases, with `--app-version` from the shell); the updater then replaces that check in the new app (owner decision 2026-12-06).
- The frozen core is a PyInstaller one-folder build (`--onedir`), never one-file. Checked 2026-12-05 in the bootloader source of PyInstaller 6.22.3 (`bootloader/src/pyi_utils_win32.c`): a Windows one-file build runs two processes (the bootloader parent and the Python child) and uses no job object, so closing the parent's handles does not kill the child; but the parent calls `TerminateProcess` on the child after a grace period of 0.5 s on a console close, logoff or shutdown event, and of 1 s on `WM_ENDSESSION`. That would cut a Save short (rule 4), and a killed parent leaves the child running with its temp folder behind. A one-folder build is one process (phase 1 finding, [01-spike-windows.md](01-spike-windows.md)) with none of this.
- One core per device: built 2026-12-08 (rules in [core-protocol.md](core-protocol.md#one-core-per-app-data-folder)). The close button can no longer orphan a Save (the shell asks `close_request`, refused during an operation), but a crashed or killed shell still leaves its core finishing a Save. Each core now holds an exclusive lock on `core.lock` in the app-data folder for its whole life (`adapters.session_lock`: `fcntl.flock` on macOS and Linux, `msvcrt.locking` on Windows). A core that finds it taken starts behind the `other_session` gate: it refuses every edit and operation, lets the window close at once, tries the lock every half second and opens the gate when it gets it. The page shows "Another window of this app is running" meanwhile. A Tauri single-instance plugin would not be enough on its own, since the orphaned core outlives its shell. The owner's phase 3 PR 5 question ("agree to defer it?") was answered: defer to phase 6. The choices left open then were made on 2026-12-08 with the owner away, each the safer and reversible option:
  - One lock for the whole app-data folder, not one per device: a core behind the gate cannot know which duckyPad it would open, and a per-device lock would let a second core write a device the orphan is still saving. A second window waits until the first closes, which also keeps two windows from editing one device (DV-46).
  - `close_request` behind the gate is `ok` at once: the gated core never loaded or edited anything, so a user is never trapped in a window that cannot close while the orphan runs.
  - Every other edit and operation is refused, the links and the app-data folders included, as the plan said. The startup stdlib fetch and the update check still run, since they touch no device.
  - The gate is an operation name (`State.operation` = `other_session`) and `PROTOCOL` stays 3: no record changed, and an older page would show it as a running operation with its controls off.
  - When locking cannot work (a file system without locks, a folder that cannot be written), the core runs without the lock and logs a warning, as before the lock existed: a broken lock must not keep the app from starting.
  - The Tk app (D16) and the `push` command take no lock: either can still run beside a core. Adding the lock to `push` is a small later change if wanted.
  - Owed: the lock is tested for real on Windows only (two processes, a killed holder); the POSIX branch ran over a fake `fcntl` here, and the same real tests run on the macOS and Linux CI runners. A crashed shell during a real device Save, followed by a relaunch, has not been tried on a duckyPad.

## 6.2 Beta

- Release the new app as a pre-release: set the app version to `5.0.0-alpha.1` ([build-and-release.md](../build-and-release.md) §8), merge, and push the tag `v5.0.0-alpha.1`. This first release ends Tk support (D12): from then on `release_tag.py` refuses Tk tags, and the last Tk release stays on the releases page.
- The release page explains the unsigned-app steps per OS ([README.md](README.md) §4) and the udev rule on Linux: the workflow puts `app/release-notes.md` first (6.1). Review it against the app before the first release.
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
