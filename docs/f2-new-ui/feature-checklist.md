# F2 feature checklist (phase 0, step 1)

This file lists every user-visible feature of today's Tk UI. It does not say where a feature is on the screen. The new layout ([00-mockups.md](00-mockups.md)) must give every row a place, and phase 4 ([04-new-ui-slices.md](04-new-ui-slices.md)) ticks each row when its slice is done: the Slice cell then reads `4.N done`, or `4.N part` with the rest named in the row.

Sources: [user-flows.md](../user-flows.md), [data-model.md](../data-model.md), the Tk modules under `dpconfig/entrypoints/tk`, the flows in `dpconfig/service_layer`, and [research.md](research.md) §3.

## How to read the tables

- **Where the rule lives** names the module and symbol that hold the behaviour. When the rule is in a Tk module, the new UI must take it over or move it to the core first.
- **Slice** is the phase 4 slice that delivers the row (4.1 to 4.10).
- **Applies to:**
  - **both**: duckyPad Pro and duckyPad 2020, on a device and in local-folder mode.
  - **Pro** or **2020**: that model only (a device, or a local folder opened for that model).
  - **local folder**: local-folder mode only (no device).
  - **Pro device**, **2020 device**: only when the device is connected.
- A row tagged **(new)** is not in Tk. It comes from decision D9 or D10 ([README.md](README.md) §1) or from the slice list.
- Bug IDs (B<N>) point to [tech-debt.md](../tech-debt.md) or [archive/tech-debt-fixed.md](../archive/tech-debt-fixed.md).

## Pro and 2020 differences, in short

| Aspect | duckyPad Pro | duckyPad 2020 |
|---|---|---|
| Keys | 20 switches (4 x 5), 2 encoders (6 actions), 4 expansion modules x 8 channels | 15 switches (3 x 5). No encoders, no expansion. Tk hides column 4 and shows stand-ins for the encoder and expansion parts (B13) |
| Connect | Reboot into USB mass storage, read the drive | Dump the SD card over HID into a local mirror |
| Save | Copy files to the drive, eject, reboot | HID file commands, reboot, refresh the mirror |
| Profile limit | 63 (B106) | 31 (B103) |
| Key name hint | 5 letters / 2 lines (portrait), 4 letters / 2 lines (landscape) | 7 letters / 1 line; line 2 is not editable (B50) |
| `.dsb` size limit | under 60911 bytes | at most 57343 bytes (B121) |
| Save question | none | "Keys a duckyPad 2020 does not have" (B69) |

The new layout must show a 2020 without empty Pro parts ([00-mockups.md](00-mockups.md)).

## 1. Connection and device

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| C1 | Connect button: scan for a duckyPad and load its profiles, or fall back to a local folder | `connect_flow.connect_button_click`, `connect_flow._connect_and_load` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed) | both |
| C2 | HID scan, sorted by serial. A device that replies BUSY or ERROR is left out, so the user sees "not found" | `hid_common.scan_duckypads`, `hid_common.get_all_dp_info` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed) | both |
| C3 | "duckyPad not found!" with tips (upper USB port, not in Bluetooth mode, other cable, USB hub). OK opens a local folder, Cancel stops | `connect_flow._not_found_fallback` (`_NOT_FOUND_TEXT`) | 4.9 done (device test owed) | both |
| C4 | Scan failed (device found, cannot open it), text per OS: macOS asks Yes (open the permissions guide) or No (pick a folder); Linux says "run me in sudo", OK picks a folder; Windows lists hints, OK picks a folder (B17) | `connect_prompts.scan_failed_text`, `connect_prompts.scan_failed_asks_yes_no`, `connect_flow._scan_failed_fallback`, `web_links.open_mac_linux_instruction` | 4.9 done (device test owed) | both |
| C5 | Device picker for 2 or more devices: "Multiple duckyPads detected!", columns Model, Serial, Firmware; double-click or Select picks one (Select with no row picked does nothing); closing the window stops Connect | `ui_dialogs.pick_duckypad`, `ui_text.dp_info_str`, `connect_flow._pick_duckypad` | 4.9 done (device test owed): `app/src/DevicePicker.tsx`; also arrows and Enter, and Escape stops Connect (DV-4) | both |
| C6 | Firmware gate on Connect (window 3.0.0 to 3.10.0; see D6, D7) | `fw_gate.dpp_is_fw_compatible`, `fw_gate.is_dp_fw_valid`, `fw_window.FW_WINDOWS` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed) | Pro device, 2020 device |
| C7 | Clock sync on Connect | `hid_common.duckypad_sync_rtc` | 4.9 done (device test owed) | Pro device, 2020 device |
| C8 | 2020 start-up wait: Connect waits up to 5 s when the 2020 may still be starting (B158) | `connect_flow._connect_and_load` | 4.9 done (device test owed) | 2020 device |
| C9 | Pro: reboot into USB mass storage and wait for the drive (0.5 s steps, up to `DUCKYPAD_MS_TIMEOUT`, default 20 s). Drive label `DP24_XXYY`, or `DUCKYPAD_MS_MOUNTPOINT` | `connect_flow._load_pro`, `drive_wait.msc_drive_path`, `drive_wait.msc_disk_label`, `hid_op.get_duckypad_drive`, `app_config.AppConfig.from_env` | 4.9 done (passed on a real Pro on Windows 2026-12-09) | Pro device |
| C10 | Pro: "duckyPad didn't show up in time!" when the drive does not mount | `connect_flow._load_pro` (`_STORAGE_TIMEOUT_TEXT`) | 4.9 done (passed on a real Pro on Windows 2026-12-09) | Pro device |
| C11 | 2020: dump the SD card over HID into `hid_dump/`, with progress in the status line; recent backups serve as an MD5 cache | `connect_flow._load_dp20`, `dp20_dumpsd.dump_sd`, `scan_md5.get_md5_dict` | 4.9 done (device test owed) | 2020 device |
| C12 | 2020: "Empty HID response!" when the dump fails | `connect_flow._load_dp20` (`_EMPTY_HID_TEXT`) | 4.9 done (device test owed) | 2020 device |
| C13 | "Connect failed" error dialog for a device that does not answer, a gone drive or folder, an unreadable file (B11, B170) | `connect_flow.connect_button_click` (`_OS_ERROR_TEXT`) | 4.9 done (device test owed) | both |
| C14 | "Cannot load profiles" error dialog when the tree cannot load (B65, B171, B172). On a 2020 it adds that the path is a copy of the card (B173) | `connect_flow.select_root_folder` (`_MIRROR_HINT`) | 4.2 done | both |
| C15 | A failed or cancelled Connect keeps the previous target, profiles and status (B6) | `connect_state.capture_connection`, `connect_flow._restore_connection`, `connect_flow._restore_model` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed) | both |
| C16 | Open a local folder: folder dialog; Cancel changes nothing | `connect_flow.select_root_folder` | 4.2 done | local folder |
| C17 | "Which duckyPad model was this backup made from?" Yes = Pro, No = 2020. It sets the layout used to read the folder | `connect_flow.select_root_folder` (`_MADE_FROM_TEXT`) | 4.2 done | local folder |
| C18 | "Which duckyPad are you planning to use this backup on?" when no device is known. It sets the target model and the view | `connect_flow._ask_target_model` | 4.2 done | local folder |
| C19 | The loaded path shows as "Selected: <path>" | `connect_flow.select_root_folder` | 4.2 done | both |
| C20 | After a load: the editing controls turn on and profile 1 is selected and shown. Profile 1 is selected. The editing controls of slices 4.3 to 4.6 turn on with `editable`. | `tk_gui.enable_buttons`, `ui_key_grid.TkSession.enable_controls`, `connect_flow._show_first_profile` | 4.6 done for a folder; 4.9 done for a device (device test owed) | both |
| C21 | Only one device is edited at a time; each Connect replaces the last one | `connect_flow.connect_button_click`, `session.Session` | 4.9 done (device test owed) | both |
| C22 | (new) A duckyPad that reports an unknown model: Connect stops, loads nothing and keeps the previous target, with the error "Unknown duckyPad" naming the firmware; Tk stops silently (owner decision 6.10 on edge case DV-9) | `operations.Operations._fw_compatible`, `fw_label.is_unknown_model`, `fw_label.UNKNOWN_MODEL_TEXT` | 4.9 done | Pro device, 2020 device |

## 2. Profiles

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| P1 | Profile list with all profile names; one profile is selected at a time | `ui_profiles.TkProfileListView`, `key_grid_flow.select_profile` | 4.2 done | both |
| P2 | Select a profile: the key grid shows it, the expansion page goes back to module 1, the key selection clears | `key_grid_flow.select_profile` | 4.2 done | both |
| P3 | New: asks "New profile name?". The name is cleaned and cut to 15 bytes (B105), with dots and spaces at the end removed (B120) | `profile_list_flow.add_profile`, `profile_store.clean_input` | 4.3 done | both |
| P4 | Duplicate: asks "New name?" with the source name filled in; copies the profile and all its keys | `profile_list_flow.duplicate_selected` | 4.3 done | both |
| P5 | Rename: asks "New name?" with the current name filled in; the profile may change only the case of its own name | `profile_list_flow.rename_selected` | 4.3 done | both |
| P6 | New, Duplicate, Rename refuse a name that clashes (case and trailing dots or spaces ignored, B12) | `profile_names.is_name_taken` | 4.3 done | both |
| P7 | New and Duplicate are disabled at the profile limit: 63 on a Pro (B106), 31 on a 2020 (B103) | `profile_list_flow._is_full`, `profile_limit.max_profile_count` | 4.3 done (`ProfileActions.test.tsx`) | both |
| P8 | Remove (X): asks "Remove profile "<name>" and all its keys? This cannot be undone." No is the default (B40) | `profile_list_flow.remove_selected` | 4.3 done | both |
| P9 | Move up and move down (arrow buttons) | `profile_list_flow.shift_up`, `profile_list_flow.shift_down` | 4.3 done | both |
| P10 | Background colour swatch: click opens a colour picker titled "Background color for <name> profile" | `profile_list_flow.pick_bg_color` | 4.3 done | both |
| P11 | "Custom Key-down Color" checkbox. On sets the last picked colour, not the profile colour; off removes the key-down colour | `profile_list_flow.set_kd_color_enabled`, `app_state.INITIAL_LAST_RGB` | 4.3 done | both |
| P12 | Key-down colour swatch: click opens a picker titled "Activation color for <name> profile" | `profile_list_flow.pick_kd_color` | 4.3 done | both |
| P13 | "Dim Unused Keys" checkbox | `profile_list_flow.set_dim_unused` | 4.3 done | both |
| P14 | "Increase RE Sensitivity": Upper and Lower checkboxes (encoder half-step), with a one-time notice "Only for SMOOTH encoders!" | `profile_list_flow.set_halfstep` (`_HALFSTEP_NOTICE`) | 4.3 done: the two boxes show on a Pro only, since a 2020 has no encoders (D1) | Pro (Tk also shows it for a 2020) |
| P15 | Profile edits hide the script panel and clear the key selection (B67) | `key_grid_flow.refresh_profile`; new UI `App.tsx` (no `State.key_editor`, no key settings or script) | 4.3 done: every edit that redraws the profile (New, Duplicate, Rename, Remove, the moves, the colours, Dim Unused Keys) clears the selection in the core; the encoder boxes and a refused edit keep it, as in Tk (`test_editor.py`, `ScriptEditor.test.tsx`) | both |
| P16 | Up and Down arrow keys in the focused profile list move the selection and show that profile (Tk listbox default) | `ui_profiles._build_list` (`<<ListboxSelect>>`), `key_grid_flow.select_profile` | 4.2 done | both |
| P17 | (new) Drag a profile tab onto another tab: the profile moves to that row and stays selected; Escape or a drop off the tabs cancels (edge case PR-17) | `editor.Editor._move_profile_to` (series of `profile_list_flow.shift_up` or `shift_down`), `profileReorder.useProfileReorder` | 4.3 done | both |
| P18 | (new) "Move to position..." in the profile menu: asks for a row from 1 to the profile count and moves the selected profile there in one command (PR-17) | `editor.Editor._move_profile_to`, `ProfileMoveDialog` | 4.3 done | both |
| P19 | (new) Alt+Left or Alt+Up and Alt+Right or Alt+Down move the focused profile tab one row; Alt+Home and Alt+End move it to the first or last row. The focus stays on the moved tab (D10, PR-17) | `profileReorder.keyTarget`, `editor.Editor._move_profile_to` | 4.3 done | both |
| P20 | (new) Removing the last row selects the row before it; Tk selects nothing (owner decision on edge case PR-7). Removing the only profile selects nothing | `editor.Editor._remove_profile` | 4.3 done | both |

## 3. Key grid, encoders and expansion channels

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| G1 | Switch grid: 20 keys (4 x 5) on a Pro, 15 keys (3 x 5) on a 2020. Pro column 4 is not shown on a 2020 (B13) | `key_grid_flow.show_model`, `key_grid_flow._place_keys`, `key_slots.visible_slots`, `key_slots.SLOT_ORDER` | 4.2 done | both |
| G2 | Key face: name line 1 and line 2; key colour, or the profile colour; text black or white by brightness | `key_grid_flow.redraw_keys`, `ui_text.key_button_text`, `ui_text.adapt_color` | 4.2 done | both |
| G3 | Empty slot look: the profile colour when "Dim Unused Keys" is off, the plain button colour when on | `key_grid_flow.redraw_keys` | 4.2 done | both |
| G4 | Select a key: the slot shows pressed; the name, the script (On Press tab) and the options load; the live check runs | `key_grid_flow.click_key`, `key_grid_flow._show_key` | 4.4 done; the name and options panel 4.5 done, the script 4.6 done | both |
| G5 | Select an empty slot: the script panel hides; the name box stays open, so typing a name creates a key (K1) | `key_grid_flow._show_empty_slot` | 4.4 done; the name box 4.5 done | both |
| G6 | Hint "<-- Select a key" while no key is selected | `ui_key_grid.build_key_hint` | 4.4 done | both |
| G7 | Hint text "Click to edit, drag to rearrange" | `ui_key_grid._build_switches_frame` | 4.4 done | both |
| G8 | Drag to swap: drop a key on another slot to swap them; keys are renumbered by slot. Works across switches, encoders and the visible expansion page. Only visible slots are targets; dragging an empty slot does nothing | `key_grid_flow.start_drag`, `key_grid_flow.release_drag`, `key_grid_flow.find_slot`, `key_grid_flow.renumber_keys` | 4.4 done | both |
| G9 | "Rotate" checkbox: portrait or landscape grid. Changes only the screen placement and `IS_LANDSCAPE`, not slot numbers or files | `key_grid_flow.rotate`, `ui_layout.landscape_placements` | 4.4 done | both (2020 firmware 3.0.0 to 3.0.4 ignores it) |
| G10 | Rotary encoders: 6 action slots, RE1 and RE2, each turn right, turn left, push. The label shows name line 1 only | `ui_layout.ROTARY_CAPTIONS`, `key_slots.SLOT_ORDER`, `key_grid_flow.redraw_keys` | 4.4 done | Pro |
| G11 | Expansion modules: 4 modules of 8 channels (CH1 to CH8), one module page at a time; "-" and "+" change the page; "Module N" shows the page | `key_grid_flow.show_page`, `key_grid_flow.next_page`, `key_grid_flow.previous_page`, `ui_layout.expansion_captions` | 4.4 done | Pro |
| G12 | Hidden expansion pages are not drop targets (B82) | `key_grid_flow.shown_slots` | 4.4 done | Pro |
| G13 | 2020 stand-ins: "None on this duckyPad :(" and a "Check out duckyPad Pro" link in place of the encoders and the expansion modules. The new layout drops the empty parts; the link may move. The 2020 view omits the Pro-only sections. The product link belongs with the other links in 4.7. | `ui_key_grid.hide_encoders`, `ui_key_grid.hide_expansion`, `web_links.open_dpp_page` | 4.2 done: the 2020 view has no encoders, module pages, encoder boxes or stand-in text, on purpose (D1); the link 4.7 done (More menu, for every model) (`key-grid.spec.ts`, `ProfileGrid.test.tsx`) | 2020 |
| G14 | An unknown model (nothing loaded yet) shows the Pro parts. The app shows its empty state until a folder is loaded. An unknown connected device stops Connect with a message and loads nothing (C22). | `key_grid_flow.show_model` | 4.2, 4.9 done | both |
| G15 | Reset of the grid and the selection before each load | `key_grid_flow.reset_ui` | 4.2 done | both |
| G16 | (new) Arrow keys move the focus through the key grid by screen position, with a visible focus; Enter or Space selects (D10). Each block (switches, encoders, the shown module) is one Tab stop | `keyGrid.arrowTarget`, `ProfileGrid` | 4.4 done | both |
| G17 | (new) Enter opens the selected key (D10) | `ProfileGrid` (`select_key`) | 4.4 done; opens the key settings (4.5) and the scripts (4.6) | both |
| G18 | (new) Move or swap keys without a mouse (D10): M carries the focused key, Enter, Space or a click drops it on another shown slot (`move_key`), Esc cancels; the carry works between the pad, the encoders and the shown module and ends when its slot leaves the screen (B82). Ctrl+Z or "Undo swap" swaps the last swap back (KY-17) | `ProfileGrid`; same rule as G8; the undo is the core's (`core_process.key_undo`, K10) | 4.4 done | both |
| G19 | Drag feedback: the dragged key gets a thick border; the slot under the pointer shows "move here" ("move" on an encoder or expansion slot); off any slot the grid is redrawn. After the drop the key's new slot is selected; a drop off any slot selects the source again | `key_grid_flow.start_drag` (`DRAGGED_BORDER`), `key_grid_flow.release_drag`, `ui_key_grid.TkKeyGridView.mark_target` | 4.4 done | both |
| G20 | Expansion pages wrap: "+" after Module 4 shows Module 1, "-" before Module 1 shows Module 4. A page change hides the script panel and clears the key name, options and selection | `key_grid_flow.next_page`, `key_grid_flow.previous_page`, `key_grid_flow.show_page` | 4.4 done | Pro |

## 4. Key settings

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| K1 | Key name box: 2 lines of 7 characters, printable ASCII; line 1 must not be empty. Typing a name into an empty slot creates the key | `key_config_flow.rename_key`, `ui_text.clean_key_name_2lines`, `dp_constants.KEY_NAME_MAX_CHAR_PER_LINE` | 4.5 done | both |
| K2 | Name limit hint: "5 Letters/2 Lines" (Pro portrait), "4 Letters/2 Lines" (Pro landscape), "7 Letters/1 Line" (2020). The enforced limit is 7 per line for both | `ui_key_config.KEY_NAME_LIMIT_PORTRAIT`, `KEY_NAME_LIMIT_LANDSCAPE`, `KEY_NAME_LIMIT_DP20` | 4.5 done | both |
| K3 | 2020: the name box takes line 1 only; the key keeps its own line 2 (B50) | `key_config_flow.rename_key` | 4.5 done | 2020 |
| K4 | "Remove Key": empties the slot, no question | `key_config_flow.remove_key` | 4.5 done | both |
| K5 | "Custom Key Color" checkbox. On sets the last picked colour; off goes back to the profile colour | `key_config_flow.set_custom_color`, `app_state.AppState.last_rgb` | 4.5 done | both |
| K6 | Key colour swatch: click opens a picker titled "Key color for <name>", starting at the key colour or the profile colour | `key_config_flow.pick_key_color` | 4.5 done | both |
| K7 | "Press Any Key to Abort" checkbox (`ab` line, `$_ALLOW_ABORT` at compile) | `key_config_flow.set_allow_abort`, `compile_service.make_final_script` | 4.5 done | both |
| K8 | "Disable Auto-Repeat" checkbox (`dr` line, `$_DONT_REPEAT` at compile) | `key_config_flow.set_dont_repeat`, `compile_service.make_final_script` | 4.5 done | both |
| K9 | The last picked colour is shared by every colour picker and checkbox | `app_state.AppState.last_rgb` | 4.5 done | both |
| K10 | (new) Undo (Ctrl+Z, or "Undo remove" in the grid hint) of Remove key, as for the last key swap (edge cases decision 8, KY-7, KY-17): one step for the last swap or remove; the key comes back with its scripts and is selected. Ctrl+Z works anywhere in the profile panel but a text box. Tk has no undo | `core_process.key_undo`, `editor.Editor._undo_key_edit` (`undo_key_edit`, `State.key_undo`), `app/src/keyUndo.ts` | 4.10 done | both |

## 5. Script editor

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| S1 | Script box for the selected key; every edit is stored in the model at once | `script_editor_flow.store_edit` | 4.6 done: the page sends the text after a 0.5 s pause in typing and before every other command; the core's flush request takes the rest | both |
| S2 | Showing a key normalises its script: leading spaces and tabs of line 1 removed, one line break at the end | `ui_text.script_text_for`, `script_editor_flow.store_edit` | 4.6 done (core rule) | both |
| S3 | "On Press" and "On Release" tabs; they do nothing without a selected key | `script_editor_flow.show_press_script`, `script_editor_flow.show_release_script` | 4.6 done | both |
| S4 | One-time notice on the first On Release: "For advanced users only! Leave blank if unsure" | `script_editor_flow` (`_ONRELEASE_NOTICE`) | 4.6 done | both |
| S5 | The On Release tab is coloured when the key has a release script | `ui_script_editor.TkScriptEditorView.mark_release_tab` | 4.6 done: a dot and the success colour on the tab | both |
| S6 | A blank release script counts as none: Save writes no release files (B48) | `script_text.is_blank_script`, `compile_service.compile_key` | 4.6 done (core rule) | both |
| S7 | Live syntax check: on a key click, 0.75 s after the last edit, and after the header editor closes; an unchanged text is not checked again | `script_editor_flow.check_syntax`, `tk_gui.repeat_func` | 4.6 done: after a 0.5 s pause in place of 0.75 s | both |
| S8 | Check result: "Code seems OK..." in the success colour, or the error line marked yellow and the message in red (D9: no other tooling) | `syntax_check.check_listing`, `syntax_check.syntax_report`, `syntax_check.OK_TEXT` | 4.6 done | both |
| S9 | An error in an import names it: "Errors in USE_UH / Click "Edit Headers" Button." or "Errors in <import>" (B32) | `syntax_check.syntax_report` | 4.6 done (core text) | both |
| S10 | Text undo and redo | `ui_script_editor._build_textbox` (Tk `undo=True`) | 4.6 done: one undo history per key and tab | both |
| S11 | Right-click menu: Cut, Copy, Paste, Delete, Undo, Redo, Select All; Cut, Copy and Delete off without a selection, Paste off with an empty clipboard. Opened by the right button, the middle button (right click on macOS) or Ctrl+click | `ui_widgets.add_right_click_menu`, `ui_widgets.update_menu_states`, `ui_widgets.RIGHT_CLICK_SEQUENCES` | 4.6 done: opened by a right click, a long press, Shift+F10 or the menu key, not by the middle button or Ctrl+click; Paste stays on when the webview cannot read the clipboard | both |
| S12 | Monospace font (Consolas, Menlo, Monospace or Courier), tab width 2 characters, word wrap, no line numbers | `ui_theme.monospace_font`, `ui_script_editor._build_textbox` | 4.6 done: line numbers and no wrapping (owner decision 6.13) | both |
| S13 | "duckyScript Instructions" link opens the language guide | `web_links.script_instruction_click` | 4.6 done: a "duckyScript Instructions" button above the script, sending `open_link` (`duckyscript_docs`) | both |
| S14 | (new) The editor allows language tooling to be added later without a rewrite (D9, F1) | none yet | 4.6 done (CodeMirror 6 extensions) | both |

## 6. User header and standard library

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| H1 | "Edit Headers" button, off until a tree loads, opens the header editor (modal) | `tk_gui.edit_header_button_click`, `ui_header_editor.open_header_editor` | 4.6 done: in the top bar, also off during an operation | both |
| H2 | The "Edit Headers" button is green when the user header has a non-blank line | `ui_header_editor.color_header_button` | 4.6 done: a green border and dot | both |
| H3 | User header text box: stored and checked on open, 500 ms after each edit, and on close; error line marked, message in red, or the OK text | `ui_header_editor.HeaderEditor.check`, `header_check.store_and_check` | 4.6 done: after a 0.5 s pause | both |
| H4 | Hint: "To include this header, add "USE_UH" to your script." | `ui_header_editor` | 4.6 done | both |
| H5 | "Save & Close" button and the Escape key store, close and re-check the shown script; the window's X keeps the last stored text | `ui_header_editor.HeaderEditor.save_and_close` | 4.6 done: Save & Close, Escape and a click beside the window all store the text; no separate close button | both |
| H6 | Right-click menu and undo in the header box (as S10, S11) | `ui_widgets.add_right_click_menu`, `ui_header_editor` | 4.6 done | both |
| H7 | Standard library panel: text "To include, add "USE_STDLIB"... Updates checked daily." | `ui_header_editor` (`_STDLIB_INFO`) | 4.6 done, with the "StdLib Docs" button the sentence names | both |
| H8 | "StdLib Docs" button opens the standard library README | `web_links.open_stdlib_doc_url` | 4.7 done: in the More menu and the header editor's standard library panel | both |
| H9 | "Fetch Latest" button: forced download in the background; the button is off until the result; "Fetch result: <result> See fetched file?" opens the folder. Nothing is shown if the window is closed first | `ui_header_editor.stdlib_fetch_click`, `startup_checks.fetch_latest_stdlib` | 4.7 done | both |
| H10 | Stdlib at start: built-in fallback written if none is cached (B111); newest cached file used; background download at most every 12 h (B20) | `startup_checks.load_stdlib`, `ds_stdlib.ensure_dpds_stdlib`, `ds_stdlib.fetch_update` | 4.7 done | both |
| H11 | A missing or unreadable `user_header.txt` loads empty; an unreadable one is protected from the sync (B16) | `profile_store._load_user_header` | 4.2 done | both |
| H12 | Header editor window: titled "Edit Headers", resizable (the standard library panel stays visible when it shrinks), the text box has the focus on open | `ui_header_editor._make_window`, `ui_header_editor.open_header_editor` | 4.6 done: a modal sized to the window in place of a resizable window | both |

## 7. Save and backups

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| B1 | Save button, off until a tree loads | `save_flow.save_click` | 4.8 done | both |
| B2 | Save waits for a running stdlib download; status "Fetching standard library..." | `startup_checks.finish_stdlib_fetch` | 4.8 done | both |
| B3 | Refuse linked profile folders and linked files (B108, B110), or a link check that fails; status "Save cancelled", nothing written | `save_flow.has_linked_profiles`, `save_flow.linked_profiles_text`, `save_flow.LINK_CHECK_FAILED_TEXT` | 4.8 done | both |
| B4 | Refuse more profiles than the target loads (63 or 31) | `save_flow.has_too_many_profiles`, `save_flow.too_many_profiles_text` | 4.8 done | both |
| B5 | Refuse a profile name over 15 bytes (B105), or one with a character outside printable ASCII (B180) | `save_flow.has_long_names`, `save_flow.long_names_text`, `save_flow.has_non_ascii_names` | 4.8 done | both |
| B6 | Refuse a profile name that ends in a dot or a space (B120) | `save_flow.has_untrimmed_names`, `save_flow.untrimmed_names_text` | 4.8 done | both |
| B7 | Ask before dropping keys a 2020 has no slot for (see D10) | `save_flow.confirm_dropped_keys` | 4.8 done | 2020 |
| B8 | Compile every key, press and release; status "Compiling...". An error dialog names profile, key, line, text and message; "Save FAILED!" | `compile_service.compile_all_scripts`, `compile_service.compile_save_listing` | 4.8 done | both |
| B9 | Size check: "Script size too large!" at `MAX_BIN_SIZE` or more, or over 57343 bytes on a 2020 (B38, B121) | `compile_service._is_too_large`, `compile_service.MAX_DSB_SIZE_DP20` | 4.8 done | both |
| B10 | Write a timestamped backup tree `duckyPad[_Pro]_backup_<time>` to app data; status "Saving..." and one line per file. "Save Failed: ..." then "Backup save failed" on an error or a name clash (B12) | `save_flow.save_everything`, `save_flow.make_backup_dir_name`, `profile_store.write_profile_tree` | 4.8 done | both |
| B11 | Target gone: a Pro drive is mounted again; a gone folder or mirror cancels Save with its own text (B18) | `save_flow._ready_target` (`DRIVE_TIMEOUT_TEXT`, `TARGET_GONE_TEXT`, `MIRROR_GONE_TEXT`) | 4.8 done | both |
| B12 | Plan the sync: the target becomes equal to the backup, except paths the load skipped, which are never deleted (B4) | `file_sync.plan_sync`, `sync_scan.get_file_sync_ops`, `sync_plan.plan_sync_ops` | 4.8 done | both |
| B13 | Copy the target's current tree to `<backup>_device_before_save` before any write; status "Backing up current profiles..." | `save_flow.back_up_device`, `device_backup.back_up_device_tree`, `device_backup.free_device_backup_path` | 4.8 done | both |
| B14 | Apply the sync in a local folder (copy and delete in place); status "Saving: <path>" per step | `file_sync.apply_sync`, `sync_exec` | 4.8 done | local folder |
| B15 | Pro: copy to the drive, then "Ejecting...", flush and eject, then reboot the device | `file_sync.apply_sync`, `save_flow._reboot_device`, `hid_op.eject_drive` | 4.9 done (passed on a real Pro on Windows 2026-12-09) | Pro device |
| B16 | 2020: HID file commands, reboot, then rebuild the mirror from the backup | `sync_exec.apply_ops_hid`, `save_flow._reboot_device`, `file_sync.refresh_hid_mirror` | 4.9 done (device test owed) | 2020 device |
| B17 | "Done!" in the status line after a full Save | `save_flow._sync_to_target` | 4.8 done: under the target until the next edit (`app/src/status.ts`) | both |
| B18 | Save failure dialogs name the cause, say the edits are kept, and say what to do (B152) | `save_errors.save_failed_text`, `save_flow.save_click` | 4.8 done | both |
| B19 | Eject timeout or unconfirmed eject: status "Saved, but not ejected", warning "Do not unplug yet", no reboot (B76, B174) | `save_flow.save_click` (`EJECT_TIMEOUT_STATUS`, `EJECT_TIMEOUT_TITLE`), `hid_op.eject_drive` | 4.9 done (device test owed) | Pro device |
| B20 | Protected files a stopped Save wrote over are not protected on the next Save of the same load (B148) | `load_notice.SkippedOnLoad.sync_started`, `load_notice.SkippedOnLoad.written_over` | 4.8 done | both |
| B21 | "Backups" button: info "All your backups are here! Copy back to SD card to restore", then opens the backup folder | `tk_gui.backup_button_click`, `backup_folder.open_backup_folder` | 4.7 done | both |
| B22 | Restore: open a backup folder as a local folder (Save then writes into that folder) | `connect_flow.select_root_folder` | 4.8 done | local folder |
| B23 | After a finished Save, delete old backups: keep the newest `DUCKYPAD_BACKUP_KEEP` (default 20) by name and by folder time, the newest 5 of each pad type and the backups in use (the new one, an opened backup), each with its device copies; a failure is only logged (F10). (new) A UI control for the kept count | `save_flow.prune_backups`, `backup_retention.plan_prune`, `backup_retention.prune_backups`, `app_config.parse_backup_keep` | 4.8 done: the prune runs after a finished Save; Settings, "Backups to keep" sets the count (`set_backup_keep`, `State.settings.backup_keep`, `app/src/backupKeep.ts`), stored like the theme and sent to the core whenever its count differs. Enter or leaving the box sets it, Escape drops the draft, and the box is off while an operation runs | both |
| B24 | (new) Ctrl+S or Cmd+S runs Save (D10) | `app/src/SaveButton.tsx` | 4.8 done: not while a dialog of the page is open | both |
| B25 | Any other error during the sync (not a device, mirror or delete error) shows an info box titled "save_click" with the save-failed text; the status line is not changed | `save_flow.save_click`, `save_errors.save_failed_text` | 4.8 done: after the sync started the status line says "Save did not finish" (`State.target_unknown`) in place of the old line | both |

## 8. Import and export

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| I1 | Import button: with a full profile list, an error and stop (B12) | `save_flow.import_profile`, `save_flow.import_full_text` | 4.7 done | both |
| I2 | Import: info "Select a duckyPad_Profile.zip file", then a file dialog | `save_flow.import_profile` | 4.7 done | both |
| I3 | Import checks the zip: at most 256 entries, 1 MB per file, 10 MB total, no path outside the folder (B39); "Import Failed: ...", "Profile not found", "Invalid Profile" | `shared.unzip_to_own_directory`, `shared.is_safe_path`, `profile_transfer.import_profile_zip` | 4.7 done | both |
| I4 | Import refuses a clashing name and a name of only dots and spaces; a long name is accepted (B12, B105, B120) | `save_flow.import_profile` (`IMPORT_CLASH_TEXT`, `IMPORT_NO_NAME_TEXT`) | 4.7 done | both |
| I5 | Export button: "Select-a-Profile" window, multi-select, "Select" button | `ui_dialogs.pick_profiles_to_export` | 4.7 done | both |
| I6 | Export folder dialog "Export Location"; Cancel keeps the picker open | `tk_gui.ask_export_dir` | 4.7 done | both |
| I7 | Export saves all profiles as Pro to a temp folder first; waits for the stdlib download; refuses untrimmed names; "Profile Export Failed" on a compile error | `export_flow.save_and_zip`, `save_flow.save_profile_to_temp_dir` | 4.7 done | both |
| I8 | One `duckyPad_Profile_<name>.zip` per selected profile; "Export Complete! Feel Free to Share Them! See the Files?" opens the folder | `profile_transfer.zip_profiles`, `export_flow.EXPORTED_TEXT` | 4.7 done | both |
| I9 | An imported profile is added at the end of the list (dots and spaces at the end of its name removed) and the list is redrawn | `save_flow.import_profile` | 4.7 done | both |
| I10 | Export picker: Select with no profile picked does nothing; closing the picker window cancels Export | `ui_dialogs.pick_profiles_to_export` | 4.7 done | both |

## 9. Settings and app chrome

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| A1 | Window title "duckyPad Configurator v<version>" | `ui_app.build_app` (`WINDOW_TITLE_PREFIX`) | 4.1 done | both |
| A2 | Light or dark theme, detected once at start (B41) | `ui_theme.Theme.detect`, `tk_gui.is_window_dark` | 4.1 done (follows the OS theme while running, with A3) | both |
| A3 | (new) Theme choice: system, light, dark | `app/src/theme.ts` (`useTheme`) | 4.1 done | both |
| A4 | UI scale from `DUCKYPAD_UI_SCALE`; fonts follow it (B52) | `app_config.AppConfig.from_env`, `ui_theme.scale_font_size`; new UI `app/src/zoom.ts` (`useZoom`), `State.settings.ui_scale` | 4.10 done: the webview zoom, 50 to 200 %; `DUCKYPAD_UI_SCALE` is the default, Ctrl+=, Ctrl+- and Ctrl+0 or Settings change it, and the choice is stored like the theme | both |
| A5 | Fixed window size today; (new) window size memory: size, position and maximised state, back on the same monitor and clamped to it, else centred (WN-4) | `ui_app.build_app`; new UI `app/src-tauri/src/window_state.rs` | 4.10 done on Windows (macOS and Linux: phase 5; a monitor unplug not tested) | both |
| A6 | Status line: "<---- Press to connect" at start, then load, progress and result texts | `ui_app.NOT_CONNECTED_STATUS`, `ui_ports.StatusLine`, `tk_gui.show_device_progress` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed): the start, connection and operation texts since 4.1; the core's `status` lines of a load, a Save and a device Connect | both |
| A7 | One operation at a time: during Connect, Save, Import or Export all input is locked and the window repaints (B11) | `operation.run_exclusive`, `ui_input_lock.input_locked`, `offload` | 4.1 done (overlay and inert frame from `state.operation`; the gate is the core's) | both |
| A8 | Editing controls are off until a tree loads; Connect, Backups and the links are always on. Open folder, Backups and the links (the More menu) are enabled once the core is ready; Import and Export follow `editable`. Connect is on once the core is ready and off while an operation runs or a reply is due (4.9). | `ui_key_grid.TkSession.enable_controls`, `ui_key_grid.TkSession.disable_controls`, `ui_key_grid.TkSession.disable_transfer`, `key_grid_flow.reset_ui`, `tk_gui.enable_buttons` | 4.2, 4.9 done | both |
| A9 | Resource link "User Manual" | `web_links.open_duckypad_user_manual_url` | 4.7 done | both |
| A10 | Resource link "Profile Autoswitcher" | `web_links.open_profile_autoswitcher_url` | 4.7 done | both |
| A11 | Resource link "Discord Chatroom" | `web_links.open_discord_link` | 4.7 done | both |
| A12 | Resource link "Troubleshooting" | `web_links.open_duckypad_troubleshooting_url` | 4.7 done | both |
| A13 | Resource link "Accessories & Upgrades" | `web_links.open_tindie_store` | 4.7 done | both |
| A14 | Linux as root: no browser opens; an info box and the URL on the console instead | `web_links.open_url_safe`, `ui_dialogs.show_root_notice` | 4.7 done | both (Linux) |
| A15 | App data folders made at start (`profile_backups`, `hid_dump`, `dpds_libs`); welcome lines on the console | `tk_gui.prepare_app_data`, `startup_checks.load_stdlib`; new UI `operations.prepare_app_data` (`core.serve_stdio`) | 4.1 done: the core makes the app-data folder, `profile_backups` and `hid_dump` at start and `dpds_libs` with the stdlib load; its welcome lines go to its stderr, which the shell appends to `core.log`, so they mark each run. The last line reads "This log holds debug information." (`test_app_data.py`) | both |
| A16 | Console log: tracebacks and warnings | `console_log.console` | 4.1 done (the shell appends the core's stderr to `core.log`) | both |
| A17 | (new) Error display for core errors | `app/src/core/client.ts` (`CoreClient`), `app/src/App.tsx` (`ErrorList`) | 4.1 done | both |
| A18 | (new) Keyboard shortcuts for the main actions (D10) | `app/src/shortcuts.ts` (`useShortcuts`), `SaveButton.tsx`, `keyUndo.ts`, `zoom.ts`; the list in Settings | 4.10 done: Ctrl+S Save, Ctrl+O Open folder, Ctrl+K Connect, Ctrl+1 to 9 and Page Up or Down a profile, `[` and `]` the expansion module, Ctrl+Z undo, the zoom keys (Cmd on macOS); none while a dialog of the page is open or the page waits. Ctrl+K for Connect comes with 4.9 | both |
| A19 | Open a folder in the OS file browser (Explorer, `open` on macOS, `xdg-open` on Linux): the backups folder, the fetched stdlib, the exported zips | `shared.open_directory_in_file_browser`, `backup_folder.open_backup_folder` | 4.7 done | both |

## 10. Dialogs, safety prompts and notices

| # | Feature | Where the rule lives | Slice | Applies to |
|---|---|---|---|---|
| D1 | "Connect without saving?" when there are unsaved changes; No is the default (B142). Text in the name box, script box or header editor is stored first | `connect_flow._may_replace_model`, `connect_prompts.UNSAVED_TEXT`, `tk_gui.has_unsaved_changes` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed) | both |
| D2 | Close while Connect, Save, Import or Export runs: refused with a beep | `close_flow.close_handler`; new UI `core_process` (`close_request` refused), `app/src/closeGuard.ts` | 4.10 done: no beep; a card says which operation to wait for and goes when it ends | both |
| D3 | Close during a worker job: "Still working... Close anyway?" (No default); Yes ends the process | `close_flow.close_handler` (`CLOSE_TITLE`, `CLOSE_TEXT`) | 4.10 done as D2: the core's worker jobs run only inside an operation, so the close is refused; the shell's native "Close anyway?" covers only a page silent for 10 s (`core-protocol.md`) | both |
| D4 | Close with unsaved changes: "Close without saving?" (No default, B40). Pending text is stored first. macOS Quit is guarded too (new UI: the menu's Quit and Cmd+Q, not Quit from the Dock) | `close_flow.close_handler`, `ui_pending_edits`, `session.Session.has_unsaved_changes`, `model_snapshot.ModelSnapshot` | 4.10 done (the flush takes the script, name and open header text) | both |
| D5 | Unsaved-changes rule: a failed or cancelled Save and an Export leave changes unsaved; a Save that failed after its sync began marks any model unsaved (B144) | `session.Session.has_unsaved_changes` | 4.10 done: the core's rule; the page shows `State.unsaved` as the Unsaved badge | both |
| D6 | Firmware too old: "duckyPad firmware too old! ... See how to update it?" OK opens the firmware guide; Connect stops | `fw_gate.is_dp_fw_valid` | 4.9 done (device test owed) | Pro device, 2020 device |
| D7 | Firmware too new: "... See how to update this app?" OK opens the release page; Connect stops. An unknown model stops silently | `fw_gate.is_dp_fw_valid` | 4.9 done (device test owed). The new app shows a message for an unknown model (C22) | Pro device, 2020 device |
| D8 | Firmware update label: "Firmware: Unknown" before Connect, then "Up to date" or "Update available! Click me!" (opens the model's update page) | `fw_gate.print_fw_update_label`, `fw_gate.fw_update_click`, `update_label.fw_update_label` | 4.9 done (passed on a real Pro on Windows 2026-12-09; the 2020 is owed): the label follows the loaded device; a refused or failed Connect keeps the one before, a local folder shows "Firmware: Unknown" (DV-10) | Pro device, 2020 device |
| D9 | App update label: "Checking...", then "Up to date", "Update available! Click me!" (orange, opens the latest release) or "Unknown" | `startup_checks.start_app_update_check`, `update_label.app_update_label`, `web_links.app_update_click` | 4.7 done | both |
| D10 | "Keys a duckyPad 2020 does not have" (Yes/No, No default): keys in slots a 2020 lacks. No stops Save before the backup (B69) | `save_flow.confirm_dropped_keys`, `dropped_keys` | 4.8 done | 2020 |
| D11 | "Some files were not loaded": once per load, after the backup and before the target is touched; lists cut at 12 (B4) | `save_flow.show_skipped_notice_once`, `load_notice.skipped_notice_text` | 4.8 done | both |
| D12 | "Delete profiles?" (warning, No default) when the sync would remove profile folders; names the target; No cancels Save (B4) | `save_flow.confirm_profile_deletes`, `profile_delete_confirm.profile_changes` | 4.8 done | both |
| D13 | "Delete old key files?" (warning, No default) for kept key files of a reassigned key or an abandoned profile. Yes deletes them; No keeps them and is remembered until the next load (B4) | `save_flow.ask_stale_key_files`, `stale_key_files.find_stale`, `load_notice.SkippedOnLoad.keep` | 4.8 done | both |
| D14 | "Could not back up the duckyPad (folder) before saving": Save stops before any write | `save_flow.back_up_device`, `device_backup.backup_failed_text` | 4.8 done | both |
| D15 | Remove profile confirm (see P8) | `profile_list_flow.remove_selected` | 4.3 done: the core asks its warning with the profile name; the page focuses No, and No keeps the profile (`test_editor.py`, `profile-actions.spec.ts`) | both |
| D16 | One-time notices: encoder half-step (P14), On Release (S4) | `profile_list_flow.set_halfstep`, `script_editor_flow.show_release_script` | 4.3, 4.6 done | both |
| D17 | (new) A question open when the window closes or crashes is answered No (rule 4) | `close_flow` (core side in phase 3) | 4.10 done: a reloaded page's `hello` answers it, and the page shows no stale question | both |

## Known Tk quirks the new UI does not need to copy

These are not features. Each item says what the new UI does instead.

- The expansion "-" and "+" buttons work before anything is loaded (`ui_key_grid.build_expansion`). The new UI shows no module buttons before a load, and they are off while the tree is not editable (4.4).
- The name hint says 5 or 4 letters on a Pro, but the limit is 7 (`ui_key_config.KEY_NAME_LIMIT_*`). The new UI keeps the hint (K2) and counts each line under the box, warning past the hint and showing what is stored (4.5).
- Text undo is not reset when the key changes, so Ctrl+Z can bring back another key's text (`ui_script_editor._build_textbox`, UNCERTAIN). The new UI keeps one undo history per key and tab (slice 4.6).
- The key slots are mouse-only (research.md §3). D10 replaces this (G16 to G18).
