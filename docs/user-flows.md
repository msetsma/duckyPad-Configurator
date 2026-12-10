# User flows

Current-code references name the module and symbol.

The GUI's handlers are thin wrappers in `dpconfig.entrypoints.tk.tk_gui` (named `tk_gui.<name>` below, or by bare name in the §4 table); the logic they call lives in the Tk-free flow modules and the `ui_*` Tk modules named next to each one. Everything runs on the Tk main thread, except the calls that Connect, Save, Import and Export hand to a worker (below) and the two startup network calls (§1).

**One operation at a time (B11).** Connect, Save, Import and Export each run through `tk_gui.run_exclusive` (`operation.run_exclusive`). While one runs, clicks and keys end in the lock frame (`ui_input_lock.input_locked`), the frame callbacks do nothing (`ui_app.guard_callbacks`; the two `<<Modified>>` handlers and the resource links are not guarded), and the window does not close. The operation's own dialogs work as before. Text typed before the click is kept. Input made while a step blocks is dropped. Details and limits: [step8-concurrency-plan.md](archive/step8-concurrency-plan.md).

**Worker jobs (B11).** `tk_gui.connect_button_click` wraps its ports with `offload.offload_connect`; `save_click`, `import_profile_click` and `save_and_zip` (Export) use `offload_save`. `scan`, `wait_for_start`, `sync_rtc`, the 0.1 s `sleep` after it, `dump_sd`, `load_tree`, `linked_profiles`, `linked_files`, `plan_sync`, `free_backup_path`, `back_up_tree`, `apply_sync`, `eject`, `sw_reset`, `refresh_hid_mirror`, `show_profile`, `import_zip` and the file checks and zips given to `file_job` then run on a worker thread, one at a time. So do the drive wait's lookup, `sw_reset` and `sleep` (`offload.offload_drive_wait`; the status line's count keeps moving during a lookup, B184) and Connect's firmware update check (`offload.offload_fw_gate`). The flow waits for each one, and the window repaints meanwhile. Closing the window during such a job asks "Closing now can leave the duckyPad half written. Close anyway?" (default No); Yes ends the process at once. Save and Export also wait for a running stdlib fetch (startup or "Fetch Latest") through such a job, so the same question appears then. Still on the Tk thread, above all: the compile of one key and the write of one file. The full list is in [step8-concurrency-plan.md](archive/step8-concurrency-plan.md) §6.

The non-UI logic lives in Tk-free modules: `compile_service` (compile), `profile_store` (load, save, backup name), `profile_reader` (the profile file readers), `profile_transfer` (zip import/export), `key_layout` (2020 <-> Pro slots), `sync_plan` / `sync_scan` / `sync_exec` / `file_sync` (sync; `sync_scan` reads the trees and `sync_plan` plans without a file system), `progress_report` (progress callback), `connect_flow` (Connect and the folder load), `save_flow` (Save, import and the export's temp save), `fw_gate` (Connect's firmware gate and the firmware label), `profile_list_flow` (profile-list edits), `script_editor_flow` (the script box, the On Press / On Release tabs and the live syntax check), `syntax_check` (the live check's compile and its label text, B32), `key_config_flow` (key name, Remove Key, key colour and the key options), `key_grid_flow` (the key slots, a key click, Rotate, drag and drop, the expansion pages, the profile refresh, a profile pick and the reset before a load), `ui_ports` (the ports `connect_flow`, `save_flow`, `fw_gate`, `profile_list_flow`, `script_editor_flow`, `key_config_flow` and `key_grid_flow` talk through: dialogs, status line, key grid, profile list, script editor, key config, colour picker, the edit controls, device layer), `connect_prompts` (failed-scan dialog text), `connect_state` (previous target that a failed Connect restores, B6), `load_report` (what a load left out, B4), `load_notice` (its once-per-load notice text, B4), `profile_delete_confirm` (the profiles a planned sync deletes, and the question Save asks first), `device_backup` (the copy of the device's current tree Save makes before the sync), `stale_key_files` (old key files of a reassigned key, and the question Save asks about them, §6.7, B4), `dropped_keys` (keys a 2020 has no slot for, and the question Save asks first, B69), `profile_names` (name clashes, B12), `session` (`Session`, the device, settings, profiles, root path and load report that Connect and Save work on) and `app_state` (`AppState`, the GUI's one state object, `tk_gui.APP_STATE`: the `Session` plus the UI fields). The other Tk-free helpers (`device_model`, `dp_constants`, `file_op`, `version_order`, `hid_transport`, `http_fetch`, `text_io`, `script_text`, `profile_codec`, `domain_errors`, `app_config`, `ui_theme`, `fw_window`, `ui_text`, `ui_layout`, `console_log` and the rest) are listed in [architecture.md](architecture.md) §1-2, which is the full module map.

## 1. Launch

Steps 7 to 17 run in `main()`, not at import. The entry shim imports `tk_gui` first, so `THIS_VERSION_NUMBER` is set last at import.

| Step | Where | What happens | On error |
|---|---|---|---|
| 1 | `app_bootstrap.configure_process`, called by `tk_gui` right after its import block | `os.environ["SSL_CERT_FILE"] = certifi.where()` (before any fetch; the frozen builds need it for `urllib`). | - |
| 2 | (no step) | Number kept so later step numbers stay the same. | - |
| 3 | `tk_gui.APP_CONFIG` (`app_config.AppConfig.from_env`) | Read `DUCKYPAD_UI_SCALE` (float, default 1), `DUCKYPAD_MS_MOUNTPOINT` (default None), `DUCKYPAD_MS_TIMEOUT` (int, default 20 s), `DUCKYPAD_BACKUP_KEEP` (int >= 1, default 20, §7) | bad value raises; a bad `DUCKYPAD_BACKUP_KEEP` is logged and takes the default |
| 4 | `tk_gui.APP_STATE` | `AppState(session=Session(device=DuckyPadDevice(), settings=dp_global_settings(), profiles=[], root_path='', skipped_on_load=load_notice.SkippedOnLoad()))` | - |
| 5 | `tk_gui.WINDOW` | `ui_app.AppSlot()`, empty. | - |
| 6 | `duckypad_config.THIS_VERSION_NUMBER` | `'4.1.0-alpha.1'` (matches the last changelog entry, B25); firmware window `3.0.0`-`3.10.0` for both models (`fw_window.FW_WINDOWS`). **Import ends here**: importing `duckypad_config` opens no window, makes no network call and writes nothing | - |
| 7 | `duckypad_config.main` | Run as a program (`python duckypad_config.py`, both PyInstaller builds): `main()` calls `tk_gui.main(THIS_VERSION_NUMBER)`, which calls `start_gui` | - |
| 8 | `tk_gui.start_gui` | `is_window_dark` once -> `ui_theme.Theme.detect` (no live switching). Runs after steps 9 to 12, because it reads the new root's background (`darkdetect.isDark()` on macOS only, B41) | - |
| 9 | `tk_gui.prepare_app_data` | Create the app-data dir, `profile_backups/` and `hid_dump/` (`shared.ensure_dir` and the path names in `shared`), then print the three welcome lines (`WELCOME_LINES`) through `console_log.console`. `temp_dir/` is **not** created here; it is created later by `shared.unzip_to_own_directory` / `profile_store.write_profile_tree`. `dpds_libs/` is created by step 10 | uncaught |
| 10 | `startup_checks.load_stdlib` | `ds_stdlib.ensure_dpds_stdlib(ext_lib_path)` writes the built-in fallback stdlib as `dpds_stdlib_0.txt` if no `dpds_stdlib*.txt` exists (B111) | uncaught |
| 11 | `startup_checks.load_stdlib` | Load the newest cached stdlib into `APP_STATE.session.settings.stdlib_line_list` (`ds_stdlib.get_latest_stdlib_lines`) | falls back to the built-in `ds_stdlib.default_stdlib_code` |
| 12 | `startup_checks.load_stdlib` | Start `ds_stdlib.fetch_update(ext_lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)` on a daemon thread and go on (B20). `requests.get` via `http_fetch.requests_get`, timeout 5 s ("Fetch Latest" keeps `STDLIB_FETCH_TIMEOUT_S`, 30 s). No download when the newest cached file is less than 12 h old (`STDLIB_CHECK_INTERVAL_HOURS`); the built-in `dpds_stdlib_0.txt` does not count, so a first install downloads (B111) | network and file errors return `NETWORK_ERROR` / `OTHER_ERROR` and are logged (`ds_stdlib.fetch_update`); the cached stdlib stays |
| 13 | `ui_app.build_app`, called by `start_gui` | `Tk()`, title `duckyPad Configurator v4.1.0-alpha.1`, fixed 1070x605 (x scale), not resizable, then every frame in the old order, widgets placed with `.place()`, editing widgets `DISABLED` (Connect, Backups and the resource links are enabled) | - |
| 14 | `ui_dashboard.build_footer` calls `tk_gui.show_app_update` | Show "This app (4.1.0-alpha.1): Checking..." and start `check_update.get_pc_app_update_status(version)` on a daemon thread (`startup_checks.start_app_update_check`): GitHub releases API via `urllib.request.urlopen` (`http_fetch.urllib_get`), timeout 2 s (`check_update.UPDATE_CHECK_TIMEOUT_S`). Returns `UpdateStatus`; 1 (`UPDATE_AVAILABLE`) -> orange "Update available! Click me!" | network and payload errors logged -> `UNKNOWN` (2) -> "Unknown" |
| 15 | `tk_gui.start_gui` | `WINDOW.fill(app)`, the close guard (`ui_input_lock.guard_close`), expansion module 1 (`key_grid_flow.show_page`), `root.update()` | - |
| 16 | `tk_gui.main` | Start the 500 ms `repeat_func` timer (`tk_gui.repeat_func`: startup results, live syntax check, header-button colour). While no operation runs, a tick applies the results of steps 12 and 14 that have arrived. A fetched stdlib replaces the cached lines, and the shown script is checked again | - |
| 17 | `tk_gui.main` | `root.mainloop()` | - |

Nothing is loaded until the user presses **Connect**.

## 2. Connect (`connect_flow.connect_button_click` and its helpers; called by the GUI wrapper `tk_gui.connect_button_click` with the ports `tk_gui.connect_ports` builds per click)

```mermaid
sequenceDiagram
    actor U as User
    participant C as connect_flow (+ GUI ports)
    participant HC as hid_common (via hid_op)
    participant HO as hid_op
    participant DS as dp20_dumpsd
    participant DO as profile_store / profile_reader
    participant DP as duckyPad
    U->>C: Connect
    opt unsaved changes (B142)
        C->>U: "Connect without saving?" (No: nothing changes, no scan)
    end
    C->>C: capture previous target (connect_state), then APP_STATE.session.device = unknown / local_dir, info_dict = None (B66)
    C->>HC: hid_op.scan_duckypads()
    HC->>DP: info query (64-byte report, byte0 = 5, byte2 = 0)
    DP-->>HC: status byte2, fw bytes 3-5, model byte6, serial bytes 7-10
    alt None (exception)
        C->>U: macOS: permissions dialog / Linux: "run me in sudo" (new UI: udev rule hint) / Windows: "couldn't talk to it" (B17)
    else [] (no device)
        C->>U: "duckyPad not found!" tips, OK -> select_root_folder()
    else 2 or more
        C->>U: Select-a-duckyPad modal (closing it aborts silently)
    end
    C->>C: dpp_is_fw_compatible: firmware label + 3.0.0..3.10.0 check
    C->>C: set device_type and info_dict, ui_reset()
    C->>C: 2020 only: wait_for_start, 5 s when it may be starting (B158)
    C->>HC: duckypad_sync_rtc (opcode 0x1A), not wrapped in try
    alt Pro (24)
        C->>C: show_relf, msc_drive = put_duckypad_in_msc_mode_and_get_drive_path, label "DP24_XXYY"
        C->>HO: get_duckypad_drive(label)
        opt not mounted
            C->>HO: duckypad_hid_sw_reset(reboot_into_usb_msc_mode=1)
            loop every 0.5 s up to DUCKYPAD_MS_TIMEOUT, then one last lookup
                C->>HO: get_duckypad_drive(label)
            end
        end
        alt drive still None
            C->>U: "duckyPad didn't show up in time!" (abort)
        end
        C->>C: select_root_folder(drive, is_dir_for_dp24=True), then connection = usbmsc
    else 2020 (20)
        C->>C: hide_relf
        C->>DS: dump_sd(hid_path, hid_dump, profile_backups, show_device_progress)
        alt dump_sd returns False
            C->>U: "Empty HID response!" (abort)
        end
        C->>C: select_root_folder(hid_dump, is_dir_for_dp24=False), then connection = hidmsg
    end
    C->>DO: profile_store.load_tree(root): profile_reader.build_profile, read_user_header,<br/>2020 only: key_layout.dp20_keylist_to_dp24
    alt ProfileLoadError (profile_info.txt is a folder, B65)
        C->>U: showerror "Cannot load profiles" (nothing loaded, abort)
    end
    C->>U: ui_reset, enable_buttons, select profile 0
    Note over C: any exit without a loaded tree: restore previous target (B6)
```

Error and edge handling:

- **Unsaved changes** (B142): `connect_flow._may_replace_model` asks "Connect without saving?" before the scan and before anything is reset, also when Connect will end in a local folder. Text still in the name box, the script box or an open header window is stored first (`tk_gui.has_unsaved_changes`, the close's check). No, the default, changes nothing. Without unsaved changes there is no question. After Yes, a Connect that loads nothing keeps the edits, still unsaved.
- **Input during Connect**: locked from the click to the end. The device picker takes the grab, so `tk_gui.ask_user_to_select_a_duckypad` takes it back with `ui_input_lock.hold`.
- **Windows scan exception** (`None`, B17): `connect_prompts.scan_failed_text` gives Windows (and any non-mac, non-Linux platform) an OK/Cancel dialog with hints; OK selects a local folder (`connect_flow._scan_failed_fallback`). macOS: Tk asks Yes/No (Yes opens the permissions page, No selects a folder). The new UI's core sets `ConnectDeps.open_failed_hint` (`connect_prompts.open_failed_hint`: the Input Monitoring guidance on macOS, the udev rule guidance on Linux, None elsewhere), so on macOS and Linux it asks OK/Cancel with `connect_prompts.open_failed_text` instead of Tk's question, and OK selects a folder.
- **BUSY/ERROR info reply**: any reply whose status byte 2 is not `HID_RESPONSE_OK` is dropped from the list silently (`hid_common.get_all_dp_info`), so the user sees "not found".
- **Firmware too low / too high**: dialog offering the firmware guide or an app update; Connect then aborts. A pre-release firmware string (`3.10.0-beta`) sorts below its release (`version_order.version_key`, B44). An unknown model returns `FW_UNKNOWN` with no message and Connect aborts silently (`fw_gate.is_dp_fw_valid`, `fw_gate.dpp_is_fw_compatible`; reached as `ports.deps.fw_compatible` = the GUI wrapper `tk_gui.dpp_is_fw_compatible`, which builds `tk_gui.fw_gate_ports` per call).
- **Firmware update label**: `fw_gate.print_fw_update_label` calls `check_update.get_firmware_update_status` (2 s timeout for both models, `check_update.UPDATE_CHECK_TIMEOUT_S`, B20; a timeout shows "Firmware: Unknown"). The check runs on the worker, and the window repaints meanwhile. It runs before the version-window check.
- **Pro MSC label**: `DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (`drive_wait.msc_disk_label`), i.e. model number plus the low 16 bits of the serial; `DUCKYPAD_MS_MOUNTPOINT` replaces it. Windows matches it as a case-insensitive substring of the volume label of removable FAT drives; macOS/Linux match it as a substring of the mount point (`hid_op.get_duckypad_drive` and its per-platform helpers). The wait loop is `drive_wait.msc_drive_path` over the `MscWait` record `tk_gui.msc_wait` builds (`device_wiring.msc_wait`).
- **RTC sync / `dump_sd` / load exceptions**: a `DeviceError` (a device that does not answer within 5 s, B11; raised by the 2020 `dump_sd` through `hid_transport.exchange`; or a file the 2020 cannot read, B102, or open, B109; or a profile on the card that the 2020 has not loaded, B112) ends Connect with a "Connect failed" error dialog (`connect_flow.connect_button_click`). A `ProfileLoadError` from `profile_store.load_tree` (`profile_info.txt` is a folder) shows "Cannot load profiles" and loads nothing (B65; `connect_flow.select_root_folder`); on a 2020 it also says that the path is a copy of the card (B173). An `OSError` of any step (an unplugged duckyPad, a gone drive or folder) ends Connect with a "Connect failed" dialog too (B170), with the traceback on the console; a `profile_info.txt` that does not decode (B171) or a `config.txt` that cannot be read (B172) is a `ProfileLoadError`. Other exceptions are bugs and are not caught; traceback on console. By then `ui_reset()` has disabled the edit buttons. The `finally` in `connect_flow.connect_button_click` (B6) first restores the previous `APP_STATE.session.device` fields, status text and encoder panel, so the record again matches `APP_STATE.session.root_path` / `APP_STATE.session.profiles`, which still describe the old tree.
- **Cancel or failure** (B6): `connect_flow.connect_button_click` captures `device_type`, `connection_type`, `info_dict` and the status text (`connect_state.capture_connection`) before the reset to `unknown`/`local_dir`; the reset also sets `info_dict` to None (`connect_flow._connect_and_load`), so a folder loaded after a failed scan does not keep the old device's info (B66), and the Pro and 2020 paths set it again after the firmware gate. Every exit of `_connect_and_load` that does not load a tree (permission or "not found" dialog cancelled, folder dialog cancelled, macOS instructions, select modal closed, firmware rejected, MSC timeout, "Empty HID response!", "Cannot load profiles", exception) restores them and shows or hides the encoder panel to match. `APP_STATE.session.root_path` is not touched by a failed Connect: `select_root_folder` sets it only after `load_tree` succeeds. A cancel before `ui_reset()` leaves the old profiles and Save exactly as before Connect; a failure after `ui_reset()` still leaves Save disabled until the next successful load.

## 3. Open a local folder (no device)

`connect_flow.select_root_folder(state, ports, root_path=None, is_dir_for_dp24=None)`, reached from the "not found" or macOS/Linux permission dialogs:

1. `askdirectory()`; cancel (empty string) returns.
2. "Which duckyPad model was this backup made from?" (Yes = Pro) -> layout used to read.
3. If `device_type` is unknown: "Which duckyPad are you planning to use this backup on?" -> sets `device_type` and shows/hides the encoder frame (`connect_flow._ask_target_model`, through `ports.grid.show_relf` / `hide_relf`).
4. `connection_type` stays `local_dir`. Save writes a backup and then syncs into this folder in place.

Common tail for all load paths (`connect_flow.select_root_folder`): `profile_store.load_tree(root, is_dir_for_dp24=...)`, which runs `profile_reader.build_profile(root)` (a `ProfileLoadError`, raised when `profile_info.txt` is a folder, shows a "Cannot load profiles" error dialog and returns False before the root path or the model changes, B65; other errors uncaught; a key whose script file cannot be read is left out of the model and its files are protected, B57), `profile_store.read_user_header(root/user_header.txt)` (through `profile_store._load_user_header`, B16: a missing file loads an empty header, and an unreadable one loads empty and is added to the load report as `SkipReason.UNREADABLE`, so the sync never deletes or overwrites it and the first Save names it; `select_root_folder` always replaces the header) and, for a 2020 tree, the layout conversion `key_layout.dp20_keylist_to_dp24`; only then set `APP_STATE.session.root_path` and the "Selected:" text (B6: a failed load keeps the previous target) and hand the load's `LoadReport` to `APP_STATE.session.skipped_on_load` (B4, see §6.4); then `ui_reset`, `update_profile_display`, `enable_buttons`, select profile 0 and show it (`connect_flow._show_first_profile`: a `TclError`, `LookupError`, `TypeError` or `ValueError` there is logged; any other error propagates, after the load, so inside Connect the B6 restore then also puts back the previous root path, profiles, user header and load report and resets the grid), and return True (False when the folder dialog was cancelled or the load failed; Connect uses it to decide whether to restore the previous target).

Loading details (profile discovery, `config.txt` parsing, silent drops): [data-model.md §3-4](data-model.md).

## 4. Edit (in memory only)

Every edit mutates `APP_STATE.session.profiles` immediately. Closing the window (`ui_input_lock.guard_close`: `WM_DELETE_WINDOW`, and `::tk::mac::Quit` on macOS) refuses with a beep while Connect, Save, Import or Export runs, and asks while its worker job runs. Otherwise it asks "Close without saving?" when the model differs from what was loaded or last saved (B40); if not, it closes at once. The comparison is `Session.has_unsaved_changes` over a `model_snapshot.ModelSnapshot` taken after a load and after a Save that ended; text still in the name box, the script box or an open header window is stored first. A failed or cancelled Save, and an Export, leave the changes unsaved; a Save that failed after its sync started makes any model count as unsaved, also one whose edit is taken back, until a Save ends well or a tree loads (B144); after an eject timeout they count as saved, because every file was written (not after an unconfirmed eject, B76, B174). A change of line breaks at the end of a script alone is not a change, because selecting a key makes one. There is no model-level undo. Text undo exists only in the two script editors (Tk `undo=True`, in `ui_script_editor._build_textbox` and `ui_header_editor._build_header_frame`; `edit_reset()` is never called when switching keys, so Ctrl+Z after switching may restore another key's text, UNCERTAIN).

The handler column names the `tk_gui` wrapper and the flow function it calls.

A handler that is only a flow function is called by `tk_gui.run_flow` (B75).

| Action | Handler | Notes |
|---|---|---|
| Select profile | `key_grid_flow.select_profile` | Resets expansion page to module 1, clears key selection |
| New profile | `profile_list_flow.add_profile` | `clean_input(name, 15)` (B105), which also drops dots and spaces at the end (B120; Duplicate and Rename too); silently refuses at 63 (B106; 31 on a 2020, B103) and a name that clashes ignoring case and trailing dots/spaces (B12) |
| Duplicate | `profile_list_flow.duplicate_selected` | `deepcopy`; silently refuses at 63 (B106; 31 on a 2020, B103) and a clashing name, the source's own name included (B12) |
| Rename | `profile_list_flow.rename_selected` | Rejects a name that clashes ignoring case and trailing dots/spaces (`profile_names.is_name_taken`; the profile may change the case of its own name) silently (B12) |
| Remove / move | `profile_list_flow.remove_selected`, `shift_up`, `shift_down` | Remove asks Yes/No with the profile's name, No is the default (B40) |
| Profile colours and flags | `profile_list_flow.pick_bg_color`, `pick_kd_color`, `set_kd_color_enabled`, `set_dim_unused`, `set_halfstep`; Rotate is `key_grid_flow.rotate` | Half-step shows a one-time warning |
| Select key | `key_button_click` over `key_grid_flow.click_key` (the slot's `<Button-1>` calls `key_button_click_event`) | Loads name/script, shows script panel if the key exists, runs `check_syntax()` |
| Create/rename key | `key_rename_click` over `key_config_flow.rename_key`, called by the name box's `<<Modified>>` handler `keyname_textbox_modified_event` (it also clears the modified flag) | Typing a name in an empty slot **creates** the key; 2 lines x 7 chars (`dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`), although the label (`ui_key_config.KEY_NAME_LIMIT_*`) says 5 letters (Pro portrait) or 4 (Pro landscape) on 2 lines, and 7 letters on 1 line on a 2020. On a 2020 the box holds line 1 only: a typed line 2 is ignored and the key keeps its own (B50) |
| Edit script | `script_textbox_modified` over `script_editor_flow.store_edit`, called by the box's `<<Modified>>` handler `script_textbox_event` | Writes `script` or `script_on_release` depending on the On Press / On Release radio; recolours On Release |
| On Press radio | `script_editor_flow.show_press_script` | Shows the press script; nothing without a selected key |
| On Release radio | `script_editor_flow.show_release_script` | One-time "For advanced users only!" warning; nothing without a selected key |
| Remove key | `key_config_flow.remove_key` | Slot = None, no confirmation |
| Key colour, abort, no-repeat | `key_config_flow.pick_key_color`, `set_custom_color`, `set_allow_abort`, `set_dont_repeat` | |
| Drag to swap | `button_drag_start` over `key_grid_flow.start_drag`, and `key_grid_flow.release_drag` | Swaps slots, renumbers `index` 1-based (`update_keylist_index` over `key_grid_flow.renumber_keys`) |
| Expansion pages | `key_grid_flow.next_page` / `previous_page`, which call `show_page` | Slots 36-67 (4 modules x 8 channels). A 2020 target swaps the expansion frame for a stand-in (B13), so they are shown only for a Pro or an unknown device |
| Edit Headers | `edit_header_button_click` (a wrapper over `ui_header_editor.open_header_editor` with `tk_gui.header_editor_deps`) | Modal. The header check (`ui_header_editor.HeaderEditor.check`, over `header_check.store_and_check`) writes the text into `user_header_line_list` on open, 500 ms after each edit, and on "Save & Close" / Escape; closing with the window's X keeps whatever the last check stored. "Fetch Latest" starts a forced stdlib download in the background and shows its result when it has ended, unless the window is closed by then (`ui_header_editor.stdlib_fetch_click`, `startup_checks.fetch_latest_stdlib`, B20) |

### 4.1 Script editor behaviour (gotchas)

The script box is a Tk `Text` bound to `<<Modified>>`: the GUI's `script_textbox_event`, bound in `ui_script_editor._build_textbox`, which also clears the box's modified flag so the next edit fires again. Its handler `script_textbox_modified` (`script_editor_flow.store_edit`) copies the **whole box** into `script` or `script_on_release`, chosen by the On Press / On Release radio **at the time the event is handled**. Tk raises `<<Modified>>` for programmatic `delete`/`insert` too, not only for typing. A programmatic `delete` + `insert("")` fires the event and `get(1.0, END)` returns `'\n'`.

Consequences:

| Behaviour | Where | Effect |
|---|---|---|
| Viewing a key rewrites its script | `key_button_click` loads `script.lstrip(" \t").rstrip('\r\n')` (`ui_text.script_text_for` through `key_grid_flow.click_key`); the event then stores `get(1.0, END).lstrip(" \t")` (`script_editor_flow.store_edit`) | Clicking a key normalises its stored script: leading spaces/tabs on line 1 are removed, all trailing newlines become exactly one `\n` (Tk always appends one). The file content (and MD5) can change on the next Save although the user typed nothing |
| Empty On Release script (B48) | `script_editor_flow.store_edit`; `script_text.is_blank_script` | Clicking On Release on a key with no release script stores `""`, and Save treats a blank (whitespace or newline only) script as empty, so it writes no `key<N>-release` files |
| Compile strips line 1 too | `compile_all_scripts` compiles `script.lstrip(" \t").split('\n')` (`compile_service.save_line_objs`); `check_syntax` compiles the raw `script.split('\n')` (`script_editor_flow.check_syntax`) | Same line numbering (only spaces/tabs are stripped), so error lines still match |

Other editor details not covered above:

- **The Scripts frame is hidden whenever the key selection is cleared (B67).** `key_grid_flow.refresh_profile` runs after every profile-list edit (Dim, Rename, a colour, Up/Down, ...): it clears the key selection and hides the frame, also when no profile is left. The On Press and On Release tabs do nothing without a selected key.
- **Right-click menu** (`ui_widgets.add_right_click_menu`, built from the `RIGHT_CLICK_MENU` table) on the script box (`ui_script_editor._build_textbox`) and the header editor (`ui_header_editor`): Cut, Copy, Paste, Delete, Undo, Redo, Select All. Bound to `<Button-3>`, `<Button-2>` and `<Control-Button-1>`. Cut/Copy/Delete are disabled without a selection; Paste is disabled when `clipboard_get()` fails (both probes catch only `TclError`; `ui_widgets.update_menu_states`). Neither editor has line numbers; tabs are set to 2 characters of the monospace font (`ui_theme.monospace_font`, read through `Theme.monospace_font`): Consolas / Menlo / Monospace / Courier, size 10.
- **Key grid widgets are `Label`s, not `Button`s** (`ui_key_grid.make_key_slot` over `ui_widgets.make_slot_label`), so they are mouse-only (no keyboard focus). The key grid's `slots` tuple (`ui_key_grid.KeyGrid.slots`) holds 20 switch labels, 6 encoder labels, 10 never-placed padding labels and 32 expansion labels, in slot order (`key_slots.SLOT_ORDER`).
- **Drag to swap works across slot classes** (`key_grid_flow.find_slot` over `TkKeyGridView.slot_boxes`): a switch can be swapped with an encoder action or with an expansion channel on the visible module page. `find_slot` takes only the slots `key_slots.visible_slots` shows for the target model (B13), so on a 2020 target a key cannot be dropped on column 4, an encoder or an expansion channel. A key already sitting in such a slot is asked about at Save (B69). Dragging an empty slot does nothing (`key_grid_flow.start_drag`).
- **Hidden expansion pages** are taken out of the frame with `place_forget` (`ui_key_grid.TkKeyGridView.hide_channels`, B82). Tk keeps their last area, so the drag hit test leaves them out (`key_grid_flow.find_slot`).
- **Expansion `-`/`+` buttons are created `state=NORMAL`** (`ui_key_grid.build_expansion`) and nothing disables them, so module paging works before anything is loaded.
- **Label rendering** (`update_key_button_appearances` over `key_grid_flow.redraw_keys`, drawn by `ui_key_grid.TkKeyGridView.draw`): text colour is black or white from luminance `0.299R + 0.587G + 0.114B > 145` (`ui_text.adapt_color`). Encoder labels show only line 1 of the name. Empty slots show the profile `bg_color` when "Dim Unused Keys" is off, else the system button colour.
- **"Rotate"** (`key_grid_flow.rotate`) only toggles `is_landscape` and re-places the 20 switch labels (`ui_key_grid.TkKeyGridView.place_keys` with `ui_layout.landscape_placements`): slot 3,7,11,15,19 become the top row, slot 0,4,8,12,16 the bottom row. It does not change slot numbers or files.
- **Colour defaults**: ticking "Custom Key-down Color" (`profile_list_flow.set_kd_color_enabled`) or "Custom Key Color" (`key_config_flow.set_custom_color`) assigns `APP_STATE.last_rgb`, the last colour picked anywhere (initially `(238,130,238)`, `app_state.INITIAL_LAST_RGB`), not the profile colour. The key colour picker opens on the key colour or, if None, the profile `bg_color` (`key_config_flow.pick_key_color`).
- **Abort / no-repeat flags** are stored as the Tk `IntVar` value (0/1 `int`; `key_config_flow.set_allow_abort` and `set_dont_repeat`), not `bool`; `compile_service.make_final_script` only tests truthiness.

## 5. Live syntax check (`script_editor_flow.check_syntax`; GUI wrapper `tk_gui.check_syntax`)

- Triggers: key click, every 500 ms tick of `repeat_func` once 0.75 s have passed since the last script edit, and `force=True` after closing the header editor.
- Checks only the script currently shown (press or release, per the radio).
- Skips if the text equals `APP_STATE.editor.last_listing`.
- Builds a fresh import dict each time (`compile_service.build_import_dict`, before it stores the new `last_listing`), compiles with `make_dsb_no_exception` (`syntax_check.check_listing`). If the user header or stdlib itself fails preprocessing, the dict keeps that import's own lines (B53): a script that does not import it compiles, and a script that does fails on an import (negative) line number, and the live check names that import (B32).
- Error: highlights the line yellow and shows the message in red. A negative (imported) line shows "Errors in USE_UH\nClick \"Edit Headers\" Button." for the user header or an unknown source, and "Errors in <import>\n<message>" for another import (`syntax_check.syntax_report` reads `compile_result.error_source_fn`, B32). A key DEFINE that clashes with an imported DEFINE is an error on the key's own line (B51).
- Differences from the save compile: the live check does **not** prepend `$_ALLOW_ABORT`/`$_DONT_REPEAT`. Both use a fresh import dict for every compile (Save deep-copies it per compile, B2).

## 6. Save (`save_flow.save_click` and its helpers; called by the GUI wrapper `tk_gui.save_click` with the ports `tk_gui.save_ports` builds per click)

`tk_gui.save_click` first waits for a running startup stdlib fetch (`startup_checks.finish_stdlib_fetch`; owner decision 2026-12-02). The input is locked, the window repaints and the status line shows "Fetching standard library...", then its old text again. The compile then uses the newest cached stdlib, which is the new one after a successful fetch. A fetch that has ended costs no wait. The 5 s timeout does not limit the whole download ([step8-concurrency-plan.md](archive/step8-concurrency-plan.md) §6).

The guardrail order in `save_flow.save_click` / `save_flow._sync_to_target`: linked profile folders (B108) and files (B110, same dialog) -> too many profiles for the model (B103) -> a profile name too long to load (B105) -> a profile name with a character outside printable ASCII (B180) -> a profile name that ends in a dot or a space (B120) -> dropped keys (B69) -> compile and write the new backup -> once-per-load notice -> `_ready_target` (B18, B175) -> plan the sync -> profile-delete question -> stale key files question -> device backup -> apply the sync -> eject/reboot or reboot/mirror refresh -> switch the pad to a profile when the caller passed `profile_name` (F13, `save_flow.show_profile`; the Tk app passes none, so its Save never switches; the new app's Save will send the selected profile; not for a local folder; status "Opening <name> on the duckyPad..."; a failure is only logged) -> "Done!" -> prune old backups (F10, §7).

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
    opt a profile folder of the target is a symlink or junction (B108), a file Save could change is a symlink (B110), or the check fails
        C->>U: showerror (linked_profiles_text), status "Save cancelled"
        Note over C: return, nothing written (no backup either)
    end
    opt more profiles than the target model loads (31 on a 2020, B103; else 63, B106)
        C->>U: showerror (too_many_profiles_text), status "Save cancelled"
        Note over C: return, nothing written (no backup either)
    end
    opt a profile name longer than 15 bytes (B105)
        C->>U: showerror (long_names_text), status "Save cancelled"
        Note over C: return, nothing written (no backup either)
    end
    opt a profile name with a character outside printable ASCII (B180)
        C->>U: showerror (non_ascii_names_text), status "Save cancelled"
        Note over C: return, nothing written (no backup either)
    end
    opt a profile name that ends in a dot or a space (B120)
        C->>U: showerror (untrimmed_names_text), status "Save cancelled"
        Note over C: return, nothing written (no backup either)
    end
    opt target not a Pro and a key sits in a slot a 2020 has no number for (B69)
        C->>U: askyesno "Keys a duckyPad 2020 does not have" (dropped_keys text)
        Note over C: No: return, nothing written (no backup either)
    end
    C->>VM: compile_service.compile_all_scripts (every key, press + release)
    alt compile error, size >= MAX_BIN_SIZE, or > 57343 bytes on a 2020 (B121)
        C->>U: "ERROR on Profile [..] Key [..]" or "Script size too large!" and status "Save FAILED!", then "Backup save failed" (abort)
    end
    C->>FS: profile_store.write_profile_tree: profile_info.txt, user_header.txt,<br/>profile_X/config.txt, keyN.txt/.dsb, keyN-release.txt/.dsb
    alt SaveError (write failed, or clashing profile names, B12)
        C->>U: "Save Failed: ..." and status "Save FAILED!", then "Backup save failed" (abort)
    end
    opt first Save after a load that skipped anything (B4)
        C->>U: showwarning "Some files were not loaded" (load_notice text)
    end
    opt APP_STATE.session.root_path no longer exists (B18)
        alt Pro over MSC
            C->>C: put_duckypad_in_msc_mode_and_get_drive_path, returned path becomes APP_STATE.session.root_path
            alt drive did not come back (None)
                C->>U: showerror DRIVE_TIMEOUT_TEXT, "Save cancelled" (backup kept, device untouched, stop)
            end
        else local folder or HID mirror
            C->>U: showerror TARGET_GONE_TEXT or MIRROR_GONE_TEXT, "Save cancelled" (backup kept, no MSC reboot, stop)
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
            C->>C: APP_STATE.session.skipped_on_load.keep(paths): not asked again until the next load
        end
    end
    C->>FS: back_up_device: device_backup.back_up_device_tree(device root -> TS_device_before_save) (guardrail, §6.6)
    alt copy fails
        C->>U: showerror "Could not back up the duckyPad/folder before saving", "Save cancelled" (device untouched, stop)
    end
    C->>MC: apply_sync(plan, APP_STATE.session.device, show_device_progress)
    alt hidmsg (2020)
        MC->>HO: sync_exec.apply_ops_hid: HID ops 17/14/15/16/19/18 (BUSY resent for up to 10 s, then a non-OK reply, a device still BUSY after 10 s or no reply within 5 s raises DeviceError, stops the sync, and Save skips the reboot and the mirror refresh, B9)
        C->>HO: duckypad_hid_sw_reset
        C->>C: file_sync.refresh_hid_mirror: hid_dump = backup + protected paths from the old hid_dump
    else usbmsc (Pro)
        MC->>DP: shutil copy / delete on the drive (a refused delete or a gone drive raises SyncDeleteError, B56)
        C->>HO: eject_drive (Windows: flush, lock, dismount, then 1 s, B76; macOS, Linux: flush, unmount, B174)
        alt the eject still runs after 30 s, or the drive cannot be flushed (B76, B174)
            C->>U: status "Saved, but not ejected", showwarning "Do not unplug yet" (no reset, no "Done!", stop)
        end
        C->>HO: duckypad_hid_sw_reset
    else local_dir
        MC->>DP: shutil copy / delete in the folder (a refused delete or a gone folder raises SyncDeleteError, B56)
    end
    C->>U: "Done!" in the status line
    C->>FS: prune_backups(profile_backups, [new backup, target]) on the worker (F10, §7; a failure is only logged)
    Note over C: Errors from the plan on: DeviceError (B9), MirrorUpdateError (B119) or SyncDeleteError (B56): "Save failed" status + showerror "Save failed", no eject, reset or mirror refresh.<br/>EjectTimeoutError: the warning above.<br/>Other DuckypadError or OSError: showinfo and the traceback on the console.<br/>Both texts come from save_errors.save_failed_text (B152).<br/>Any other error propagates (ValueError too, B74).
```

Per-key compile is `compile_service.compile_key`; `save_flow` keeps the dialogs, status line and operation order through `ui_ports.SavePorts`.

### 6.1 `compile_service.compile_all_scripts`

For each key: `compile_service.make_final_script` (prepends flag lines), build `ds_line`s, compile press with `make_dsb_with_exception` using the import dict (the user header and stdlib are preprocessed once per Save, when the first key compiles, and every compile gets its own deep copy, B2); if the release script is not blank (`script_text.is_blank_script`: whitespace/newlines only counts as empty), compile it with its own copy, else set `binary_array_on_release = None` (B5, B48); check sizes against `dsvm_common.MAX_BIN_SIZE` (`>=`, `compile_service._is_too_large`, B38), and against 57343 bytes when the target is a 2020 (`MAX_DSB_SIZE_DP20`, B121; Export is not such a target). Save compiles through `compile_service.compile_save_listing` (B21, B63), which calls `make_dsb_no_exception`, so an error the compiler raises comes back as a failed result with its line. A failed compile raises `CompileError` whose text names the script line (counted without the prepended flag lines), its text and the compiler message, for example `ERROR on Profile [P] Key [K1]:\n-------\nLine 2: a\nUnknown symbol "a"`; an imported line names its import (`USE_UH line N`), and a release script says `(release script)`. Errors the compiler raises after walking the whole program (`compile_service.WHOLE_PROGRAM_ERRORS`: too many globals, too many locals in a function, "Bin size too large!") show the message alone.

### 6.2 `save_flow.save_everything(state, ports, save_path, dp_obj)` (body in `profile_store.write_profile_tree`)

1. Status "Compiling...". `compile_service.compile_all_scripts(APP_STATE.session.profiles, APP_STATE.session.settings, ports.deps.pump, device_type=dp_obj.device_type)`; it runs `root.update()` after each compiled key, with the input locked; a `CompileError` shows its text in an error dialog, sets the status to "Save FAILED!" and aborts.
2. Status "Saving...". `profile_store.validate_data_objs`: rewrite every `profile.path` to `save_path/profile_<name>`, None scripts -> `""`, `key.index = slot + 1`.
3. `profile_info.txt`: `"{i+1} {name}"` per profile.
4. `user_header.txt`: written, or deleted if the header list is empty.
5. Per profile: `Path.mkdir` (names that clash ignoring case or trailing dots/spaces were already refused by `write_profile_tree` before step 2, with `Save Failed:` and `profile_names.clash_text` and nothing written, B12; so was a key without bytecode, B77), `config.txt` (`z`/`x`/`ab`/`dr` lines, `BG_COLOR`, optional `KEYDOWN_COLOR`, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1`, `LOWER_HS 1`), then per key: `keyN.txt` (always, even if empty), `keyN-release.txt` (only if the release script is not blank, B48), `keyN.dsb` (always), `keyN-release.dsb` (whenever `binary_array_on_release` is not None; the compile resets it to None for a blank release script, B5), and `SWCOLOR_N` lines. Key file number N comes from `key_layout.get_appropriate_key_index`; keys with no 2020 mapping are skipped when the target is not a Pro (Save asks about them first, before the backup, B69).
6. Status text updated with `root.update()` per file (with the input locked, so no click or edit changes the model during the write), through `SaveHooks.status`, which `save_flow.make_save_hooks` builds: status text, then `ports.status.update()`.
7. `OSError` or `ValueError` (`profile_store._WRITE_ERRORS`, B78) -> `SaveError` ("Save Failed: ..."); any other error propagates. `SaveError` is shown by `save_everything` in an error dialog, which also sets the status to "Save FAILED!" and returns False; the partial backup folder is left behind; `save_click` then shows "Backup save failed".

### 6.3 Sync

Diff rules, op order and HID/MSC execution: [device-protocol.md §7](device-protocol.md). Key behaviours (`sync_plan.plan_sync_ops` and the protected-path rules in `sync_plan`; the tree reads in `sync_scan.scan_trees`):

- Device made equal to the new backup tree for whitelisted names (`profile_`, `dpkm_`, `config.txt`, `key`, `profile_info.txt`, `user_header.txt`; anything containing `keymaps` excluded), except the protected paths of §6.4: anything the model dropped (a profile or key removed in the editor) is deleted, anything the load never read is kept. Only the top level and one level of subfolders are compared.
- Order: every write, then the removals (B10), then the renames of folders whose spelling changed: a profile renamed only in case is updated in place (B118). The `state_dpp.sps` of a changed profile folder is deleted before anything else in it changes (B104), also in a folder the load skipped and the model now has (B149). Among the writes, `profile_info.txt` follows the files of the new folders and of folders a stopped Save left (B114), so a Save that stops part way does not list a half-written new profile. Changed files are copied over in place. Not atomic. Details: [device-protocol.md §7.1](device-protocol.md).
- The status line shows "Saving: <path>" before each op.
- HID replies are checked (B9, `hid_transport.request`): a BUSY reply is retried, and a device that stays BUSY for 10 s, a non-OK reply or a silent device (5 s read timeout) raises `DeviceError`. The sync stops at that op and Save shows "Save failed" (no reset, no HID mirror refresh). A USB error from hidapi (cable pulled, path gone) is a `DeviceUnreachableError` in the sync. An MSC or local-folder delete the OS refuses (read-only, locked), or any delete after the drive or folder is gone, raises `SyncDeleteError` (`sync_exec._delete_planned`, B56); Save shows "Save failed" the same way, with no eject or reboot. A folder delete removes what it can before it raises. Later ops do not run and nothing is rolled back (B10).
- **Error texts** (B152, `save_errors.save_failed_text`): every error that reaches the last two handlers of `save_click` names the cause, then says that the edits are still in the window, that the new backup holds everything and that Connect replaces the edits, and then what to do. That is "press Save again", after a check of the cable or a restart of the duckyPad where that can help. Connect is named only where it may be needed, after the Export steps that keep the edits: an error reply that keeps coming back (B119 limits, SD card error), a duckyPad that Save does not find again (another one needs Connect), one with another firmware or profile list than at Connect (`DeviceChangedError`, B154), and no info reply at all. Connect's own errors say "press Connect". A gone target (`_ready_target`), a failed device backup (§6.6) and the eject timeout keep their own texts.
- "Eject" is a flush (`posix_volume.flush`, B174) and then `diskutil unmountDisk force` on macOS or `umount -l` on Linux, and a flush, lock and dismount plus a 1 s sleep on Windows (`win_volume.eject`, B76), before the reset command (`hid_op.eject_drive`, `hid_op._eject_argv`). On Windows a drive that is flushed but in use by another program stays mounted; that is logged and Save goes on. So is a flushed drive on macOS and Linux whose unmount fails (device-protocol.md §6). It runs on the worker.
- **Eject timeout** (macOS and Linux): when the unmount command does not end within 30 s (`hid_op.EJECT_TIMEOUT_S`), `eject_drive` raises `EjectTimeoutError` and leaves the command running. The profiles are copied, but the drive may still be writing. Save sets the status "Saved, but not ejected" and shows a warning titled "Do not unplug yet". The text says to wait a few minutes, eject the drive in the file manager if it is still listed, then unplug the duckyPad, plug it in again and press Connect. The duckyPad is not rebooted and "Done!" is not shown.
- **Eject not confirmed** (Windows, B76; macOS and Linux, B174): when Windows cannot flush the drive, or the eject does not end within 30 s, `eject_drive` raises `EjectUnconfirmedError`. Status, title and the missing reboot are the same as for the timeout, but the text gives the error and ends with "press Save again", and the edits still count as unsaved. On macOS and Linux the same happens when the flush fails or does not end within 30 s, the drive is gone, or the flush is refused and the unmount does not succeed either.

### 6.4 What the load skipped (B4)

`profile_store.load_tree` returns a `load_report.LoadReport` next to the profiles (`load_report.scan_load`, run on the tree just loaded, before the 2020 layout conversion). It lists, as POSIX paths relative to the tree root:

- profile folders the loader did not load: not in `profile_info.txt`, a number above 64, or (no `profile_info.txt`) a `profile_<name>` folder without a number;
- key files `key<N>[-release].txt/.dsb` whose key is not in the model (no `z<N>` line, the line came after the first bad `config.txt` line, or a 2020 key with no Pro slot);
- files that could not be read (`SkipReason.UNREADABLE`, "file could not be read"): a key file `profile_reader.get_script` could not read, whose key is then not in the model (B57; the key's other files are listed as key files above, and its `config.txt` lines as lost lines), and an unreadable `user_header.txt` (B16);
- any other name the sync would delete: whitelisted names at the root other than `profile_info.txt`, `user_header.txt` and loaded profile folders (a stray `config.txt`, `key9.txt`, `dpkm_*`, a `profile_*` file), and whitelisted files inside a loaded profile other than `config.txt` and loaded key files (`key99.txt`, `key0.txt`, `config.txt.bak`, `keyboard.txt`). Names outside the whitelist (`notes.txt`, `state_dpp.sps`, `keymaps/`) and sub-folders of a profile are never deleted by the sync and are not listed;
- lost lines: `config.txt` lines no rule used (unknown words, wrong case) and the first line that failed to parse plus every line after it (the parser stops there), and `profile_info.txt` lines that did not parse or are above 64. `DIM_UNUSED_KEYS`, `IS_LANDSCAPE`, `UPPER_HS`, `LOWER_HS` with a default value are not lost (Save leaves the default out).

The GUI keeps the report in `APP_STATE.session.skipped_on_load` (`load_notice.SkippedOnLoad`); it changes only when a tree loads, so a failed Connect keeps it with the old target (B6). On Save, after the backup is written and before the device is touched, the first Save after a load that skipped anything shows one warning ("Some files were not loaded", text from `load_notice.skipped_notice_text`, each list cut at 12 with "...and N more"; `save_flow.show_skipped_notice_once`); later Saves of the same load do not repeat it. Then the sync (`file_sync.plan_sync` and `apply_sync`, §6.3) runs with `protected=report.protected_paths` for every connection type (MSC drive, local folder, HID): `sync_scan.get_file_sync_ops` drops every delete and rmdir of a protected path or of anything inside a protected folder, and turns the rmdir of a folder that holds a protected path (a profile removed in the editor that still holds an unread file) into deletes of its other entries, so the folder stays with only the protected entries. Copies are never dropped: a model file whose name matches a protected path is still written. After a sync finishes, `APP_STATE.session.skipped_on_load.synced(backup)` releases every protected file the backup also holds (`LoadReport.released_by`): the device now holds the model's version, so if the user later removes that key or profile in the same session, the next Save deletes it like any model file (a protected folder stays protected). A failed sync releases nothing by itself. `SkippedOnLoad.sync_started` remembers the protected files the plan writes over (`stopped_save.ProtectedWrite`, old and new content), and the next Save of the same load asks `written_over` before its plan (B148) and does not protect those files. They leave the report when its sync starts, so a cancelled Save changes nothing. A file is one of them only when the target proves that the write began: the file holds the new content or the start of it and not the old content, or the 2020 mirror says that the card opened it. A file the stopped Save may not have reached, or that the user changed since, stays protected. On HID, `file_sync.refresh_hid_mirror` rebuilds `hid_dump` from the backup plus the protected paths, so the mirror still matches the card.

`config.txt` and `profile_info.txt` are model-owned and are rewritten from the model; lost lines are **not** appended back. They are listed in the notice instead, because appending them verbatim could duplicate or contradict lines the model writes (a `z<N>` for a key the user added, a `SWCOLOR_<N>` for a removed key, the bad line itself) and the firmware's handling of that is untested.

### 6.5 Confirm before deleting profiles (guardrail)

Save plans the sync before running it (`file_sync.plan_sync`, the same ops `duckypad_file_sync` would run). `save_flow.confirm_profile_deletes` passes the plan to `profile_delete_confirm.profile_changes`: a profile counts as removed when the plan deletes a top-level `profile_*` folder (prefix case-insensitive, as the sync whitelist), or deletes files inside one (a folder emptied around a protected file, §6.4), and the new backup has no entry of that exact name. A root file op (`rmf PROFILE_INFO.TXT` replaced by the model's `profile_info.txt`, a stray `profile_notes.txt`) is not a profile folder and asks nothing. Edits inside a kept profile and new profiles alone ask nothing. When something is removed, Save asks Yes/No ("Delete profiles?", warning icon, **No** is the default button so Enter does not delete) listing the removed names (cut at 12 with "...and N more"), naming the target ("duckyPad", or "folder" in local-folder mode). A rename is planned as delete + create; the names cannot be paired cheaply, so when the plan also adds profiles the text lists them and says that a renamed profile shows up this way.

- **Yes**: `file_sync.apply_sync(plan, ...)` runs the plan unchanged, then the usual eject/reset/mirror tail.
- **No**: status "Save cancelled"; no device write, no eject or reset, no HID mirror refresh, and `APP_STATE.session.skipped_on_load` releases nothing. The new backup is already written by then and is kept: the plan compares the device with that backup, so it must exist before the question, and it holds exactly the edits the user is keeping in the app. A Pro that Save had to switch into USB mass storage for this plan stays mounted, as after Connect. The §6.7 question is not asked.
- **Known, accepted behaviour** (owner decision): the once-per-load notice of §6.4 is shown before this question, so a No uses it up: the next Save of the same load does not show it again, although nothing reached the device. The protection itself does not depend on the notice: every later Save still keeps the skipped paths.

### 6.6 Back up the device before the sync (guardrail)

After the plan (and the §6.5 and §6.7 questions, if any) and before the first device write, `save_flow.back_up_device` copies the sync's device root (`plan.device_root`, i.e. `APP_STATE.session.root_path`) to `profile_backups/<backup name>_device_before_save/`, next to the new backup of the same Save (`device_backup.free_device_backup_path`; the name is `profile_store.make_backup_dir_name` plus the suffix). Each Save gets its own new backup folder: `save_flow.make_backup_dir_name` moves to the next second no folder has (B179). When the device copy's name is still taken, it goes to `<backup name>_2_device_before_save/` (then `_3`, ...) instead of failing. The status line shows "Backing up current profiles..." meanwhile. The source per mode:

- duckyPad Pro (USB mass storage): the mounted drive.
- duckyPad 2020 (HID): the `hid_dump` mirror, i.e. the card as dumped at Connect, or as `refresh_hid_mirror` left it after the last Save. It is not read from the card again, but it follows every HID op (B119). A file whose op failed has unknown content on the card, so the mirror has a placeholder there. The copy leaves such a file out (B148, `stopped_save.is_placeholder`); the old version is in the copy that the failed Save made.
- Local folder: the folder.

Only the top-level names the sync may touch are copied (`sync_plan.is_duckypad_file`: `profile_*`, `dpkm_*`, `config.txt`, `key*`, `profile_info.txt`, `user_header.txt`, nothing containing `keymaps`), each with everything inside it. So every file the sync can delete or overwrite is in the copy, including the paths a load skipped (B4, §6.4) and extra files inside profile folders (an rmdir removes them too). System entries at a drive root (`System Volume Information`, `$RECYCLE.BIN`, `.Trashes`, `.Spotlight-V100`, `.fseventsd`, other dotfiles) are never whitelisted and never copied. The device is only read.

If the copy fails (device root unreadable, disk full, or no free name after 100 tries; an existing copy is never merged into), Save shows "Could not back up the duckyPad before saving: <error>" ("folder" in local-folder mode, `device_backup.backup_failed_text`), sets "Save cancelled" and stops: no sync, no eject or reset, no HID mirror refresh, `APP_STATE.session.skipped_on_load` releases nothing. The new backup and any partial device copy stay. A No in §6.5 stops before this step, so a cancelled Save makes no device copy.

### 6.7 Old key files of a reassigned key or an abandoned profile (B4)

The sync keeps every key file the load skipped (§6.4), for example `profile_X/key3-release.txt` and `key3-release.dsb` left on the card by an old key 3 that has no `z3` line in `config.txt`. If the user then assigns key 3 in the app, Save writes `z3`, `key3.txt` and `key3.dsb`, but no release files when the new key has no on-release script. The kept `key3-release.*` files would then belong to the new key, and the firmware may run the old on-release macro when it is released. The same happens with a profile folder that a stopped Save left (B114): when the user makes a profile of that name with fewer keys, Save lists the folder and the firmware runs the abandoned keys too.

After the §6.5 question (if any) and before the device backup of §6.6, `save_flow.ask_stale_key_files` calls `stale_key_files.find_stale(protected, plan.device_root, plan.model_root)`. A file is stale when all of these hold:

- it is protected: listed directly (`profile_X/key<N>[-release].txt/.dsb`), or inside a protected profile folder (one not in `profile_info.txt`) that the new model tree also has, because the user made a profile of that name;
- it is a `key<N>`, `key<N>-release` `.txt` or `.dsb` file and is still on the device root of this Save (Pro drive, 2020 `hid_dump` mirror, local folder);
- the new model tree holds key N in the same profile folder (`key<N>.txt` or `key<N>.dsb`), or the whole folder is protected (then any key number counts, because the firmware runs every `key<N>.dsb` in it);
- the new model tree does not hold that file itself. A file the model writes is overwritten by the sync and then released (`LoadReport.released_by`, §6.4), so it is never asked about.

A stale file that is a symlink never gets this far: `save_scope.SaveScope` counts these files as ones Save could delete, so Save refuses them before it writes anything (B110).

Files the user already kept since the last load (`APP_STATE.session.skipped_on_load.kept`) are left out. When any remain, Save asks Yes/No ("Delete old key files?", warning icon, **No** is the default button) with one line per profile, key and kind, for example `Profile X, key 3: old on-release macro (key3-release.dsb, key3-release.txt)` ("old macro" for `key<N>.txt/.dsb`), cut at 12 with "...and N more", naming the target ("duckyPad", or "folder" in local-folder mode).

- **Yes**: `stale_key_files.release` removes those paths from the protected set (a protected folder is replaced by its other entries on the device, each still protected) and Save plans the sync again with the smaller set, so the new plan deletes the stale files and nothing else that was protected. The device backup of §6.6 then runs on the same device root before any device write, so the deleted files are in `<backup name>_device_before_save/`. Exception (B148): a file whose content the 2020 mirror lost when an earlier Save stopped is a placeholder and is in no new copy. The question names such files and points to the copy that the stopped Save made first. After a finished sync `APP_STATE.session.skipped_on_load.synced(backup, deleted)` drops them from the report, and on HID `refresh_hid_mirror` gets the smaller set, so the mirror does not get them back. A failed sync releases nothing: the next Save asks again.
- **No**: the files stay on the device. `APP_STATE.session.skipped_on_load.keep(paths)` records the answer, so later Saves of the same load do not ask about these paths again; a file that becomes stale later (another key reassigned) is still asked about. The next load (Connect or opening a folder) forgets the answers.

Both questions come before any device write: a No to §6.5 cancels the Save before this question, and this question never cancels the Save. The same flow runs for USB mass storage, HID and local-folder mode. Not covered: key files whose name is not lower-case `key<N>` (the load lists them as unrecognized and they stay protected), and files in sub-folders of a profile (the sync never deletes those).

## 7. Backups

- Every Save writes a full tree to `profile_backups/duckyPad[_Pro]_backup_<YYYY-MM-DDTHH-MM-SS>/` first (`save_flow.make_backup_dir_name`, which calls `profile_store.make_backup_dir_name`; `_Pro` only when `device_type` is `dp24`; a name already taken moves on to the next free second, so each Save writes a fresh folder); that tree is also what gets synced. Export also runs a full save into `temp_dir/`.
- A backup is the model tree only: the paths the load skipped (B4, §6.4) stay on the device but are **not** in the backup, and lost `config.txt` / `profile_info.txt` lines are in neither. The notice says so.
- Every Save that reaches the sync also writes `<backup name>_device_before_save/`, the device's tree before that Save (§6.6).
- Retention (F10): after a Save that ends in "Done!", `save_flow.prune_backups` calls `SaveDeps.prune_backups` (`backup_retention.prune_backups`, run as a worker job, B11) for the same three targets (Pro drive, 2020, local folder). A Save that is cancelled, fails, or ends in the eject warning prunes nothing. The policy (`backup_retention.plan_prune`):
  - Keep the newest N model backups (`duckyPad_backup_<time>` and `duckyPad_Pro_backup_<time>` counted together, newest by the time in the name). N is `DUCKYPAD_BACKUP_KEEP` (`app_config.AppConfig.backup_keep`, default 20); a value that is not a whole number of at least 1 is logged and N stays 20. The new app sets it in Settings, "Backups to keep" (`set_backup_keep`): the page stores the choice and gives it to the core at every start, in place of the variable's value.
  - Whatever N is, also keep the newest 5 of each pad type (`backup_retention.MIN_KEPT_PER_MODEL`): the 2020 dump uses the newest 5 `duckyPad_backup*` + 5 `duckyPad_Pro_backup*` folders as an MD5 cache (`scan_md5.get_md5_dict`; `_device_before_save` folders are left out of that cache). Also keep the newest N by folder modification time, so a clock set back or a time zone change never ranks the newest Saves as the oldest names, and the backups in use: the one this Save wrote and a backup (or a device copy, which keeps its model backup) that holds the Save's target, as when a backup is opened as the local folder to restore it (below). The target is matched by file identity, not by its spelling; if it cannot be checked, nothing is pruned.
  - A device copy (`<name>_device_before_save`, `<name>_<n>_device_before_save`) is deleted only with its model backup `<name>`, just before it; a copy whose model backup is gone stays.
  - Only real folders with exactly those names are touched. Other names, files, symlinks and junctions in `profile_backups/` stay. The delete is `sync_exec.delete_tree`, which removes a link inside a backup as a link and never deletes what it points to (B101).
  - A failed delete is logged on the console and skips the rest of that backup (its model backup stays while a device copy is left); the next Save tries again. Any `OSError` or `DuckypadError` of the prune is logged and never changes the Save's result; another error is a bug and propagates.
  So `profile_backups/` holds at most 2N model backups (N by name, N by folder time; the same N in normal use) plus up to 5 per pad type and the ones in use, each with its device copies, plus what the user put there.
- "Backups" button (`tk_gui.backup_button_click`): info box "All your backups are here! Copy back to SD card to restore", then opens the folder (`open` on macOS, `xdg-open` on Linux, `web_links.open_url_safe` (`webbrowser.open`) on Windows).
- Restore is manual: copy a backup to the SD card, or Connect -> no device -> choose the backup folder (local-dir flow; but note that Save then syncs **into that backup folder in place**).

## 8. Import and export

**Import** (`save_flow.import_profile`; the GUI's button command `tk_gui.import_profile_click` passes `save_ports()` wrapped by `offload.offload_save` and goes through `run_exclusive`; logic in `profile_transfer.import_profile_zip`):

1. With 63 profiles already (B106; 31 on a 2020, B103), Import shows `save_flow.import_full_text` and stops (B12). Otherwise an info box "Select a duckyPad_Profile.zip file", then the file dialog; `shared.unzip_to_own_directory(file, temp_dir)` (resets `temp_dir`; limits 256 entries, 1 MB/file, 10 MB total; path-traversal check, a `commonpath` containment test (B39), `shared.is_safe_path`). Errors -> `ProfileImportError` ("Import Failed: ..." for the errors in `profile_transfer._UNZIP_ERRORS`, any other error propagates, B97; "Profile not found" when no `profile*` folder exists).
2. `shared.get_profile_dir` takes the first directory (in `os.listdir` order) whose name starts with `profile`.
3. `profile_reader.import_profile_single` (assumes Pro layout, no 2020 conversion); name None -> "Invalid Profile" (practically unreachable, since step 2 already requires the `profile` prefix).
4. `APP_STATE.session.profiles.append`. B12: a profile whose name clashes with one in the list (ignoring case and trailing dots/spaces, `profile_names.is_name_taken`) is not appended, with `save_flow.IMPORT_CLASH_TEXT`. A name over 15 bytes is accepted, so that it can be renamed; Save refuses it until then (B105). Dots and spaces at the end of the name are dropped, and a name of nothing else is refused with `save_flow.IMPORT_NO_NAME_TEXT` (B120).

**Export** (`tk_gui.export_profile_click`; the window is `ui_dialogs.pick_profiles_to_export`, and the temp save, zip and question are `tk_gui.save_and_zip`, which `tk_gui.export_profiles` runs through `run_exclusive`; the picker is outside it, with its own grab):

1. Modal `Select-a-Profile` multi-select, then `askdirectory` (`tk_gui.ask_export_dir`). (Cancelling the folder dialog keeps the window open; the next Select exports the rows selected then.)
2. `export_flow.save_and_zip` (over the ports `tk_gui.save_and_zip` builds) waits for a running startup stdlib fetch, as Save does (§6). Then `save_flow.save_profile_to_temp_dir`: a name that ends in a dot or a space is refused with `untrimmed_names_text` (B120); then `rmtree(temp_dir)` and `save_everything(temp_dir, DuckyPadDevice with device_type forced to dp24)` for **all** profiles; a compile error in any profile blocks the export ("Profile Export Failed"); every `profile.path` now points into `temp_dir`.
3. `profile_transfer.zip_profiles`: `duckyPad_Profile_<name>.zip` per selected profile, then "Export Complete!" with an offer to open the folder.

## 9. Multiple devices

- Scan sorted by serial (`hid_common.scan_duckypads`); 2 or more opens `Select-a-duckyPad` (`ui_dialogs.pick_duckypad`, called by `tk_gui.ask_user_to_select_a_duckypad`) listing model, serial, firmware (`ui_text.dp_info_str`).
- Only one device is edited at a time; `APP_STATE.session.device` is overwritten on each Connect.
- Reset rescans and matches by serial (`hid_op.duckypad_hid_sw_reset`). The Pro's firmware puts only the low 16 bits of the serial in the MSC label (B45), so two Pros sharing them would be ambiguous. `DUCKYPAD_MS_MOUNTPOINT` overrides the label for every device.

## 10. Where errors are swallowed

| Location | Behaviour |
|---|---|
| `ds_stdlib.fetch_update`; `startup_checks.load_stdlib` | Network and file errors returned as `stdlib_fetch_result` and logged; `load_stdlib` then keeps the cached stdlib |
| `background.BackgroundCalls.start` | Any exception of a startup call is printed by `threading.excepthook`: the cached stdlib stays, or the app label shows "Unknown" |
| `check_update.get_pc_app_update_status`, `check_update._check_firmware` | Network and payload errors (`NetworkError`, `ValueError`, `LookupError`, `TypeError`, `AttributeError`) logged -> 2 ("Unknown") |
| `hid_common.get_all_dp_info`, `hid_common.scan_duckypads` | Non-OK (BUSY/ERROR/EOF) devices skipped; scan exception -> `None` |
| `hid_common.duckypad_sync_rtc` | RTC reply printed, not checked (HID file op replies are checked, B9) |
| `profile_reader._read_config` | Config parse stops at the first bad line. A missing file loads as an empty profile; one that cannot be read is a `ProfileLoadError` (B172) |
| `profile_reader.get_script` | Missing script -> `""`. An unreadable one raises and the key is left out of the model and protected from the sync, logged at WARNING (`profile_reader._read_script_or_none`, B57) |
| `profile_store.read_user_header`, `profile_store._load_user_header`; `connect_flow.select_root_folder` | A missing header loads empty, and an unreadable one loads empty, is logged and is protected through the load report (B16) |
| `connect_flow._show_first_profile` (`ports.grid_errors` = `tk_gui.CONNECT_GRID_ERRORS`: `TclError`, `LookupError`, `TypeError`, `ValueError`) | Selecting or showing the first profile after a load fails: the error goes to the console (`select_root_folder: ...`) and the load still counts. Other errors propagate |
| `compile_service.compile_all_scripts` (`_error_text`, `compile_save_listing`) | The Save dialog names the line and the compiler message (B21, B63); "Compile failed" only when the compiler gives no message |
| `profile_store._key_configs`, `profile_store._write_profile` | 2020-unmappable keys skipped (Save asks about them first, B69) |
| `save_flow._ready_target` | B175: a Pro's drive is always looked up again by label (`msc_drive`, no reboot while it is mounted) and Save uses the path it finds, so another drive at the old Windows letter is never the target. B18: a gone Pro drive is remounted and Save uses the returned path; a remount timeout or a gone local folder / HID mirror cancels Save with an error dialog (`DRIVE_TIMEOUT_TEXT` / `TARGET_GONE_TEXT` / `MIRROR_GONE_TEXT`) before any device write. The first two say to press Save again, the last how to keep the edits over the Connect a 2020 needs (B142) |
| `save_flow.save_click` | Sync/eject/reset `DuckypadError` (with `HidRequestError`, a HID path with a character above 255, B74) / `OSError` (with a HID path over 55 characters) other than `DeviceError`, `MirrorUpdateError`, `SyncDeleteError` and `EjectTimeoutError` shown in a `showinfo` with `save_errors.save_failed_text(e)`, traceback on the console (`DeviceError`, B9, `MirrorUpdateError`, B119, and `SyncDeleteError`, B56, set the status to "Save failed" and show a "Save failed" error dialog with `save_errors.save_failed_text(e)`); any other error propagates |
| `hid_op.eject_drive` | macOS, Linux: a missing tool or a non-zero exit of the unmount is logged at WARNING when the drive was flushed before (B174). Windows: so is a drive that was flushed but not dismounted (B76). Save goes on with the reboot and "Done!". An eject that still runs after 30 s is not swallowed: `EjectTimeoutError`, status "Saved, but not ejected", warning "Do not unplug yet", no reboot (§6.3) |
| `shared.delete_path` | Ignores errors. The sync's copies and deletes on the device do not use it (B56); `profile_store` uses it for old key files, and `file_sync.refresh_hid_mirror` for the old and the failed `hid_dump` mirror |
| `dp20_dumpsd._read_misses` | Fetches `profile_info.txt`, then `user_header.txt` through `dp20_dumpsd._dump_optional_file`, which skips the header when the card has none (B15) |

## 11. Push from the command line (F13, `dpconfig.entrypoints.cli.push.push`)

`python -m dpconfig.entrypoints.cli push <folder>` (from `src/`, with `uv run`) is Connect, then Save, with the profile folder as the model and no window. Options and agent rules: [hid-dev-loop.md](hid-dev-loop.md) §3.2.

1. Load the folder (`profile_store.load_tree` through `ConnectDeps.load_tree`). A missing folder, a `ProfileLoadError`, no profile in it, an unknown `--model`, a `--profile` the folder lacks, `--to-folder` without `--model` or not a folder, and a folder load that left out a key, a profile folder or a line (anything in its `LoadReport` but a `SkipReason.UNRECOGNIZED` path) without `--allow-skipped` stop the push before any device step (exit code 2).
2. Connect exactly as §2, with headless ports (`cli.headless`): the scan keeps only the duckyPads that `--model` and `--serial` allow; several left is an error, never a pick; none, or a failed scan, answers Cancel to the "not found" question, so a push never falls back to a folder; the firmware gate refuses a firmware outside the window (its "see how to update" question answers Cancel), also with `--yes`. A Pro is put in USB storage mode and its drive is loaded, a 2020's SD card is dumped. With `--to-folder <dir>` the target is that folder instead, loaded as §3 with the model from `--model` and no question.
3. Load the folder again in the target's layout (`--folder-model` overrides it) and check its `LoadReport` again, as in step 1 (a 2020 target loads it in another layout). Log every path and lost line the app does not read as "not pushed". The folder's profiles replace the model's; its user header too, also an empty one, unless its `user_header.txt` is missing or unreadable (then the target's stays). The target's load report stays, so the paths that load skipped stay protected (B4, §6.4). With `--allow-skipped`, the folder's skipped key files (each with its key's other three files) and profile folders are added to that report, so Save keeps the target's copies.
4. Load the cached stdlib (no fetch), then `save_flow.save_click` as §6, with `profile_name=--profile`. Every question that guards data (§6.5 profile deletes, §6.7 stale key files, dropped keys of B69) is refused without `--yes`: No, or for the stale key files question a `ChoiceUnansweredError`, since its No goes on writing (D17); either way Save is cancelled before any device write. With `--yes` each is answered Yes. The skipped-items notice and every message go to the console.
5. Exit code 0 only after "Done!" (then the backups are pruned as §7); 1 for a push that stopped (a refused question, an error dialog, no target loaded, the eject warning), listing the refused questions.

## 12. Firmware update (F17, the new app's button and `flash`)

The checks, writes and recovery are in [firmware-update.md](firmware-update.md) §3; this section is what the flash does to the loaded session in the new app (`core_process.operations.Operations.flash_firmware`).

1. The flush runs first, as for every operation, so the unsaved check below sees every edit.
2. The target is the connected duckyPad (model and serial) while one is connected, else the one the scan finds. A connected pad that is gone is refused by name, also with another pad plugged in; nothing is written.
3. Before the first write to the connected Pro, with unsaved changes: "Unsaved changes" (`firmware.UNSAVED_TEXT`). No writes nothing and changes nothing.
4. Once the copy to the connected Pro's card started, whether the flash then ends well or not, the grid resets as after a failed Connect (`CoreGrid.ui_reset`, `State.editable` False). The profiles stay loaded; every edit, Import and Export is refused, and Save shows `operations.NOT_SAVABLE_TEXT` and writes nothing, until the next Connect or folder load. The firmware label reads "Firmware: Unknown". Reason: Save finds a Pro's drive by its label and checks no firmware, so without this a Save after a flash to a firmware outside the window would write bytecode compiled for the old one.
5. A flash that wrote nothing (a refusal, a No, a 2020's manual steps, a failure before the copy) or one with no pad connected leaves the profiles, the connection, the label and Save as they were (the label goes after a write to an unconnected pad).
