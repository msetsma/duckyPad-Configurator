# New UI

Feature F2 replaces the Tk window with a Tauri v2 shell and a React + TypeScript page, with the Python core shipped inside as a background process. The plan is in [[docs/f2-new-ui/README.md]].

The page lives in [[app/src]] and the Rust shell in [[app/src-tauri]]. The core is [[src/dpconfig/entrypoints/core_process]], frozen from [[src/duckypad_core.py]].

## Shape

The page talks to the shell, the shell talks to the core over stdio, and the core talks to the device. Python owns all state.

The page holds no profile data. It renders versioned state snapshots and sends commands. The connect, save and firmware-gate flows run unchanged and synchronously on one core thread; a dialog becomes a question sent to the page, and the flow blocks until the answer comes. The page reaches the shell through one transport module ([[app/src/transport]]), so a switch to Electron would change only that module and the shell. In a plain browser the page runs against a fake core, [[app/src/transport/fake.ts]].

At start the core claims stdout for the protocol and starts its log through [[src/dpconfig/entrypoints/common/log_setup.py#configure]]. Then it makes its app-data folders and writes its welcome lines to the log, before it takes the one-core lock ([[src/dpconfig/entrypoints/core_process/operations.py#prepare_app_data]]). Log lines go to stderr and to `<app data>/logs/core_process.log`, never to stdout. The shell appends stderr to `core.log` and moves a `core.log` over 1 MB to `core.log.1` when the core starts ([[app/src-tauri/src/core_log.rs#rotate_if_full]]).

The shell keeps its own log, `<app data>/logs/shell.log` next to the core's, rotated like it ([[app/src-tauri/src/shell_log.rs#LogFile]]). The page sends its uncaught errors, unhandled rejections, error cards and core stops there through the `page_log` command ([[app/src/pageLog.ts#installPageLog]]): an error's type and frames and a card's title, never a message or detail that could quote a script.

## Import rules

`pnpm depcruise` checks the page's imports against [[app/.dependency-cruiser.cjs]] in both CI tiers when `app/` changed. It keeps the page on one transport module.

The rules: no import cycles; only [[app/src/transport/tauri.ts]] imports `@tauri-apps/api`; app code picks a transport only through [[app/src/transport/index.ts]]; app code imports no test file and no devDependency; every import resolves, so an unlisted package, a typo or a missing file fails; no module is an orphan. It parses with swc because TypeScript 7.0 has no JS API it can use, so its `missing-tsc-transpiler` notice is expected. It resolves each package through its `exports` field, as Node and Vite do.

## Page controls

The page builds dialogs, lists, menus and form controls from ui-sdk components rather than hand-written ARIA roles (D18, [[decisions#New UI stack]]).

[[app/src/styles.css]] imports ui-sdk's `layer.css` first and styles each part through its `data-slot` and state attributes with the app's own tokens. The core's questions show in an ui-sdk alert dialog ([[app/src/App.tsx#QuestionDialog]]) that Escape cannot close, because No goes on writing for some questions (D17); the error list stays usable over it. [[app/src/test-setup.ts]] stubs the popover and layout calls jsdom lacks.

## Local folder browser

Open folder reads a local profile tree through [[src/dpconfig/service_layer/connect_flow.py#open_folder]]. The source model determines file numbering. The target model determines the visible slots.

The shell opens the native picker through [[app/src-tauri/src/lib.rs#pick_path]]. The page renders the selected profile from [[src/dpconfig/entrypoints/core_process/protocol.py#ProfileView]] and the core's visible slots in [[app/src/ProfileGrid.tsx#ProfileGrid]]. Selecting another profile requests a new snapshot. [[app/src/ProfileActions.tsx#ProfileActions]] sends list edits to [[src/dpconfig/entrypoints/core_process/editor.py#Editor]]. [[app/src/ProfileSettings.tsx#ProfileSettings]] edits colours, dimming and encoder sensitivity. The page waits for each command's reply before enabling another profile edit. The core publishes the updated selection and settings before that reply.

### Profile reorder

Drag, "Move to position" and Alt+arrow keys all send one [[src/dpconfig/entrypoints/core_process/records.py#MoveProfileTo]]; the core selects the source row and swaps it one row at a time.

[[src/dpconfig/entrypoints/core_process/editor.py#Editor#_move_profile_to]] reuses Tk's `shift_up` and `shift_down`, so a move keeps Tk's order rules and the moved profile stays selected. [[app/src/profileReorder.ts#useProfileReorder]] runs the tab drag on pointer events, since the Tauri webview takes HTML drag and drop for file drops, and keeps the focus on a tab moved by keyboard. [[app/src/ProfileMoveDialog.tsx#ProfileMoveDialog]] asks for the new position.

Removing the last row selects the row before it, an owner decision where Tk selects nothing ([[src/dpconfig/entrypoints/core_process/editor.py#Editor#_remove_profile]]).

## Key grid edits

The grid sends `select_key`, `move_key`, `turn_page` and `set_landscape`; the core's `key_grid_flow` decides, and the page only draws the state it gets back.

[[app/src/ProfileGrid.tsx#ProfileGrid]] makes every shown slot a button. Drag to swap uses pointer events in [[app/src/useKeyDrag.ts#useKeyDrag]], since WebKitGTK has no HTML5 drag and drop: the drop target is the slot under the pointer, a drop off every slot selects the dragged key again, and Escape cancels. Without a mouse, arrows move the focus by screen position ([[app/src/keyGrid.ts#arrowTarget]]), M carries a key and Enter drops it. A carry ends when its slot leaves the screen, as the core accepts only shown slots (B82), and when another profile is shown. The Undo button and Ctrl+Z are the core's (see Key edit undo). Rotate toggles between the two layouts `config.txt` stores; [[app/src/keyGrid.ts#switchOrder]] turns the screen order a quarter left without changing slot numbers. The fake core runs `move_key` and `set_landscape` in [[app/src/transport/fake-key-grid.ts#runGridCommand]] and builds the key panel of the result with the key settings fake; `select_key` and the page turn run in [[app/src/transport/fake.ts]].

## Key edit undo

Ctrl+Z or the Undo button in the grid hint undoes the last key swap or Remove key, one step (K10, KY-17). The core holds the edit and the removed key, scripts included, since the page holds no profile data.

[[src/dpconfig/entrypoints/core_process/editor.py#Editor#_move_key]] and [[src/dpconfig/entrypoints/core_process/editor.py#Editor#_remove_key]] record a [[src/dpconfig/entrypoints/core_process/key_undo.py#KeySwap]] or [[src/dpconfig/entrypoints/core_process/key_undo.py#KeyRemoval]]; [[src/dpconfig/entrypoints/core_process/editor.py#Editor#_undo_key_edit]] reverses it and selects the slot. The edit stays undoable while its profile object is selected, its slots are shown and its slots hold what the edit left: the same key objects in both slots of a swap, the emptied slot of a removal still empty ([[src/dpconfig/entrypoints/core_process/key_undo.py#undoable]]); every edit drops one that is not, so a page turn, another profile, naming the emptied slot or a load ends it for good. `State.key_undo` shows it to the page.

[[app/src/keyUndo.ts#onUndoKey]] handles Ctrl+Z (Cmd+Z) on the profile panel, so it works from the grid and from the focused Remove key button, but never in a text box, where the name box and CodeMirror keep their own undo, and never while a dialog of the page is open ([[app/src/pageDialog.ts#dialogOpen]]), whose draft, such as a key colour, belongs to the selected key. The fake core keeps the same rules in [[app/src/transport/fake-key-undo.ts#undoable]].

## Key settings

[[app/src/KeySettings.tsx#KeySettings]] edits the selected slot from `State.key_editor`: the name box, Remove key, Custom key color, the key colour picker and the two key options.

The name box hands each change to the page's one text sender, [[app/src/editor/textSender.ts#TextSender]], as the script and header boxes do (see Script and header editors). It goes out as `rename_key` after a pause in typing, at once on Enter on a 2020 and on blur, before the page's next command, and in the core's flush, so a name never lands on another key. A name the core refuses because an operation just started is sent again unless the flush took it, and shows no error card. The hint follows `State.key_name_limit`; [[app/src/KeySettings.tsx#nameFit]] shows what the core will store. An empty slot shows only the name box, and typing a name makes the key.

## More menu

The top bar's More menu holds Import, Export, Backups, Logs, the stdlib fetch and docs, the resource links and the app update notice.

[[app/src/MoreMenu.tsx#MoreMenu]] sends `open_link` and `open_app_folder`; [[src/dpconfig/entrypoints/core_process/operations.py#Operations#open_link]] and [[src/dpconfig/entrypoints/core_process/operations.py#Operations#open_app_folder]] open the page or folder from the core, so the Linux root notice stays one core rule and the shell needs no opener. Logs opens the core's log folder, [[src/dpconfig/entrypoints/common/log_setup.py#LOG_DIR]]. Export picks its profiles and folder in the page; a cancelled folder keeps the picker open. After an Import the page selects the new last profile. The "See fetched file?" question follows only a fetch this page started.

## Script and header editors

The selected key's scripts and the user header are edited in plain CodeMirror 6 text boxes: line numbers, no wrapping, the checked error line marked, no syntax highlighting (D9).

[[app/src/editor/ScriptEditor.tsx#ScriptEditor]] shows the On Press and On Release tabs, the box and the core's check line. [[app/src/editor/HeaderEditor.tsx#HeaderEditor]] opens "Edit Headers" as a modal. Closing it stores the text and re-checks the script with `force`; when an operation closes it, the flush takes the text and the re-check follows the operation. Both use [[app/src/editor/CodeEditor.tsx#CodeEditor]]. The script box is mounted anew for each profile, key and tab and after each command, so undo never reaches another key's text; the header box for each open. A remounted script box starts from the text still held for it ([[app/src/editor/pendingText.ts#PendingText#peek]]), so text typed while a reply was due stays visible. The script panel links the duckyScript guide and the header modal the stdlib docs, both through the core's `open_link`.

The page holds typed text in [[app/src/editor/pendingText.ts#PendingText]], one text per box. [[app/src/editor/textSender.ts#TextSender]] sends it after a pause in typing (then `check_script`) and before every other command, one command at a time. The core's `flush` request gets the texts still pending or on their way, so an operation never misses text the page holds; a refused text no flush took is sent again.

## Local Save

Save and Ctrl+S or Cmd+S send one `save`; the core runs every refusal and question of Tk's Save, and the page only shows them and reports how the Save ended.

[[app/src/SaveButton.tsx#SaveButton]] is on while `State.editable` and the page is idle. The shortcut does nothing while a dialog of the page is open, since that dialog holds an edit not yet in the model. Each question shows in [[app/src/App.tsx#QuestionDialog]]; a warning's first button is No, so Enter keeps the data.

[[app/src/status.ts#statusLine]] keeps Save's last status line ("Done!", "Save cancelled") under the target until `unsaved` changes, drops a line that ends in "..." (a step, not an outcome), and says "Save did not finish" while `State.target_unknown`. [[src/dpconfig/entrypoints/core_process/core.py#take_state]] sets that flag from `session.TargetUnknown`, from the start of a sync until a Save ends well (B144). The fake core's Save is [[app/src/transport/fake-save.ts#fakeSave]].

## Device Connect and Save

Connect sends one `connect`; the core runs Tk's scan, picker, firmware gate, drive wait or 2020 dump and load unchanged, and the page shows each question, status line and the firmware label. Not yet run on a real duckyPad.

[[app/src/DeviceControls.tsx#ConnectButton]] is on once the core is ready and off while an operation runs or a reply is due. More than one duckyPad gives the `pick_device` question, which [[app/src/DevicePicker.tsx#DevicePicker]] shows as rows of Model, Serial and Firmware (`Question.devices`): arrows move, Enter or a double-click picks, Escape or Cancel answers -1 and Connect stops. Every other question uses the shared question dialog.

The firmware label ([[app/src/DeviceControls.tsx#FirmwareLabel]], `State.fw_update`) belongs to the loaded duckyPad. [[src/dpconfig/entrypoints/core_process/fw_label.py#fw_update_view]] shows the label the gate made only while the connected device holds that same info reply, so a refused or failed Connect keeps the label of the device still loaded ([[src/dpconfig/entrypoints/core_process/fw_label.py#kept_label]]) and a local folder shows "Firmware: Unknown" (DV-10). An offered update is a link the core opens (`open_link` `firmware_update`). A model this app does not know stops Connect with one error, [[src/dpconfig/entrypoints/core_process/fw_label.py#UNKNOWN_MODEL_TEXT]], where Tk stops silently (owner decision on DV-9, in [[src/dpconfig/entrypoints/core_process/operations.py#Operations#_fw_compatible]]).

Device Save is Local Save plus the core's phase texts ("Ejecting...", "Opening <profile> on the duckyPad...", "Done!"); [[app/src/status.ts#statusLine]] gives any other Save outcome an amber dot, such as "Saved, but not ejected" (B19). After a Connect that fails past its reset, `State.editable` is off: the tabs and keys are disabled with a note to Connect or open a folder (DV-15). The fake core's Connect is [[app/src/transport/fake-connect.ts#fakeConnect]]; the device run is [[docs/f2-new-ui/device-checklist-4.9.md]].


### Firmware update button

Under the firmware label, **Update firmware** and **Flash a file...** send `flash_firmware` (F17), on whenever the page is idle, also before a Connect, so a pad the firmware gate refuses can be updated.

[[app/src/DeviceControls.tsx#FirmwareUpdateButtons]] sends the command; the core runs [[src/dpconfig/entrypoints/core_process/firmware.py#flash_firmware]], the CLI's [[src/dpconfig/service_layer/flash.py#flash]] with the dialog bridge as its questions and `progress` lines as its steps, as one operation. The target is the connected duckyPad, else the one the scan finds; a connected pad that is gone is refused by name ([[src/dpconfig/entrypoints/core_process/firmware.py#not_found_text]]). It flushes first, as every operation. A Pro gets "Unsaved changes" when the connected Pro is the target and the model has unsaved changes, then a last "Update firmware" question before its first write; the end is one message, none after a No. The core holds the one-core lock, so the flash gets [[src/dpconfig/service_layer/flash.py#HeldByCaller]] and opens no second lock.

Once the copy to a pad's card started ([[src/dpconfig/service_layer/flash.py#FlashOutcome]] `pad_changed`), ended well or not, [[src/dpconfig/entrypoints/core_process/operations.py#Operations#flash_firmware]] drops the firmware label; when the pad is the connected one it resets the grid as a failed Connect does, so `State.editable` is off with the profiles still loaded and Save answers [[src/dpconfig/entrypoints/core_process/operations.py#NOT_SAVABLE_TEXT]] until the next Connect. Save never checks a Pro's firmware, so this keeps bytecode for the old firmware off a reflashed pad. A flash that wrote nothing leaves the session as it was. The fake core's flash is [[app/src/transport/fake-flash.ts#fakeFlash]]. Not yet run on a real duckyPad.

## Close guard

The shell sends the window's close as a `close_request`; the core refuses it during an operation and asks "Close without saving?" (No first) when changes are unsaved. The page shows the outcome.

The close request is an operation, so its flush stores the script, key name and header text the page still holds before the core checks `unsaved` (D4). A refused close shows one error card from [[app/src/closeGuard.ts#closeRefusedText]] naming the operation to wait for; [[app/src/core/client.ts#CoreClient]] drops it when the operation ends. The core's worker jobs run only inside an operation, so Tk's "Still working... Close anyway?" (D3) is the same refusal; the shell's own "Close anyway?" covers only a page that stays silent. A reloaded page's `hello` answers an open question No (D17).

## Keyboard shortcuts

Main actions have keys (A18): Ctrl or Cmd with S, O, K, 1 to 9 and Z, Page Up or Down for the profile, `[` and `]` for the expansion module, and the zoom keys.

[[app/src/shortcuts.ts#useShortcuts]] maps a key press through [[app/src/shortcuts.ts#shortcutCommand]] and sends nothing while the page waits for the core or one of its dialogs is open. Page Up, Page Down, `[` and `]` do nothing in a text box or menu, where they edit or move. Ctrl+1 to 9 also reads the key position, for layouts without plain digits. Save's key is in [[app/src/SaveButton.tsx#SaveButton]], undo's in [[app/src/keyUndo.ts#onUndoKey]]. Settings lists them all from [[app/src/shortcuts.ts#SHORTCUT_LIST]].

## Settings dialog

The top bar's Settings button opens the zoom, the count of backups Save keeps, and the shortcut list. The page stores the zoom and the count in local storage, as it stores the theme.

[[app/src/zoom.ts#useZoom]] sets the webview zoom through the shell (A4), in browser steps from 50 to 200 %. Ctrl or Cmd with `=`, `-` and `0` work everywhere, also in a text box. The default is the core's `State.settings.ui_scale`, read from `DUCKYPAD_UI_SCALE` by [[src/dpconfig/entrypoints/core_process/core.py#start_settings]].

[[app/src/backupKeep.ts#useBackupKeep]] sends the stored count with `set_backup_keep` (B23) whenever `State.settings.backup_keep` differs and no operation runs, so a core that starts again gets it too. [[src/dpconfig/entrypoints/core_process/operations.py#Operations#set_backup_keep]] keeps it in the editor view, and each Save builds its prune with it ([[src/dpconfig/entrypoints/core_process/operations.py#Adapters]]). The dialog is [[app/src/SettingsDialog.tsx#SettingsDialog]]: Enter or leaving the box sets the count, Escape drops the draft, and the box is off while an operation runs, because a running Save prunes with the count it started with.

## Window size memory

The shell brings the main window back with its last size, position and maximised state (A5, WN-4), in logical px relative to the monitor it was on, so another scale keeps its size on screen.

[[app/src-tauri/src/window_state.rs#restore]] places the hidden window before showing it: on the same monitor (by name, then origin) clamped with its frame to the work area, else centred on the primary monitor ([[app/src-tauri/src/window_state.rs#place]]). [[app/src-tauri/src/window_state.rs#Tracker]] follows moves and resizes and keeps the last normal rect while maximised or minimised; on Windows the move that maximises reports a normal window, so the resize after it takes that move back. On macOS [[app/src-tauri/src/window_state.rs#put]] passes the rect in points of the monitor it lands on, since macOS converts physical px with the window's current scale. The file `window-state.json` in the app config folder is written once, at exit, through a temporary file ([[app/src-tauri/src/window_state.rs#write_replacing]]). The Tauri window-state plugin was not used: it stores physical px and clamps neither size nor position.

## Design renders

`pnpm shots` renders the page against the fake core in Chromium, light and dark, to `app/shots-out/` for design review; the redesign epic F18 uses it ([[docs/ui-redesign/README.md]]).

[[app/shots/scenes.spec.ts]] drives the page into each scene and saves a PNG, a video with `--video`, and for the tour a contact sheet of one frame per step, so an agent can review a flow from one image. [[app/shots/mockups.spec.ts]] renders the static mockups in `docs/ui-redesign/mockups/` and [[app/shots/board.spec.ts]] puts them side by side. [[app/shots/gifs.spec.ts]] records each demo of [[app/shots/demos]] as a GIF through [[app/shots/gif.ts#recordGif]]. [[app/shots/run.mjs]] maps the flags to Playwright. Nothing compares pixels; the renders are for people and agents to look at.

## Windows test installer

A manual run of [[.github/workflows/app.yml]] builds an unsigned NSIS installer for Windows. [[app/build-windows-test.ps1]] freezes the Python core, and [[app/src-tauri/windows-test.conf.json]] includes it under the installed resources.

## Release packages

The `v5.*` tag that equals the version in `app/package.json` builds the new app's packages on each OS and drafts a GitHub release; the owner publishes it. Tk and the new app share the `v<version>` tags, told apart by version (D11).

[[tools/release/release_tag.py#classify]] picks the app whose version equals the tag: `THIS_VERSION_NUMBER` for Tk, `version` in `app/package.json` for the new app, the one version source its copies must match. [[tools/release/release_tag.py#UNRELEASED_APP_VERSION]] is never released, and once the app version leaves it, Tk tags are refused (D12).

[[.github/workflows/app-package.yml]] freezes the core with PyInstaller one-folder from the locked environment and builds an NSIS installer, an ad-hoc signed `.dmg` and a `.deb` and `.rpm` with [[app/src-tauri/release.conf.json]]. [[tools/release/core_hello.py#check]] sends `hello` to the frozen core and to the copy in each package. The `.deb` and `.rpm` install the udev rule [[tools/hw/41-duckypad.rules]] with [[app/src-tauri/linux/udev-reload.sh]] as their install and remove scripts, which never fail the install, and the workflow checks both packages for them. On Linux the core's Connect then shows the rule's path ([[src/dpconfig/service_layer/connect_prompts.py#open_failed_hint]]) in place of the sudo text Tk keeps. [[.github/workflows/release.yml]] runs the full tier of [[.github/workflows/app.yml]] before the packages ([[decisions#Lean CI]]) and puts [[app/release-notes.md]] (unsigned-app steps, Linux untested) before the generated notes. A manual run of the app workflow is the dry run.

A release shell finds the frozen core in its resource folder ([[app/src-tauri/src/core_path.rs#bundled_core]]). On macOS Tauri refuses an exe path with a symlink in it (a `.dmg` mounted under `/var`), so [[app/src-tauri/src/lib.rs#core_command]] then passes its canonical exe path, and the shell uses that path's `Contents/Resources`.

## Core protocol

JSON objects, one per line each way, over the core's stdin and stdout. The records are Pydantic models; the client rules are in [[docs/f2-new-ui/core-protocol.md]].

[[src/dpconfig/entrypoints/core_process/transport.py#claim_stdout]] keeps a duplicate of fd 1 for protocol lines and points fd 1 at stderr, so a stray `print` can never corrupt the stream. The core writes ASCII only, escaping everything else, so non-UTF-8 file names survive the round trip.

The page sends `hello` with [[src/dpconfig/entrypoints/core_process/protocol.py#PROTOCOL]] first. After that, `cmd` messages carry commands and get a `reply`. Each change arrives as a full [[src/dpconfig/entrypoints/core_process/protocol.py#State]] with a growing `version`, always before the reply it caused. The core also sends `question`, `flush`, `status` and `progress`.

### Command kinds

Each command is a query, an edit or an operation, and the kind decides when it may run.

- A query, such as `get_state`, is answered at once, also during an operation, from the last state sent.
- An edit runs on the flow thread in order and is refused while an operation runs.
- An operation (Open folder, Connect, Save, Import, Export, the close request) runs one at a time. It starts with a flush request for text the page still holds. The core refuses rather than queues a command that arrives while an operation runs.

### Questions and a missing UI

The dialog bridge turns a flow's dialog call into a `question` and blocks for the `answer`. If the page is gone, the core answers in whatever way stops writes.

[[src/dpconfig/entrypoints/core_process/bridge.py#Questions]] holds the open question; end of file on stdin, a new `hello` or a failed write answers it. Where No stops or cancels, a missing answer is No. Where No or OK would go on writing, such as Save's stale key file question and its skipped-items notice, a missing answer cancels the operation (owner decision D17). A Save already writing to the device is never killed halfway, and the shell never kills the core.

### One core per app-data folder

Each core holds an exclusive lock on a file in the app-data folder for its whole life, so a relaunch never writes a duckyPad that a core left by a crashed shell still saves.

[[src/dpconfig/adapters/session_lock.py#SessionLock]] takes the lock without waiting: `fcntl.flock` on macOS and Linux, `msvcrt.locking` on Windows ([[src/dpconfig/adapters/session_lock.py#platform_calls]]). The OS drops it when the process ends, also after a crash or a kill. Where locking cannot work, the core logs a warning and runs without it.

[[src/dpconfig/entrypoints/core_process/core.py#serve_stdio]] holds it while the core serves. A core that finds it taken starts with `State.operation` set to [[src/dpconfig/entrypoints/core_process/protocol.py#OTHER_SESSION]]: the gate refuses every edit and operation, and `close_request` is `ok` at once because nothing was loaded. The flow thread tries again before each idle tick ([[src/dpconfig/entrypoints/core_process/core.py#Core#_open_gate]], via [[src/dpconfig/entrypoints/core_process/core.py#FlowHooks]]) and opens the gate when it gets the lock.

The lock covers the whole folder, not one device, so a second window also waits until the first closes. [[app/src/status.ts#statusLine]] shows "Another window of this app is running" meanwhile. The Tk app and the `push` command take no lock. Tests: [[tests/core_process/test_session_lock.py]] (two real processes on this OS, fakes for the other OS's calls), [[tests/core_process/test_other_session.py]] (the gate, and two real cores) and [[app/src/OtherSession.test.tsx]].

### Generated types

[[app/src/generated/core-protocol.ts]] holds TypeScript types generated from the Pydantic records by [[src/dpconfig/entrypoints/core_process/ts_types.py#render]]. Never edit it by hand.

After changing [[src/dpconfig/entrypoints/core_process/protocol.py]], regenerate it with `uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types`. [[tests/core_process/test_ts_types.py]] fails while the file is stale.
