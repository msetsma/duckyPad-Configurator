# Archive: decisions of the second parallel wave of 2026-12-07

The owner was away and asked the agents to decide for themselves and record each decision with its reason. History, not current guidance; the live docs describe the result.

Work items, each built in its own thread and branch, then merged into `feat/parallel-roadmap-work-items-1`: F2 slice 4.8 and the parts of 4.10 that do not need Save.

## Orchestration

| Decision | Why |
|---|---|
| Run slice 4.8 and part of 4.10 (window size memory, undo of Remove key) side by side | `docs/roadmap.md` lists slices 4.8 to 4.10 as next. The 4.10 parts chosen touch neither Save nor the 4.8 files, so the two threads could not collide. |
| Leave out 4.9 (device Save) | The slice plan ships 4.9 only after 4.8 has passed its tests, and its first run needs a device test with a backed-up SD card. |
| Leave out F12's pending model run, F14 and F6's macOS `sudo` run note | F12's run is a headless `claude -p` run the owner starts. F14 needs a firmware fork and owner answers. The macOS change cannot be tested on the Windows machine this wave ran on. |
| One integration branch and one PR | As in the first wave of 2026-12-07; it avoids stacked PRs (owner rule). |
| On merge, the 4.10 row no longer says D5 and B24 wait for Save | 4.8 shipped Save and Ctrl+S in the same branch. |

## Slice 4.8, local Save


| Decision | Why |
|---|---|
| The page adds no Save check or question of its own; it sends `save` and shows the core's questions in the existing question dialog | Edge-case rule: the UI never moves a core check into its own code. The core already asks every Save question in Tk's order, tested in Python (`test_operations.py`). |
| Save is on while `State.editable` and the page is idle, also with zero profiles or with too many | B1 (Tk: off until a load). PR-5: an empty model is valid. The core refuses too many profiles (B4). |
| Device targets are not blocked in the page | Connect stays off until 4.9, so only a local folder can be loaded. The core's Save is the same for every target. |
| Ctrl+S and Cmd+S (B24) are done here, not in 4.10 | The kickoff named the shortcut. 4.10's thread covers the close guard, the window size and K10. |
| The shortcut does nothing while a dialog of the page is open (rename, move, export picker, header editor), but always blocks the browser's "Save page as" | Such a dialog holds an edit that is not in the model yet. A Save under it would write without that edit. |
| Key repeat of the shortcut is ignored | Holding the keys must not send a second Save, which the core would refuse with an error card. |
| New `State.target_unknown` (core change), `PROTOCOL` stays 3 | DV-29 and DV-31 ask for an error state after a sync that failed part way. Without the flag the page could only guess from status text. An older page ignores an extra field, so no peer breaks. |
| While `target_unknown`, the status line says "Save did not finish" with a red dot and "The folder (or the duckyPad) may hold old and new files. Save again." | The core's dialog already says why. The line says what to do, and it stays until a Save ends well (B144). |
| After a Save the status line keeps the core's last line ("Done!", "Save cancelled", "Save FAILED!") under the target, until `unsaved` changes | B17 and DV-35 want "Done!" shown. Tk keeps the line forever. Once the next edit makes the model unsaved, "Done!" would mislead. |
| A last line that ends in "..." is not shown as the outcome | Every in-progress status in the core ends in "...". B25 before the sync leaves one ("Writing ..."). DV-31 says not to copy that stale line. |
| The client records the finished operation (`CoreView.finished`) when `State.operation` goes back to null | The status texts arrive during the operation. The page needs them after it, and a reload starts empty, as it should. |
| Long question texts scroll inside the dialog; the title and buttons stay in view | WN-18: Save's lists (skipped paths, old key files, long names) can run past the window. |
| Warning questions keep No as the first button, which gets the focus | DV-23: Enter must not delete. A test checks the focus and Enter. |
| The fake core's Save lives in `app/src/transport/fake-save.ts`, with `saveSetup` for skipped paths, old key files and a failing sync | It keeps `fake.ts` small. Tests and a browser session can reach every question and outcome without a real target. |
| The fake asks "Delete profiles?" from the names the target held at the load or the last Save | It behaves like the real plan. Removing a profile in the page leads to the question with no test hook. |
| The fake does not raise the 2020 dropped-keys question or the link refusal | Its sample profiles have no hidden keys and no links. The page shows these like any other warning or error, and Python tests cover their order. |
| The UI control for the kept backup count (B23) is left open | It is a new setting with its own design, not part of showing Save's questions. The prune already runs in the core after every finished Save. |

## Slice 4.10, window size and K10

The owner was away; the implementation thread made these choices. Branch `feat/window-state-and-undo-remove-key`.

| Decision | Why |
|---|---|
| Window size memory is our own Rust module (`app/src-tauri/src/window_state.rs`), not `tauri-plugin-window-state` 2.5.1 | Read from the plugin's 2.5.1 source: it stores physical px, so a window moved to a monitor at another scale comes back at the wrong size; it clamps neither size nor position and restores the position only when the saved rect still meets a monitor, which leaves a window partly off screen. WN-4 asks for logical px and a clamp. The module is about 390 lines plus 200 of tests, and needs no new crate and no capability entry |
| Store the rect in logical px relative to the monitor's origin, with the monitor's name and physical origin, plus the maximised flag | Logical px keep the size on screen across a scale change. Relative to the monitor, the position survives a change of that monitor's scale or of the layout of the others. Name plus origin tells two monitors of the same model apart; the name alone is the fallback when the origin moved |
| Clamp the outer frame, not the inner size, to the monitor's work area; on a lost monitor, centre on the primary monitor (else the first) | The inner size alone left the bottom of the frame about 37 px under the taskbar in the live test. Centring is the first-start behaviour, so a lost monitor looks like a fresh start |
| The main window starts hidden (`"visible": false`) and centred (`"center": true`); `restore` places it, maximises it if saved so, then shows it | No visible jump from the default place to the saved one. A first start or an unreadable file keeps Tauri's own centring |
| Write the file once, at `RunEvent::Exit`; keep the state in memory meanwhile | One write per run, no writes during a drag, nothing written on a crash (the last good file stays). The close guard already decides when the app exits |
| A small state machine (`Tracker`) follows `Moved` and `Resized` and keeps the last normal rect | On Windows the move that maximises arrives while `is_maximized` is still false, so the maximised position would have replaced the normal one. The resize that follows takes that move back, the same idea as the plugin's previous-position field. A minimised window keeps the normal rect too |
| The tracker is seeded from the placed window after a restore, not from the file | A clamped restore would otherwise write the unclamped rect back at exit |
| A file with another format number, a non-finite value or a size out of range is ignored (first-start behaviour) | A broken or hand-edited file must never start the window off screen or fail the start |
| Undo of a key swap moves from the page to the core, with Remove key in the same record (`undo_key_edit`, `State.key_undo`) | The page holds no profile data, so it cannot put a removed key and its scripts back. One record for both keeps one rule for Ctrl+Z and the Undo button. This replaces 4.4's page-side swap undo |
| One step, no redo; a newer swap or Remove key replaces the record | Decision 8 and KY-17 ask for undo of the last key edit only. Tk had none, so one step already adds a safety net without a history model |
| The record is dropped for good, after any editor command, once its profile object is no longer selected, a slot of it is no longer shown, or the slot no longer holds what the edit left (a key after a swap, nothing after a remove) | The core accepts only shown slots (B82). A page turn, another profile, naming the emptied slot or a load make the undo surprising or wrong. Other edits, a profile rename included, keep it, since they do not touch the slots |
| Ctrl+Z (Cmd+Z) works on the whole profile panel except text boxes (inputs, CodeMirror); the Undo button sits in the grid hint, labelled "Undo swap" or "Undo remove" | After Remove key the focus is on the key panel's button, not the grid, so a grid-only handler would miss the common case. Text boxes keep their own undo (the name box, one CodeMirror history per key) |
| While a command waits for its reply or an operation runs, Ctrl+Z is swallowed but sends nothing | The page locks input then; letting the key through would reach the browser's own undo |
| `PROTOCOL` stays 3 | Only a new command and a new State field were added; an older page ignores the field and never sends the command |
| The fake core knows the undo's profile by name | The fake builds a new profile object on every edit, so identity cannot work there; it follows a profile rename |
| No other 4.10 row was done (A4 UI scale, A18 shortcuts, the page side of the close guard and the unsaved prompts D2 to D5, D17) | The brief made them optional. D5 and B24 need Save from slice 4.8, which runs in another thread, and the prompts touch `App.tsx` beside it |
| Not tested by hand: a monitor unplugged between runs, a scale change between runs, macOS and Linux | A monitor unplug or DPI change cannot be done here; unit tests of `place` cover a lost monitor, another scale and a smaller work area. macOS and Linux wait for phase 5 |

## Review fixes (PR #157)

A review thread on another vendor's model (Codex) read the merged branch. Each finding was checked against the code and fixed in this PR.

| Finding | Decision | Why |
|---|---|---|
| Ctrl+Z with the key colour picker open undid a swap behind it, and Apply then coloured the newly selected key | `onUndoKey` ignores Ctrl+Z while any dialog of the page is open; `dialogOpen` moves to `app/src/pageDialog.ts`, shared with Save's Ctrl+S | The page's dialogs hold a draft for the current selection, as Save's shortcut already assumed. Blocking the key covers every dialog at once; binding each draft to its slot would fix only the colour picker. |
| A swap into an empty slot stayed undoable after a new key was made in the emptied source, and the undo then moved that new key | `KeySwap` records the key objects the move left in both slots; `undoable` checks both by identity. The fake core checks whether the source still holds a key | Identity is what "the slots hold what the edit left" means; a renamed or recoloured key is the same object, so those edits keep the undo as before. |
| On macOS with mixed scales, a restored window could land on the wrong monitor at the wrong size | On macOS `put` passes the rect in logical px of the monitor it lands on (`scale_at`); Windows and Linux keep physical px | The reviewer traced tao 0.38's macOS backend, which converts physical px with the window's current scale. Not tested on a Mac (none available); `scale_at` has a unit test. |
| The exit write truncated `window-state.json` before the new text was complete | `write_replacing` writes a sibling `.tmp` file and renames it over the old one | A cut write leaves the last good file. |
| Two Saves within one second wrote into one backup folder, so a removed profile was never deleted (pre-existing, B179) | `save_flow.make_backup_dir_name` moves a taken name to the next free second | Data-loss class bug (AGENTS.md: fix first). Ctrl+S makes two quick Saves easy. A later second keeps the name format `backup_retention` and `scan_md5` read, unlike a suffix. |

