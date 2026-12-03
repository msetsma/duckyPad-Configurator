# Phase 6: release pipeline, beta, and the end of Tk

**Goal:** users install the new app from GitHub Releases on Windows, macOS and Linux; then the new UI becomes the default and Tk is removed.

Depends on phases 4 and 5.

## 6.1 Release pipeline

- A workflow builds on a version tag: a Windows installer, a macOS `.dmg` (ad-hoc signed), and the Linux packages chosen in Q4. Each OS builds on its own runner, because PyInstaller does not cross-compile.
- The workflow attaches the files and their checksums to a draft GitHub release on the fork. The owner publishes it.
- The app version keeps one source. Today the build scripts read `THIS_VERSION_NUMBER` from `src/duckypad_config.py` as text; the Tauri config and the web package must take the same value, and a test checks that they agree.
- The update check points at the fork's releases, not upstream's, for the new app.
- The frozen core is built with locked dependencies (`uv sync --locked`), and the web build with a lock file.

## 6.2 Beta

- Release as a pre-release beside the Tk builds.
- The release page explains the unsigned-app steps per OS ([README.md](README.md) §4) and the udev rule on Linux.
- Collect problems for a set time; the owner decides when it ends.

## 6.3 Switch and removal

1. The new app becomes the main download. Tk builds stay available for one release as a fallback.
2. Remove Tk: `dpconfig/entrypoints/tk`, the Tk tests and goldens under `tests/ui`, the Tk build scripts and their tests, and the `darkdetect` dependency if nothing else uses it. The removal is its own PR, after a release without open parity problems.
3. Update `CLAUDE.md`, `docs/architecture.md`, `docs/build-and-release.md`, `docs/user-flows.md` and `tests/README.md`.
4. Decide Q5: what the source zip for pip users becomes.

## 6.4 Later, not part of F2

CLI installs that point at the same releases: a Homebrew tap, a winget manifest, a Linux install script. Homebrew and winget have their own rules for unsigned apps, to be checked then.

## Done when

- A tagged release with packages for all three OSes exists on the fork, and the owner has installed each on a clean machine.
- Tk is removed and the suite is green.
- Q3 and Q5 are answered.
