# End-to-end coverage of the user flows (F18 R12)

Every flow of the UI redesign audit's §3.2 (the core loop) and §3.3 (the other flows), and the spec that drives it
against the fake core (`src/transport/fake*.ts`). The audit lives in history: `git show 20eaf33^:docs/ui-redesign/README.md`.
A package that adds or changes a flow adds its row here with its spec.

## §3.2 The core loop

| Step | Spec | What it proves |
|---|---|---|
| Get a device in: Connect a Pro | `connect.spec.ts`, `core-loop.spec.ts` (Pro test) | The picker for two pads, the drive load, the firmware label and its update link |
| Get a device in: Connect a 2020 | `core-loop.spec.ts` (2020 test) | The HID load, 15 keys, its firmware label |
| Get a device in: open a folder, its model asked | `frame.spec.ts`, `core-loop.spec.ts` (Ctrl+O) | The "made from" question, Pro and 2020 layouts |
| Get a device in: from the empty state | `empty-state.spec.ts` | Connect with nothing plugged in keeps its tips; Open a backup |
| Get a device in: Connect fails | `core-loop.spec.ts` (Connect stops) | Old firmware opens the guide; no drive; empty HID reply; a pad it cannot open; nothing loads |
| Pick a profile: list, arrows | `frame.spec.ts`, `command-palette.spec.ts`, `editor-shell.spec.ts` | Click and arrow keys on the list; Ctrl+K right after a tab switch opens the palette every time (20 tries) |
| Pick a profile: a list of 30, search | `profile-list.spec.ts` | 30 rows, End scrolls to the last, the filter keeps the selected row, Escape clears it, a right-click on a row opens the profile menu |
| Pick a profile: colour and key count in the list | `profile-facts.spec.ts` | The row's colour swatch, key count and its description |
| Pick a profile: Ctrl+1..9, Page Up/Down | `core-loop.spec.ts` (2020 test), `profile-settings.spec.ts` | The core receives each `select_profile` |
| Pick a key | `key-editor.spec.ts`, `key-grid.spec.ts`, `pad-render.spec.ts` | Keys, knob actions open in the editor area; the pad stays in view (`shell.spec.ts`) |
| Change it: name, script | `key-editor.spec.ts`, `script-editor.spec.ts` | The key strip's name lines, the key menu's options, a click on a key puts the cursor in its script (J1), the script tabs, On Release; typing into an empty slot makes a key named K2 there, renamed later (owner issue 13) |
| Change it: the action builder | `action-builder.spec.ts` | The "Add an action" dialog from the Actions button and Ctrl+K: a media key after the script and its undo, a recorded shortcut in an empty slot, a typed name kept, Escape and Tab while recording |
| Change it: key colour and options | `core-loop.spec.ts` (2020 and Pro tests), `key-editor.spec.ts`, `profile-settings.spec.ts` | The key menu's own colour, picked colour, Don't repeat and Allow abort reach the core; each knob card's Sensitive switch under the pad (owner 30-34) |
| Check it: script error | `script-editor.spec.ts`, `core-loop.spec.ts` (script error) | The live check in the Problems bar; Save stops, names the key and line, then saves once fixed |
| Check it: a problem count per profile in the list | `profile-facts.spec.ts`, `profile-list.spec.ts` | A script error adds a count to its profile's row and undo removes it; a profile of 30 with a failing key |
| Check it: the Problems panel (F24 B2) | `editor-shell.spec.ts` | Ctrl+Shift+M and its toggle; a click on another profile's row shows it, on a key's row opens the key, on the open script's row puts the cursor in it |
| Put it on the pad: Save a folder | `save.spec.ts` | Skipped files, delete confirm, stale key files, the steps, "Removed Media." |
| Put it on the pad: Save a 2020 | `core-loop.spec.ts` (2020 test) | "Done!", "Changed Media.", nothing unsaved |
| Put it on the pad: Save a Pro drive | `connect.spec.ts`, `core-loop.spec.ts` (Pro test) | The Eject and Reboot steps; an eject that times out |
| Put it on the pad: Deploy (owner issues 14-17) | `connect.spec.ts`, `core-loop.spec.ts` | Deploy runs in a modal "Deploying to duckyPad Pro" with its steps, ends "Deployed to duckyPad Pro" and closes; Connect reads Connected and is off while connected |
| Put it on the pad: a sync that fails | `save.spec.ts` | "Save did not finish", unsaved until a Save ends well |
| Put it on the pad: the Save preview (F21) | `save-preview.spec.ts`, `save.spec.ts`, `core-loop.spec.ts` | Added, changed and removed profiles after the delete question; Save is a danger button when a profile goes; Cancel writes nothing and keeps the edits; Show Save preview off asks nothing and survives a reload |
| Every step: a question's buttons | `question-labels.spec.ts` | The page shows the button names the core sends and answers with the button's value |
| Every step: a narrow window | `narrow-window.spec.ts`, `shell.spec.ts` | Open folder, Connect, Save and the rooms rail stay on screen at any width; at 900x640 the whole pad and Rotate show with no scroll on a 2020 and a Pro, upright and turned; at 900x480 keys stay 30px and the pane scrolls |

## §3.3 The other flows

| Flow | Spec | What it proves |
|---|---|---|
| 1. Arrange keys: drag, M to carry, undo, remove | `key-grid.spec.ts`, `shell.spec.ts`, `undo.spec.ts` | Swap by drag and keyboard, Ctrl+Z and Undo, the pad stays put; the Key tools buttons remove and duplicate a key and Undo takes each back; a key made on an empty slot goes away with one Ctrl+Z (owner 20, 24, 35, 43) |
| 1. Arrange keys: snippet library (F22e) | `snippets.spec.ts` | Save a key, rename the snippet, insert it in another profile, verify its script, undo the replacement and remove the snippet |
| 1. Arrange keys: copy and paste a key (F22c) | `key-clipboard.spec.ts` | Ctrl+C on key 3 of one profile, Ctrl+V into an empty slot of another: its colour and both scripts; Ctrl+Z empties it; a paste over a key and Undo paste bring the key and its script back |
| 2. Manage profiles: new, duplicate, rename, move, remove | `profile-actions.spec.ts`, `profile-reorder.spec.ts`, `command-palette.spec.ts`, `profile-dialogs.spec.ts` | Name rules, drag and Alt+arrow reorder (the dragged tab follows the pointer and the others slide aside, owner 21, 50), remove confirm; Rename and Move to position from the palette; a profile dialog hands the focus to the selected tab |
| 2. Manage profiles: import, export | `device-room.spec.ts` | From the Device room and the palette: the imported profile is selected; the zip the core wrote |
| 3. Profile look: background, dim, sensitivity, rotate | `profile-settings.spec.ts`, `key-editor.spec.ts`, `key-grid.spec.ts`, `pad-render.spec.ts` | In the "profile settings" dialog from the path row, the profile menu's Settings... and the palette, kept per profile; the landscape pad turns |
| 3. Profile look: rotate warns of long names, the knob captions, the module strip | `ProfileGrid.test.tsx`, `CommandPalette.test.tsx` (vitest) | A turned pad names the keys longer than 4 letters; knobs read Knob 1/2 with the action; the module strip hides from the pad, Settings and the palette (owner issues 5, 7, 9) |
| 3. Profile look: the colours the profile uses | `ProfileSettings.test.tsx` (vitest) | The picker's swatches of the profile's colours pick one (owner issue 12) |
| 2. Pad copies: New pad copy's model | `PadCopies.test.tsx` (vitest) | With no pad connected neither Pro nor 2020 is picked and the copy waits; a connected Pro is picked first (owner issue 6) |
| 3. Profile look: key-down colour | `profile-settings.spec.ts` | Turned on, picked, kept per profile; the core receives both commands |
| 4. User header and stdlib | `script-editor.spec.ts`, `editor-shell.spec.ts`, `device-room.spec.ts` | The header card opens the header's editor tab (also from the palette), its check; the stdlib fetch from the palette |
| 5. Backups and restore | `device-room.spec.ts`, `empty-state.spec.ts`, `save.spec.ts` | The Device room opens the backups folder; a backup opens as a folder; Save runs its Backup step |
| 6. Settings | `frame.spec.ts`, `settings-room.spec.ts`, `save-preview.spec.ts`, `editor-shell.spec.ts` | The Settings room: theme and light or dark (Catppuccin dark by default); backups to keep reach the core and a bad count is refused; zoom; Show Save preview; Reset pane sizes |
| 6. Help and links | `settings-room.spec.ts`, `device-room.spec.ts`, `command-palette.spec.ts` | Shortcut sheet from Settings and `?`, the links and the logs folder, the palette |
| 6. App update | `settings-room.spec.ts` | The rail marks Settings; its button and the palette offer it; a failed install says why; a second installs the release |
| 6. Firmware update | `device-room.spec.ts`, `connect.spec.ts` | The rail marks Device; Firmware page and Update firmware in the Device room; the status bar's firmware label |

## The F24 B2 shell

| Flow | Spec | What it proves |
|---|---|---|
| Rooms rail | `editor-shell.spec.ts`, `settings-room.spec.ts`, `device-room.spec.ts` | Edit profiles, Device and Settings switch the room; the palette goes to them; a key picked from the palette brings the Edit room back |
| Editor tabs | `editor-shell.spec.ts` | A pick replaces the preview tab, a double-click keeps it, a click on a tab selects its key, its close button |
| Split groups | `editor-shell.spec.ts` | Ctrl+\ splits up to three groups, Ctrl+Shift+\ splits down; a group that is not focused looks as the focused one; one click in it focuses it, and its Allow abort switch focuses it and applies; a tab drags into another group (owner issues 1-4); a split down inside a right split nests, and a tab dropped on a group's edge splits there (owner 38-42) |
| Splitters | `editor-shell.spec.ts` | Arrow keys and a drag resize; the sizes and the Problems panel survive a reload; a double-click resets one; Settings "Reset pane sizes" resets all |
| Key menu, snippets | `key-clipboard.spec.ts`, `key-grid.spec.ts`, `snippets.spec.ts` | Copy key, Paste key, Remove key and Snippet library... in the key menu; the snippets dialog stays open across profiles; Ctrl+K inserts a snippet |

## Not testable against the fake core

| Flow | Why |
|---|---|
| Try it: press the key on the pad | It needs a real pad; the fake core reaches no device. F7's OLED preview, once built, gets its own test. |
| Put it on the pad: an unsaved count | Not built yet: the status bar shows "Unsaved", not a count. |
| Restore a backup onto the pad | No such flow in the app: the backups message says to copy the folder back to the SD card. |
| Get a device in: the model from the folder's layout | Not built yet: Open folder asks "made from" unless the folder's name or `pad.json` tells the model. |
