# Architecture

All paths are under `src/` unless noted. Line counts are from `wc -l` on branch `refactor/step-7-8-widgets-dialogs` after step 7.8 (rebased onto commit `ba4e644`), for `ui_dashboard.py` on branch `refactor/step-7.9a-dashboard` after step 7.9a, and for `duckypad_config.py`, `ui_ports.py`, `ui_profiles.py` and `profile_list_flow.py` on branch `refactor/step-7-9b-ui-split` after step 7.9b; the rows these steps did not touch keep their earlier counts. The rows of the modules the bug sweep changed (`compile_service`, `profile_store`, `profile_codec`, `domain_errors`, `sync_exec`, `load_report`, `connect_flow`, `save_flow`, `fw_window`, `check_update`, `ds_stdlib`, `duck_objs`) give counts and lines from branch `fix/bug-sweep-tk-free-and-compiler`. The `duckypad_config.py` lines cited in sections 1, 3 and 4.1 are from step 7.9b. Line citations *inside* the rows for modules the refactor did not touch (`shared.py`, `duck_objs.py`, `hid_common.py`, `scan_md5.py`, `check_update.py`, `ds_stdlib.py`, `dsvm_*`) are still against commit `e8d5d58` and may be a few lines off; citations for `duckypad_config.py` and the new modules are current. `wc -l` counts newlines, so files without a trailing newline (`hid_common.py`, `duck_objs.py`, all `dsvm_*` except `dsvm_common.py`/`dsvm_myast.py`, `_build_windows.py`, `_zip_source.py`, `../resources/_pull_dsvm.py`, `../resources/dumpsd_standalone.py`) have one more line than shown.

## 1. Module map

| File | Lines | Responsibility | Imports (direct) |
|---|---|---|---|
| `duckypad_config.py` | 1354 | **Entry point and UI module** (still builds the UI at import time). Changelog docstring (ends 266; its leftover `<<<<<<< HEAD` merge marker was removed in step 2, B25), `THIS_VERSION_NUMBER = '4.0.3'` (268; was `'4.0.2'` before B25), `APP_STATE = AppState(...)` (275-282; step 7.5a: the one mutable model, `device` / `settings` / `profiles` / `root_path` / `skipped_on_load`, replacing the globals `THIS_DUCKYPAD`, `this_global_setting`, `profile_list`, `dp_root_folder_path`, `skipped_on_load`; handlers change it in place; since step 7.5b it also holds the UI state, and the module has no `global` statement left), debug lines through `console_log.console` where step 7.5a touched them (B46), firmware window, env overrides and dark-mode colours (since step 7.3 in `fw_window`, `app_config` and `ui_theme`; `duckypad_config` keeps `UI_SCALE`, `USB_MSC_*`, `color_*_both_light_and_dark_mode`, `text_color_both_light_and_dark_mode` and `default_button_color` as one-line aliases of `APP_CONFIG` / `THEME`), key-slot and resource-button placement (since step 7.4 from `ui_layout` tables via `place_at`, `make_slot_label`, `make_key_slot`, `check_slot_count`; since step 7.8 `place_at` and `make_slot_label` live in `ui_widgets`), startup stdlib ensure/fetch/load (308-311), Connect wiring (since step 7.6 the flow itself is `connect_flow`; the GUI keeps `CONNECT_GRID_ERRORS` 387, the port adapters `TkDialogs` 390 and `TkGridView` 423, `connect_ports` 445, which builds a `ui_ports.ConnectPorts` from the current globals on every click, and the button command `connect_button_click` 473; since step 7.7 the status port is `TkStatusLine` (the `StringVar` plus `root.update`; since step 7.9a a frozen record in `ui_dashboard` that `status_line` 418 builds per call); since step 7.8 the MSC wait `put_duckypad_in_msc_mode_and_get_drive_path` 366 is a wrapper over `ui_dialogs.msc_drive_path` with the `ui_dialogs.MscWait` that `msc_wait` 352 builds per call, and the device picker `ask_user_to_select_a_duckypad` 374 a wrapper over `ui_dialogs.pick_duckypad`; firmware gate wrapper `dpp_is_fw_compatible` 513 over `fw_gate` with `fw_gate_ports` 501, progress callback `show_device_progress` 379), Save wiring (since step 7.7 the flow itself is `save_flow`; the GUI keeps `save_ports` 478, built per click like `connect_ports`, and the button command `save_click` 679), profile-list wiring (step 7.9b: the edits are `profile_list_flow`; the GUI keeps `clear_key_grid` 518, `profile_list_ports` 524, built per click like `connect_ports`, and the same-named one-line wrappers `profile_shift_up` ... `kd_color_checkbox_click` that the widgets call), `Tk()` 695, widgets and handlers (695-1340), the "Edit Headers" wrappers (step 7.8: `update_header_button_color` 774 over `ui_header_editor.color_header_button`, `header_editor_deps` 778, built per click, and `edit_header_button_click` 789 over `ui_header_editor.open_header_editor`, called by the button's lambda in `DASHBOARD_CALLBACKS` 795), the Dashboard (step 7.9a: `DASHBOARD` 801 from `ui_dashboard.build_dashboard`; `dp_root_folder_display`, `save_button`, `backup_button` and `edit_header_button` are rebound from it), the Profiles frame (step 7.9b: `PROFILES_CALLBACKS` 809 and `PROFILES` 823 from `ui_profiles.build_profiles`; `profiles_lf`, `profile_var`, `profile_lstbox`, the buttons, swatches and Checkbuttons are rebound from it; `TRANSFER_CALLBACKS` 1268 and `TRANSFER` 1269 from `ui_profiles.build_transfer_buttons` give `profile_import_button` and `profile_export_button`), live `check_syntax` 1199, app update check `show_app_update` 1227 (step 7.9a: `ui_dashboard.build_footer` calls it; `FOOTER` 1233 also gives `resources_lf` and `dp_fw_update_label`), resource buttons (`RESOURCE_LINKS` 1259, `ui_dashboard.build_resource_buttons` 1266), import/export (the button command `import_profile_click` 1237 over `save_flow.import_profile`; `export_profile_click` 1254 over `ui_dialogs.pick_profiles_to_export` with `ask_export_dir` 1241 and `export_profiles` 1245, which calls `save_flow.save_profile_to_temp_dir`), 500 ms timer (1341-1351), `root.mainloop()` (1354). Compile, serialize, key-slot mapping and zip import/export moved out in S2. | Explicit names from `shared`, `hid_common`, `domain_errors`, `tkinter`; modules `duck_objs`, `check_update`, `file_sync`, `compile_service`, `connect_flow` (step 7.6), `fw_gate` and `save_flow` (step 7.7), `syntax_check` (B32), `ui_dialogs` and `ui_header_editor` (step 7.8), `ui_dashboard` (step 7.9a), `ui_profiles` and `profile_list_flow` (step 7.9b), `load_notice`, `profile_transfer`, `ui_layout`, `ui_text`, `hid_op`, `dp20_dumpsd`, `ds_stdlib`, `darkdetect`; names from `app_config`, `ui_layout`, `ui_widgets` (step 7.8), `ui_ports` (`ConnectDeps`, `ConnectPorts`, step 7.6; `DeviceInfo`, `FwGatePorts`, `SaveDeps`, `SavePorts`, step 7.7; `ProfileListPorts`, step 7.9b), `ui_theme`, `script_text` (+ `subprocess`, stdlib; `traceback`, `shutil`, `pathlib` and the save-only service imports left in step 7.7); `AppState` from `app_state`, `console` from `console_log` (step 7.5a), `DragState` from `app_state` and `replace` from `dataclasses` (step 7.5b), `partial` from `functools` (step 7.8; `Frame`, `Menu` and `Toplevel` are no longer imported; nor are `dsvm_make_bytecode` and `make_list_of_ds_line_obj_from_str_listing`, which the live check and the header editor now use from `syntax_check` and `ui_header_editor`; since step 7.9b `copy`, `Listbox`, `StringVar`, `is_name_taken`, `clean_input` and `MAX_PROFILE_NAME_LEN` are not imported either: the profile-list edits use them from `profile_list_flow` and `ui_profiles`) (1-89) |
| `shared.py` | 264 | Grab-bag: sets `SSL_CERT_FILE=certifi.where()` (3-4), prints a "NOTE TO MYSELF" line on import (12), profile/expansion limits (14-17), `ensure_dir` and app-data paths (19-28), `open_url_safe` and URL openers (30-67), `make_final_script` (72-79), key-slot constants (84-114), filename/tag constants (116-120), HID opcode constants (122-133) and `HID_READ_FILE_PATH_SIZE_MAX` (the report buffer sizes now live only in `hid_common`), `dp_file_op` (139-182), `ui_print` (184-188), `delete_path` (190-198; no longer used by the sync since B56), zip/unzip helpers with size limits (200-258; `is_safe_path` is a real path-containment test since B39), `get_profile_dir` (260-267). | `sys`, `certifi`, `webbrowser`, `platformdirs.user_data_dir`, `pathlib`, `zipfile`, `platform`, `subprocess` (no app modules) |
| `duck_objs.py` | 277 | Data model: `dp_key`, `get_script` (57; '' for a missing file, raises for one it cannot read, B57 fixed), `dp_profile` (`read_config` 87 reads `config.txt` and hands the lines to `profile_codec.parse_config`, step 4, and returns the `ParsedConfig`; the lines it did not load are kept in `unparsed_config_lines`, B4; `load_from_path` 118 builds each key with `index = slot + 1`, B26 fixed, and leaves out a key whose script file cannot be read, recording the file in `unreadable_key_files` and its `config.txt` lines as lost lines, B57 fixed), `read_profile_order_file` (194) and `read_profile_order_skips` (199; ignored `profile_info.txt` lines, B4), `build_profile*` (legacy folder numbers by `_legacy_profile_number` 222, B34 fixed; `build_profile` 251 raises `ProfileLoadError` when `profile_info.txt` is a folder, B65 fixed), `import_profile_single`, `dp_global_settings` (own default lists per instance, B35 fixed). | `logging`, `os`, `profile_codec`, `domain_errors`, names from `shared`, `text_io` |
| `profile_codec.py` | 329 | (step 4) `config.txt` / `profile_info.txt` grammar without file I/O: frozen `ProfileSettings`, `KeyConfig`, `ParsedConfig` (`key_lines`: each slot's lines as read, B57); reader `parse_config` (219; stops at the first bad line, B4) and `parse_profile_order` / `profile_order_skips`; writer `format_key_lines`, `format_profile_lines`, `format_color_line`, `format_profile_info` (B50 tagged). | `shared` (`MAX_KEY_COUNT`, `MAX_PROFILE_COUNT`) |
| `key_layout.py` | 54 | (S2) 2020 <-> Pro slot tables `DP24_TO_DP20_LOOKUP_1IDX` / `DP20_TO_DP24_LOOKUP_0IDX` (read-only `MappingProxyType`), `get_appropriate_key_index` (29; B6, B13), `dp20_keylist_to_dp24` (39; renumbers moved keys, B26 fixed). | `duck_objs.dp_key`, `hid_common.DP_MODEL_DUCKYPAD_PRO`, `shared.MAX_KEY_COUNT` |
| `compile_service.py` | 179 | (S2) Save-path compile: `build_import_dict` (64; also used by the live check), `save_listing` (73; the lines Save compiles, flag lines prepended), `compile_save_listing` (78; each compile deep-copies the import dict, B2 fixed; calls `make_dsb_no_exception`, so it never raises and a raised compiler error keeps its line, B63 fixed), `compile_key` (121; B5 and B48 fixed; takes an optional prebuilt import dict, step 6), `compile_all_scripts` (164; builds the import dict once per Save, when the first key compiles, step 6; B38 at 160). Raises `CompileError` / `ScriptTooLargeError`; a failed compile's text names the script line (without the flag lines), its text and the compiler message, or an import line (`USE_UH line N`), with no line for `WHOLE_PROGRAM_ERRORS` (`_error_location` 88, `_error_text` 101; B21 fixed). | `dsvm_make_bytecode`, `dsvm_preprocessor`, `dsvm_common`, `duck_objs`, `domain_errors`, `shared` |
| `profile_store.py` | 319 | (S2) Profile tree load and save: `clean_input`, `make_backup_dir_name`, `read_user_header` (123; `[]` for a missing file, None for an unreadable one), `_load_user_header` (135; an unreadable header loads empty and is reported `UNREADABLE`, B16 fixed), `load_tree` (148; returns frozen `LoadedTree` with the `load_report.LoadReport` of what it skipped, B4, then does the 2020 key-order conversion), `validate_data_objs` (171), `write_profile_tree` (296; `config.txt` / `profile_info.txt` lines from `profile_codec`; text files through `text_io`, B54) with frozen `SaveTarget` (save path, device type) and `SaveHooks` (status callback, post-`mkdir` pause). Raises `SaveError`. Refuses profile names that clash ignoring case before any write (`profile_names`, B12 fixed for Save). Carries B22, B50. | `duck_objs`, `profile_codec`, `profile_names`, `key_layout`, `domain_errors`, `hid_common.DP_MODEL_DUCKYPAD_PRO`, `shared` |
| `profile_transfer.py` | 54 | (S2) `import_profile_zip` (27; raises `ProfileImportError`) and `zip_profiles` (44). | `duck_objs`, `domain_errors`, `shared` (zip helpers, `get_profile_dir`) |
| `domain_errors.py` | 73 | (S2) `DuckypadError` > `CompileError` > `ScriptTooLargeError`, `SaveError`, `ProfileImportError`, `ProfileLoadError` (bug sweep, B65), `DeviceBackupError`, `SyncDeleteError` (bug sweep, B56), `DeviceError` > `DeviceTimeoutError`, `DeviceBusyError`, `DeviceReplyError` (step 5, B9/B11), `NetworkError` (step 6, raised by `http_fetch`); `str(error)` is the dialog text. | stdlib only |
| `http_fetch.py` | 73 | (step 6) `HttpGet` protocol (33): `fetch(url, timeout_s) -> str` (the body as text) or `NetworkError`. Defaults `urllib_get` (41; update checks, https URLs only, body decoded as `json.loads(bytes)` decodes it: encoding detected, BOM dropped; transport `OSError`/`HTTPException` -> `NetworkError`) and `requests_get` (63; stdlib download, `raise_for_status`, `RequestException` -> `NetworkError`, returns `response.text`). Both look `urllib.request.urlopen` / `requests.get` up per call, so tests patch the library functions. | `urllib.request`, `http.client`, `requests`, `domain_errors` |
| `hid_common.py` | 138 | HID enumeration (VID `0x0483`, PIDs `0xd11c`/`0xd11d`, `usage == 58` filter on Windows only) (14-27), info query (command byte 0; `_query_info` 47 reads through `hid_transport.exchange` with a timeout and closes the handle, step 5) and `make_dp_info_dict` (37-75), `hid_txrx` (82; read with a timeout), RTC sync `duckypad_sync_rtc` (command `0x1A`) (96), `DP_MODEL_OG_DUCKYPAD=20` / `DP_MODEL_DUCKYPAD_PRO=24`, `dp_type` state class (120). Sole owner of `PC_TO_DUCKYPAD_HID_BUF_SIZE` / `DUCKYPAD_TO_PC_HID_BUF_SIZE`. | `hid` (hidapi), `hid_transport`, `sys`, `datetime` |
| `hid_op.py` | 180 | Software reset / reboot to MSC (`duckypad_hid_sw_reset` 33; handle closed in `finally`), find (51-79) and eject (81-112; macOS/Linux `subprocess.run` with an argument list, no shell, B19; on Windows only `time.sleep(1)`) the MSC drive, HID file operations (115-180; `do_hid_fileop` 152 runs one sync op through `hid_transport.request`, B9). Since S3 it has no sync loop and imports no sync module. | `hid`, `psutil`, `hid_transport`, `subprocess`, `shutil`, names from `shared` and `hid_common`, `win32api` on Windows only (`pywin32` is in `requirements.txt` with a `sys_platform == "win32"` marker, B23) |
| `hid_transport.py` | 134 | (step 5, B9/B11) One frame builder for every HID request (`make_frame` 85, `text_payload` 97), `exchange` (102; write + read with `READ_TIMEOUT_MS` = 5000, `DeviceTimeoutError` on no reply) and `request` (115; `exchange` + BUSY resend every 50 ms for up to 10 s, `DeviceReplyError` on any status but OK). `Pacing` (frozen) holds the timeouts, sleep and clock, so tests run without waiting; `HidHandle` is the protocol of an open `hid.device`. | `domain_errors`, `time` |
| `sync_plan.py` | 372 | (S3) Pure sync planner (reads both trees, changes neither): `compare_dir` (129) -> frozen `DirDiff` (names sorted), `make_file_op` (213), `get_file_sync_ops` (265; two trees -> `dp_file_op` list; since step 5 writes before removals via `_diff_ops` 193 and `_ordered_ops` 248, a changed file copied over without a delete, B10, and one level deep inside folders, B36; since the data-loss pass, B4, an optional `protected` set of relative paths that no delete or rmdir may touch, with `op_rel_path`, `is_protected`, `holds_protected` and `_keep_protected` 335), `get_remove_sps_ops` (355; device-side folder since step 5, B14), the `is_duckypad_file` filter (71). Uses `os.scandir` and a stat-based `_is_dir` so empty roots and permission errors behave as `os.listdir` / `os.path.isdir` did. | `hashlib`, `pathlib`, names from `shared` |
| `sync_exec.py` | 117 | (S3) Sync executors: `apply_ops_msc` (95; filesystem ops for MSC and local folder; since the bug sweep `rmf`/`rmdir` go through `_delete_planned` 63, which raises `SyncDeleteError` when the OS refuses a delete or the op's root is gone, B56 fixed; `shared.delete_path` is no longer used) and `apply_ops_hid` (102; one HID handle closed in `finally`, `Saving: <path>` progress per op, `hid_op.do_hid_fileop`; a `DeviceError` stops the sync, B9). Was `my_compare.execute_sync_ops_msc` and the loop of `hid_op.duckypad_file_sync_hid`. | `hid`, `hid_op`, `domain_errors`, `progress_report`, `shared.dp_file_op` |
| `file_sync.py` | 133 | (S1/S3) `plan_sync` (plan only, returns a frozen `SyncPlan` of `device_root`, `model_root`, `ops`; writes nothing) and `apply_sync` (run a plan: HID executor for `hidmsg`, returning without opening the device when the plan is empty, else `apply_ops_msc`), split in the data-loss pass so Save can ask before deleting profiles. `duckypad_file_sync` (dispatch a Save by connection type) is `plan_sync` then `apply_sync`; `duckypad_file_sync_hid` is plan, then HID executor (returns 0 without opening the device when there is nothing to do). They take an optional progress callback and (B4) the `protected` paths. `refresh_hid_mirror` (115; B4) rebuilds the 2020 `hid_dump` mirror after a HID save: the backup plus the protected paths the card kept. | `sync_plan`, `sync_exec`, `progress_report`, `hid_common.dp_type`, `shared.delete_path` |
| `text_io.py` | 64 | (B54) Profile text I/O: `read_text` (46; UTF-8, fallback `legacy_encoding` 26, universal newlines), `open_text_reader` (51), `open_text_writer` (56) and `write_text` (61) (UTF-8, LF on every OS). | stdlib only |
| `script_text.py` | 12 | (B48) `is_blank_script`: a script of only whitespace/newlines is empty; used by `compile_service`, `profile_store` and the editor handler. | stdlib only |
| `progress_report.py` | 19 | (S3) `ProgressCallback = Callable[[str], None]` and `report_progress` (no-op without a callback). | stdlib only |
| `connect_state.py` | 74 | (data-loss pass, B6) Previous Connect target: frozen `ConnectionState` (`device_type`, `connection_type`, `info_dict`, status text), `capture_connection`, `apply_connection` (writes back onto the GUI's `dp_type`), `rotary_panel_visible` (only a 2020 hides the encoder panel). | `hid_common.DP_MODEL_OG_DUCKYPAD` |
| `load_report.py` | 195 | (data-loss pass, B4) What a load left out: `scan_load` (174) compares the tree with the freshly built profiles and returns a frozen `LoadReport` (`skipped`: `SkippedPath(path, SkipReason)` for unlisted profile folders, key files of keys not in the model, files that could not be read (`SkipReason.UNREADABLE`: a key file in `dp_profile.unreadable_key_files`, B57, and `user_header.txt`, added by `profile_store` through `with_skipped`, B16), and other names the sync would delete; `lost_lines`: `LostLine` for `config.txt` / `profile_info.txt` lines not loaded; `protected_paths`, `is_empty`, `released_by`). Paths are POSIX, relative to the tree root. | `duck_objs`, `key_layout`, `shared`, `sync_plan.is_duckypad_file` |
| `load_notice.py` | 104 | (data-loss pass, B4) Notice text for a `LoadReport` (`skipped_notice_text`, lists cut at `MAX_LISTED` with "...and N more"; `NOTICE_TITLE`) and `SkippedOnLoad`, the GUI's holder of the last report that hands out the notice once per load and, after each finished sync, releases the protected files the model wrote over or the sync deleted (`synced(model_root, deleted)`, via `LoadReport.released_by`); `keep`/`kept` record the old key files the user chose to keep (`stale_key_files`) until the next load. | `load_report` |
| `stale_key_files.py` | 144 | (data-loss pass, B4) `find_stale(protected, device_root, model_root)` -> frozen `StaleKeyFile`s: protected `key<N>[-release].txt/.dsb` files (directly, or inside a protected profile folder the model now also has) in a profile where the new model tree holds key N but not that file, so the kept file would belong to the new key; `release(protected, paths, device_root)` (the protected set without them; a protected folder is replaced by its other device entries); `stale_question_text` (Yes/No text, one line per profile/key/kind, cut at `MAX_LISTED`), `STALE_TITLE`. | none (stdlib) |
| `profile_names.py` | 59 | (B12) Profile name clashes, Tk-free: `name_key` (`lower` after dropping trailing dots and spaces: the SD card and the default Windows/macOS file systems ignore case, and Windows/FAT drop trailing dots; not `casefold`, which would join `ß` and `ss`), `is_name_taken(name, names, skip_index=None)` (Rename passes its own index; New, Duplicate and Import get it with step 7.9b), `find_name_clashes` (groups of two or more, first-appearance order), `clash_text` (dialog text, one line per group). | none |
| `profile_delete_confirm.py` | 125 | (data-loss pass, guardrail) `profile_changes(ops, model_root)` -> frozen `ProfileChanges` (`removed`: `profile_*` folders the plan deletes or empties that the new tree lacks; `added`: top-level `profile_*` mkdirs; names without the prefix, sorted; `needs_confirm`), `confirm_delete_text` (Yes/No text; lists cut at `MAX_LISTED`; a rename note when the plan also adds profiles), `target_name` ('folder' for local-folder mode, else 'duckyPad'), `CONFIRM_TITLE`. | `sync_plan.op_rel_path`, `hid_common.dp_type`, `shared.dp_file_op` |
| `device_backup.py` | 121 | (data-loss pass, guardrail) `back_up_device_tree(device_root, destination, target)` copies the top-level names `sync_plan.is_duckypad_file` accepts (each with everything inside) to a new folder and returns a frozen `DeviceBackup` (`source`, `destination`, `entries`); any failure raises `DeviceBackupError` with `backup_failed_text`. `device_backup_path` (new backup + `_device_before_save`), `free_device_backup_path` (that path, or `_<n>_device_before_save` when a Save in the same second took it), `is_device_backup_name` (used by `scan_md5` to keep these folders out of the MD5 cache), `BACKUP_STATUS`. | `sync_plan.is_duckypad_file`, `domain_errors` |
| `connect_prompts.py` | 37 | (step 2, B17) Dialog text for Connect when `scan_duckypads()` returns `None`: `scan_failed_text(platform)` (macOS permissions, Linux sudo, otherwise Windows-style hints) and `scan_failed_asks_yes_no(platform)` (macOS only). | stdlib only |
| `dp20_dumpsd.py` | 200 | duckyPad 2020 SD walk over HID (`HID_COMMAND_DUMP_SD` = 32; `_walk_sd` 157, `_Walk` 115), single-file read (33 open / 11 read, `hid_dump_file` 90), MD5 cache via `scan_md5` (`dump_sd` 188; takes an optional progress callback since S3). Step 5: reads with a timeout (B11), handle closed in `finally`, `user_header.txt` fetched by name and skipped when missing (`_dump_optional_file` 98, B15), a file record before any `NEW_DIR` raises `OSError` (B49). | `hid`, `hid_transport`, `scan_md5`, `progress_report`, names from `hid_common` and `shared` |
| `scan_md5.py` | 33 | `{md5: path}` index of the 5 newest (by reverse-sorted name) `duckyPad_backup*` and 5 newest `duckyPad_Pro_backup*` folders (18-30); `device_backup.is_device_backup_name` keeps `_device_before_save` folders out. | `os`, `hashlib`, `device_backup.is_device_backup_name` |
| `check_update.py` | 198 | App and firmware version checks against the GitHub API. Every check returns an `UpdateStatus` `IntEnum` (54; `NO_UPDATE` 0, `UPDATE_AVAILABLE` 1, `UNKNOWN` 2, compared with ints by the GUI), takes an injectable `fetch: HttpGet` (default `http_fetch.urllib_get`) and waits `UPDATE_CHECK_TIMEOUT_S` = 2 s (45; the 2020 check had no timeout until step 2, B20). Versions are compared with `version_key` (93; types `VersionKey`, `PreReleaseId`; bug sweep, B44 fixed): a pre-release tag sorts below its release, a plain `x.y.z` keeps `(versiontuple(v), 1, ())`; a firmware listing is sorted with it, and a version that is not a string reports `UNKNOWN`. `versiontuple` (62) still rejects pre-release tags. Network and payload errors (`_CHECK_ERRORS`: `NetworkError`, `ValueError`, `LookupError`, `TypeError`, `AttributeError`) report `UNKNOWN` and are logged (step 6, no `print`). `get_pc_app_update_status` 121, `get_firmware_update_status` 192 (dispatch on `dp_model`), the Pro and 2020 checks share `_check_firmware` 161. | `json`, `logging`, `re`, `http_fetch`, `domain_errors`, `hid_common` (`DP_MODEL_*`) |
| `ds_stdlib.py` | 256 | Built-in fallback stdlib source (52-93; its `ABS` no longer reads the undefined `_UNSIGNED_MATH`, B33 fixed), `ensure_dpds_stdlib` 116, `get_latest_stdlib_lines` 146 (fallback on `OSError`/`ValueError`), `fetch_update` 235 (12 h interval; keyword-only `timeout_s` (default `STDLIB_FETCH_TIMEOUT_S` = 30), `fetch: HttpGet` (default `http_fetch.requests_get`) and `clock` (default `time.time`), step 6). Startup passes `STARTUP_FETCH_TIMEOUT_S` = 5 (B20, step 6); the "Fetch Latest" button keeps 30 s. Results `stdlib_fetch_result` unchanged; logging instead of `print`. | `requests`, `http_fetch`, `domain_errors`, `text_io`, `enum`, `shared.open_url_safe` |
| `dsvm_common.py` | 1023 | Compiler constants: keywords, HID key table, opcode table, memory map (`MAX_BIN_SIZE` 575), reserved vars, `ds_line` (647), `compile_result` (450), helpers, C header generator (`generate_c_code` 981). | stdlib only (`enum`, `dataclasses`, `struct`, `keyword`, `uuid`) |
| `dsvm_preprocessor.py` | 855 | Line-level validation and expansion (DEFINE, blocks, LOOP, REPEAT, combos, imports). | `dsvm_common *` |
| `dsvm_ds2py.py` | 166 | duckyScript lines -> Python-syntax lines. | `dsvm_common *`, `dsvm_preprocessor` |
| `dsvm_myast.py` | 182 | Post-order walk of Python `ast` (`postorder_walk` 59), emits pseudo-nodes (`add_alloc`, `add_nop`, `add_jmp`, `add_push0`, `add_default_return`, 34-52) for codegen. | `dsvm_common *` |
| `dsvm_optimizer.py` | 215 | AST dead-function removal and constant folding (`optimize_ast` 75); instruction peephole (`optimize_pass` 5). | `ast`, `math`, `operator`, `dsvm_common *` (`import math` added in step 2, B7) |
| `dsvm_make_bytecode.py` | 718 | Compiler driver and backend: codegen, label/address resolution, binary emit (`make_dsb_with_exception` 579, `make_dsb_no_exception` 648). CLI at 674-705. | `dsvm_common *`, `dsvm_preprocessor`, `dsvm_ds2py`, `dsvm_myast`, `dsvm_optimizer` |
| `_build_windows.py` / `_build_mac_pyinstaller.py` / `_zip_source.py` | 62 / 96 / 30 | Release packaging (see [build-and-release.md](build-and-release.md)). | `PyInstaller` (build scripts only) |
| `app_config.py` | 49 | (step 7.3) Frozen `AppConfig.from_env(Mapping)`: `ui_scale` (`DUCKYPAD_UI_SCALE`, `float`), `msc_mountpoint` (`DUCKYPAD_MS_MOUNTPOINT`), `msc_timeout_s` (`DUCKYPAD_MS_TIMEOUT`, `int`); a bad value raises the same `ValueError` as before. `scale_px(size, scale)` truncates with `int()` like `scaled_size`. | none (stdlib) |
| `ui_theme.py` | 54 | (step 7.3) Frozen `Theme.detect(is_dark=, platform=)`: `link` (blue / skyblue1), `ok` (green / palegreen), `text` (black / white), `default_button_color` (grey on Linux, else `SystemButtonFace`), `monospace_font` (Consolas / Menlo / Monospace / Courier, size 10). Never imports `darkdetect`; the GUI passes one `isDark()` result. | none |
| `fw_window.py` | 97 | (step 7.3) `FW_WINDOWS` (`3.0.0`..`3.10.0` for both models), `FwStatus` (IntEnum 0-3, the old `FW_*` ints), pure `check(model, version)` (an unknown model is `UNKNOWN` before the version is parsed; versions compared with `version_key`, so a pre-release sorts below its release, B44 fixed), `model_name`, `fw_update_url`. | `check_update.version_key`, `hid_common` |
| `ui_layout.py` | 265 | (step 7.4) Frozen `Placement` / `Caption` / `RotaryRow` / `ResourceButton` records built per UI scale from the old inline expressions: `portrait_placements` (20 grid keys), `landscape_placements` (`(slot, placement)` in the old call order), `rotary_rows` (6 RE slots and captions), `expansion_captions` (CH1-CH8), `expansion_placements` (8 channels of the shown module), `resource_buttons` (5, keyed to their link). `SLOT_ORDER` (grid 0-19, rotary 20-25, spare 26-35, expansion 36-67) is the order of `key_button_list`; it raises `RuntimeError` if it disagrees with `shared.MAX_KEY_COUNT`. Unscaled sizes kept (B42). `visible_slots(model)` (step 7.11, pure part; B13): the slots the grid shows per model (2020: the 15 slots `key_layout.DP24_TO_DP20_LOOKUP_1IDX` keeps; any other model: grid, rotary and expansion; spare pads never); not read by the GUI until 7.9e. | `app_config.scale_px`, `shared`, `hid_common` (`DP_MODEL_OG_DUCKYPAD`), `key_layout` |
| `ui_text.py` | 116 | (step 7.3) `clean_key_name_2lines` (a length check replaced the bare excepts), `key_button_text`, `adapt_color` (luma threshold 145), `dp_info_str` (device-picker row), `script_text_for`, `UpdateLabel` with `app_update_label` / `fw_update_label` (the `black` / `orange` literals stay, B41). | `duck_objs`, `fw_window`, `profile_store.clean_input`, `shared` |
| `app_state.py` | 92 | (step 7.5a) `AppState`: a plain `__slots__` class, keyword-only, model fields required: `device` (`hid_common.dp_type`), `settings` (`duck_objs.dp_global_settings`), `profiles` (list of `dp_profile`), `root_path` (str), `skipped_on_load` (`load_notice.SkippedOnLoad`). (Step 7.5b) UI fields set by the constructor to the old globals' start values: `selected_key` (None), `last_rgb` (`INITIAL_LAST_RGB` = `(238, 130, 238)`), `drag` (frozen `DragState(source, destination)`), `expansion_page` (0), `notices` (frozen `Notices(halfstep_shown, onrelease_shown)`), `editor` (frozen `EditorState(last_edit, last_listing)`); handlers replace the frozen records (`dataclasses.replace`). The GUI's one mutable session object; not frozen because the handlers change it in place, as they changed the old globals. | `duck_objs`, `hid_common`, `load_notice`, `profile_codec` (`Rgb`) |
| `console_log.py` | 37 | (step 7.5a, B46 GUI part) `console`: logger `duckypad.console`, INFO, `propagate = False`, with one handler that writes the bare message and a newline to the current `sys.stdout` (looked up per record; nothing when it is `None`), as `print` did. It does not configure the root logger, so the INFO records of `check_update`, `ds_stdlib`, `duck_objs`, `hid_op`, `profile_store` stay hidden as before. | `logging`, `sys` |
| `ui_ports.py` | 271 | (step 7.6, extended in 7.7 and 7.9b) The ports a Tk-free GUI flow talks through: Protocols `Dialogs` (`askyesno`, `askokcancel`, `showinfo`, `showerror` with tkinter's `title`/`message` keywords, `askdirectory`), `StatusLine` (`set`, `get`, since 7.7 `update`, i.e. `root.update`; the GUI's `TkStatusLine`), `GridView` (`ui_reset`, `update_profile_display`, `enable_buttons`, `show_relf`, `hide_relf`, `select_first_profile`); `DeviceInfo` (one scan entry); frozen `ConnectDeps` (`platform`, `scan`, `pick`, `fw_compatible`, `sync_rtc`, `sleep`, `msc_drive`, `dump_sd`, `progress`, `hid_dump_path`, `backup_path`, `open_mac_linux_instruction`) and `ConnectPorts` (`dialogs`, `status`, `grid`, `deps`, `grid_errors`); since step 7.7 `SaveDialogs` (`Dialogs` plus `showwarning`, `askopenfilename`, `askyesno_warning`: warning icon, No is the default button), frozen `SaveDeps` (`backup_path`, `hid_dump_path`, `temp_dir_path`, `msc_drive`, `eject`, `sw_reset`, `plan_sync`, `apply_sync`, `refresh_hid_mirror`, `progress`, `sleep`, `now`) and `SavePorts` (`dialogs`, `status`, `grid`, `deps`), `OkCancelDialogs`, `UpdateLabelView` (`config`, `bind`, `unbind`; a Tk `Label` fits) and frozen `FwGatePorts` (`dialogs`, `label`, `open_url`, `app_update_click`, `fw_status`, `default_button_color`); since step 7.9b `ProfileListView` (`selection`, `reselect(index, row_count)`, `dim_unused`, `halfstep`, `kd_checked`), `ProfileDialogs` (`askstring(title, prompt, initial=None)`, `pick_color(initial, title)`, `showinfo`) and frozen `ProfileListPorts` (`view`, `dialogs`, `refresh`, `clear_keys`). | `file_sync` (`SyncPlan`), `hid_common` (`dp_type`), `profile_codec` (`Rgb`), `progress_report` |
| `connect_flow.py` | 260 | (step 7.6) Connect without Tk, moved from `duckypad_config.py` with its dialogs, status text, console lines and call order unchanged: `select_root_folder` (70; asks for a folder and the model when needed, `profile_store.load_tree`, B4, B6; since the bug sweep a `ProfileLoadError` shows a "Cannot load profiles" error dialog and loads nothing, B65 fixed, and the loaded header always replaces the old one, B16 fixed; `_show_first_profile` 61 logs only `ports.grid_errors`), `connect_button_click` (154; B6 restore in `finally`, which since the step 7.6 review also puts the previous model back through `_restore_model` 128 when a tree loaded before an error, B9 `DeviceError` dialog), `_restore_connection` 145, `_scan_failed_fallback` 175 (B17, `deps.platform`), `_not_found_fallback` 189, `_pick_duckypad` 195, `_load_pro` 204, `_load_dp20` 216, `_connect_and_load` 228 (clears `info_dict` with the `local_dir` reset, B66 fixed). Every function takes `(state: AppState, ports: ConnectPorts)`. | `connect_prompts`, `connect_state`, `profile_store`, `app_state`, `console_log`, `domain_errors`, `duck_objs`, `hid_common`, `load_notice`, `ui_ports` |
| `save_flow.py` | 299 | (step 7.7) Save, import and the export's temp save without Tk, moved from `duckypad_config.py` with dialogs, status text and call order unchanged: `DRIVE_TIMEOUT_TEXT` / `TARGET_GONE_TEXT` (71, 74; B18 dialogs), `make_save_hooks` (80; status text, `update`, 50 ms pause after each profile folder), `save_everything` (93), `make_backup_dir_name` (113), frozen `SaveSteps` (119) and `DEFAULT_STEPS` (126; the injectable `save_everything` / backup-name pair), `show_skipped_notice_once` (129, B4), `confirm_profile_deletes` (136), `ask_stale_key_files` (148, B4), `back_up_device` (163), `_reboot_device` (182), `_ready_target` (196; B18 fixed: remount a gone Pro drive and use the returned path, else cancel with a dialog), `_sync_to_target` (219; B4 order: `_ready_target`, plan, confirm, stale question, re-plan, device backup, apply, `synced`, reboot or mirror, "Done!"), `save_click` (244; a `DeviceError` (B9) or, since the bug sweep, a `SyncDeleteError` (B56) shows "Save failed" with no reboot, then `except (DuckypadError, OSError, ValueError)` with `console.exception` and the `save_click` info dialog), `import_profile` (275), `save_profile_to_temp_dir` (290). Every function takes `(state: AppState, ports: SavePorts)`. | `compile_service`, `device_backup`, `load_notice`, `profile_delete_confirm`, `profile_store`, `profile_transfer`, `stale_key_files`, `app_state`, `console_log`, `domain_errors`, `file_sync` (`SyncPlan`), `hid_common`, `ui_ports` |
| `fw_gate.py` | 78 | (step 7.7) Connect's firmware gate and the firmware update label without Tk, moved from `duckypad_config.py` with texts and branches unchanged: `fw_update_click` (23; opens the model's update page), `show_update_label` (30; only a clickable label gets the hand cursor and the binding; unbinding keeps an earlier hand cursor), `print_fw_update_label` (41), `is_dp_fw_valid` (55; too-old / too-new dialogs), `dpp_is_fw_compatible` (75). Each takes `ports: FwGatePorts` (`show_update_label` takes the label). | `fw_window`, `ui_text`, `ui_ports` |
| `syntax_check.py` | 54 | (B32/B51 fix) The script editor's live check without Tk: `check_listing` (compiles the editor's lines like `check_syntax` always did; `tests/compiler/compiler_harness.check_syntax_compile` calls it too), `syntax_report` (frozen `SyntaxReport`: `is_ok`, label `text`, `highlight_line`). A negative (imported) error line names its import from `compile_result.error_source_fn`: `USE_UH` (or unknown) keeps the 'Click "Edit Headers" Button.' text, another import shows "Errors in <import>" and the compiler's message. | `compile_service`, `dsvm_make_bytecode`, `dsvm_common`, `shared` |
| `ui_widgets.py` | 136 | (step 7.8, Tk) Widget helpers moved from `duckypad_config.py`: the right-click menu of the script and header text boxes built from the `RIGHT_CLICK_MENU` table of frozen `MenuEntry` records (Cut, Copy, Paste, Delete, separator, Undo, Redo, separator, Select All; bound to `RIGHT_CLICK_SEQUENCES` `<Button-3>`, `<Button-2>`, `<Control-Button-1>`), `update_menu_states` (90; Cut/Copy/Delete need a selection, Paste a clipboard; the two blind excepts are `except TclError`), `add_right_click_menu` (101), `place_at` (121) and `make_slot_label` (131) from step 7.4. The app-update and firmware labels already share the Tk-free `fw_gate.show_update_label`, so no `render_status_label` was added. | `ui_layout.Placement`, `tkinter` |
| `ui_dashboard.py` | 169 | (step 7.9a, Tk) The Dashboard frame and the Resources and Updates frames, moved from `duckypad_config.py` with the same widgets, options, places and order: frozen `DashboardCallbacks` (47; `connect`, `save`, `backups`, `edit_header`), `Dashboard` (57; `status` `StringVar`, `save_button`, `backup_button`, `edit_header_button`) and `Footer` (67; `resources_frame`, `fw_update_label`); the port adapters `TkStatusLine` (75; `ui_ports.StatusLine` over the status `StringVar` and a `pump`, `root.update`) and `TkUpdateLabel` (95; `ui_ports.UpdateLabelView` over a `Label`); `build_dashboard` (118; the `StringVar` before the frame, one `root.update()` after the frame is placed), `build_footer` (145; calls the injected `show_app_update` with the app-update label before the firmware label exists) and `build_resource_buttons` (166; from `ui_layout.resource_buttons`). | `app_config.scale_px`, `shared.edit_header_button_name`, `ui_layout`, `ui_theme.Theme`, `ui_widgets.place_at`, `tkinter` |
| `ui_profiles.py` | 302 | (step 7.9b, Tk) The Profiles frame, moved from `duckypad_config.py` with the same widgets, options, places and order: frozen `ProfilesCallbacks` (12 fields: `select`, `shift_up`, `remove`, `shift_down`, `add`, `duplicate`, `rename`, `bg_color`, `kd_color`, `dim_unused`, `halfstep`, `kd_checkbox`), `TransferCallbacks` (`import_profiles`, `export_profiles`), `Toggle` (`var`, `box`), `ProfileButtons`, `ProfileOptions`, `Profiles` (`frame`, `names`, `listbox`, `buttons`, `options`, `scale`; holds every variable so none is collected) and `TransferButtons`; the port adapters `TkProfileListView` (`ui_ports.ProfileListView` over the built frame) and `TkProfileDialogs` (`ui_ports.ProfileDialogs` over the injected `askstring`, `askcolor`, `showinfo`; `parent=` always, `initialvalue` only when given); `build_profiles` (the names `StringVar` before the frame, one `root.update()` after it is placed, the New/Duplicate width measured from it, each `IntVar` made right before its Checkbutton) and `build_transfer_buttons` (Import and Export, built late at the old call site). | `app_config.scale_px`, `profile_codec.Rgb`, `tkinter` |
| `profile_list_flow.py` | 207 | (step 7.9b) The Profiles frame's edits without Tk, moved 1:1 from `duckypad_config.py`: `shift_up`, `shift_down`, `add_profile`, `remove_selected`, `duplicate_selected`, `rename_selected` (B12 check), `pick_bg_color` (sets `last_rgb`), `pick_kd_color`, `set_dim_unused`, `set_halfstep` (the one-time notice, `Notices` replaced), `set_kd_color_enabled`, each `(state, ports)` over `ui_ports.ProfileListPorts`. Changes `state.profiles` in place. `# B12` open rest: New and Duplicate do not check clashes, Duplicate ignores `MAX_PROFILE_COUNT` (step 7.12). | `app_state`, `duck_objs`, `profile_names`, `profile_store`, `shared`, `ui_ports` |
| `requirements.txt` | 8 entries | Unpinned deps: `platformdirs`, `hidapi`, `psutil`, `pyinstaller`, `requests`, `darkdetect`, `certifi`, `pywin32; sys_platform == "win32"` (B23). | |
| `requirements-dev.txt` | 2 entries | Test deps: `-r requirements.txt` plus `pytest`. | |
| `../resources/_pull_dsvm.py` | 40 | Downloads the `*.py` files from `msetsma/DuckStack` (our fork of `duckyPad/DuckStack`) `ds_compiler/` (branch `master`) into the CWD. | `requests` |
| `../resources/dumpsd_standalone.py` | 145 | Old standalone 2020 SD dumper (no MD5 cache). Not imported. | |
| `../resources/_scrap.py` | 1913 | Dead scratch code. Not imported. | |

Untracked files `src/pgmlst0_preprocessed.txt`, `src/pgmlst1_unoptimized.py`, `src/pgmlst2_optimized.py` are compiler debug output written to the CWD when `should_print=True` (`dsvm_make_bytecode.py:615-620`); they are not source. The app never passes `should_print=True`; only the CLI does (`dsvm_make_bytecode.py:692`).

## 2. Dependency graph

```mermaid
graph TD
    UI["duckypad_config.py"] --> shared
    UI --> duck_objs
    UI --> hid_op
    UI --> file_sync
    UI --> dp20_dumpsd
    UI --> check_update
    UI --> ds_stdlib
    UI --> hid_common
    UI --> compile_service
    UI --> profile_store
    UI --> profile_transfer
    UI --> domain_errors
    UI --> load_notice
    UI --> profile_delete_confirm
    UI --> device_backup
    UI --> stale_key_files
    UI --> app_config
    UI --> ui_theme
    UI --> fw_window
    UI --> ui_text
    UI --> ui_layout
    UI --> app_state
    UI --> console_log
    UI --> connect_flow
    UI --> ui_ports
    UI --> save_flow
    UI --> fw_gate
    UI --> syntax_check
    UI --> profile_names
    syntax_check --> compile_service
    syntax_check --> dsvm_make_bytecode
    UI --> ui_widgets
    UI --> ui_dialogs
    UI --> ui_header_editor
    UI --> ui_dashboard
    UI --> ui_profiles
    UI --> profile_list_flow
    UI --> script_text
    connect_state --> hid_common
    connect_flow --> connect_prompts
    connect_flow --> connect_state
    connect_flow --> profile_store
    connect_flow --> ui_ports
    connect_flow --> app_state
    connect_flow --> console_log
    connect_flow --> domain_errors
    connect_flow --> hid_common
    ui_ports --> progress_report
    save_flow --> profile_store
    save_flow --> ui_ports
    fw_gate --> fw_window
    fw_gate --> ui_ports
    ui_widgets --> ui_layout
    ui_dialogs --> app_config
    ui_dialogs --> console_log
    ui_dialogs --> ui_ports
    ui_header_editor --> ui_widgets
    ui_header_editor --> ds_stdlib
    ui_header_editor --> dsvm_make_bytecode
    ui_header_editor --> ui_theme
    ui_dashboard --> ui_widgets
    ui_dashboard --> ui_layout
    ui_dashboard --> ui_theme
    ui_dashboard --> app_config
    ui_profiles --> app_config
    ui_profiles --> profile_codec
    profile_list_flow --> app_state
    profile_list_flow --> duck_objs
    profile_list_flow --> profile_names
    profile_list_flow --> profile_store
    profile_list_flow --> shared
    profile_list_flow --> ui_ports
    ui_ports --> profile_codec
    hid_common --> hid_transport
    hid_op --> hid_transport
    dp20_dumpsd --> hid_transport
    hid_transport --> domain_errors
    app_state --> duck_objs
    app_state --> hid_common
    app_state --> load_notice
    app_state --> profile_codec
    ui_layout --> app_config
    ui_layout --> key_layout
    ui_text --> fw_window
    fw_window --> check_update
    check_update --> http_fetch
    ds_stdlib --> http_fetch
    http_fetch --> domain_errors
    device_backup --> sync_plan
    scan_md5 --> device_backup
    profile_delete_confirm --> sync_plan
    load_notice --> load_report
    load_report --> duck_objs
    load_report --> key_layout
    load_report --> sync_plan
    profile_store --> load_report
    compile_service --> dsvm_make_bytecode
    compile_service --> dsvm_preprocessor
    compile_service --> dsvm_common
    compile_service --> duck_objs
    compile_service --> domain_errors
    compile_service --> shared
    compile_service --> script_text
    profile_store --> script_text
    profile_store --> duck_objs
    profile_store --> key_layout
    profile_store --> domain_errors
    profile_store --> hid_common
    profile_store --> shared
    profile_store --> text_io
    profile_transfer --> duck_objs
    profile_transfer --> domain_errors
    profile_transfer --> shared
    key_layout --> duck_objs
    key_layout --> hid_common
    key_layout --> shared
    duck_objs --> profile_codec
    profile_codec --> shared
    profile_store --> profile_codec
    duck_objs --> shared
    duck_objs --> text_io
    file_sync --> sync_exec
    file_sync --> sync_plan
    file_sync --> hid_common
    file_sync --> progress_report
    sync_exec --> hid_op
    sync_exec --> progress_report
    sync_exec --> shared
    sync_plan --> shared
    hid_op --> shared
    hid_op --> hid_common
    dp20_dumpsd --> progress_report
    dp20_dumpsd --> shared
    dp20_dumpsd --> hid_common
    dp20_dumpsd --> scan_md5
    check_update --> hid_common
    ds_stdlib --> shared
    ds_stdlib --> text_io
    dsvm_make_bytecode --> dsvm_common
    dsvm_make_bytecode --> dsvm_preprocessor
    dsvm_make_bytecode --> dsvm_ds2py
    dsvm_make_bytecode --> dsvm_myast
    dsvm_make_bytecode --> dsvm_optimizer
    dsvm_ds2py --> dsvm_common
    dsvm_ds2py --> dsvm_preprocessor
    dsvm_preprocessor --> dsvm_common
    dsvm_myast --> dsvm_common
    dsvm_optimizer --> dsvm_common
```

Layering in practice:

- **Compiler (`dsvm_*`)** has no dependency on the app. It is vendored from DuckStack (`resources/_pull_dsvm.py`) and can run standalone: `python dsvm_make_bytecode.py script.txt [out.dsb]` (`dsvm_make_bytecode.py:674-705`).
- **Device layer** (`hid_common`, `hid_op`, `dp20_dumpsd`, `sync_plan`, `sync_exec`, `file_sync`, `progress_report`, `scan_md5`): Tk-free since refactor step S3 (commit `65b1af0`, review fix `5d5afc3`). `dp20_dumpsd.dump_sd`, `file_sync.duckypad_file_sync` and `file_sync.duckypad_file_sync_hid` take an optional `progress: Callable[[str], None]` (`progress_report.ProgressCallback`) instead of the Tk root and `StringVar`. The GUI passes `show_device_progress`, which calls `shared.ui_print(text, root, dp_root_folder_display)`, so the status text and the `root.update()` after each message are as before. The planner (`sync_plan`) only reads the two trees; the executors (`sync_exec`) apply the ops. Per-op console `print`s of the old sync loops are now `logging` DEBUG records.
- **Services (Tk-free, refactor step S2, commit `90f20a1`)**: `key_layout.py` (2020 <-> Pro slot tables, `get_appropriate_key_index`, `dp20_keylist_to_dp24`), `compile_service.py` (`build_import_dict`, `save_listing`, `compile_save_listing`, `compile_key`, `compile_all_scripts`), `profile_store.py` (`load_tree`, `read_user_header`, `clean_input`, `make_backup_dir_name`, `validate_data_objs`, `write_profile_tree` with a `SaveTarget` and `SaveHooks` status/pause callbacks), `profile_transfer.py` (`import_profile_zip`, `zip_profiles`) and `domain_errors.py` (`DuckypadError` > `CompileError` > `ScriptTooLargeError`, `SaveError`, `ProfileImportError`; `str(error)` is the dialog text). They take what used to be GUI globals (`profile_list`, `this_global_setting`, since step 7.5a `APP_STATE.profiles` / `APP_STATE.settings`; the target device type, the save path) as parameters and raise instead of calling `messagebox`. Known bugs are carried over and tagged with their IDs.
- **UI** owns everything else. Its `save_everything` (since step 7.7 `save_flow.save_everything(state, ports, save_path, dp_obj)`) is now thin glue: `compile_all_scripts`, status "Saving...", `write_profile_tree`, and the same error dialogs as before; it is used both for Save (backup folder) and for profile export (`temp_dir`). `connect_flow.select_root_folder` loads with `profile_store.load_tree`, `save_flow.import_profile` and the export dialog call `profile_transfer`. The live syntax check builds its import dict with `compile_service.build_import_dict`. Console `print` calls inside the old save loop and `load_user_header` are gone (`load_user_header`'s message goes to `logging`). The GUI no longer imports `dsvm_preprocessor` directly, and `convert_key_order_dp20_to_dp24`, `load_user_header`, `clean_input`, `validate_data_objs`, `compile_all_scripts` and the key-index tables are no longer defined in `duckypad_config.py`.

### Star imports and hidden dependencies

Refactor step S1 (import hygiene, commit `7082544`) removed every star import from the app modules. Each one now imports the names it uses from the module that defines them: `duckypad_config.py` imports `dp_type` and `duckypad_sync_rtc` from `hid_common` (since step 7.6 `DP_MODEL_*` is imported by `connect_flow`), `make_list_of_ds_line_obj_from_str_listing` from `dsvm_common`, and imports `dsvm_make_bytecode` itself (both are gone since the live check moved to `syntax_check`, B32, and the header editor to `ui_header_editor`, step 7.8). `shared.py` imports `sys` itself and no longer imports `hid_common`, `dsvm_common` or `dsvm_make_bytecode`. The report buffer sizes are defined once, in `hid_common`. The `hid_op` <-> `my_compare` cycle is gone: the dispatcher `duckypad_file_sync` moved to `file_sync.py`. S3 then replaced `my_compare` with `sync_plan` and `sync_exec`; the sync imports now run `file_sync -> sync_exec -> hid_op` and `file_sync -> sync_plan`, and `hid_op` imports no sync module.

What is left:

- The vendored compiler still uses star imports: `dsvm_myast.py` uses `@dataclass` (34-50) from `dsvm_common`'s star import (`dsvm_common.py:2`).
- The other legacy modules define no `__all__` (`check_update` and `ds_stdlib` gained one in step 6). The modules that define `__all__` are `check_update`, `ds_stdlib`, `http_fetch`, `hid_transport`, `key_layout`, `profile_codec`, `compile_service`, `profile_store`, `profile_transfer`, `domain_errors`, `sync_plan`, `sync_exec`, `file_sync`, `progress_report`, `text_io`, `script_text`, `connect_prompts`, `connect_state`, `ui_ports`, `connect_flow`, `save_flow`, `fw_gate`, `load_report`, `load_notice`, `profile_delete_confirm`, `device_backup`, `stale_key_files`, `app_config`, `ui_theme`, `fw_window`, `ui_text`, `ui_layout`, `app_state`, `console_log`, `ui_widgets`, `ui_dialogs`, `ui_header_editor`, `ui_dashboard`, `ui_profiles`, `profile_list_flow`.
- `HID_COMMAND_*` and `HID_READ_FILE_PATH_SIZE_MAX` still live in `shared.py`, not next to the buffer sizes in `hid_common`.
- `resources/dumpsd_standalone.py` (dead, not imported) now imports every name it uses explicitly from its owning module (commit `1de2028`).

## 3. Runtime model

- **Script-style startup.** `duckypad_config.py` runs top to bottom on import and blocks in `root.mainloop()` (1354). Since step 7.2 the first `repeat_func` arm and `root.mainloop()` run only under `if __name__ == '__main__':` (as a script and in the PyInstaller builds), so the UI snapshot test can build the window without the event loop. Handlers defined near the top reference widgets created further down (e.g. `ui_reset` 317 uses `profile_add_button`); this only works because they are not called until the file has finished loading. Importing the module launches the app, so it still cannot be imported by tests. Since S2/S3 the logic it used to hold (compile, serialize, load, zip, sync, device I/O) lives in Tk-free modules that the test suite imports directly; since step 7.6 Connect lives in the Tk-free `connect_flow` and since step 7.7 Save, import, the export's temp save (`save_flow`) and the firmware gate (`fw_gate`) do too, and since step 7.8 the header window, the device and export pickers and the MSC wait live in `ui_header_editor` and `ui_dialogs`, and since step 7.9a the Dashboard, Resources and Updates frames in `ui_dashboard`, and since step 7.9b the Profiles frame in `ui_profiles` (its edits in the Tk-free `profile_list_flow`), which take a parent window and injected deps; tests import them directly with the port fakes in `tests/profile/connect_fakes.py`, `tests/profile/save_fakes.py` and `tests/profile/profile_list_fakes.py` (the `ast` extractor `gui_glue_extract.py` was deleted in 7.7).
- **One thread.** There are no threads. Everything runs on the Tk main thread: network calls at startup (`ds_stdlib.fetch_update` with `STARTUP_FETCH_TIMEOUT_S` = 5 s at 310, B20; app update check with 2 s timeout in `show_app_update` 1227, called by `ui_dashboard.build_footer`), the firmware check on Connect (`fw_gate.print_fw_update_label`, `fw_gate.py:41`, via `dpp_is_fw_compatible` 513; 2 s timeout for both models since step 2, B20), HID reads (blocking, but with a 5 s timeout since step 5, `hid_transport.READ_TIMEOUT_MS`, B11 device part: a silent device makes the info-query scan return None instead of hanging, and file ops raise `DeviceTimeoutError`; while testing on this branch a plugged-in Pro in normal mode did not answer the info query within 3 s on its usage-58 interface, cause unknown, see tech-debt B11), the 2020 SD dump, the Pro MSC wait loop (up to `DUCKYPAD_MS_TIMEOUT`, default 20 s, polling every 0.5 s), compile of every key, file writes and sync.
- **Progress by re-entrancy.** Long operations call `root.update()` to repaint (`shared.ui_print` via the GUI's `show_device_progress` 379 for the dump and sync, MSC wait loop `ui_dialogs._wait_for_drive` (`ui_dialogs.py:145-158`, `MscWait.pump` = `root.update`), save status from `save_flow.make_save_hooks` (`save_flow.py:71`, `ports.status.update()` = `TkStatusLine.update`, `ui_dashboard.py:89`), which `profile_store.write_profile_tree` calls through `SaveHooks.status` once per written file, and `save_flow.save_everything`, `save_flow.py:84`). That also dispatches user clicks, so Save/Connect/Remove can fire in the middle of an operation. Buttons are not disabled during save (`save_flow.save_click`, `save_flow.py:235-262`).
- **Timers.** `repeat_func` (1341-1345, first armed at 1351) re-arms itself with `root.after(500, ...)`. It runs `check_syntax()` if the last script edit was at least 0.75 s ago, and recolours the "Edit Headers" button. The header editor window has its own 500 ms debounce (`HeaderEditor.schedule_check`, `ui_header_editor.py:120`; since step 7.8 the pending check's after-id is an attribute of the `HeaderEditor` object instead of a `_syntax_timer` attribute stashed on the text widget).
- **Startup order** (summary; detail in [user-flows.md](user-flows.md)): imports (`SSL_CERT_FILE` set, "NOTE TO MYSELF" printed) -> version constant (268) -> env vars (`AppConfig.from_env(os.environ)` since 7.3, 270-273) -> `APP_STATE = AppState(device=dp_type(), settings=dp_global_settings(), profiles=[], root_path='', skipped_on_load=SkippedOnLoad())` (275-282, step 7.5a; before it `THIS_DUCKYPAD = dp_type()` came before the env vars, `this_global_setting` after them, and `profile_list` / `skipped_on_load` / `dp_root_folder_path` after `Tk()`) -> dark-mode detect (one `darkdetect.isDark()` call into `ui_theme.Theme.detect` since 7.3; it was 3 calls) -> create app-data dirs (293-295) -> stdlib ensure/fetch/load into `APP_STATE.settings` (308-311) -> `Tk()` (695) -> widgets -> app update check (`show_app_update` 1227, inside `build_footer` at 1233) -> timer (1351) -> `mainloop` (1354).

```mermaid
flowchart TD
    A["save_flow.save_click (201)"] --> B["save_everything(backup_path/duckyPad[_Pro]_backup_TIMESTAMP) (72)"]
    B --> C["compile_service.compile_all_scripts"]
    C -->|"CompileError"| X["error dialog, abort"]
    C -->|"ok"| D["profile_store.write_profile_tree: profile_info.txt, user_header.txt, config.txt, keyN.txt, keyN.dsb"]
    D -->|"SaveError"| X
    D --> E{"APP_STATE.root_path exists?"}
    E -->|"no"| F["ports.deps.msc_drive = put_duckypad_in_msc_mode_and_get_drive_path (GUI 370, ui_dialogs.msc_drive_path)"]
    E -->|"yes"| G["file_sync.plan_sync; confirm_profile_deletes; ask_stale_key_files (re-plan if any deleted); back_up_device; file_sync.apply_sync"]
    F --> G
    G -->|"connection_type == hidmsg"| H["file_sync.duckypad_file_sync_hid: sync_plan + sync_exec.apply_ops_hid"]
    G -->|"otherwise"| I["sync_plan + sync_exec.apply_ops_msc: local file copy"]
    H --> J["sw reset; file_sync.refresh_hid_mirror (backup plus protected paths, B4)"]
    I --> K{"connection_type == usbmsc?"}
    K -->|"yes"| L["eject_drive + sw reset"]
    K -->|"no (local folder)"| M["done"]
```

## 4. Global state

### 4.1 `duckypad_config.py` module globals

| Global | Initial | Written by | Notes |
|---|---|---|---|
| `APP_STATE` (`app_state.AppState`, step 7.5a) | 275-282 | never rebound; its fields are changed in place (no `global` statement) | Replaced five globals; one row per field below. Flow tests build one (`app_state_support.make_app_state`) and read it back from that object |
| `APP_STATE.device` (`dp_type`; was `THIS_DUCKYPAD`) | 276; `device_type=255`, `connection_type=255` | `connect_flow._connect_and_load` 223-224 (reset to unknown/local_dir *before* scan), 237-238, `_load_pro` 206, `_load_dp20` 218; `connect_flow._ask_target_model` 52, 55 (from `select_root_folder`); `connect_flow._restore_connection` 140 puts the pre-Connect values back on any exit without a loaded tree (B6) | Decides save layout (2020 vs Pro, `key_layout.get_appropriate_key_index` via `SaveTarget.device_type`), backup name (`save_flow.make_backup_dir_name`, `save_flow.py:104`), sync method (`file_sync.apply_sync`). For Pro, `connection_type` becomes `usbmsc` only after `select_root_folder` returns True (`connect_flow.py:204-207`) |
| `APP_STATE.settings` (`dp_global_settings`; was `this_global_setting`) | 277 | stdlib load 311, "Fetch Latest" (`ui_header_editor.stdlib_fetch_click`, `ui_header_editor.py:77`), header load `connect_flow.py:100` (`select_root_folder`, from `LoadedTree.user_header`, always replaced since B16), header editor (`HeaderEditor.check`, `ui_header_editor.py:107`, through `open_header_editor`'s `settings` parameter, which the button's lambda (`DASHBOARD_CALLBACKS`, step 7.9a) binds to `APP_STATE.settings`; both write that one object, which nothing rebinds) | Holds `user_header_line_list`, `stdlib_line_list` (constructor uses mutable `[]` defaults, `duck_objs.py:205`) |
| `APP_STATE.profiles` (was `profile_list`) | `[]` at 278 | Replaced by `connect_flow.select_root_folder` (`connect_flow.py:95`); mutated by the profile-list edits (step 7.9b: `profile_list_flow.add_profile` and `duplicate_selected` insert, `remove_selected` pops, `_move` swaps for Up/Down); `profile_store.validate_data_objs` (inside `write_profile_tree`) and `compile_service.compile_all_scripts` rewrite paths, indices and bytecode in place; import appends (`save_flow.import_profile`, `save_flow.py:276`) | The whole in-memory document |
| `APP_STATE.root_path` (was `dp_root_folder_path`) | `''` at 279 | `connect_flow.select_root_folder` (`connect_flow.py:93`) | Device root: Pro drive, `hid_dump`, or a local folder. `save_flow._ready_target` (`save_flow.py:195`, called by `_sync_to_target`) tests `state.root_path and Path(state.root_path).is_dir()`; a Pro whose drive is gone gets the path the MSC remount returns (B18 fixed); the test is the negation of the old `os.path.isdir(dp_root_folder_path) is False` (the guard is there because `Path('')` is `.`) |
| `APP_STATE.skipped_on_load` (`load_notice.SkippedOnLoad`; was `skipped_on_load`) | empty at 281 | `connect_flow.select_root_folder` (`connect_flow.py:98`) (`loaded(report)` after a tree loads, B4); `save_flow._sync_to_target` (`save_flow.py:230`, `synced(backup, deleting)` after a finished sync); `save_flow.ask_stale_key_files` (`save_flow.py:150`, `keep(paths)` when the user keeps old key files) | Its `report.protected_paths` go to every sync (`save_flow.py:243`); `save_flow.show_skipped_notice_once` (`save_flow.py:120`) takes the notice on the first Save after a load that skipped anything |
| `APP_STATE.selected_key` (step 7.5b; was `selected_key`) | None (`AppState`) | `ui_reset` 335, `update_profile_display` 603, `key_button_click` 710 | Slot index 0..67 (`MAX_KEY_COUNT` = 68, `shared.py:114`). Handlers that re-click the selected key get its widget from `selected_key_button()` (1061), which raises `TypeError` when none is selected, as `key_button_list[None]` did |
| `APP_STATE.last_rgb` (was `last_rgb`) | `app_state.INITIAL_LAST_RGB` `(238, 130, 238)` | colour pickers (`profile_list_flow.pick_bg_color`, step 7.9b; `key_color_button_click` 1079), key selection (`key_button_click` 751) | Seeds new colours: read by `profile_list_flow.set_kd_color_enabled` (through `kd_color_checkbox_click`) and `custom_key_color_click` (hidden coupling kept) |
| `APP_STATE.drag` (frozen `DragState`; was `drag_source_button_index`, `drag_destination_button_index`) | `DragState()` (both None) | `button_drag_start` 900-906, `button_drag_release` 945 | Replaced, never changed in place |
| `APP_STATE.editor` (frozen `EditorState`; was `last_textbox_edit`, `last_check_syntax_listing`) | `EditorState()` (0.0, `()`) | `script_textbox_modified` 1142 (`last_edit`), `check_syntax` 1212 (`last_listing`, a tuple; compared with `tuple(listing)`) | Debounce (`repeat_func` 1341) and memo |
| `APP_STATE.expansion_page` (was `current_selected_expansion_module`) | 0 (`AppState`; the two module-level resets are gone) | +/- buttons (1304, 1308), profile select (645) | 0..3 |
| `APP_STATE.notices` (frozen `Notices`; was `is_halfstep_warning_shown`, `is_onrelease_warning_shown`) | `Notices()` (both False) | first use (`profile_list_flow.set_halfstep`, step 7.9b, through `halfstep_checkbox_click`; `on_release_rb_click` 1188) | One-shot warnings |
| `APP_CONFIG`, `THEME`, theme colours, `default_button_color`, `UI_SCALE`, `USB_MSC_MOUNTPOINT`, `USB_MSC_SECONDS_TO_WAIT` | 268-298 | read-only after import | |

The selected **profile** is not stored anywhere; every handler reads `profile_lstbox.curselection()[0]` (the profile-list edits through `TkProfileListView.selection`).

### 4.2 Compiler state (per compile since step 3)

The compiler kept three module globals until refactor step 3. They are gone; each compile now keeps its state in its own objects:

| Was a global | Now | Effect |
|---|---|---|
| `global_context_dict` (`dsvm_make_bytecode.py`) | the compile's `rdict`, handed to `make_dsb_no_exception` through a per-call holder (`_make_dsb`) | The error line of an exception comes from this compile; before preprocessing finished it is 0 (B28 fixed) |
| `print_asm` (`dsvm_make_bytecode.py`) | `rdict['print_asm']` (from `should_print`) | Debug listings print only when asked; other diagnostics go to `logging` (B46, compiler part) |
| `already_imported_header_set` (`dsvm_preprocessor.py`) | a local set in `preprocessor.run_all`, passed to `get_import_lineobjs` | Each `USE_*` import is spliced once per compile |

`make_dsb_with_exception` also deep-copies the import dict it is given, so callers may pass the same dict to several compiles (B2 now holds inside the compiler too). Labels are numbered per compile (`ctx_dict['label_count']`).

### 4.3 App-data directory

`user_data_dir('duckypad_config', 'dekuNukem', roaming=True)` (`shared.py:22-24`), i.e. `%APPDATA%\dekuNukem\duckypad_config\` on Windows:

| Subfolder | Created | Use |
|---|---|---|
| `profile_backups/` | startup (`duckypad_config.py:296`) | One full tree per Save, named `duckyPad_backup_<ts>` / `duckyPad_Pro_backup_<ts>` (`profile_store.make_backup_dir_name`, called from `save_flow.make_backup_dir_name`, `save_flow.py:106`); also, before each sync, a `<name>_device_before_save` copy of the device's tree (`device_backup`, called from `save_flow.back_up_device`, `save_flow.py:160-161`); never pruned |
| `hid_dump/` | startup (297) | Local mirror of a 2020's SD card; rebuilt after a HID save from the backup plus the protected paths the card kept (`file_sync.refresh_hid_mirror`, through `ports.deps` from `save_flow._reboot_device`, `save_flow.py:184`, B4) |
| `temp_dir/` | lazily (`shared.reset_directory` 233-236, `profile_store.write_profile_tree`) | Import/export staging |
| `dpds_libs/` | `ds_stdlib.ensure_dpds_stdlib` (`ds_stdlib.py:58`) | Cached stdlib `dpds_stdlib_<unixtime>.txt` |

## 5. Environment variables

| Variable | Default | Effect (read by `app_config.AppConfig.from_env` since step 7.3) |
|---|---|---|
| `DUCKYPAD_UI_SCALE` | `1` | Float multiplier via `scaled_size` (286); applied unevenly (landscape key width/height and expansion channel width/height are not scaled; `ui_layout.LANDSCAPE_KEY_SIZE`, `EXPANSION_SLOT_WIDTH` / `EXPANSION_SLOT_HEIGHT` since 7.4). Fonts are never scaled: key labels use `KEY_SLOT_FONT = 'None 13'` (1292, the string Tk got from the old `font=(None, 13)`; `make_key_slot`, 1318) and both script editors use size 10 (`ui_theme.monospace_font` since 7.3) (tech-debt B52) |
| `DUCKYPAD_MS_MOUNTPOINT` | None | Replaces the computed label `DP{model}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (e.g. `DP24_XXYY`, 410). Matched case-insensitively as a substring of the volume label on Windows (`hid_op.py:42-44`) and of the mount-point path on macOS/Linux (`hid_op.py:47-54`) |
| `DUCKYPAD_MS_TIMEOUT` | `20` | Seconds to wait for the Pro's drive to appear (loop at 420-429) |

A malformed value raises `ValueError` at startup (plain `float()`/`int()`, so `DUCKYPAD_MS_TIMEOUT=20.5` also fails).
