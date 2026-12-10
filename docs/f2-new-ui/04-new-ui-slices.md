# Phase 4: the new UI in slices

**Goal:** build the chosen layout over the core process, one slice at a time. Tk stays the default UI and keeps working until [phase 6](06-release-and-tk-retirement.md).

Depends on phase 0 (the layout) and phase 3 (the core process).

## Layout of the code

- The web UI lives in its own top-level folder with its own `package.json`; the Tauri shell lives beside it. Neither is inside `src/dpconfig`.
- The UI reaches the shell only through one transport module ([README.md](README.md) rule 5). A second implementation of that module is a fake backend for tests and for work in a plain browser.
- The Rust part only opens the window, shows native file and folder dialogs, starts and stops the core, and passes messages; it also remembers the window state (`window_state.rs`), caps the size of `core.log`, where it appends the core's stderr (`core_log.rs`), and times the close guard (`close_clock.rs`).

## Slices

Each slice is one or more PRs, is usable on its own, and ticks rows of `feature-checklist.md` (phase 0).

| Slice | Content | Status |
|---|---|---|
| 4.1 | App frame, theme (system, light, dark), start of the core, status line, error display, the busy overlay | implemented. At start the core makes the app-data folders and writes the welcome lines to its stderr, which the shell appends to `core.log` (A15) |
| 4.2 | Open a local folder with the native picker, choose source and target models, and browse profiles and keys read-only in Pro or 2020 layout | implemented; [Windows test build](../../app/README.md#try-a-windows-test-build). The 2020 view leaves out the encoders, the module pages and the encoder boxes, with no stand-ins (G13, D1) |
| 4.3 | Profile edits: new, duplicate, rename, delete, reorder, colours and the profile settings | implemented. List actions and profile settings edit the loaded session. Controls wait for the command reply so each edit uses the current selection and settings. Profiles reorder by drag, "Move to position" and Alt+arrow keys (`move_profile_to`); removing the last row selects the row before it. An edit that redraws the profile clears the key selection, which closes the key settings and the script panel (P15, B67). Local Save is 4.8. |
| 4.4 | Key grid edits: select, drag to swap, encoders, expansion channels, orientation | implemented: select, pointer drag to swap (no HTML5 drag and drop, for WebKitGTK), keyboard focus and carry (M, Enter, Esc), undo of the last swap (held by the core since 4.10, with Remove key), the Rotate button, encoder captions and module pages. Selecting a key opens its settings (4.5) and scripts (4.6). |
| 4.5 | Key settings: name, colour, the per-key options | implemented: the key settings panel of the selected slot (name box with hint and fit, Remove key, Custom key color, key colour picker, the two options). A key is selected from the 4.4 grid. |
| 4.6 | Script editor: on press and on release, the live compiler error line (no highlighting, D9); the user header editor | implemented: CodeMirror 6 with line numbers and no wrapping (owner 6.13), one undo history per key and tab, the error line marked, a right-click menu, Escape to leave the box, the duckyScript Instructions link; the header editor in a modal with the StdLib Docs link. Text goes to the core after a 0.5 s pause and before every other command, and the core's flush request takes the rest. Fetch Latest is in the More menu (4.7); a key click in the 4.4 grid opens the editor |
| 4.7 | Import and export, backups folder, the stdlib fetch, update notice, links | implemented: the top bar's More menu (`app/src/MoreMenu.tsx`). The core opens every link and folder (`open_link`, `open_app_folder`), so the shell has no opener. Import selects the imported profile (PR-19). Not tested yet on macOS and Linux, nor the Linux root notice on a real root session. |
| 4.8 | Save to a local folder with every question and warning | implemented: the Save button (`app/src/SaveButton.tsx`, on while `State.editable`) and Ctrl+S or Cmd+S, not while a dialog of the page is open. The core runs every refusal and question; the page shows each in its question dialog (warnings with the focus on No, long texts scroll). The status line keeps Save's last line ("Done!", "Save cancelled", "Save FAILED!") until the next edit, and says "Save did not finish" while `State.target_unknown` (a sync that started and failed, B144). Settings, "Backups to keep" sets the kept backup count (B23, `set_backup_keep`), stored like the theme |
| 4.9 | Connect and Save with a device: device picker, firmware gate, Pro mass-storage mode, 2020 HID path | implemented and closed (owner, 2026-12-09): the Pro steps of the [checklist](device-checklist-4.9.md) passed on a real Pro on Windows; the 2020 steps and the steps that need a person at the pad are deferred and block nothing ([deferred-tests-4.9.md](deferred-tests-4.9.md)). The Connect button (`app/src/DeviceControls.tsx`) sends `connect`; the core runs the scan, the picker, the firmware gate, the drive wait or the 2020 dump and the load, and asks every question. The picker (`app/src/DevicePicker.tsx`) shows Model, Serial and Firmware from `Question.devices`. The firmware label (`State.fw_update`) sits under the status line and opens the update page when one is offered. An unknown model shows a message (C22, owner 6.10). Device Save shows the core's phase texts ("Ejecting...", "Opening <profile> on the duckyPad...", "Done!"); a Save note other than "Done!" gets an amber dot. While `State.editable` is false after a failed Connect, the tabs and keys are off with a note (DV-15) |
| 4.10 | Close guard, unsaved-changes prompts, window size memory, undo of Remove key (K10), remaining checklist rows. The shell's part of the close guard is done (phase 3 PR 5: `close_request`, refused during an operation, the unsaved question through the page, a native "close anyway?" dialog for a page silent for 10 s; Quit from the Dock on macOS is a known limit, `core-protocol.md`) | implemented. Window size memory (A5, WN-4: size, position and maximised state in logical px per monitor, clamped to that monitor's work area, else centred on the primary one; `app/src-tauri/src/window_state.rs`); undo (Ctrl+Z or the Undo button) of the last key swap or Remove key (K10), one step held by the core (`undo_key_edit`, `State.key_undo`); the page side of the close guard (D2 to D5, D17: a refused close says which operation to wait for, the flush takes the held text, the close question focuses No); the zoom (A4: `DUCKYPAD_UI_SCALE` is the default, Ctrl+=, Ctrl+-, Ctrl+0 and Settings, stored like the theme); keyboard shortcuts (A18: Ctrl+O, Ctrl+K (Connect), Ctrl+1 to 9, Page Up or Down, `[` and `]`, listed in Settings; Ctrl+K comes with 4.9's Connect). Owed: a run with a monitor unplugged or at another scale (WN-4), the window state and the zoom on macOS and Linux |

Slice 4.9 is the data-loss risk. It ships only after 4.8 has passed its tests, and its first device test uses a spare SD card or a backed-up one.

## Tests

- Component tests for the UI (Vitest), and end-to-end tests in a browser against the fake backend (Playwright).
- The dialog-order checks stay in the Python tests of phase 3; the UI tests check that each question is shown and answered.
- A smoke test of the packaged app on each OS in CI: the window opens and shows the main screen (a screenshot check, not only "the process is alive"). Deferred until after the first new-UI release (owner, 2026-12-09: no UI tests before it). A working version, which passed on Windows, macOS and Linux runners and on the owner's Mac, is parked on branch `feat/wave-1208b-package-smoke`.
- A manual device checklist for 4.9 on the owner's Pro and 2020. Its Pro steps passed on Windows; the rest is in [deferred-tests-4.9.md](deferred-tests-4.9.md).

## Done when

Every row of `feature-checklist.md` is ticked, on Windows at least. The macOS and Linux state comes from [phase 5](05-non-root-and-platforms.md).
