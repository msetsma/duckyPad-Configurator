# End-to-end coverage of the user flows (F18 R12)

Every flow of the UI redesign audit's §3.2 (the core loop) and §3.3 (the other flows), and the spec that drives it
against the fake core (`src/transport/fake*.ts`). The audit lives in history: `git show 20eaf33^:docs/ui-redesign/README.md`.
A package that adds or changes a flow adds its row here with its spec.

## §3.2 The core loop

| Step | Spec | What it proves |
|---|---|---|
| Get a device in: Connect a Pro | `connect.spec.ts`, `core-loop.spec.ts` (Pro test) | The picker for two pads, the drive load, the firmware label and its update link |
| Get a device in: Connect a 2020 | `core-loop.spec.ts` (2020 test) | The HID load, 15 keys, its firmware label |
| Get a device in: open a folder, its model asked | `frame.spec.ts`, `core-loop.spec.ts` (Ctrl+O) | Both model questions, Pro and 2020 layouts |
| Get a device in: from the empty state | `empty-state.spec.ts` | Connect with nothing plugged in keeps its tips; Open a backup |
| Get a device in: Connect fails | `core-loop.spec.ts` (Connect stops) | Old firmware opens the guide; no drive; empty HID reply; a pad it cannot open; nothing loads |
| Pick a profile: list, arrows | `frame.spec.ts`, `command-palette.spec.ts` | Click and arrow keys on the list |
| Pick a profile: a list of 30, search | `profile-list.spec.ts` | 30 rows, End scrolls to the last, the filter keeps the selected row, Escape clears it, a right-click opens the profile menu |
| Pick a profile: colour and key count in the list | `profile-facts.spec.ts` | The row's colour swatch and key count |
| Pick a profile: Ctrl+1..9, Page Up/Down | `core-loop.spec.ts` (2020 test), `profile-settings.spec.ts` | The core receives each `select_profile` |
| Pick a key | `inspector.spec.ts`, `key-grid.spec.ts`, `pad-render.spec.ts` | Keys, knob actions; the pad stays in view (`shell.spec.ts`) |
| Change it: name, script | `inspector.spec.ts`, `script-editor.spec.ts` | Name lines, the script tabs, On Release |
| Change it: the action builder | `action-builder.spec.ts` | A media key after the script and its undo, a recorded shortcut in an empty slot, a typed name kept, Escape and Tab while recording |
| Change it: key colour and options | `core-loop.spec.ts` (2020 and Pro tests) | Custom key colour, picked colour, auto-repeat and abort reach the core |
| Check it: script error | `script-editor.spec.ts`, `core-loop.spec.ts` (script error) | The live check; Save stops, names the key and line, then saves once fixed |
| Check it: a problem count per profile in the list | `profile-facts.spec.ts`, `profile-list.spec.ts` | A script error adds a count to its profile's row and undo removes it; a profile of 30 with a failing key |
| Put it on the pad: Save a folder | `save.spec.ts` | Skipped files, delete confirm, stale key files, the steps, "Removed Media." |
| Put it on the pad: Save a 2020 | `core-loop.spec.ts` (2020 test) | "Done!", "Changed Media.", nothing unsaved |
| Put it on the pad: Save a Pro drive | `connect.spec.ts`, `core-loop.spec.ts` (Pro test) | The Eject and Reboot steps; an eject that times out |
| Put it on the pad: a sync that fails | `save.spec.ts` | "Save did not finish", unsaved until a Save ends well |
| Put it on the pad: the Save preview (F21) | `save-preview.spec.ts`, `save.spec.ts`, `core-loop.spec.ts` | Added, changed and removed profiles after the delete question; Save is a danger button when a profile goes; Cancel writes nothing and keeps the edits; Show Save preview off asks nothing and survives a reload |
| Every step: a question's buttons | `question-labels.spec.ts` | The page shows the button names the core sends and answers with the button's value |
| Every step: a narrow window | `narrow-window.spec.ts` | Open folder, Connect and Save stay on screen at any width |

## §3.3 The other flows

| Flow | Spec | What it proves |
|---|---|---|
| 1. Arrange keys: drag, M to carry, undo, remove | `key-grid.spec.ts`, `shell.spec.ts` | Swap by drag and keyboard, Ctrl+Z and Undo, the pad stays put |
| 1. Arrange keys: snippet library (F22e) | `snippets.spec.ts` | Save a key, rename the snippet, insert it in another profile, verify its script, undo the replacement and remove the snippet |
| 1. Arrange keys: copy and paste a key (F22c) | `key-clipboard.spec.ts` | Ctrl+C on key 3 of one profile, Ctrl+V into an empty slot of another: its colour and both scripts; Ctrl+Z empties it; a paste over a key and Undo paste bring the key and its script back |
| 2. Manage profiles: new, duplicate, rename, move, remove | `profile-actions.spec.ts`, `profile-reorder.spec.ts`, `command-palette.spec.ts`, `profile-dialogs.spec.ts` | Name rules, drag and Alt+arrow reorder, remove confirm; Rename and Move to position from the palette; a profile dialog hands the focus to the selected tab; the narrow list has no empty row |
| 2. Manage profiles: import, export | `more-menu.spec.ts` | The imported profile is selected; the zip the core wrote |
| 3. Profile look: background, dim, sensitivity, rotate | `profile-settings.spec.ts`, `key-grid.spec.ts`, `pad-render.spec.ts` | Kept per profile; the landscape pad turns |
| 3. Profile look: key-down colour | `profile-settings.spec.ts` | Turned on, picked, kept per profile; the core receives both commands |
| 4. User header and stdlib | `script-editor.spec.ts`, `more-menu.spec.ts` | Header editor and its check; the stdlib fetch |
| 5. Backups and restore | `more-menu.spec.ts`, `empty-state.spec.ts`, `save.spec.ts` | The backups folder opens; a backup opens as a folder; Save runs its Backup step |
| 6. Settings | `frame.spec.ts`, `app-menu.spec.ts`, `save-preview.spec.ts` | Theme; backups to keep reach the core and a bad count is refused; zoom; Show Save preview |
| 6. Help and links | `more-menu.spec.ts`, `command-palette.spec.ts` | Shortcut sheet, links, the palette |
| 6. App update | `app-menu.spec.ts` | The menu offers it; a failed install says why; a second installs the release |

## Not testable against the fake core

| Flow | Why |
|---|---|
| Try it: press the key on the pad | It needs a real pad; the fake core reaches no device. F7's OLED preview, once built, gets its own test. |
| Put it on the pad: an unsaved count | Not built yet: the status bar shows "Unsaved", not a count. |
| Restore a backup onto the pad | No such flow in the app: the backups message says to copy the folder back to the SD card. |
| Get a device in: the model from the folder's layout | Not built yet: Open folder always asks both model questions. |
