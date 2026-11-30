# Architecture

All paths are under `src/` unless noted. Line counts are from `wc -l` at commit `e8d5d58` (the tracked `src/` files are unchanged from that commit). `wc -l` counts newlines, so files without a trailing newline (`hid_common.py`, `duck_objs.py`, `ds_stdlib.py`, all `dsvm_*` except `dsvm_common.py`/`dsvm_myast.py`, `_build_windows.py`, `_zip_source.py`, `requirements.txt`) have one more line than shown.

## 1. Module map

| File | Lines | Responsibility | Imports (direct) |
|---|---|---|---|
| `duckypad_config.py` | 2142 | **Entry point and god module.** Changelog docstring (26-202, contains a leftover `<<<<<<< HEAD` merge marker at 196), `THIS_VERSION_NUMBER = '4.0.2'` (204; the changelog already lists `4.0.3` at 199), firmware window `MIN/MAX_*_FIRMWARE_VERSION` `3.0.0`..`3.10.0` (208-211), env overrides (213-215), dark-mode colours (222-232), startup stdlib ensure/fetch/load (253-255), all widget construction (1065-2123), every event handler, load/save/compile orchestration (`compile_all_scripts` 886, `save_everything` 917, `save_click` 1029), Connect flow (`connect_button_click` 544), key-index maps `dp24_to_dp20_lookup_1idx` / `dp20_to_dp24_lookup_0idx` (865-866), import/export (1919-1996), 500 ms timer (2127-2133), `root.mainloop()` (2142). | Explicit names from `shared`, `hid_common`, `dsvm_common`, `tkinter`; modules `duck_objs`, `check_update`, `dsvm_make_bytecode`, `file_sync`, `hid_op`, `dp20_dumpsd`, `dsvm_preprocessor`, `ds_stdlib`, `darkdetect` (+ `subprocess`, `traceback`, stdlib) (1-87; S1 import hygiene shifted later line numbers by about 62) |
| `shared.py` | 268 | Grab-bag: sets `SSL_CERT_FILE=certifi.where()` (3-4), prints a "NOTE TO MYSELF" line on import (12), profile/expansion limits (14-17), `ensure_dir` and app-data paths (19-28), `open_url_safe` and URL openers (30-67), `make_final_script` (72-79), key-slot constants (84-114), filename/tag constants (116-120), HID opcode constants (122-133) and `HID_READ_FILE_PATH_SIZE_MAX` (the report buffer sizes now live only in `hid_common`), `dp_file_op` (139-182), `ui_print` (184-188), `delete_path` (190-198), zip/unzip helpers with size limits (200-258), `get_profile_dir` (260-267). | `sys`, `certifi`, `webbrowser`, `platformdirs.user_data_dir`, `pathlib`, `zipfile`, `platform`, `subprocess` (no app modules) |
| `duck_objs.py` | 206 | Data model: `dp_key` (4), `dp_profile` (46, with `config.txt` parser at 54), `read_profile_order_file` (141), `build_profile*` (161-197), `import_profile_single` (199), `dp_global_settings` (204). | `os`, names from `shared` |
| `key_layout.py` / `compile_service.py` / `profile_store.py` / `profile_transfer.py` / `domain_errors.py` | (S2) | Tk-free logic extracted from `duckypad_config.py` in refactor step S2: key slot mapping, compile-all, profile tree load/save, zip import/export, domain errors. See §2 "Layering in practice". | `duck_objs`, `hid_common` (`DP_MODEL_DUCKYPAD_PRO`), `shared`, `dsvm_make_bytecode`, `dsvm_preprocessor`, `dsvm_common` |
| `hid_common.py` | 131 | HID enumeration (VID `0x0483`, PIDs `0xd11c`/`0xd11d`, `usage == 58` filter on Windows only) (5-25), info query (command byte 0) and `make_dp_info_dict` (35-71), `hid_txrx` (78-83), RTC sync `duckypad_sync_rtc` (command `0x1A`) (91-108), `DP_MODEL_OG_DUCKYPAD=20` / `DP_MODEL_DUCKYPAD_PRO=24` (110-111), `dp_type` state class (113-132). Sole owner of `PC_TO_DUCKYPAD_HID_BUF_SIZE` / `DUCKYPAD_TO_PC_HID_BUF_SIZE`. | `hid` (hidapi), `sys`, `datetime` |
| `hid_op.py` | 168 | Software reset / reboot to MSC (`duckypad_hid_sw_reset` 14), find (35-63) and eject (65-72; on Windows only `time.sleep(1)`) the MSC drive, HID file operations (74-139; `do_hid_fileop` runs one sync op). Since S3 it has no sync loop and imports no sync module. | `hid`, `psutil`, names from `shared` and `hid_common`, `win32api` on Windows only (11-12; `pywin32` is not in `requirements.txt`) |
| `sync_plan.py` | S3 | Pure sync planner (reads both trees, changes neither): `compare_dir` -> frozen `DirDiff`, `make_file_op`, `get_file_sync_ops` (two trees -> `dp_file_op` list, same op order as the old `my_compare`), `get_remove_sps_ops`, the `is_duckypad_file` filter. Carries B10, B14, B36. | `hashlib`, `pathlib`, names from `shared` |
| `sync_exec.py` | S3 | Sync executors: `apply_ops_msc` (filesystem ops for MSC and local folder) and `apply_ops_hid` (one HID handle, `Saving: <path>` progress per op, `hid_op.do_hid_fileop`). Was `my_compare.execute_sync_ops_msc` and the loop of `hid_op.duckypad_file_sync_hid`. | `hid`, `hid_op`, `progress_report`, names from `shared` |
| `file_sync.py` | S3 | `duckypad_file_sync` (dispatch a Save by connection type) and `duckypad_file_sync_hid` (plan, then HID executor; returns 0 without opening the device when there is nothing to do). Both take an optional progress callback. | `sync_plan`, `sync_exec`, `progress_report`, `hid_common.dp_type` |
| `progress_report.py` | S3 | `ProgressCallback = Callable[[str], None]` and `report_progress` (no-op without a callback). | stdlib only |
| `dp20_dumpsd.py` | 136 | duckyPad 2020 SD walk over HID (`HID_COMMAND_DUMP_SD` = 32), single-file read (33 open / 11 read), MD5 cache via `scan_md5` (`dump_sd` 69; takes an optional progress callback since S3). | `hid`, `scan_md5`, `progress_report`, names from `hid_common` and `shared` |
| `scan_md5.py` | 31 | `{md5: path}` index of the 5 newest (by reverse-sorted name) `duckyPad_backup*` and 5 newest `duckyPad_Pro_backup*` folders (18-30). | `os`, `hashlib` |
| `check_update.py` | 69 | App and firmware version checks against the GitHub API (2 s timeout, except the 2020 firmware check at 49 which has none). | `json`, `urllib.request`, `hid_common` (`DP_MODEL_*`) |
| `ds_stdlib.py` | 171 | Built-in fallback stdlib source (8-53), ensure/load/download-and-cache of DPDS stdlib (`fetch_update` 116, 12 h interval, `requests` with 30 s timeout at 146). | `requests`, `enum`, `shared.open_url_safe` |
| `dsvm_common.py` | 1020 | Compiler constants: keywords, HID key table, opcode table, memory map (`MAX_BIN_SIZE` 575), reserved vars, `ds_line` (647), `compile_result` (450), helpers, C header generator (`generate_c_code` 981). | stdlib only (`enum`, `dataclasses`, `struct`, `keyword`, `uuid`) |
| `dsvm_preprocessor.py` | 849 | Line-level validation and expansion (DEFINE, blocks, LOOP, REPEAT, combos, imports). | `dsvm_common *` |
| `dsvm_ds2py.py` | 164 | duckyScript lines -> Python-syntax lines. | `dsvm_common *`, `dsvm_preprocessor` |
| `dsvm_myast.py` | 168 | Post-order walk of Python `ast` (`postorder_walk` 59), emits pseudo-nodes (`add_alloc`, `add_nop`, `add_jmp`, `add_push0`, `add_default_return`, 34-52) for codegen. | `dsvm_common *` |
| `dsvm_optimizer.py` | 212 | AST dead-function removal and constant folding (`optimize_ast` 75); instruction peephole (`optimize_pass` 5). | `ast`, `operator`, `dsvm_common *` (missing `import math`; `math.fmod` used at 73) |
| `dsvm_make_bytecode.py` | 705 | Compiler driver and backend: codegen, label/address resolution, binary emit (`make_dsb_with_exception` 579, `make_dsb_no_exception` 648). CLI at 674-705. | `dsvm_common *`, `dsvm_preprocessor`, `dsvm_ds2py`, `dsvm_myast`, `dsvm_optimizer` |
| `_build_windows.py` / `_build_mac_pyinstaller.py` / `_zip_source.py` | 62 / 96 / 30 | Release packaging (see [build-and-release.md](build-and-release.md)). | `PyInstaller` (build scripts only) |
| `requirements.txt` | 7 entries | Unpinned deps: `platformdirs`, `hidapi`, `psutil`, `pyinstaller`, `requests`, `darkdetect`, `certifi`. | |
| `../resources/_pull_dsvm.py` | 38 | Downloads the `*.py` files from `duckyPad/DuckStack` `ds_compiler/` (branch `master`) into the CWD. | `requests` |
| `../resources/dumpsd_standalone.py` | 138 | Old standalone 2020 SD dumper (no MD5 cache). Not imported. | |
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
    UI --> dsvm_preprocessor
    UI --> dsvm_make_bytecode
    UI --> dsvm_common
    UI --> hid_common
    duck_objs --> shared
    file_sync --> sync_exec
    file_sync --> sync_plan
    file_sync --> hid_common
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
- **Device layer** (`hid_common`, `hid_op`, `dp20_dumpsd`, `sync_plan`, `sync_exec`, `file_sync`, `scan_md5`): Tk-free since refactor step S3. `dp20_dumpsd.dump_sd`, `file_sync.duckypad_file_sync` and `file_sync.duckypad_file_sync_hid` take an optional `progress: Callable[[str], None]` (`progress_report.ProgressCallback`) instead of the Tk root and `StringVar`. The GUI passes `show_device_progress`, which calls `shared.ui_print(text, root, dp_root_folder_display)`, so the status text and the `root.update()` after each message are as before. The planner (`sync_plan`) only reads the two trees; the executors (`sync_exec`) apply the ops. Per-op console `print`s of the old sync loops are now `logging` DEBUG records.
- **Services (Tk-free, refactor step S2)**: `key_layout.py` (2020 <-> Pro slot tables, `get_appropriate_key_index`, `dp20_keylist_to_dp24`), `compile_service.py` (`build_import_dict`, `compile_save_listing`, `compile_key`, `compile_all_scripts`), `profile_store.py` (`load_tree`, `read_user_header`, `clean_input`, `make_backup_dir_name`, `validate_data_objs`, `write_profile_tree` with a `SaveTarget` and `SaveHooks` status/pause callbacks), `profile_transfer.py` (`import_profile_zip`, `zip_profiles`) and `domain_errors.py` (`DuckypadError` > `CompileError` > `ScriptTooLargeError`, `SaveError`, `ProfileImportError`; `str(error)` is the dialog text). They take what used to be GUI globals (`profile_list`, `this_global_setting`, the target device type, the save path) as parameters and raise instead of calling `messagebox`. Known bugs are carried over and tagged with their IDs.
- **UI** owns everything else. Its `save_everything(save_path, dp_obj)` is now thin glue: `compile_all_scripts`, status "Saving...", `write_profile_tree`, and the same error dialogs as before; it is used both for Save (backup folder) and for profile export (`temp_dir`). `select_root_folder` loads with `profile_store.load_tree`, `import_profile_click` and the export dialog call `profile_transfer`. The live syntax check builds its import dict with `compile_service.build_import_dict`. Console `print` calls inside the old save loop and `load_user_header` are gone (`load_user_header`'s message goes to `logging`).

### Star imports and hidden dependencies

Refactor step S1 (import hygiene) removed every star import from the app modules. Each one now imports the names it uses from the module that defines them: `duckypad_config.py` imports `dp_type`, `DP_MODEL_*` and `duckypad_sync_rtc` from `hid_common`, `MAX_BIN_SIZE` and `make_list_of_ds_line_obj_from_str_listing` from `dsvm_common`, and imports `dsvm_make_bytecode` itself. `shared.py` imports `sys` itself and no longer imports `hid_common`, `dsvm_common` or `dsvm_make_bytecode`. The report buffer sizes are defined once, in `hid_common`. The `hid_op` <-> `my_compare` cycle is gone: the dispatcher `duckypad_file_sync` moved to `file_sync.py`. S3 then replaced `my_compare` with `sync_plan` and `sync_exec`; the sync imports now run `file_sync -> sync_exec -> hid_op` and `file_sync -> sync_plan`, and `hid_op` imports no sync module.

What is left:

- The vendored compiler still uses star imports: `dsvm_myast.py` uses `@dataclass` (34-50) from `dsvm_common`'s star import (`dsvm_common.py:2`).
- The legacy modules define no `__all__` (only the new modules from S2/S3 do).
- `HID_COMMAND_*` and `HID_READ_FILE_PATH_SIZE_MAX` still live in `shared.py`, not next to the buffer sizes in `hid_common`.
- `resources/dumpsd_standalone.py` (dead, not imported) still does `from shared import *` and reads HID names that `shared` no longer re-exports.

## 3. Runtime model

- **Script-style startup.** `duckypad_config.py` runs top to bottom on import and blocks in `root.mainloop()` (2142). Handlers defined near the top reference widgets created further down (e.g. `ui_reset` 325 uses `profile_add_button`); this only works because they are not called until the file has finished loading. Importing the module launches the app, so nothing in it is unit-testable.
- **One thread.** There are no threads. Everything runs on the Tk main thread: network calls at startup (`ds_stdlib.fetch_update` with 30 s timeout at 254; app update check with 2 s timeout at 1904), the firmware check on Connect (`print_fw_update_label` 367 via `dpp_is_fw_compatible` 538; no timeout for the 2020 check, `check_update.py:49`), HID reads (blocking `hid.device.read`, no timeout), the 2020 SD dump, the Pro MSC wait loop (up to `DUCKYPAD_MS_TIMEOUT`, default 20 s, polling every 0.5 s), compile of every key, file writes and sync.
- **Progress by re-entrancy.** Long operations call `root.update()` to repaint (`shared.py:188`, MSC wait loop 456-465, save loop 985/993/1005/1012). That also dispatches user clicks, so Save/Connect/Remove can fire in the middle of an operation. Buttons are not disabled during save (`save_click` 1029-1051).
- **Timers.** `repeat_func` (2127-2131, first armed at 2133) re-arms itself with `root.after(500, ...)`. It runs `check_syntax()` if the last script edit was at least 0.75 s ago, and recolours the "Edit Headers" button. The header editor window has its own 500 ms debounce (1297-1300).
- **Startup order** (summary; detail in [user-flows.md](user-flows.md)): imports (`SSL_CERT_FILE` set, "NOTE TO MYSELF" printed) -> version constant and `THIS_DUCKYPAD = dp_type()` (204-211) -> env vars (213-215) -> `dp_global_settings` (217) -> dark-mode detect (3 calls to `darkdetect.isDark()`, 223-232) -> create app-data dirs (234-236) -> stdlib ensure/fetch/load (253-255) -> `Tk()` (1065) -> widgets -> app update check (1904) -> timer (2133) -> `mainloop` (2142).

```mermaid
flowchart TD
    A["save_click (1029)"] --> B["save_everything(backup_path/duckyPad[_Pro]_backup_TIMESTAMP)"]
    B --> C["compile_all_scripts (886)"]
    C -->|"fail"| X["error dialog, abort"]
    C -->|"ok"| D["write profile_info.txt, user_header.txt, config.txt, keyN.txt, keyN.dsb"]
    D --> E{"dp_root_folder_path exists?"}
    E -->|"no"| F["put_duckypad_in_msc_mode_and_get_drive_path (440)"]
    E -->|"yes"| G["file_sync.duckypad_file_sync"]
    F --> G
    G -->|"connection_type == hidmsg"| H["file_sync.duckypad_file_sync_hid: sync_plan + sync_exec.apply_ops_hid"]
    G -->|"otherwise"| I["sync_plan + sync_exec.apply_ops_msc: local file copy"]
    H --> J["sw reset; replace hid_dump with backup copy"]
    I --> K{"connection_type == usbmsc?"}
    K -->|"yes"| L["eject_drive + sw reset"]
    K -->|"no (local folder)"| M["done"]
```

## 4. Global state

### 4.1 `duckypad_config.py` module globals

| Global | Initial | Written by | Notes |
|---|---|---|---|
| `THIS_DUCKYPAD` (`dp_type`) | 206; `device_type=255`, `connection_type=255` | `connect_button_click` 545-546 (reset to unknown/local_dir *before* scan), 576-577, 590, 597; `select_root_folder` 416, 419 | Decides save layout (2020 vs Pro, `get_appropriate_key_index` 868), backup name (`make_backup_dir_name` 1024), sync method (`my_compare.py:162`). For Pro, `connection_type` becomes `usbmsc` only after `select_root_folder` returns (589-590) |
| `this_global_setting` (`dp_global_settings`) | 217 | stdlib load 255, "Fetch Latest" 1193, header load 397, header editor 1275 | Holds `user_header_line_list`, `stdlib_line_list` (constructor uses mutable `[]` defaults, `duck_objs.py:205`) |
| `profile_list` | `[]` at 1069 | Replaced by `select_root_folder` 424; mutated by profile handlers (insert 812/845, pop 823); `validate_data_objs` (873-884) and `save_everything` rewrite paths/indices; import appends (1937) | The whole in-memory document |
| `dp_root_folder_path` | `''` at 1155 | `select_root_folder` 422 | Device root: Pro drive, `hid_dump`, or a local folder |
| `selected_key` | None at 1418 | `ui_reset` 344, `update_profile_display` 692, `key_button_click` 1086 | Slot index 0..67 (`MAX_KEY_COUNT` = 68, `shared.py:114`) |
| `last_rgb` | `(238,130,238)` at 251 | colour pickers (763, 1739), key selection (1127) | Seeds new colours |
| `drag_source_button_index`, `drag_destination_button_index` | 1452-1453 | drag handlers (1460-1512) | |
| `last_textbox_edit`, `last_check_syntax_listing` | 1799, 1862 | script editor (1804), `check_syntax` (1877) | Debounce and memo |
| `current_selected_expansion_module` | 0 (2025, reset again 2121) | +/- buttons (2058, 2063), profile select (746) | 0..3 |
| `is_halfstep_warning_shown`, `is_onrelease_warning_shown` | 1141, 1842 | first use (1146, 1851) | One-shot warnings |
| Theme colours, `default_button_color`, `UI_SCALE`, `USB_MSC_MOUNTPOINT`, `USB_MSC_SECONDS_TO_WAIT` | 213-244 | read-only after import | |

The selected **profile** is not stored anywhere; every handler reads `profile_lstbox.curselection()[0]`.

### 4.2 Compiler globals (not re-entrant)

| Global | Where | Effect |
|---|---|---|
| `global_context_dict` | `dsvm_make_bytecode.py` (defined 67, set at 598) | Preprocessor result reused as codegen context; also read by `make_dsb_no_exception` for the error line (658-659), so an exception raised before line 598 reports the previous compile's line |
| `print_asm` | `dsvm_make_bytecode.py` (defined 36, set at 582 and 650) | Debug-print switch |
| `already_imported_header_set` | `dsvm_preprocessor.py:631` (cleared at 645 in `run_all`) | Ensures each `USE_*` import is spliced once per compile |

### 4.3 App-data directory

`user_data_dir('duckypad_config', 'dekuNukem', roaming=True)` (`shared.py:22-24`), i.e. `%APPDATA%\dekuNukem\duckypad_config\` on Windows:

| Subfolder | Created | Use |
|---|---|---|
| `profile_backups/` | startup (`duckypad_config.py:235`) | One full tree per Save, named `duckyPad_backup_<ts>` / `duckyPad_Pro_backup_<ts>` (1024-1027); never pruned |
| `hid_dump/` | startup (236) | Local mirror of a 2020's SD card; replaced by the backup copy after a HID save (1045-1046) |
| `temp_dir/` | lazily (`shared.reset_directory` 233-236, `save_everything`) | Import/export staging |
| `dpds_libs/` | `ds_stdlib.ensure_dpds_stdlib` (`ds_stdlib.py:58`) | Cached stdlib `dpds_stdlib_<unixtime>.txt` |

## 5. Environment variables

| Variable | Default | Effect (`duckypad_config.py:213-215`) |
|---|---|---|
| `DUCKYPAD_UI_SCALE` | `1` | Float multiplier via `scaled_size` (219); applied unevenly (landscape key width/height at 1567-1595 and expansion button width/height at 2035-2042 are not scaled). Fonts are never scaled: key labels use `font=(None, 13)` (1550, 1598-1643) and both script editors use size 10 (`get_monospace_font`, 257-267) (tech-debt B52) |
| `DUCKYPAD_MS_MOUNTPOINT` | None | Replaces the computed label `DP{model}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (e.g. `DP24_XXYY`, 446). Matched case-insensitively as a substring of the volume label on Windows (`hid_op.py:42-44`) and of the mount-point path on macOS/Linux (`hid_op.py:47-54`) |
| `DUCKYPAD_MS_TIMEOUT` | `20` | Seconds to wait for the Pro's drive to appear (loop at 456-465) |

A malformed value raises `ValueError` at startup (plain `float()`/`int()`, so `DUCKYPAD_MS_TIMEOUT=20.5` also fails).
