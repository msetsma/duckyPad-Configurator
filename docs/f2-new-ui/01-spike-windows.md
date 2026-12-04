# Phase 1: spike on Windows

**Goal:** prove on Windows that the chosen shape works, and confirm Tauri or switch to Electron. The code is throwaway and lives on its own branch; none of it merges.

Owner decision D6: the spike runs on Windows only. Its macOS and Linux parts are in [phase 5](05-non-root-and-platforms.md).

## What to build

A minimal Tauri v2 app with a React page and the Python core as a frozen sidecar (PyInstaller, one-folder build shipped as a resource), talking JSON over stdio.

## Checks (each ends in pass or fail)

| # | Check | Pass |
|---|---|---|
| S1 | **Build.** A GitHub Actions job builds a Windows installer with the sidecar inside. | The installer installs and the app starts on a Windows PC without Python, Node or Rust. Record the installer size and the time from start to a usable window. |
| S2 | **Key grid.** 68 slots, drag by pointer events. | 50 of 50 swaps work, including onboard key to encoder and to expansion channel. |
| S3 | **Editor.** CodeMirror 6, plain text, no language support (D9). | Copy, paste and undo work. One compiler error from the real compiler marks the right line. |
| S4 | **Theme.** | A change of the Windows theme reaches the page and the title bar without a restart. |
| S5 | **Folder dialog.** Opened from a core request. | A path comes back 50 of 50 times with no hang. |
| S6 | **Close guard.** During a fake 10 s job, and with unsaved edits. | The close button and Alt+F4 are refused during the job, and ask when edits are unsaved. |
| S7 | **Save bridge.** The real `save_flow` saves into a local folder through the bridge. | The order of questions equals the order of the record fakes in `tests/profile`. 100 edit commands sent during the Save are all refused. The page stays responsive during the compile. |
| S8 | **Window dies during Save.** Kill or reload the window at each question, and once during the file writes. | A pending question is answered No or cancel. Afterwards the target folder is unchanged or complete, never partial. No core process is left running. |
| S9 | **Devices, read-only.** Enumeration and the info query, for the Pro and the 2020, from the installed app. | A valid firmware reply 20 of 20 times for each pad. No reset, file, dump or mass-storage command is sent. |
| S10 | **Logging.** | Core log output does not corrupt the message stream (`console_log` writes to `sys.stdout` today). |

## Decision at the end

- All pass: Tauri is confirmed. Write the measured numbers and the lessons here, then start phase 3.
- S1, S5, S6 or S8 fail because of the shell and have no clean fix: repeat those checks with Electron and the same page. Record the result and update [README.md](README.md) D2.
- S7 or S8 fail because of the core: the bridge design in phase 3 changes before any UI work starts.

## Limits

- Never press Connect or Save against a real device in this phase. S7 and S8 use local folders only.
- No hardware command besides enumeration and the info query (S9).
- Nothing from the spike branch is copied into `src/` without a review.
