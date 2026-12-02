# User flows

All handlers live in `src/duckypad_config.py` unless another file is named. Bare numbers are line numbers in that file. In §1, the §5, §6 and §6.2 headings, §6.2 step 6, the §8 import and export-save lines and the §10 `save_click` rows they are current for branch `refactor/step-7.7-save-flow` after step 7.7, which moved Save, import and the export's temp save to `src/save_flow.py` and the firmware gate to `src/fw_gate.py` (cited as `save_flow.py:N` and `fw_gate.py:N`); §2 (with its error list) and §3 are current too (the GUI wrapper numbers in the §2 and §6 headings and the §8 export heading are current after step 7.8), and cite `src/connect_flow.py` as `connect_flow.py:N` for the Connect code that step 7.6 moved there. The §5 body and §7 are current after step 7.7 too. Against step 7.6 (commit `0288a39`) step 7.7 moved the file's lines by these net offsets: -8 from line 96 to 411, -29 for 433-497, -48 for 517-544, -26 for 545-599, +14 for 600-831, -102 for 951-1701, -119 after line 1726. Against step 7.5b (commit `5140f0e`) step 7.6 moved the file's lines by these net offsets: +1 before line 430, -40 for lines 472-560 and -70 after line 670. The other bare numbers in §8 and the §10 table were current for branch `refactor/extract-core` (after refactor steps S1-S3) and are now a few to about 60 lines off (step 7 moved code); in the §4 edit table the New, Duplicate, Rename, Remove / move and profile colours and flags rows are current after step 7.9b, which moved those edits to `src/profile_list_flow.py`, the Select key, Edit script, On Press and On Release rows, the handler names in §4.1 and the §5 heading are current after step 7.9c, which moved the script editor's logic to `src/script_editor_flow.py` and its widgets to `src/ui_script_editor.py`, the Create/rename key, Remove key and Key colour, abort, no-repeat rows are current after step 7.9d, which moved the Key Config logic to `src/key_config_flow.py` and its widgets to `src/ui_key_config.py`, and the Select profile, Select key, Rotate, Drag to swap and Expansion pages rows and the editor gotchas on the Scripts frame, drag, label rendering and Rotate are current after step 7.9e, which moved the key grid's logic and the refreshes that span the frames to `src/key_grid_flow.py` and its widgets to `src/ui_key_grid.py` (every GUI line number in the §4 edit table from Select key down, §4.1 and the §5 heading is from step 7.9e); the remaining bare numbers (the other §4 edit-table rows and editor gotchas, §9) still cite commit `e8d5d58` and do not match the current file (S1 added about 60 lines at the top, S2/S3 removed about 190 lines from the middle). Everything runs on the Tk main thread.

Since refactor steps S2 and S3 the non-UI logic lives in Tk-free modules: `compile_service` (compile), `profile_store` (load, save, backup name), `profile_transfer` (zip import/export), `key_layout` (2020 <-> Pro slots), `sync_plan` / `sync_scan` / `sync_exec` / `file_sync` (sync; since step L1d `sync_scan` reads the trees and `sync_plan` plans without a file system) `progress_report` (progress callback), `connect_flow` (Connect and the folder load, step 7.6), `save_flow` (Save, import and the export's temp save, step 7.7), `fw_gate` (Connect's firmware gate and the firmware label, step 7.7), `profile_list_flow` (profile-list edits, step 7.9b), `script_editor_flow` (the script box, the On Press / On Release tabs and the live syntax check, step 7.9c), `key_config_flow` (key name, Remove Key, key colour and the key options, step 7.9d), `key_grid_flow` (the key slots, a key click, Rotate, drag and drop, the expansion pages, the profile refresh, a profile pick and the reset before a load, step 7.9e), `ui_ports` (the ports `connect_flow`, `save_flow`, `fw_gate`, `profile_list_flow`, `script_editor_flow`, `key_config_flow` and `key_grid_flow` talk through: dialogs, status line, key grid, profile list, script editor, key config, colour picker, the edit controls, device layer), `connect_prompts` (failed-scan dialog text), `connect_state` (previous target that a failed Connect restores, B6), `load_report` (what a load left out, B4), `load_notice` (its once-per-load notice text, B4), `profile_delete_confirm` (the profiles a planned sync deletes, and the question Save asks first), `device_backup` (the copy of the device's current tree Save makes before the sync), `stale_key_files` (old key files of a reassigned key, and the question Save asks about them, §6.7, B4), `dropped_keys` (keys a 2020 has no slot for, and the question Save asks first, B69) and `app_state` (`AppState`, the GUI's one session object, `APP_STATE`; steps 7.5a/7.5b). The other Tk-free helpers (`hid_transport`, `http_fetch`, `text_io`, `script_text`, `profile_codec`, `domain_errors`, `app_config`, `ui_theme`, `fw_window`, `ui_text`, `ui_layout`, `console_log`) are listed in architecture.md. See [architecture.md](architecture.md) §1-2.

## 1. Launch

§1 is current after step 7.10, which moved everything below step 6 from import time into `main()`; the order is unchanged.

| Step | Where | What happens | On error |
|---|---|---|---|
| 1 | `app_bootstrap.py:21` | `os.environ["SSL_CERT_FILE"] = certifi.where()` (at import, before any fetch; the frozen builds need it for `urllib`). Since step L1b `duckypad_config` calls `app_bootstrap.configure_process()` right after its import block (`duckypad_config.py:88`); before it `shared.py:4-5` ran this during the first import of the block | - |
| 2 | `app_bootstrap.py:22` (was `shared.py:10`), called at `duckypad_config.py:88` | Prints, through `console_log.console` since step L1b, "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace." | - |
| 3 | 267 | `THIS_VERSION_NUMBER = '4.0.3'` (matches the last changelog entry since B25; was `'4.0.2'`); firmware window `3.0.0`-`3.10.0` for both models | - |
| 4 | 269-272 | Read `DUCKYPAD_UI_SCALE` (float, default 1), `DUCKYPAD_MS_MOUNTPOINT` (default None), `DUCKYPAD_MS_TIMEOUT` (int, default 20 s) | bad value raises |
| 5 | 274-281 | `APP_STATE = AppState(device=DuckyPadDevice(), settings=duck_objs.dp_global_settings(), profiles=[], root_path='', skipped_on_load=load_notice.SkippedOnLoad())` (`dp_type()` until step L1a moved the class to `device_model`; step 7.5a: one model object instead of the globals `THIS_DUCKYPAD`, `this_global_setting`, `profile_list`, `dp_root_folder_path`, `skipped_on_load`; the last three were created after `Tk()` before) | - |
| 6 | 285 | `WINDOW = ui_app.AppSlot()`, empty. **Import ends here**: importing `duckypad_config` opens no window, makes no network call and writes nothing (step 7.10) | - |
| 7 | 886, 879-881 | Run as a program (`python duckypad_config.py`, both PyInstaller builds): `main()` calls `start_gui` (850) | - |
| 8 | 860 | `darkdetect.isDark()` once -> `ui_theme.Theme` (no live switching) | - |
| 9 | 293-299 | `prepare_app_data`: create the app-data dir, `profile_backups/` and `hid_dump/` (`shared.py:33-42` since step L1b, `ensure_dir` and the path names), then print the three welcome lines through `console_log.console`. `temp_dir/` is **not** created here; it is created later by `unzip_to_own_directory` / `profile_store.write_profile_tree`. `dpds_libs/` is created by step 10 | uncaught |
| 10 | 303 | `ds_stdlib.ensure_dpds_stdlib(ext_lib_path)` writes the built-in fallback stdlib as `dpds_stdlib_<now>.txt` if no `dpds_stdlib*.txt` exists (`ds_stdlib.py:117-127`) | uncaught |
| 11 | 305 | `ds_stdlib.fetch_update(ext_lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)`: **blocking `requests.get` (via `http_fetch.requests_get`), timeout 5 s** (was 30 s until step 6, B20; "Fetch Latest" keeps 30 s), skipped if newest cached file < 12 h old (`STDLIB_CHECK_INTERVAL_HOURS`). On a fresh install the fallback file from step 10 is timestamped "now", so the first download happens only 12 h later (or via "Fetch Latest") | network and file errors return `NETWORK_ERROR` / `OTHER_ERROR` and are logged (`ds_stdlib.fetch_update`), result ignored |
| 12 | 306 | Load newest stdlib into `APP_STATE.settings.stdlib_line_list` | falls back to built-in (`ds_stdlib.py:147-159`) |
| 13 | 864 (`ui_app.build_app`) | `Tk()`, title `duckyPad Configurator v4.0.3`, fixed 1070x605 (x scale), not resizable, the Scripts tab variable, then every frame in the old order, widgets placed with `.place()`, editing widgets `DISABLED` (Connect, Backups and the resource links are enabled) | - |
| 14 | 752 (inside `ui_dashboard.build_footer`) | `check_update.get_pc_app_update_status('4.0.3')`: GitHub releases API via `urllib.request.urlopen` (`http_fetch.urllib_get`), timeout 2 s (`UPDATE_CHECK_TIMEOUT_S`). Returns `UpdateStatus`; 1 (`UPDATE_AVAILABLE`) -> orange "Update available! Click me!" | network and payload errors logged -> `UNKNOWN` (2) -> "Unknown" |
| 15 | 865-868 | `WINDOW.fill(app)`, expansion module 1 (`key_grid_flow.show_page`), `root.update()` | - |
| 16 | 882 | Start 500 ms `repeat_func` timer (871-877: live syntax check + header-button colour) | - |
| 17 | 883 | `root.mainloop()` | - |

Nothing is loaded until the user presses **Connect**.

## 2. Connect (`connect_flow.connect_button_click`, `connect_flow.py:148`, and helpers 104-252; called by the GUI wrapper `duckypad_config.connect_button_click` 500 with the ports `connect_ports` 472 builds per click)

```mermaid
sequenceDiagram
    actor U as User
    participant C as connect_flow (+ GUI ports)
    participant HC as hid_common (via hid_op)
    participant HO as hid_op
    participant DS as dp20_dumpsd
    participant DO as profile_reader
    participant DP as duckyPad
    U->>C: Connect
    C->>C: capture previous target (connect_state), then APP_STATE.device = unknown / local_dir
    C->>HC: hid_op.scan_duckypads()
    HC->>DP: info query (64-byte report, byte0 = 5, byte2 = 0)
    DP-->>HC: status byte2, fw bytes 3-5, model byte6, serial bytes 7-10
    alt None (exception)
        C->>U: macOS: permissions dialog / Linux: "run me in sudo" / Windows: "couldn't talk to it" (B17 fixed)
    else [] (no device)
        C->>U: "duckyPad not found!" tips, OK -> select_root_folder()
    else 2 or more
        C->>U: Select-a-duckyPad modal (closing it aborts silently)
    end
    C->>C: dpp_is_fw_compatible: firmware label + 3.0.0..3.10.0 check
    C->>C: set device_type and info_dict, ui_reset()
    C->>HC: duckypad_sync_rtc (opcode 0x1A), not wrapped in try
    alt Pro (24)
        C->>C: put_duckypad_in_msc_mode_and_get_drive_path, label "DP24_XXYY"
        C->>HO: get_duckypad_drive(label)
        opt not mounted
            C->>HO: duckypad_hid_sw_reset(reboot_into_usb_msc_mode=1)
            loop every 0.5 s up to DUCKYPAD_MS_TIMEOUT
                C->>HO: get_duckypad_drive(label)
            end
        end
        alt drive still None
            C->>U: "duckyPad didn't show up in time!" (abort)
        end
        C->>C: select_root_folder(drive, is_dir_for_dp24=True), then connection = usbmsc
    else 2020 (20)
        C->>DS: dump_sd(hid_path, hid_dump, profile_backups, show_device_progress)
        alt dump_sd returns False
            C->>U: "Empty HID response!" (abort)
        end
        C->>C: select_root_folder(hid_dump, is_dir_for_dp24=False), then connection = hidmsg
    end
    C->>DO: profile_store.load_tree(root): build_profile, read_user_header,<br/>2020 only: key_layout.dp20_keylist_to_dp24
    C->>U: ui_reset, enable_buttons, select profile 0
    Note over C: any exit without a loaded tree: restore previous target (B6)
```

Error and edge handling:

- **Windows scan exception** (`None`): until step 2 there was no branch and Connect silently did nothing (B17). Now `connect_prompts.scan_failed_text` gives Windows (and any non-mac, non-Linux platform) an OK/Cancel dialog with hints; OK selects a local folder.
- **BUSY/ERROR info reply**: any reply whose status byte 2 is not `HID_RESPONSE_OK` is dropped from the list silently (`hid_common.py:56-57`), so the user sees "not found".
- **Firmware too low / too high**: dialog offering the firmware guide or an app update; Connect then aborts. A pre-release firmware string (`3.10.0-beta`) sorts below its release since the bug sweep (`check_update.version_key`, `version_order.version_key` since step L1d, B44); `versiontuple` used to raise on it. Unknown model returns `FW_UNKNOWN` with no message and Connect aborts silently (`fw_gate.is_dp_fw_valid`, `fw_gate.py:55-72`; `fw_gate.dpp_is_fw_compatible`, `fw_gate.py:75-78`, step 7.7; reached as `ports.deps.fw_compatible` = the GUI wrapper `dpp_is_fw_compatible` 611, which builds `fw_gate_ports` 599 per call).
- **Firmware update label**: `fw_gate.print_fw_update_label` (`fw_gate.py:41-52`) calls `check_update.get_firmware_update_status` (2 s timeout for both models, `check_update.UPDATE_CHECK_TIMEOUT_S` for the 2020 check; the 2020 check had no timeout and could freeze the UI until step 2, B20; a timeout shows "Firmware: Unknown"). It runs before the version-window check.
- **Pro MSC label**: `DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (410), i.e. model number plus the low 16 bits of the serial; `DUCKYPAD_MS_MOUNTPOINT` replaces it. Windows matches it as a case-insensitive substring of the volume label of removable FAT drives; macOS/Linux match it as a substring of the mount point (`hid_op.py:35-54`).
- **RTC sync / `dump_sd` / load exceptions**: a `DeviceError` (a device that does not answer within 5 s, B11, step 5; raised by the 2020 `dump_sd` through `hid_transport.exchange`) ends Connect with a "Connect failed" error dialog (`connect_flow.connect_button_click`). Other exceptions (RTC sync, `dump_sd`'s `OSError`, load) are not caught; traceback on console. By then `ui_reset()` has disabled the edit buttons. Since the data-loss pass (B6) the `finally` in `connect_flow.connect_button_click` first restores the previous `APP_STATE.device` fields, status text and encoder panel, so the record again matches `APP_STATE.root_path` / `APP_STATE.profiles`, which still describe the old tree.
- **Cancel or failure** (B6, fixed in the data-loss pass): `connect_flow.connect_button_click` captures `device_type`, `connection_type`, `info_dict` and the status text (`connect_state.capture_connection`) before the reset to `unknown`/`local_dir`; since the bug sweep the reset also sets `info_dict` to None, so a folder loaded after a failed scan does not keep the old device's info (B66), and the Pro and 2020 paths set it again after the firmware gate. Every exit of `_connect_and_load` that does not load a tree (permission or "not found" dialog cancelled, folder dialog cancelled, macOS instructions, select modal closed, firmware rejected, MSC timeout, "Empty HID response!", exception) restores them and shows or hides the encoder panel to match. `APP_STATE.root_path` is not touched by a failed Connect: `select_root_folder` sets it only after `load_tree` succeeds. A cancel before `ui_reset()` leaves the old profiles and Save exactly as before Connect; a failure after `ui_reset()` still leaves Save disabled until the next successful load. Before the fix the record stayed `unknown`/`local_dir`, so a Save used the 2020 layout and a plain folder sync, deleting Pro-only keys from a still-mounted Pro drive.

## 3. Open a local folder (no device)

`connect_flow.select_root_folder(state, ports, root_path=None)` (`connect_flow.py:68-100`), reached from the "not found" or macOS/Linux permission dialogs:

1. `askdirectory()`; cancel (empty string) returns.
2. "Which duckyPad model was this backup made from?" (Yes = Pro) -> layout used to read.
3. If `device_type` is unknown: "Which duckyPad are you planning to use this backup on?" -> sets `device_type` and shows/hides the encoder frame (`show_relf`/`hide_relf`, 1192-1198, through `ports.grid`).
4. `connection_type` stays `local_dir`. Save writes a backup and then syncs into this folder in place.

Common tail for all load paths (`connect_flow.py:83-100`): `profile_store.load_tree(root, is_dir_for_dp24=...)` (`profile_store.py:119`), which runs `profile_reader.build_profile(root)` (`duck_objs.build_profile` before step L1c; a `ProfileLoadError`, raised when `profile_info.txt` is a folder, shows a "Cannot load profiles" error dialog and returns False before the root path or the model changes, B65 fixed in the bug sweep; other errors uncaught; a key whose script file cannot be read is left out of the model and its files are protected, B57), `read_user_header(root/user_header.txt)` (`profile_store.py:123-145`; since the bug sweep, B16 fixed: a missing file loads an empty header, and an unreadable one loads empty and is added to the load report as `SkipReason.UNREADABLE`, so the sync never deletes or overwrites it and the first Save names it; `select_root_folder` always replaces the header, `connect_flow.py:100`. Before, any error, including a missing file, kept the **previous** header in memory) and, for a 2020 tree, the layout conversion `key_layout.dp20_keylist_to_dp24` (was `convert_key_order_dp20_to_dp24`); only then set `APP_STATE.root_path` and the "Selected:" text (B6: a failed load keeps the previous target) and hand the load's `LoadReport` to `APP_STATE.skipped_on_load` (B4, see §6.4); then `ui_reset`, `update_profile_display`, `enable_buttons`, select profile 0 and show it (`_show_first_profile`: a `TclError`, `LookupError`, `TypeError` or `ValueError` there is logged as before; since step 7.6 any other error propagates, after the load, so inside Connect the B6 restore then also puts back the previous root path, profiles, user header and load report and resets the grid), and return True (False when the folder dialog was cancelled; Connect uses it to decide whether to restore the previous target).

Loading details (profile discovery, `config.txt` parsing, silent drops): [data-model.md §3-4](data-model.md).

## 4. Edit (in memory only)

Every edit mutates `APP_STATE.profiles` (`profile_list` before step 7.5a) immediately. There is no dirty flag, no unsaved-changes prompt on close (no `WM_DELETE_WINDOW` handler), and no model-level undo. Text undo exists only in the two script editors (Tk `undo=True`, 1254 and 1825; `edit_reset()` is never called when switching keys, so Ctrl+Z after switching may restore another key's text, UNCERTAIN).

| Action | Handler | Notes |
|---|---|---|
| Select profile | `on_profile_lstbox_select` 533 over `key_grid_flow.select_profile` (step 7.9e) | Resets expansion page to module 1, clears key selection |
| New profile | `profile_add_click` 663, since step 7.9b a wrapper over `profile_list_flow.add_profile` | `clean_input(name, 16)`; silently refuses at 64 and a name that clashes ignoring case and trailing dots/spaces (B12, fixed in step 7.12) |
| Duplicate | `profile_dupe_click` 671 over `profile_list_flow.duplicate_selected` (step 7.9b) | `deepcopy`; silently refuses at 64 and a clashing name, the source's own name included (B12, fixed in step 7.12) |
| Rename | `profile_rename_click` 675 over `profile_list_flow.rename_selected` (step 7.9b) | Rejects a name that clashes ignoring case and trailing dots/spaces (`profile_names.is_name_taken`; the profile may change the case of its own name) silently (B12) |
| Remove / move | `profile_remove_click` 667, `profile_shift_up` 555, `profile_shift_down` 559 over `profile_list_flow.remove_selected`, `shift_up`, `shift_down` (step 7.9b) | Remove has no confirmation |
| Profile colours and flags | `bg_color_click` 653, `kd_color_click` 658, `kd_color_checkbox_click` 769, `dim_unused_keys_click` 640, `halfstep_checkbox_click` 765 over `profile_list_flow.pick_bg_color`, `pick_kd_color`, `set_kd_color_enabled`, `set_dim_unused`, `set_halfstep` (step 7.9b); Rotate is `rotate_keys_click` 661 over `key_grid_flow.rotate` (step 7.9e) | Half-step shows a one-time warning |
| Select key | `key_button_click` 587 over `key_grid_flow.click_key` (step 7.9e; the slot's `<Button-1>` calls `key_button_click_event` 577) | Loads name/script, shows script panel if the key exists, runs `check_syntax()` |
| Create/rename key | `key_rename_click` 721 over `key_config_flow.rename_key` (step 7.9d), called by the name box's `<<Modified>>` handler `keyname_textbox_modified_event` 715 (it also clears the modified flag) | Typing a name in an empty slot **creates** the key; 2 lines x 7 chars (`KEY_NAME_MAX_CHAR_PER_LINE`), although the label says 5 or 4 letters |
| Edit script | `script_textbox_modified` 766 over `script_editor_flow.store_edit` (step 7.9c), called by the box's `<<Modified>>` handler `script_textbox_event` 770 | Writes `script` or `script_on_release` depending on the On Press / On Release radio; recolours On Release |
| On Press radio | `on_press_rb_click` 776 over `script_editor_flow.show_press_script` (step 7.9c) | Shows the press script; no "key selected" guard (B67) |
| On Release radio | `on_release_rb_click` 780 over `script_editor_flow.show_release_script` (step 7.9c) | One-time "For advanced users only!" warning; no "key selected" guard (B67) |
| Remove key | `key_remove_click` 725 over `key_config_flow.remove_key` (step 7.9d) | Slot = None, no confirmation |
| Key colour, abort, no-repeat | `key_color_button_click` 737, `custom_key_color_click` 742, `allow_abort_click` 746, `dont_repeat_click` 750 over `key_config_flow.pick_key_color`, `set_custom_color`, `set_allow_abort`, `set_dont_repeat` (step 7.9d) | |
| Drag to swap | `button_drag_start` 665 / `button_drag_release` 670 over `key_grid_flow.start_drag` / `release_drag` (step 7.9e) | Swaps slots, renumbers `index` 1-based (`update_keylist_index` 675 over `key_grid_flow.renumber_keys`) |
| Expansion pages | `exp_page_plus_button_click` 679 / `exp_page_minus_button_click` 683 over `key_grid_flow.next_page` / `previous_page`, which call `show_page` (was `exp_page_update`; step 7.9e) | Slots 36-67 (4 modules x 8 channels); shown also for 2020 but not saved there |
| Edit Headers | `edit_header_button_click` 1197-1316 (since step 7.8 a wrapper over `ui_header_editor.open_header_editor`, `ui_header_editor.py:185`) | Modal. `check_user_header_syntax` (since 7.8 `HeaderEditor.check`) writes the text into `user_header_line_list` on open, 500 ms after each edit, and on "Save & Close" / Escape; closing with the window's X keeps whatever the last check stored. "Fetch Latest" forces a stdlib download (`stdlib_fetch_click`, 1190-1195; since 7.8 `ui_header_editor.py:73`) |

### 4.1 Script editor behaviour (gotchas)

The script box is a Tk `Text` bound to `<<Modified>>` (`script_textbox_event`, 1819-1821, bound at 1829; since step 7.9c the GUI's `script_textbox_event` 770, bound in `ui_script_editor._build_textbox`, which also clears the box's modified flag so the next edit fires again). Its handler `script_textbox_modified` (1800-1817; since step 7.9c `script_editor_flow.store_edit`) copies the **whole box** into `script` or `script_on_release`, chosen by the On Press / On Release radio **at the time the event is handled**. Tk raises `<<Modified>>` for programmatic `delete`/`insert` too, not only for typing. This was verified with a minimal Tk test in this audit: a programmatic `delete` + `insert("")` fires the event and `get(1.0, END)` returns `'\n'`.

Consequences:

| Behaviour | Where | Effect |
|---|---|---|
| Viewing a key rewrites its script | `key_button_click` loads `script.lstrip(" \t").rstrip('\r\n')` (1074-1077, 1102-1103); the event then stores `get(1.0, END).lstrip(" \t")` (1813-1817) | Clicking a key normalises its stored script: leading spaces/tabs on line 1 are removed, all trailing newlines become exactly one `\n` (Tk always appends one). The file content (and MD5) can change on the next Save although the user typed nothing |
| **Phantom on-release script** (fixed in step 2, see tech-debt B48) | `on_release_rb_click` (1844-1854) clears the box and inserts the (empty) release text while the radio is already 1 | For a key with no release script, merely clicking "On Release" sets `script_on_release = "\n"`. The radio label still looks "empty" (green only when `len > 1`, 1104-1107, 1809-1812), but `compile_all_scripts` tests `len(script_on_release.lstrip(" \t")) > 0` (900), which is true for `"\n"`. Save then writes `key<N>-release.txt` (one newline, 988-994) and a 4-byte `key<N>-release.dsb` = `ff 02 00 0b` (VMVER 2, HALT; compiled and checked in this audit). What the firmware does with an empty release script is UNCERTAIN. See tech-debt B48 |
| Compile strips line 1 too | `compile_all_scripts` compiles `script.lstrip(" \t").split('\n')` (892, 901); `check_syntax` compiles the raw `script.split('\n')` (1870-1872; since step 7.9c in `script_editor_flow.check_syntax`) | Same line numbering (only spaces/tabs are stripped), so error lines still match |

```mermaid
sequenceDiagram
    actor U as User
    participant RB as On Release radio
    participant TX as script_textbox
    participant K as dp_key
    U->>RB: click (var becomes 1)
    RB->>TX: delete(1.0, end), insert(script_on_release = "")
    TX-->>TX: <<Modified>> queued
    TX->>K: script_textbox_modified: script_on_release = get(1.0, END) = "\n"
    Note over K: Before step 2, Save treated "\n" as non-empty and wrote key<N>-release.txt + .dsb. Now the handler stores "" and Save treats a blank script as empty (B48)
```

Other editor details not covered above:

- **The Scripts frame can stay on screen with no key selected (B67, open).** `update_profile_display` (since step 7.9e `key_grid_flow.refresh_profile`) sets `APP_STATE.selected_key = None` and clears the box, but only a profile click, the expansion paging and an empty key slot hide `scripts_lf`. After a profile-list edit (Dim, Rename, a colour, Up/Down, ...) with a key selected, the empty frame stays visible: typing in it stores nothing (`store_edit` returns while no key is selected), and a click on On Press / On Release raises `TypeError`, which Tk prints (`script_editor_flow._selected_key`; before step 7.9c it was `keylist[None]`). Kept as it was in step 7.9c.

- **Right-click menu** (`add_right_click_menu`, 276-323; since step 7.8 `ui_widgets.py:101`, built from the `RIGHT_CLICK_MENU` table) on the script box (1832; since step 7.9c `ui_script_editor._build_textbox`) and the header editor (1257): Cut, Copy, Paste, Delete, Undo, Redo, Select All. Bound to `<Button-3>`, `<Button-2>` and `<Control-Button-1>` (321-323). Cut/Copy/Delete are disabled without a selection; Paste is disabled when `clipboard_get()` fails (since 7.8 both probes catch only `TclError`). Neither editor has line numbers; tabs are set to 2 characters of the monospace font (`get_monospace_font`, 257-267, since step 7.3 `ui_theme.monospace_font` via `THEME.monospace_font`: Consolas / Menlo / Monospace / Courier, size 10; 1823-1826; since step 7.9c `ui_script_editor._build_textbox`).
- **Key grid widgets are `Label`s, not `Button`s** (1550, 1598-1648, 2115), so they are mouse-only (no keyboard focus). `key_button_list` holds 20 switch labels, 6 encoder labels, 10 never-placed padding labels (1653-1655) and 32 expansion labels, in slot order.
- **Drag to swap works across slot classes** (`search_button` 1442-1450 scans every widget in `key_button_list`; since step 7.9e `key_grid_flow.find_slot` over `TkKeyGridView.slot_boxes`): a switch can be swapped with an encoder action or with an expansion channel on the visible module page. In 2020 mode a key dragged to column 4, an encoder or an expansion channel is silently not saved (see data-model §5.1). Dragging an empty slot does nothing (1462-1465; since step 7.9e `key_grid_flow.start_drag`).
- **Hidden expansion pages** are "hidden" by placing their labels at `(999, 999)` scaled (2031, comment "place_forget doesnt seem to work"), i.e. outside the frame.
- **Expansion `-`/`+` buttons are created `state=NORMAL`** (2070-2074) and the disable/enable calls are commented out (357-358, 617-618), so module paging works before anything is loaded.
- **Label rendering** (`update_key_button_appearances`, 708-734; since step 7.9e `key_grid_flow.redraw_keys`, drawn by `ui_key_grid.TkKeyGridView.draw`): text colour is black or white from luminance `0.299R + 0.587G + 0.114B > 145` (`adapt_color`, 647-650). Encoder labels show only line 1 of the name (728-729). Empty slots show the profile `bg_color` when "Dim Unused Keys" is off, else the system button colour.
- **"Rotate"** (`rotate_keys_click`, 1424-1432; since step 7.9e `key_grid_flow.rotate`) only toggles `is_landscape` and re-places the 20 switch labels (`place_obsw_buttons_landscape`, 1541, since step 7.9e `TkKeyGridView.place_keys`, with `ui_layout.landscape_placements` since 7.4: slot 3,7,11,15,19 become the top row, slot 0,4,8,12,16 the bottom row). It does not change slot numbers or files.
- **Colour defaults**: ticking "Custom Key-down Color" (1380-1389) or "Custom Key Color" (1744-1755) assigns `APP_STATE.last_rgb` (step 7.5b; was the global `last_rgb`), the last colour picked anywhere (initially `(238,130,238)`, `app_state.INITIAL_LAST_RGB`), not the profile colour. The key colour picker opens on the key colour or, if None, the profile `bg_color` (1735; since step 7.9d `key_config_flow.pick_key_color`, and Custom Key Color is `key_config_flow.set_custom_color`).
- **Abort / no-repeat flags** are stored as the Tk `IntVar` value (0/1 `int`, 1763, 1772; since step 7.9d `key_config_flow.set_allow_abort` and `set_dont_repeat`), not `bool`; `make_final_script` only tests truthiness (`shared.py:74-77`; `compile_service.make_final_script` since step L1b).

## 5. Live syntax check (`script_editor_flow.check_syntax` since step 7.9c; GUI wrapper `check_syntax` 784)

- Triggers: key click, every 500 ms tick of `repeat_func` once 0.75 s have passed since the last script edit, and `force=True` after closing the header editor.
- Checks only the script currently shown (press or release, per the radio).
- Skips if the text equals `APP_STATE.editor.last_listing` (step 7.5b; was `last_check_syntax_listing`).
- Builds a fresh import dict each time (`compile_service.build_import_dict`, before it stores the new `last_listing`), compiles with `make_dsb_no_exception`. If the user header or stdlib itself fails preprocessing, the dict keeps that import's own lines (B53, fixed in step 2): a script that does not import it compiles, and a script that does fails on an import (negative) line number, and the live check names that import (B32).
- Error: highlights the line yellow and shows the message in red. A negative (imported) line shows "Errors in USE_UH\nClick \"Edit Headers\" Button." for the user header or an unknown source, and "Errors in <import>\n<message>" for another import (`syntax_check.syntax_report` reads `compile_result.error_source_fn`, B32). A key DEFINE that clashes with an imported DEFINE is an error on the key's own line (B51).
- Differences from the save compile: the live check does **not** prepend `$_ALLOW_ABORT`/`$_DONT_REPEAT`. Both use a fresh import dict for every compile (Save deep-copies it per compile since the B2 fix in step 2).

## 6. Save (`save_flow.save_click`, `save_flow.py:235-262`; helpers 59-198; called by the GUI wrapper `duckypad_config.save_click` 776 with the ports `save_ports` 505 builds per click)

```mermaid
sequenceDiagram
    actor U as User
    participant C as save_flow
    participant VM as dsvm_make_bytecode
    participant FS as profile_backups/TS
    participant MC as file_sync
    participant HO as hid_op
    participant DP as duckyPad / folder
    U->>C: Save
    opt target not a Pro and a key sits in a slot a 2020 has no number for (B69)
        C->>U: askyesno "Keys a duckyPad 2020 does not have" (dropped_keys text)
        Note over C: No: return, nothing written (no backup either)
    end
    C->>VM: compile_service.compile_all_scripts (every key, press + release)
    alt compile error or size >= MAX_BIN_SIZE
        C->>U: "ERROR on Profile [..] Key [..]" or "Script size too large!", then "Backup save failed" (abort)
    end
    C->>FS: profile_store.write_profile_tree: profile_info.txt, user_header.txt,<br/>profile_X/config.txt, keyN.txt/.dsb, keyN-release.txt/.dsb
    opt first Save after a load that skipped anything (B4)
        C->>U: showwarning "Some files were not loaded" (load_notice text)
    end
    opt APP_STATE.root_path no longer exists (B18 fixed)
        alt Pro over MSC
            C->>C: put_duckypad_in_msc_mode_and_get_drive_path, returned path becomes APP_STATE.root_path
            alt drive did not come back (None)
                C->>U: showerror DRIVE_TIMEOUT_TEXT, "Save cancelled" (backup kept, device untouched, stop)
            end
        else local folder or HID mirror
            C->>U: showerror TARGET_GONE_TEXT, "Save cancelled" (no MSC reboot, stop)
        end
    end
    C->>MC: plan_sync(orig = device root, modified = backup, protected)
    opt plan deletes a profile_* folder the backup lacks (guardrail, §6.5)
        C->>U: askyesno "Delete profiles?" (profile_delete_confirm text)
        alt No
            C->>U: "Save cancelled" in the status line (backup kept, device untouched, stop)
        end
    end
    opt a protected key file belongs to a key the model now has, and the model does not write it (B4, §6.7)
        C->>U: askyesno "Delete old key files?" (stale_key_files text)
        alt Yes
            C->>MC: plan_sync again, without those paths in protected
        else No
            C->>C: APP_STATE.skipped_on_load.keep(paths): not asked again until the next load
        end
    end
    C->>FS: back_up_device: device_backup.back_up_device_tree(device root -> TS_device_before_save) (guardrail, §6.6)
    alt copy fails
        C->>U: showerror "Could not back up the duckyPad/folder before saving", "Save cancelled" (device untouched, stop)
    end
    C->>MC: apply_sync(plan, APP_STATE.device, show_device_progress)
    alt hidmsg (2020)
        MC->>HO: sync_exec.apply_ops_hid: HID ops 17/14/15/16/19/18 (BUSY resent for up to 10 s, then a non-OK reply, a device still BUSY after 10 s or no reply within 5 s raises DeviceError, stops the sync, and Save skips the reboot and the mirror refresh, B9)
        C->>HO: duckypad_hid_sw_reset
        C->>C: file_sync.refresh_hid_mirror: hid_dump = backup + protected paths from the old hid_dump
    else usbmsc (Pro)
        MC->>DP: shutil copy / delete on the drive
        C->>HO: eject_drive (Windows: sleep 1 s), duckypad_hid_sw_reset
    else local_dir
        MC->>DP: shutil copy / delete in the folder
    end
    C->>U: "Done!" in the status line (DeviceError: "Save failed" status + showerror, no reset or mirror refresh, DuckypadError or OSError: showinfo(str(e)) and the traceback on the console; since step 7.7 any other error propagates)
```

Since refactor step S2 the logic below lives in Tk-free modules: §6.1 in `compile_service.compile_all_scripts` (`compile_service.py:105`, per key `compile_key` at 70), steps 2-5 of §6.2 in `profile_store.write_profile_tree` (`profile_store.py:267`, with `key_layout.get_appropriate_key_index`), §7's folder name in `profile_store.make_backup_dir_name` (`profile_store.py:99`), and §8's unzip/zip steps in `profile_transfer`. Since S3 the sync in §6.3 is `sync_plan` (planner) plus `sync_exec` (executors). The GUI (since step 7.7 `save_flow` through `ui_ports.SavePorts`) keeps the dialogs, the status line and the order of operations described here. Bare line numbers inside §6.1 and §6.2 still cite the old GUI code at commit `e8d5d58`; the bug IDs are tagged at the new locations.

### 6.1 `compile_all_scripts` (`compile_service.py:105-117`; was GUI 886-915 at `e8d5d58`)

For each key: `make_final_script` (`shared.py:72-79`, since step L1b `compile_service.py:65-73`; prepends flag lines), build `ds_line`s, compile press with `make_dsb_with_exception` using the import dict (the user header and stdlib are preprocessed once per Save, when the first key compiles, and every compile gets its own deep copy, B2); if the release script is not blank (`script_text.is_blank_script`: whitespace/newlines only counts as empty), compile it with its own copy, else set `binary_array_on_release = None` (B5, B48, fixed in step 2); check sizes against `MAX_BIN_SIZE` (`>=`, `dsvm_common.py:575`). Since the bug sweep (B21, B63 fixed) Save compiles through `compile_service.compile_save_listing`, which calls `make_dsb_no_exception`, so an error the compiler raises comes back as a failed result with its line. A failed compile raises `CompileError` whose text names the script line (counted without the prepended flag lines), its text and the compiler message, for example `ERROR on Profile [P] Key [K1]:\n-------\nLine 2: a\nUnknown symbol "a"`; an imported line names its import (`USE_UH line N`), and a release script says `(release script)`. Errors the compiler raises after walking the whole program (`compile_service.WHOLE_PROGRAM_ERRORS`: too many globals, too many locals in a function, "Bin size too large!") show the message alone. Before the fix a failed result showed only "Compile failed", and a raised error its text with no line.

### 6.2 `save_everything(state, ports, save_path, dp_obj)` (`save_flow.py:84-101`, step 7.7, was GUI 839-854; body in `profile_store.write_profile_tree`, was GUI 917-1022 at `e8d5d58`)

1. `compile_service.compile_all_scripts(APP_STATE.profiles, APP_STATE.settings)`; a `CompileError` shows its text in an error dialog and aborts.
2. Status "Saving...". `profile_store.validate_data_objs` (`profile_store.py:140`): rewrite every `profile.path` to `save_path/profile_<name>`, None scripts -> `""`, `key.index = slot + 1`.
3. `profile_info.txt`: `"{i+1} {name}"` per profile.
4. `user_header.txt`: written, or deleted if the header list is empty.
5. Per profile: `Path.mkdir` (names that clash ignoring case or trailing dots/spaces were already refused by `write_profile_tree` before step 2, with `Save Failed:` and `profile_names.clash_text` and nothing written, B12), 50 ms sleep, `config.txt` (`z`/`x`/`ab`/`dr` lines, `BG_COLOR`, optional `KEYDOWN_COLOR`, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1`, `LOWER_HS 1`), then per key: `keyN.txt` (always, even if empty), `keyN-release.txt` (only if the release script is not blank, B48), `keyN.dsb` (always), `keyN-release.dsb` (whenever `binary_array_on_release` is not None; the compile resets it to None for a blank release script, B5), and `SWCOLOR_N` lines. Key file number N comes from `get_appropriate_key_index`; keys with no 2020 mapping are skipped when the target is not a Pro (since the B69 fix Save has asked about them first, before the backup).
6. Status text updated with `root.update()` per file (re-entrancy), through `SaveHooks.status`, which `save_flow.make_save_hooks` (`save_flow.py:71-81`, step 7.7; was the GUI's `_show_save_status`) builds: status text, then `ports.status.update()`; its `after_mkdir` is the 50 ms pause (`ports.deps.sleep`).
7. Exception -> `SaveError` ("Save Failed: ..."), shown by the GUI, which also sets the status to "Save FAILED!" and returns False; the partial backup folder is left behind; `save_click` then shows "Backup save failed".

### 6.3 Sync

Diff rules, op order and HID/MSC execution: [device-protocol.md §7](device-protocol.md). Key behaviours (`sync_plan.py:120-223`, was `my_compare.py:113-180`; since step L1d the reads are in `sync_scan.py` and the plan in `sync_plan.plan_sync_ops`, `sync_plan.py:213-234`):

- Device made equal to the new backup tree for whitelisted names (`profile_`, `dpkm_`, `config.txt`, `key`, `profile_info.txt`, `user_header.txt`; anything containing `keymaps` excluded), except the protected paths of §6.4: anything the model dropped (a profile or key removed in the editor) is deleted, anything the load never read is kept. Only the top level and one level of subfolders are compared.
- Order: top-level deletes, copies, rmdirs, mkdirs; then the files of new folders; then deletes and copies inside folders that exist on both sides; then `state.sps` deletes for touched profile folders. Changed files are deleted and then copied. Not atomic.
- HID replies are checked since step 5 (B9, `hid_transport.request`): a BUSY reply is retried, and a device that stays BUSY for 10 s, a non-OK reply or a silent device (5 s read timeout) raises `DeviceError`. The sync stops at that op and Save shows "Save failed" (no reset, no HID mirror refresh). Since the bug sweep (B56 fixed) an MSC or local-folder delete the OS refuses (read-only, locked), or any delete after the drive or folder is gone, raises `SyncDeleteError` (`sync_exec._delete_planned`); Save shows "Save failed" the same way, with no eject or reboot. A folder delete removes what it can before it raises. Later ops do not run and nothing is rolled back (B10).
- "Eject" is `diskutil unmountDisk force` on macOS, `umount -l` on Linux, and a 1 s sleep on Windows, before the reset command (`hid_op.py:73-80`).

### 6.4 What the load skipped (B4, fixed in the data-loss pass)

`profile_store.load_tree` returns a `load_report.LoadReport` next to the profiles (`load_report.scan_load`, run on the tree just loaded, before the 2020 layout conversion). It lists, as POSIX paths relative to the tree root:

- profile folders the loader did not load: not in `profile_info.txt`, a number above 64, or (no `profile_info.txt`) a `profile_<name>` folder without a number;
- key files `key<N>[-release].txt/.dsb` whose key is not in the model (no `z<N>` line, the line came after the first bad `config.txt` line, or a 2020 key with no Pro slot);
- files that could not be read (`SkipReason.UNREADABLE`, "file could not be read", bug sweep): a key file `get_script` could not read, whose key is then not in the model (B57; the key's other files are listed as key files above, and its `config.txt` lines as lost lines), and an unreadable `user_header.txt` (B16);
- any other name the sync would delete: whitelisted names at the root other than `profile_info.txt`, `user_header.txt` and loaded profile folders (a stray `config.txt`, `key9.txt`, `dpkm_*`, a `profile_*` file), and whitelisted files inside a loaded profile other than `config.txt` and loaded key files (`key99.txt`, `key0.txt`, `config.txt.bak`, `keyboard.txt`). Names outside the whitelist (`notes.txt`, `state.sps`, `keymaps/`) and sub-folders of a profile are never deleted by the sync and are not listed;
- lost lines: `config.txt` lines no rule used (unknown words, wrong case) and the first line that failed to parse plus every line after it (the parser stops there), and `profile_info.txt` lines that did not parse or are above 64. `DIM_UNUSED_KEYS`, `IS_LANDSCAPE`, `UPPER_HS`, `LOWER_HS` with a default value are not lost (Save leaves the default out).

The GUI keeps the report in `APP_STATE.skipped_on_load` (`load_notice.SkippedOnLoad`); it changes only when a tree loads, so a failed Connect keeps it with the old target (B6). On Save, after the backup is written and before the device is touched, the first Save after a load that skipped anything shows one warning ("Some files were not loaded", text from `load_notice.skipped_notice_text`, each list cut at 12 with "...and N more"); later Saves of the same load do not repeat it. Then the sync (`file_sync.plan_sync` and `apply_sync`, §6.5) runs with `protected=report.protected_paths` for every connection type (MSC drive, local folder, HID): `sync_scan.get_file_sync_ops` (`sync_plan.get_file_sync_ops` before step L1d) drops every delete and rmdir of a protected path or of anything inside a protected folder, and turns the rmdir of a folder that holds a protected path (a profile removed in the editor that still holds an unread file) into deletes of its other entries, so the folder stays with only the protected entries. Copies are never dropped: a model file whose name matches a protected path is still written. After a sync finishes, `APP_STATE.skipped_on_load.synced(backup)` releases every protected file the backup also holds (`LoadReport.released_by`): the device now holds the model's version, so if the user later removes that key or profile in the same session, the next Save deletes it like any model file (a protected folder stays protected). A failed sync releases nothing. On HID, `refresh_hid_mirror` rebuilds `hid_dump` from the backup plus the protected paths, so the mirror still matches the card.

`config.txt` and `profile_info.txt` are model-owned and are rewritten from the model; lost lines are **not** appended back. They are listed in the notice instead, because appending them verbatim could duplicate or contradict lines the model writes (a `z<N>` for a key the user added, a `SWCOLOR_<N>` for a removed key, the bad line itself) and the firmware's handling of that is untested.

### 6.5 Confirm before deleting profiles (guardrail, data-loss pass)

Save plans the sync before running it (`file_sync.plan_sync`, the same ops `duckypad_file_sync` would run). `confirm_profile_deletes` passes the plan to `profile_delete_confirm.profile_changes`: a profile counts as removed when the plan deletes a top-level `profile_*` folder (prefix case-insensitive, as the sync whitelist), or deletes files inside one (a folder emptied around a protected file, §6.4), and the new backup has no entry of that exact name. A root file op (`rmf PROFILE_INFO.TXT` replaced by the model's `profile_info.txt`, a stray `profile_notes.txt`) is not a profile folder and asks nothing. Edits inside a kept profile and new profiles alone ask nothing. When something is removed, Save asks Yes/No ("Delete profiles?", warning icon, **No** is the default button so Enter does not delete) listing the removed names (cut at 12 with "...and N more"), naming the target ("duckyPad", or "folder" in local-folder mode). A rename is planned as delete + create; the names cannot be paired cheaply, so when the plan also adds profiles the text lists them and says that a renamed profile shows up this way.

- **Yes**: `file_sync.apply_sync(plan, ...)` runs the plan unchanged, then the usual eject/reset/mirror tail.
- **No**: status "Save cancelled"; no device write, no eject or reset, no HID mirror refresh, and `APP_STATE.skipped_on_load` releases nothing. The new backup is already written by then and is kept: the plan compares the device with that backup, so it must exist before the question, and it holds exactly the edits the user is keeping in the app. A Pro that Save had to switch into USB mass storage for this plan stays mounted, as after Connect. The §6.7 question is not asked.
- **Known, accepted behaviour** (owner decision): the once-per-load notice of §6.4 is shown before this question, so a No uses it up: the next Save of the same load does not show it again, although nothing reached the device. The protection itself does not depend on the notice: every later Save still keeps the skipped paths.

### 6.6 Back up the device before the sync (guardrail, data-loss pass)

After the plan (and the §6.5 question, if any) and before the first device write, `back_up_device` copies the sync's device root (`plan.device_root`, i.e. `APP_STATE.root_path`) to `profile_backups/<backup name>_device_before_save/`, next to the new backup of the same Save (`device_backup.free_device_backup_path`; the name is `profile_store.make_backup_dir_name` plus the suffix). Backup names have one-second resolution, so a second Save in the same second writes into the same new backup folder; its device copy then goes to `<backup name>_2_device_before_save/` (then `_3`, ...) instead of failing. The status line shows "Backing up current profiles..." meanwhile. The source per mode:

- duckyPad Pro (USB mass storage): the mounted drive.
- duckyPad 2020 (HID): the `hid_dump` mirror, i.e. the card as dumped at Connect, or as `refresh_hid_mirror` left it after the last Save. It is not read from the card again, so if an earlier HID sync failed half way the copy shows the mirror, not the card.
- Local folder: the folder.

Only the top-level names the sync may touch are copied (`sync_plan.is_duckypad_file`: `profile_*`, `dpkm_*`, `config.txt`, `key*`, `profile_info.txt`, `user_header.txt`, nothing containing `keymaps`), each with everything inside it. So every file the sync can delete or overwrite is in the copy, including the paths a load skipped (B4, §6.4) and extra files inside profile folders (an rmdir removes them too). System entries at a drive root (`System Volume Information`, `$RECYCLE.BIN`, `.Trashes`, `.Spotlight-V100`, `.fseventsd`, other dotfiles) are never whitelisted and never copied. The device is only read.

If the copy fails (device root unreadable, disk full, or no free name after 100 tries; an existing copy is never merged into), Save shows "Could not back up the duckyPad before saving: <error>" ("folder" in local-folder mode), sets "Save cancelled" and stops: no sync, no eject or reset, no HID mirror refresh, `APP_STATE.skipped_on_load` releases nothing. The new backup and any partial device copy stay. A No in §6.5 stops before this step, so a cancelled Save makes no device copy.

### 6.7 Old key files of a reassigned key (B4, data-loss pass)

The sync keeps every key file the load skipped (§6.4), for example `profile_X/key3-release.txt` and `key3-release.dsb` left on the card by an old key 3 that has no `z3` line in `config.txt`. If the user then assigns key 3 in the app, Save writes `z3`, `key3.txt` and `key3.dsb`, but no release files when the new key has no on-release script. The kept `key3-release.*` files would then belong to the new key, and the firmware may run the old on-release macro when it is released.

After the §6.5 question (if any) and before the device backup of §6.6, `ask_stale_key_files` calls `stale_key_files.find_stale(protected, plan.device_root, plan.model_root)`. A file is stale when all of these hold:

- it is protected: listed directly (`profile_X/key<N>[-release].txt/.dsb`), or inside a protected profile folder (one not in `profile_info.txt`) that the new model tree also has, because the user made a profile of that name;
- it is a `key<N>`, `key<N>-release` `.txt` or `.dsb` file and is still on the device root of this Save (Pro drive, 2020 `hid_dump` mirror, local folder);
- the new model tree holds key N in the same profile folder (`key<N>.txt` or `key<N>.dsb`);
- the new model tree does not hold that file itself. A file the model writes is overwritten by the sync and then released (`LoadReport.released_by`, §6.4), so it is never asked about.

Files the user already kept since the last load (`APP_STATE.skipped_on_load.kept`) are left out. When any remain, Save asks Yes/No ("Delete old key files?", warning icon, **No** is the default button) with one line per profile, key and kind, for example `Profile X, key 3: old on-release macro (key3-release.dsb, key3-release.txt)` ("old macro" for `key<N>.txt/.dsb`), cut at 12 with "...and N more", naming the target ("duckyPad", or "folder" in local-folder mode).

- **Yes**: `stale_key_files.release` removes those paths from the protected set (a protected folder is replaced by its other entries on the device, each still protected) and Save plans the sync again with the smaller set, so the new plan deletes the stale files and nothing else that was protected. The device backup of §6.6 then runs on the same device root before any device write, so the deleted files are in `<backup name>_device_before_save/`. After a finished sync `APP_STATE.skipped_on_load.synced(backup, deleted)` drops them from the report, and on HID `refresh_hid_mirror` gets the smaller set, so the mirror does not get them back. A failed sync releases nothing: the next Save asks again.
- **No**: the files stay on the device (the behaviour before this question). `APP_STATE.skipped_on_load.keep(paths)` records the answer, so later Saves of the same load do not ask about these paths again; a file that becomes stale later (another key reassigned) is still asked about. The next load (Connect or opening a folder) forgets the answers.

Both questions come before any device write: a No to §6.5 cancels the Save before this question, and this question never cancels the Save. The same flow runs for USB mass storage, HID and local-folder mode. Not covered: key files whose name is not lower-case `key<N>` (the load lists them as unrecognized and they stay protected), and files in sub-folders of a profile (the sync never deletes those).

## 7. Backups

- Every Save writes a full tree to `profile_backups/duckyPad[_Pro]_backup_<YYYY-MM-DDTHH-MM-SS>/` first (`save_flow.make_backup_dir_name`, `save_flow.py:104-106`, which calls `profile_store.make_backup_dir_name` at `profile_store.py:99`; `_Pro` only when `device_type` is `dp24`); that tree is also what gets synced. Export also runs a full save into `temp_dir/`.
- A backup is the model tree only: the paths the load skipped (B4, §6.4) stay on the device but are **not** in the backup, and lost `config.txt` / `profile_info.txt` lines are in neither. The notice says so.
- Since the data-loss pass every Save that reaches the sync also writes `<backup name>_device_before_save/`, the device's tree before that Save (§6.6).
- Backups are never pruned, so `profile_backups/` grows by up to two full trees per Save (the new tree, plus the device copy); a typical tree is well under 1 MB, but nothing caps it. Retention (keep-last-N or age-based pruning) is a deferred feature: [tech-debt.md §5](tech-debt.md). The 2020 dump uses the newest 5 `duckyPad_backup*` + 5 `duckyPad_Pro_backup*` folders as an MD5 cache (`scan_md5.py:18-30`); `_device_before_save` folders are left out of that cache, so it holds the same model backups as before.
- "Backups" button (`backup_button_click`, 850-857): info box "All your backups are here! Copy back to SD card to restore", then opens the folder (`open` on macOS, `xdg-open` on Linux, `open_url_safe` (`webbrowser.open`) on Windows).
- Restore is manual: copy a backup to the SD card, or Connect -> no device -> choose the backup folder (local-dir flow; but note that Save then syncs **into that backup folder in place**).

## 8. Import and export

**Import** (`save_flow.import_profile`, `save_flow.py:265-277`, step 7.7; the GUI's button command `import_profile_click` 1605 passes `save_ports()`; logic in `profile_transfer.import_profile_zip`, `profile_transfer.py:27`):

1. Info box "Select a duckyPad_Profile.zip file", then file dialog; `shared.unzip_to_own_directory(file, temp_dir)` (resets `temp_dir`; limits 256 entries, 1 MB/file, 10 MB total; path-traversal check, a `commonpath` containment test since B39; `shared.py:86-125` since step L1b: `is_safe_path` 86-98, `unzip_to_own_directory` 105-125). Errors -> `ProfileImportError` ("Import Failed: ..." for unzip errors, "Profile not found" when no `profile*` folder exists).
2. `get_profile_dir` takes the first directory (in `os.listdir` order) whose name starts with `profile`.
3. `profile_reader.import_profile_single` (`duck_objs` before step L1c; assumes Pro layout, no 2020 conversion); name None -> "Invalid Profile" (practically unreachable, since step 2 already requires the `profile` prefix).
4. `APP_STATE.profiles.append`. B12 (fixed in step 7.12): with 64 profiles already, Import shows `IMPORT_FULL_TEXT` before step 1 and stops; a profile whose name clashes with one in the list (ignoring case and trailing dots/spaces) is not appended, with `IMPORT_CLASH_TEXT`.

**Export** (`export_profile_click`, 1406-1409; since step 7.8 the window is `ui_dialogs.pick_profiles_to_export`, `ui_dialogs.py:70`, and the temp save, zip and question are `duckypad_config.export_profiles`):

1. Modal `Select-a-Profile` multi-select, then `askdirectory`. (Cancelling the folder dialog keeps the selection appended; a second click duplicates entries. B43, kept and tagged.)
2. `save_flow.save_profile_to_temp_dir` (`save_flow.py:280-289`, step 7.7): `rmtree(temp_dir)` then `save_everything(temp_dir, DuckyPadDevice with device_type forced to dp24)` for **all** profiles; a compile error in any profile blocks the export ("Profile Export Failed"); every `profile.path` now points into `temp_dir`.
3. `profile_transfer.zip_profiles` (`profile_transfer.py:44`): `duckyPad_Profile_<name>.zip` per selected profile, then "Export Complete!" with an offer to open the folder.

## 9. Multiple devices

- Scan sorted by serial (`hid_common.py:70`); 2 or more opens `Select-a-duckyPad` (477-509; since step 7.8 `ui_dialogs.pick_duckypad`, `ui_dialogs.py:39`) listing model, serial, firmware.
- Only one device is edited at a time; `APP_STATE.device` (`THIS_DUCKYPAD` before step 7.5a) is overwritten on each Connect.
- Reset rescans and matches by serial (`hid_op.py:14-33`). The Pro MSC label embeds only the low 16 bits of the serial, so two Pros sharing them would be ambiguous. `DUCKYPAD_MS_MOUNTPOINT` overrides the label for every device.

## 10. Where errors are swallowed

| Location | Behaviour |
|---|---|
| `ds_stdlib.py:252-257`; `duckypad_config.py:313` | Network errors returned as enum, ignored |
| `check_update.py:47,72-74,112-114` | Network and payload errors (`NetworkError`, `ValueError`, `LookupError`, `TypeError`, `AttributeError`) logged -> 2 ("Unknown") |
| `hid_common.py:56-57`, `66-69` | Non-OK (BUSY/ERROR/EOF) devices skipped; scan exception -> `None` |
| `hid_common.py:96-115` (`duckypad_sync_rtc`) | RTC reply printed, not checked (HID file op replies are checked since step 5, B9) |
| `duck_objs.py:95-97` (now `profile_reader._read_config`, `profile_reader.py:83-102`) | Config parse stops at the first bad line |
| `duck_objs.py:37-44` (now `profile_reader.get_script`, `profile_reader.py:49-57`) | Missing script -> `""`. Since the bug sweep (B57 fixed) an unreadable one raises and the key is left out of the model and protected from the sync, logged at WARNING (`profile_reader._read_script_or_none`, `duck_objs` before step L1c); before, it loaded as `""` and was saved back empty |
| `profile_store.py:123-145`; `connect_flow.py:100` (`select_root_folder`) | Since the bug sweep (B16 fixed) a missing header loads empty, and an unreadable one loads empty, is logged and is protected through the load report; before, both kept the previous header |
| `connect_flow.py:59-65` (`_show_first_profile`; `ports.grid_errors` = `duckypad_config.CONNECT_GRID_ERRORS`: `TclError`, `LookupError`, `TypeError`, `ValueError`) | Selecting or showing the first profile after a load fails: the error goes to the console (`select_root_folder: ...`) and the load still counts. Other errors propagate (step 7.6; was `except Exception`) |
| `compile_service.py:88-118` | Fixed in the bug sweep (B21, B63): the Save dialog names the line and the compiler message; "Compile failed" only when the compiler gives no message |
| `profile_store.py:181-182,245-247` | 2020-unmappable keys skipped |
| `save_flow.py:187-207` (`_ready_target`) | B18 fixed: a gone Pro drive is remounted and Save uses the returned path; a remount timeout or a gone local folder / HID mirror cancels Save with an error dialog (`DRIVE_TIMEOUT_TEXT` / `TARGET_GONE_TEXT`) before any device write |
| `save_flow.py:251-262` | Sync/eject/reset `DuckypadError` / `OSError` / `ValueError` (a HID path too long or not ASCII) other than `DeviceError` and `SyncDeleteError` shown as raw `str(e)`, traceback on the console (`DeviceError`, B9, and since the bug sweep `SyncDeleteError`, B56, show a "Save failed" error dialog with `str(e)`); any other error propagates (step 7.7; was `except Exception`) |
| `shared.py:48-56` (since step L1b) | `delete_path` ignores errors; since the bug sweep (B56) the sync no longer calls it |
| `dp20_dumpsd.py:125` | `user_header.txt` not force-fetched: the 3-tuple `('', profile_info.txt, user_header.txt)` is read as `(dir, name)`, so only `profile_info.txt` is fetched |
