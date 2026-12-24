# User flows

Current-code references name the module and symbol.

The new app's page sends commands to the core process ([core-protocol.md](f2-new-ui/core-protocol.md)). The core's handlers (`operations.Operations` for the operations, `editor.Editor` for the edits) build their ports per call and call the flow modules named next to each one. Every edit and operation runs on the core's flow thread, except the calls that Connect, Save, Import and Export hand to a worker (below) and the two startup network calls (§1).

**One operation at a time (B11).** While Connect, Save, Import, Export or a firmware update runs, the core refuses every other edit and operation, the close request included (`ErrorCode.REFUSED`). The operation's own questions go to the page, and the flow thread waits for the answer. Before an operation the core asks the page for the text it has not sent yet (`FlushRequest`), so the operation sees what the user typed. Details and limits of the worker: [step8-concurrency-plan.md](archive/step8-concurrency-plan.md).

**Worker jobs (B11).** The core's Connect wraps its ports with `offload.offload_connect`; Save, Import and Export use `offload_save`. `scan`, `wait_for_start`, `sync_rtc`, the 0.1 s `sleep` after it, `dump_sd`, `load_tree`, `linked_profiles`, `linked_files`, `plan_sync`, `free_backup_path`, `back_up_tree`, `apply_sync`, `eject`, `sw_reset`, `refresh_hid_mirror`, `show_profile`, `import_zip` and the file checks and zips given to `file_job` then run on a worker thread, one at a time. So do the drive wait's lookup, `sw_reset` and `sleep` (`offload.offload_drive_wait`; the status line's count keeps moving during a lookup, B184) and Connect's firmware update check (`offload.offload_fw_gate`). The flow waits for each one. Save and Export also wait for a running stdlib fetch (startup or "Fetch Latest") through such a job. Still on the flow thread, above all: the compile of one key and the write of one file. The full list is in [step8-concurrency-plan.md](archive/step8-concurrency-plan.md) §6.

The non-UI logic lives in modules that know no UI toolkit: `compile_service` (compile), `profile_store` (load, save, backup name), `profile_reader` (the profile file readers), `profile_transfer` (zip import/export), `key_layout` (2020 <-> Pro slots), `sync_plan` / `sync_scan` / `sync_exec` / `file_sync` (sync; `sync_scan` reads the trees and `sync_plan` plans without a file system), `progress_report` (progress callback), `connect_flow` (Connect and the folder load), `save_flow` (Save, import and the export's temp save), `fw_gate` (Connect's firmware gate and the firmware label), `profile_list_flow` (profile-list edits), `script_editor_flow` (the script box, the On Press / On Release tabs and the live syntax check), `syntax_check` (the live check's compile and its label text, B32), `key_config_flow` (key name, Remove Key, key colour and the key options), `key_grid_flow` (the key slots, a key click, Rotate, drag and drop, the expansion pages, the profile refresh, a profile pick and the reset before a load), `ui_ports` (the ports `connect_flow`, `save_flow`, `fw_gate`, `profile_list_flow`, `script_editor_flow`, `key_config_flow` and `key_grid_flow` talk through: dialogs, status line, key grid, profile list, script editor, key config, colour picker, the edit controls, device layer), `connect_prompts` (failed-scan dialog text), `connect_state` (previous target that a failed Connect restores, B6), `load_report` (what a load left out, B4), `load_notice` (its once-per-load notice text, B4), `profile_delete_confirm` (the profiles a planned sync deletes, and the question Save asks first), `device_backup` (the copy of the device's current tree Save makes before the sync), `stale_key_files` (old key files of a reassigned key, and the question Save asks about them, §6.7, B4), `dropped_keys` (keys a 2020 has no slot for, and the question Save asks first, B69), `profile_names` (name clashes, B12), `session` (`Session`, the device, settings, profiles, root path and load report that Connect and Save work on) and `app_state` (`AppState`, the core's one state object: the `Session` plus the UI fields). The other helpers (`device_model`, `dp_constants`, `file_op`, `version_order`, `hid_transport`, `http_fetch`, `text_io`, `script_text`, `profile_codec`, `domain_errors`, `app_config`, `fw_window`, `ui_text`, `console_log` and the rest) are listed in [architecture.md](architecture.md) §1-2, which is the full module map.

## 1. Launch

The new app's shell starts the core when it opens: from source `uv run python duckypad_core.py` in `src/` (`pnpm tauri dev`), in a release the bundled `core/duckypad_core`. It passes `--app-version` with the app's version. The steps run in `core.main` and `core.serve_stdio`; importing the core opens nothing, makes no network call and writes nothing.

| Step | Where | What happens | On error |
|---|---|---|---|
| 1 | `transport.claim_stdout` | Keep fd 1 for the protocol; fd 1 and `sys.stdout` now go to stderr, so no print reaches the protocol stream. | - |
| 2 | `log_setup.configure` | The core's log (F16): stderr and `<app data>/logs/core_process.log` ([logging.md](logging.md)). | a log folder that cannot be made leaves the file out with one warning |
| 3 | `app_bootstrap.configure_process` | `os.environ["SSL_CERT_FILE"] = certifi.where()` (before any fetch; the frozen core needs it for `urllib`). | - |
| 4 | `app_config.AppConfig.from_env`, `core.start_settings` | Read `DUCKYPAD_UI_SCALE` (float, default 1, the app's default zoom), `DUCKYPAD_MS_MOUNTPOINT` (default None), `DUCKYPAD_MS_TIMEOUT` (int, default 20 s), `DUCKYPAD_BACKUP_KEEP` (int >= 1, default 20, §7) | bad value raises; a bad `DUCKYPAD_BACKUP_KEEP` is logged and takes the default |
| 5 | `operations.prepare_app_data` | Create the app-data dir, `profile_backups/` and `hid_dump/` (`shared.ensure_dir` and the path names in `shared`), then log the three welcome lines (`WELCOME_LINES`) through `console_log.console`. `temp_dir/` is **not** created here; it is created later by `shared.unzip_to_own_directory` / `profile_store.write_profile_tree`. `dpds_libs/` is created by step 7 | uncaught |
| 6 | `session_lock.SessionLock` on `operations.CORE_LOCK_PATH` | The one-core lock (phase 6.1). When another core holds it, this one starts behind the `OTHER_SESSION` gate and tries again on each idle tick. `core.new_app_state` builds the empty `AppState` | a file system without locks runs without one, with a warning |
| 7 | `startup_checks.load_stdlib` | `ds_stdlib.ensure_dpds_stdlib(ext_lib_path)` writes the built-in fallback stdlib as `dpds_stdlib_0.txt` if no `dpds_stdlib*.txt` exists (B111) | uncaught |
| 8 | `startup_checks.load_stdlib` | Load the newest cached stdlib into `AppState.session.settings.stdlib_line_list` (`ds_stdlib.get_latest_stdlib_lines`) | falls back to the built-in `ds_stdlib.default_stdlib_code` |
| 9 | `startup_checks.load_stdlib` | Start `ds_stdlib.fetch_update(ext_lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)` on a daemon thread and go on (B20). `requests.get` via `http_fetch.requests_get`, timeout 5 s ("Fetch Latest" keeps `STDLIB_FETCH_TIMEOUT_S`, 30 s). No download when the newest cached file is less than 12 h old (`STDLIB_CHECK_INTERVAL_HOURS`); a file stamped after now downloads (B194); the built-in `dpds_stdlib_0.txt` does not count, so a first install downloads (B111) | network and file errors return `NETWORK_ERROR` / `OTHER_ERROR` and are logged (`ds_stdlib.fetch_update`); the cached stdlib stays |
| 10 | `operations.start_app_update_check`, from `core.build_core` | With `--app-version`: the state shows "This app (<version>): Checking..." and `check_update.get_pc_app_update(version)` starts on a daemon thread (`startup_checks.start_app_update_check`): GitHub releases API via `urllib.request.urlopen` (`http_fetch.urllib_get`), timeout 2 s (`check_update.UPDATE_CHECK_TIMEOUT_S`). Returns an `AppUpdateCheck` (`UpdateStatus` and the newest tag); 1 (`UPDATE_AVAILABLE`) -> "Update available!" | network and payload errors logged -> `UNKNOWN` (2) -> "Unknown" |
| 11 | `core.Core.serve` | Serve stdin. The page's `hello` gets the first state; nothing is editable until a load. While no command runs, the flow thread's `idle` hook (every `core.IDLE_S`, 0.5 s) applies the results of steps 9 and 10 that have arrived. A fetched stdlib replaces the cached lines, and the shown script is checked again | - |

After the `hello` the page sends `set_library_root` once, at the first idle state, with the library folder it stored (null: the core's default, `~/.duckypad_config`, `app_config.AppConfig.library_root`). While nothing is loaded, the core then reopens the pad copy edited last (`last_open.json`, `pad_copies.PadCopies.set_library_root`, through `pad_copy_flow.open_copy` with no question). The copy opens offline: the editor is ready, Deploy waits for its pad (§13). A missing or unreadable copy opens nothing. Nothing scans or connects at launch.

Without a pad copy to reopen, nothing is loaded until the user presses **Connect** or opens a folder.

## 2. Connect (`connect_flow.connect_button_click` and its helpers; called by the core's `operations.Operations` with the ports it builds per command)

```mermaid
sequenceDiagram
    actor U as User
    participant C as connect_flow (+ core ports)
    participant HC as hid_common (via hid_op)
    participant HO as hid_op
    participant DS as dp20_dumpsd
    participant DO as profile_store / profile_reader
    participant DP as duckyPad
    U->>C: Connect
    opt unsaved changes (B142)
        C->>U: "Connect without saving?" (No: nothing changes, no scan)
    end
    C->>C: capture previous target (connect_state), then AppState.session.device = unknown / local_dir, info_dict = None (B66)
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
        C->>C: select_root_folder(drive), then connection = usbmsc
    else 2020 (20)
        C->>C: hide_relf
        C->>DS: dump_sd(hid_path, hid_dump, profile_backups, show_device_progress)
        alt dump_sd returns False
            C->>U: "Empty HID response!" (abort)
        end
        C->>C: select_root_folder(hid_dump), then connection = hidmsg
    end
    C->>DO: profile_store.load_tree(root): profile_reader.build_profile, read_user_header,<br/>2020 only: key_layout.dp20_keylist_to_dp24
    alt ProfileLoadError (profile_info.txt is a folder, B65, does not decode, B171, is UTF-16, dpc-ego, or is missing beside profile folders, dpc-3tz)
        C->>U: showerror "Cannot load profiles" (nothing loaded, abort)
    end
    C->>U: ui_reset, enable_buttons, select profile 0
    Note over C: any exit without a loaded tree: restore previous target (B6)
```

Error and edge handling:

- **Unsaved changes** (B142): `connect_flow.may_replace_model` asks "Connect without saving?" before the scan and before anything is reset, also when Connect will end in a local folder. The page's unsent text is stored first (the flush before every operation). No, the default, changes nothing. Without unsaved changes there is no question. After Yes, a Connect that loads nothing keeps the edits, still unsaved.
- **Input during Connect**: every edit and operation is refused from the command to its reply. The device picker is a question to the page (`BridgeDialogs`, with `fw_label.device_choice` rows).
- **Windows scan exception** (`None`, B17): `connect_prompts.scan_failed_text` gives Windows (and any non-mac, non-Linux platform) an OK/Cancel dialog with hints; OK selects a local folder (`connect_flow._scan_failed_fallback`). The core sets `ConnectDeps.open_failed_hint` (`connect_prompts.open_failed_hint`: the Input Monitoring guidance on macOS, the udev rule guidance on Linux, None elsewhere), so on macOS and Linux it asks OK/Cancel with `connect_prompts.open_failed_text`, and OK selects a folder. Without a hint (the CLI's `push`), macOS asks Yes/No (`connect_prompts.scan_failed_asks_yes_no`); `push` gives that question no answer, so Connect ends with nothing loaded.
- **BUSY/ERROR info reply**: any reply whose status byte 2 is not `HID_RESPONSE_OK` is dropped from the list silently (`hid_common.get_all_dp_info`), so the user sees "not found".
- **Firmware too low / too high**: dialog offering the firmware guide or an app update; Connect then aborts. A pre-release firmware string (`3.10.0-beta`) sorts below its release (`version_order.version_key`, B44). An unknown model returns `FW_UNKNOWN` and Connect aborts; the core shows `fw_label.UNKNOWN_MODEL_TEXT` (DV-9) (`fw_gate.is_dp_fw_valid`, `fw_gate.dpp_is_fw_compatible`; reached as `ports.deps.fw_compatible`, which the core builds per call and offloads with `offload.offload_fw_gate`).
- **Firmware update label**: `fw_gate.print_fw_update_label` calls `check_update.get_firmware_update_status` (2 s timeout for both models, `check_update.UPDATE_CHECK_TIMEOUT_S`, B20; a timeout shows "Firmware: Unknown"). The check runs on the worker. It runs before the version-window check.
- **Pro MSC label**: `DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (`drive_wait.msc_disk_label`), i.e. model number plus the low 16 bits of the serial; `DUCKYPAD_MS_MOUNTPOINT` replaces it. Windows matches it, ignoring case, to the whole volume label of removable FAT drives; macOS/Linux to the last part of the mount point, or that name with the number the OS adds to a second mount of it (`hid_op.get_duckypad_drive` and its per-platform helpers; B190: never a part of a name). The wait loop is `drive_wait.msc_drive_path` over the `MscWait` record `device_wiring.msc_wait` builds.
- **RTC sync / `dump_sd` / load exceptions**: a `DeviceError` (a device that does not answer within 5 s, B11; raised by the 2020 `dump_sd` through `hid_transport.exchange`; or a file the 2020 cannot read, B102, or open, B109; or a profile on the card that the 2020 has not loaded, B112) ends Connect with a "Connect failed" error dialog (`connect_flow.connect_button_click`). A `ProfileLoadError` from `profile_store.load_tree` (`profile_info.txt` is a folder, or is missing from a folder that has profile folders, dpc-3tz; a Pro's drive loads without it) shows "Cannot load profiles" and loads nothing (B65; `connect_flow.select_root_folder`); on a 2020 it also says that the path is a copy of the card (B173). An `OSError` of any step (an unplugged duckyPad, a gone drive or folder) ends Connect with a "Connect failed" dialog too (B170), with the traceback on the console; a `profile_info.txt` that does not decode (B171) or is UTF-16 (dpc-ego: the message says to save it as UTF-8) or a `config.txt` that cannot be read (B172) is a `ProfileLoadError`. Other exceptions are bugs and are not caught; traceback on console. By then `ui_reset()` has disabled the edit buttons. The `finally` in `connect_flow.connect_button_click` (B6) first restores the previous `AppState.session.device` fields, status text and encoder panel, so the record again matches `AppState.session.root_path` / `AppState.session.profiles`, which still describe the old tree.
- **Cancel or failure** (B6): `connect_flow.connect_button_click` captures `device_type`, `connection_type`, `info_dict` and the status text (`connect_state.capture_connection`) before the reset to `unknown`/`local_dir`; the reset also sets `info_dict` to None (`connect_flow._connect_and_load`), so a folder loaded after a failed scan does not keep the old device's info (B66), and the Pro and 2020 paths set it again after the firmware gate. Every exit of `_connect_and_load` that does not load a tree (permission or "not found" dialog cancelled, folder dialog cancelled, macOS instructions, select modal closed, firmware rejected, MSC timeout, "Empty HID response!", "Cannot load profiles", exception) restores them and shows or hides the encoder panel to match. `AppState.session.root_path` is not touched by a failed Connect: `select_root_folder` sets it only after `load_tree` succeeds. A cancel before `ui_reset()` leaves the old profiles and Save exactly as before Connect; a failure after `ui_reset()` still leaves Save disabled until the next successful load.

### 2.1 The pad copy (F8)

The core's Connect is `pad_copy_flow.connect` (from `pad_copies.PadCopies.connect`, after `startup_checks.finish_stdlib_fetch`). It runs the Connect above into a scratch `Session` (`pad_copy_flow.scratch_session`, ports without an unsaved question), so the pad's tree P never becomes the editor's model. A Connect that ends in a local folder (no pad found, a failed scan) makes that folder the model as before, with no copy (`pad_copy_flow._adopt`). For a pad it then finds the pad's copy in the library root (`pad_copy_store.PadCopyStore`, keyed by model and the full serial):

- No copy, but unlinked copies of the same model ("New pad copy"): "Use a pad copy for this duckyPad?" lists them and "Make a new copy from the duckyPad" (`pad_copies.PICK_COPY_TITLE`). A picked copy is linked (its `pad.json` gets the serial and its folder the name `<model>-<serial>`, `pad_copy_flow._linked`) only once Connect opens it or fills it from the pad, so a Cancel there, or at the questions after it, leaves it unlinked (owner decision 2026-12-16). Cancel ends Connect with nothing changed. A link renames the open copy's folder, so `last_open.json` is written again.
- A copy that does not load stops Connect with an error (`pad_copy_flow.COPY_ERROR_TITLE`) that names the broken file and the copy's folder, and says to fix the files, or to move the folder away so that Connect makes a new copy. This covers profile files that do not load (`pad_copy_flow._load_copy`) and a `pad.json` that is missing or unreadable (`pad_copy_flow._record_of`). The files of the copy that is open are read again only when the pad changed (case D); the error then also says to try Save first, which writes the profiles and unsaved edits over files that do not load. It comes before the `connect_diff` question, and the duckyPad's profiles and the copy stay as they are. When the pad has no copy, the open copy counts too if it is of the pad's model, not linked, and its `pad.json` is unreadable now (`pad_copy_flow._check_open_unlinked`): the list above leaves it out, so Connect would make a second copy.
- Case A, no copy: P is written into a new copy, L (`pad.json` `last_deploy`) is set to P, and the copy opens. If that write fails (also with a `NameTakenError`), the new folder is removed again (`PadCopyStore.discard`) and Connect ends with an error.
- Filling a copy from P (case A, and "Use the duckyPad's profiles" below) is a plain tree write and a local sync, not a Save (`pad_copy_flow._fill_copy`, owner decision 2026-12-16): P's sources go to a new backup folder (`write_profile_tree` with `SaveTarget.compiled` False, so no `.dsb` and no compile, and `user_header.txt` also when it is empty), the copy's old files go to its folder backup (§6.6), then the sync makes the copy equal to P. None of Save's refusals run (B103, B105, B108, B110, B120, B180, a compile error): the copy is the app's own store, so a pad that would not Save still opens and is fixed in its copy, where the next Save checks and compiles it.
- The copy C, P and L are compared as digests (`pad_compare.connect_case`). Same, or copy ahead (P equals L): the copy opens.
- Case D, the pad changed since the last Deploy (P differs from L and C, or L is unknown): the `connect_diff` question (`pad_copies.DIFF_TITLE`) lists the profiles changed on the pad, only on the pad, only in the copy and changed in the copy (`pad_compare.connect_diff`, each cut at 12). Its text also names, uncut, every file and folder of the copy that was not loaded, as the copy is on disk now (`Diff.not_loaded`, dpc-sxx), since the fill removes or replaces those too. "Use the duckyPad's profiles" writes P into the copy (the fill above; the folder backup of §6.6 keeps the copy's old state), sets L to P and opens the copy. "Keep my copy" opens the copy and keeps L, so Deploy shows the pad's changes again (§13). Cancel, the default, changes nothing.

Opening another copy asks "Connect without saving?" first when there are unsaved edits (`connect_flow.may_replace_model`, B142). When the copy that opens is the one already open, the editor keeps its model and its unsaved edits, and nothing is asked. The exception is an open copy that a pull changed and that did not load (`Session.saved` is None, `State.editable` False): once its files are repaired, Connect loads it again. A Connect that loads a copy clears the undo steps. The pad found is kept in `Session.pad` (the state's `pad_connected`, the firmware label) and the Deploy line follows (`pad_compare.deploy_line`). The pad's load report is not kept: Deploy loads the pad again (§13).

## 3. Open a local folder (no device)

`connect_flow.select_root_folder(state, ports, root_path=None)`, reached from the new app's Open folder (`connect_flow.open_folder`) and from the "not found" or macOS/Linux permission dialogs:

1. `askdirectory()`; cancel (empty string) returns.
2. `connect_flow._target_for` finds the model the folder is for (`profile_store.folder_model`: the name of a Save's backup or of a linked pad copy, or `pad.json`; a name and a `pad.json` that disagree are refused). Only when nothing says it, and always for a `_device_before_save` copy without a `pad.json`, it asks "Which duckyPad model was this backup made from?" (Yes = Pro).
3. If `device_type` is unknown, that model becomes the target's (`connect_flow._use_model`). A known target refuses a folder that says the other model: a duckyPad 2020 and a duckyPad Pro never use each other's profiles (dpc-7yv).
4. `connection_type` stays `local_dir`. Save writes a backup and then syncs into this folder in place.

An opened folder is not a pad copy (F8): the core's `operations.Operations.open_folder` closes the open copy (`Session.open_copy(None)`) once a new tree loaded, so Save keeps today's questions there and Deploy is not offered. `open_pad_copy` opens a copy of the library (`pad_copy_flow.open_copy`): the same load as a folder, with the copy's model as the target's and no question, then `last_open.json` names it.

Common tail for all load paths (`connect_flow.select_root_folder`): `profile_store.load_tree(root, is_dir_for_dp24=...)`, which runs `profile_reader.build_profile(root)` (a `ProfileLoadError`, raised when `profile_info.txt` is a folder, does not decode (B171), is UTF-16 (dpc-ego), or is missing beside `profile_` folders and no old `profile<N>_` profile loaded, dpc-3tz, shows a "Cannot load profiles" error dialog and returns False before the root path or the model changes, B65; other errors uncaught; a key whose script file cannot be read is left out of the model and its files are protected, B57), `profile_store.read_user_header(root/user_header.txt)` (through `profile_store._load_user_header`, B16: a missing file loads an empty header, and an unreadable one loads empty and is added to the load report as `SkipReason.UNREADABLE`, so the sync never deletes or overwrites it and the first Save names it; `select_root_folder` always replaces the header) and, for a 2020 tree, the check that it has no key past 15 (`model_fit.ProKeysError`, a `ProfileLoadError`; for the connected 2020's own card the dialog says which lines to remove there, `model_fit.card_refusal`) and the move to the in-memory slots, `key_layout.dp20_keylist_to_dp24`; only then set `AppState.session.root_path` and the "Selected:" text (B6: a failed load keeps the previous target) and hand the load's `LoadReport` to `AppState.session.skipped_on_load` (B4, see §6.4); then `ui_reset`, `update_profile_display`, `enable_buttons`, select profile 0 and show it (`connect_flow._show_first_profile`: a `LookupError`, `TypeError` or `ValueError` there (`ui_ports.GRID_ERRORS`) is logged; any other error propagates, after the load, so inside Connect the B6 restore then also puts back the previous root path, profiles, user header and load report and resets the grid), and return True (False when the folder dialog was cancelled or the load failed; Connect uses it to decide whether to restore the previous target).

## 4. Edit (in memory only)

Every edit mutates `AppState.session.profiles` immediately. Closing the window sends `close_request` (`protocol.CloseRequest`); the core refuses it while an operation runs. Otherwise it stores the page's unsent text and asks "Close without saving?" (`close_flow.UNSAVED_TEXT`, No by default) when the model differs from what was loaded or last saved (B40); if not, the window closes at once. The comparison is `Session.has_unsaved_changes` over a `model_snapshot.ModelSnapshot` taken after a load and after a Save that ended. A failed or cancelled Save, and an Export, leave the changes unsaved; a Save that failed after its sync started makes any model count as unsaved, also one whose edit is taken back, until a Save ends well or a tree loads (B144); after an eject timeout they count as saved, because every file was written (not after an unconfirmed eject, B76, B174). A change of line breaks at the end of a script alone is not a change. Model-level undo and redo are the core's (`undo`, `redo`, `State.history`, `core_process/history.py`): every profile and key edit, Import, a key made on an empty slot in one step; text undo inside the key name box and the code editor is the page's.

The command column names the core's command (`protocol`); the handler column names the flow function the core's `editor.Editor` calls with ports built per command.

| Action (command) | Handler | Notes |
|---|---|---|
| Select profile (`select_profile`) | `key_grid_flow.select_profile` | Resets expansion page to module 1, clears key selection |
| New profile (`new_profile`) | `profile_list_flow.add_profile` | `clean_input(name, 15)` (B105), which also drops dots and spaces at the end (B120; Duplicate and Rename too); silently refuses at 63 (B106; 31 on a 2020, B103) and a name that clashes ignoring case and trailing dots/spaces (B12) |
| Duplicate (`duplicate_profile`) | `profile_list_flow.duplicate_selected` | `deepcopy`; silently refuses at 63 (B106; 31 on a 2020, B103) and a clashing name, the source's own name included (B12) |
| Rename (`rename_profile`) | `profile_list_flow.rename_selected` | Rejects a name that clashes ignoring case and trailing dots/spaces (`profile_names.is_name_taken`; the profile may change the case of its own name) silently (B12) |
| Remove / move (`remove_profile`, `move_profile`, `move_profile_to`) | `profile_list_flow.remove_selected`, `shift_up`, `shift_down` | Remove asks Yes/No with the profile's name, No is the default (B40) |
| Profile colours and flags (`set_profile_color`, `set_keydown_color`, `set_keydown_color_enabled`, `set_dim_unused`, `set_halfstep`, `set_landscape`) | `profile_list_flow.pick_bg_color`, `pick_kd_color`, `set_kd_color_enabled`, `set_dim_unused`, `set_halfstep`; Rotate is `key_grid_flow.rotate` | Half-step shows a one-time warning |
| Select key (`select_key`) | `key_grid_flow.click_key` | Loads name/script, shows script panel if the key exists, runs `check_syntax()` |
| Create/rename key (`rename_key`) | `key_config_flow.rename_key` | Typing a name in an empty slot **creates** the key; 2 lines x 7 chars (`dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`), although the limit the page shows (`ui_ports.KeyNameLimit`) is 5 letters (Pro portrait) or 4 (Pro landscape) on 2 lines, and 7 letters on 1 line on a 2020. On a 2020 the box holds line 1 only: a typed line 2 is ignored and the key keeps its own (B50) |
| Edit script (`store_script`) | `script_editor_flow.store_edit` | Writes `script` or `script_on_release` for the tab the text was typed for; a changed selection refuses the text (`editor.STALE_TEXT`); marks the On Release tab |
| On Press tab (`select_tab`) | `script_editor_flow.show_press_script` | Shows the press script; nothing without a selected key |
| On Release tab (`select_tab`) | `script_editor_flow.show_release_script` | One-time "For advanced users only!" warning; nothing without a selected key |
| Remove key (`remove_key`) | `key_config_flow.remove_key` | Slot = None, no confirmation; `undo` takes it back |
| Key colour, abort, no-repeat (`set_key_color`, `set_key_custom_color`, `set_allow_abort`, `set_dont_repeat`) | `key_config_flow.pick_key_color`, `set_custom_color`, `set_allow_abort`, `set_dont_repeat` | |
| Drag to swap (`move_key`) | `key_grid_flow.start_drag` and `key_grid_flow.release_drag` | Swaps slots, renumbers `index` 1-based (`key_grid_flow.renumber_keys`); `undo` takes it back |
| Expansion pages (`turn_page`) | `key_grid_flow.next_page` / `previous_page`, which call `show_page` | Slots 36-67 (4 modules x 8 channels). A 2020 target has none (B13), so they are shown only for a Pro or an unknown device |
| Edit headers (`store_header`, `fetch_stdlib`) | `header_check.store_and_check`; `startup_checks.fetch_latest_stdlib` | The page's header editor sends the text; the check writes it into `user_header_line_list` and returns the bad line, if any. "Fetch Latest" starts a forced stdlib download in the background; the state shows its result when it has ended (B20) |

### 4.1 Script editor behaviour (gotchas)

The page holds the typed text and sends it with `store_script` after a pause, before every other command, and in answer to the core's `flush` ([app/README.md](../app/README.md), `src/editor/`). The core stores the **whole text** of the tab it was typed for (`script_editor_flow.store_edit`), plus the one line break the flows expect at the end.

| Behaviour | Where | Effect |
|---|---|---|
| Storing a script normalises it | `store_script` stores `text + '\n'` with `lstrip(" \t")` (`script_editor_flow.store_edit`); the state shows `script.lstrip(" \t").rstrip('\r\n')` (`ui_text.script_text_for`) | Leading spaces/tabs on line 1 are removed, and all trailing newlines become exactly one `\n`. The file content (and MD5) can change on the next Save after a key's text was sent, also when it was not changed |
| Empty On Release script (B48) | `script_editor_flow.store_edit`; `script_text.is_blank_script` | Save treats a blank (whitespace or newline only) release script as empty, so it writes no `key<N>-release` files |
| Compile strips line 1 too | `compile_all_scripts` compiles `script.lstrip(" \t").split('\n')` (`compile_service.save_line_objs`); `check_syntax` compiles the raw `script.split('\n')` (`script_editor_flow.check_syntax`) | Same line numbering (only spaces/tabs are stripped), so error lines still match |

Other editor details not covered above:

- **The script editor is hidden whenever the key selection is cleared (B67).** `key_grid_flow.refresh_profile` runs after every profile-list edit (Dim, Rename, a colour, Up/Down, ...): it clears the key selection and hides the scripts, also when no profile is left. The On Press and On Release tabs do nothing without a selected key.
- **Drag to swap works across slot classes** (`key_grid_flow.find_slot`): a switch can be swapped with an encoder action or with an expansion channel on the visible module page. `find_slot` takes only the slots `key_slots.visible_slots` shows for the target model (B13), so on a 2020 target a key cannot be dropped on column 4, an encoder or an expansion channel. A key already sitting in such a slot is asked about at Save (B69). Dragging an empty slot does nothing (`key_grid_flow.start_drag`). Hidden expansion pages are left out of the hit test (B82).
- **Expansion paging works before anything is loaded**: `turn_page` needs no load.
- **Key faces** (`key_grid_flow.key_face`, the state's `KeyView`): text colour is black or white from luminance `0.299R + 0.587G + 0.114B > 145` (`ui_text.adapt_color`). Encoder keys show only line 1 of the name. Empty slots show the profile `bg_color` when "Dim Unused Keys" is off.
- **"Rotate"** (`set_landscape`, `key_grid_flow.rotate`) only toggles `is_landscape` and the places of the 20 switches: slot 3,7,11,15,19 become the top row, slot 0,4,8,12,16 the bottom row. It does not change slot numbers or files.
- **Colour defaults**: ticking "Custom Key-down Color" (`profile_list_flow.set_kd_color_enabled`) or "Custom Key Color" (`key_config_flow.set_custom_color`) assigns `AppState.last_rgb`, the last colour picked anywhere (initially `(238,130,238)`, `app_state.INITIAL_LAST_RGB`), not the profile colour. The key colour picker opens on the key colour or, if None, the profile `bg_color` (`key_config_flow.pick_key_color`).
- **Abort / no-repeat flags** are stored as 0/1 `int` (`key_config_flow.set_allow_abort` and `set_dont_repeat`), not `bool`; `compile_service.make_final_script` only tests truthiness.

## 5. Live syntax check (`script_editor_flow.check_syntax`; the core's `check_script` and idle tick)

- Triggers: key click, `check_script` (with `force=True` from the page), and the core's idle tick (every `core.IDLE_S`, 0.5 s) once 0.75 s have passed since the last script edit.
- Checks only the script currently shown (press or release, per the radio).
- Skips if the text equals `AppState.editor.last_listing`.
- Builds a fresh import dict each time (`compile_service.build_import_dict`, before it stores the new `last_listing`), compiles with `make_dsb_no_exception` (`syntax_check.check_listing`). If the user header or stdlib itself fails preprocessing, the dict keeps that import's own lines (B53): a script that does not import it compiles, and a script that does fails on an import (negative) line number, and the live check names that import (B32).
- Error: the state names the line and the message (`EditorCheck`), and the page marks them. A negative (imported) line shows "Errors in USE_UH\nClick \"Edit Headers\" Button." for the user header or an unknown source, and "Errors in <import>\n<message>" for another import (`syntax_check.syntax_report` reads `compile_result.error_source_fn`, B32). A key DEFINE that clashes with an imported DEFINE is an error on the key's own line (B51).
- Differences from the save compile: the live check does **not** prepend `$_ALLOW_ABORT`/`$_DONT_REPEAT`. Both use a fresh import dict for every compile (Save deep-copies it per compile, B2).

## 6. Save (`save_flow.save_click` and its helpers; called by the core's `operations.Operations` with the ports it builds per command)

**A pad copy (F8).** While a pad copy is open (`Session.pad_copy`), Save writes the copy in place, as a local folder, with or without its pad. It does not ask "Delete profiles?" (§6.5) and shows no Save preview (F21): both move to Deploy (§13). The folder backup of §6.6 still keeps the copy's old profiles. It always writes `user_header.txt`, empty when there is no header (`SaveTarget.header_file`), so Deploy writes the copy's header and never keeps the pad's (owner decision 2026-12-16; before, a copy without the file kept the pad's header while L recorded none, so the next Connect asked). After the Save the state's unsaved marks clear and the Deploy line counts the profiles that differ from L.

The core's Save first waits for a running startup stdlib fetch (`startup_checks.finish_stdlib_fetch`; owner decision 2026-12-02). Edits are refused meanwhile, and the status line shows "Fetching standard library...", then its old text again. The compile then uses the newest cached stdlib, which is the new one after a successful fetch. A fetch that has ended costs no wait. The 5 s timeout does not limit the whole download ([step8-concurrency-plan.md](archive/step8-concurrency-plan.md) §6).

The guardrail order in `save_flow.save_click` / `save_flow._sync_to_target`: linked profile folders (B108) and files (B110, same dialog; not yet for a Pro) -> too many profiles for the model (B103) -> a profile name too long to load (B105) -> a profile name with a character outside printable ASCII (B180) -> a profile name that ends in a dot or a space (B120) -> dropped keys (B69) -> compile and write the new backup -> once-per-load notice -> `_ready_target` (B18, B175) -> for a Pro, linked folders and files on the drive it found (B108, B110) -> a profile that would go into a folder that was not loaded (`_may_write_folders`, dpc-lrz: a Save stops, Deploy and `push` ask) -> plan the sync (a folder with the name of a file to write, or a file with the name of a profile folder, stops Save, dpc-vnk) -> profile-delete question -> stale key files question -> a Pro's drive looked up by label again, another path or none stops Save (`_same_target`, B189) -> for a local folder or pad copy, the files changed on disk outside the app (§6.8) -> device backup -> for a local folder or pad copy, that check once more -> apply the sync -> eject/reboot or reboot/mirror refresh -> switch the pad to a profile when the caller passed `profile_name` (F13, `save_flow.show_profile`; the core passes the selected profile, `push` its `--profile`; not for a local folder; status "Opening <name> on the duckyPad..."; a failure is only logged) -> "Done!" -> prune old backups (F10, §7).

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
    opt local folder or HID mirror: a profile folder of the target is a symlink or junction (B108), a file Save could change is a symlink (B110), or the check fails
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
    opt target not a Pro and a key sits in a slot a 2020 has no number for (B69, only through a hand-edited zip, dpc-a9w)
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
    opt AppState.session.root_path no longer exists (B18)
        alt Pro over MSC
            C->>C: put_duckypad_in_msc_mode_and_get_drive_path, returned path becomes AppState.session.root_path
            alt drive did not come back (None)
                C->>U: showerror DRIVE_TIMEOUT_TEXT, "Save cancelled" (backup kept, device untouched, stop)
            end
        else local folder or HID mirror
            C->>U: showerror TARGET_GONE_TEXT or MIRROR_GONE_TEXT, "Save cancelled" (backup kept, no MSC reboot, stop)
        end
    end
    opt Pro over MSC: the drive it found has such a link (B108, B110), or the check fails
        C->>U: showerror (linked_profiles_text), "Save cancelled" (backup kept, device untouched, stop)
    end
    opt a profile would go into a profile folder of the target that was not loaded and holds anything else (dpc-lrz, §6.4)
        alt Deploy or push
            C->>U: askyesno_warning "Profile folder in the way", Replace or Cancel
            Note over C: Cancel: "Save cancelled" (backup kept, device untouched, stop)
        else Save
            C->>U: showerror "Profile folder in the way", "Save cancelled" (backup kept, folder untouched, stop)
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
            C->>C: AppState.session.skipped_on_load.keep(paths): not asked again until the next load
        end
    end
    opt local folder or pad copy: the plan replaces or deletes a file that changed on disk outside the app (dpc-267, §6.8)
        C->>U: askyesno_warning "Files changed on disk" (disk_guard text), again when a file changes while it is open
        alt No
            C->>U: "Save cancelled" (backup kept, folder untouched, stop)
        end
    end
    C->>FS: back_up_device: device_backup.back_up_device_tree(device root -> TS_device_before_save) (guardrail, §6.6)
    alt copy fails
        C->>U: showerror "Could not back up the duckyPad/folder before saving", "Save cancelled" (device untouched, stop)
    end
    opt local folder or pad copy: such a file changed again since the last check
        Note over C,U: the same question for a change the app does not know, then another backup, until nothing changed (§6.8)
    end
    C->>MC: apply_sync(plan, AppState.session.device, show_device_progress)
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

1. Status "Compiling...". `compile_service.compile_all_scripts(AppState.session.profiles, AppState.session.settings, device_type=dp_obj.device_type)`; a `CompileError` shows its text in an error dialog, sets the status to "Save FAILED!" and aborts.
2. Status "Saving...". `profile_store.validate_data_objs`: rewrite every `profile.path` to `save_path/profile_<name>`, None scripts -> `""`, `key.index = slot + 1`.
3. `profile_info.txt`: `"{i+1} {name}"` per profile.
4. `user_header.txt`: written, or deleted if the header list is empty.
5. Per profile: `Path.mkdir` (names that clash ignoring case or trailing dots/spaces were already refused by `write_profile_tree` before step 2, with `Save Failed:` and `profile_names.clash_text` and nothing written, B12; so was a key without bytecode, B77), `config.txt` (`z`/`x`/`ab`/`dr` lines, `BG_COLOR`, optional `KEYDOWN_COLOR`, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1`, `LOWER_HS 1`), then per key: `keyN.txt` (always, even if empty), `keyN-release.txt` (only if the release script is not blank, B48), `keyN.dsb` (always), `keyN-release.dsb` (whenever `binary_array_on_release` is not None; the compile resets it to None for a blank release script, B5), and `SWCOLOR_N` lines. Key file number N comes from `key_layout.get_appropriate_key_index`; keys with no 2020 mapping are skipped when the target is not a Pro (Save asks about them first, before the backup, B69).
6. Status text updated per file (edits are refused meanwhile, so nothing changes the model during the write), through `SaveHooks.status`, which `save_flow.make_save_hooks` builds: the status text.
7. `OSError` or `ValueError` (`profile_store._WRITE_ERRORS`, B78) -> `SaveError` ("Save Failed: ..."); any other error propagates. `SaveError` is shown by `save_everything` in an error dialog, which also sets the status to "Save FAILED!" and returns False; the partial backup folder is left behind; `save_click` then shows "Backup save failed".

### 6.3 Sync

Diff rules, op order and HID/MSC execution: [device-protocol.md §7](device-protocol.md). Key behaviours (`sync_plan.plan_sync_ops` and the protected-path rules in `sync_plan`; the tree reads in `sync_scan.scan_trees`):

- Device made equal to the new backup tree for whitelisted names (`profile_`, `dpkm_`, `config.txt`, `key`, `profile_info.txt`, `user_header.txt`; anything containing `keymaps` excluded), except the protected paths of §6.4: anything the model dropped (a profile or key removed in the editor) is deleted, anything the load never read is kept. Only the top level and one level of subfolders are compared.
- Order: every write, then the removals (B10), then the renames of folders whose spelling changed: a profile renamed only in case is updated in place (B118). The `state_dpp.sps` of a changed profile folder is deleted before anything else in it changes (B104), also in a folder the load skipped and the model now has (B149). Among the writes, `profile_info.txt` follows the files of the new folders and of folders a stopped Save left (B114), so a Save that stops part way does not list a half-written new profile. Changed files are copied over in place. Not atomic. Details: [device-protocol.md §7.1](device-protocol.md).
- The status line shows "Saving: <path>" before each op.
- HID replies are checked (B9, `hid_transport.request`): a BUSY reply is retried, and a device that stays BUSY for 10 s, a non-OK reply or a silent device (5 s read timeout) raises `DeviceError`. The sync stops at that op and Save shows "Save failed" (no reset, no HID mirror refresh). A USB error from hidapi (cable pulled, path gone) is a `DeviceUnreachableError` in the sync. An MSC or local-folder delete the OS refuses (read-only, locked), or any delete after the drive or folder is gone, raises `SyncDeleteError` (`sync_exec._delete_planned`, B56); Save shows "Save failed" the same way, with no eject or reboot. A folder delete removes what it can before it raises. A copy onto a folder with the name of the file raises `NameTakenError`, with "Save failed" too; the plan already refuses the ones it can see, before any write (dpc-vnk). Later ops do not run and nothing is rolled back (B10).
- **Error texts** (B152, `save_errors.save_failed_text`): every error that reaches the last two handlers of `save_click` names the cause, then says that the edits are still in the window, that the new backup holds everything and that Connect replaces the edits, and then what to do. That is "press Save again", after a check of the cable or a restart of the duckyPad where that can help. Connect is named only where it may be needed, after the Export steps that keep the edits: an error reply that keeps coming back (B119 limits, SD card error), a duckyPad that Save does not find again (another one needs Connect), one with another firmware or profile list than at Connect (`DeviceChangedError`, B154), and no info reply at all. Connect's own errors say "press Connect". A gone target (`_ready_target`), a failed device backup (§6.6) and the eject timeout keep their own texts.
- "Eject" is a flush (`posix_volume.flush`, B174) and then `diskutil unmountDisk force` on macOS or `umount -l` on Linux, and a flush, lock and dismount plus a 1 s sleep on Windows (`win_volume.eject`, B76), before the reset command (`hid_op.eject_drive`, `hid_op._eject_argv`). On Windows a drive that is flushed but in use by another program stays mounted; that is logged and Save goes on. So is a flushed drive on macOS and Linux whose unmount fails (device-protocol.md §6). It runs on the worker.
- **Eject timeout** (macOS and Linux): when the unmount command does not end within 30 s (`hid_op.EJECT_TIMEOUT_S`), `eject_drive` raises `EjectTimeoutError` and leaves the command running. The profiles are copied, but the drive may still be writing. Save sets the status "Saved, but not ejected" and shows a warning titled "Do not unplug yet". The text says to wait a few minutes, eject the drive in the file manager if it is still listed, then unplug the duckyPad, plug it in again and press Connect. The duckyPad is not rebooted and "Done!" is not shown.
- **Eject not confirmed** (Windows, B76; macOS and Linux, B174): when Windows cannot flush the drive, or the eject does not end within 30 s, `eject_drive` raises `EjectUnconfirmedError`. Status, title and the missing reboot are the same as for the timeout, but the text gives the error and ends with "press Save again", and the edits still count as unsaved. On macOS and Linux the same happens when the flush fails or does not end within 30 s, the drive is gone, or the flush is refused and the unmount does not succeed either.

### 6.4 What the load skipped (B4)

`profile_store.load_tree` returns a `load_report.LoadReport` next to the profiles (`load_report.scan_load`, run on the tree just loaded, before a 2020 tree moves to the in-memory slots). It lists, as POSIX paths relative to the tree root:

- profile folders the loader did not load: not in `profile_info.txt`, a number above 64, or (no `profile_info.txt`) a `profile_<name>` folder without a number;
- key files `key<N>[-release].txt/.dsb` whose key is not in the model (no `z<N>` line, the line came after the first bad `config.txt` line, or a 2020 key with no Pro slot);
- files that could not be read (`SkipReason.UNREADABLE`, "file could not be read"): a key file `profile_reader.get_script` could not read, whose key is then not in the model (B57; the key's other files are listed as key files above, and its `config.txt` lines as lost lines), and an unreadable `user_header.txt` (B16);
- any other name the sync would delete: whitelisted names at the root other than `profile_info.txt`, `user_header.txt` and loaded profile folders (a stray `config.txt`, `key9.txt`, `dpkm_*`, a `profile_*` file), and whitelisted files inside a loaded profile other than `config.txt` and loaded key files (`key99.txt`, `key0.txt`, `config.txt.bak`, `keyboard.txt`). Names outside the whitelist (`notes.txt`, `state_dpp.sps`, `keymaps/`) and sub-folders of a profile are never deleted by the sync and are not listed;
- lost lines: `config.txt` lines no rule used (unknown words, wrong case) and the first line that failed to parse plus every line after it (the parser stops there), and `profile_info.txt` lines that did not parse or are above 64. `DIM_UNUSED_KEYS`, `IS_LANDSCAPE`, `UPPER_HS`, `LOWER_HS` with a default value are not lost (Save leaves the default out).

The session keeps the report in `AppState.session.skipped_on_load` (`load_notice.SkippedOnLoad`); it changes only when a tree loads, so a failed Connect keeps it with the old target (B6). On Save, after the backup is written and before the device is touched, the first Save after a load that skipped anything shows one warning ("Some files were not loaded", text from `load_notice.skipped_notice_text`, each list cut at 12 with "...and N more"; `save_flow.show_skipped_notice_once`); later Saves of the same load do not repeat it. Then the sync (`file_sync.plan_sync` and `apply_sync`, §6.3) runs with `protected=report.protected_paths` for every connection type (MSC drive, local folder, HID): `sync_scan.get_file_sync_ops` drops every delete and rmdir of a protected path or of anything inside a protected folder, and turns the rmdir of a folder that holds a protected path (a profile removed in the editor that still holds an unread file) into deletes of its other entries, so the folder stays with only the protected entries. Copies are never dropped: a model file whose name matches a protected path is still written. A whole profile folder that was not loaded is checked before the plan (`save_flow._may_write_folders`, dpc-lrz): a Save that would write a profile into it stops, and Deploy or `push` asks, because one that stopped part way leaves such folders. A folder that holds only the new content or the start of it, or that a Save wrote a profile into since the load, passes. After a sync finishes, `AppState.session.skipped_on_load.synced(backup)` releases every protected file the backup also holds (`LoadReport.released_by`): the device now holds the model's version, so if the user later removes that key or profile in the same session, the next Save deletes it like any model file (a protected folder stays protected). A failed sync releases nothing by itself. `SkippedOnLoad.sync_started` remembers the protected files the plan writes over (`stopped_save.ProtectedWrite`, old and new content), and the next Save of the same load asks `written_over` before its plan (B148) and does not protect those files. They leave the report when its sync starts, so a cancelled Save changes nothing. A file is one of them only when the target proves that the write began: the file holds the new content or the start of it and not the old content, or the 2020 mirror says that the card opened it. A file the stopped Save may not have reached, or that the user changed since, stays protected. On HID, `file_sync.refresh_hid_mirror` rebuilds `hid_dump` from the backup plus the protected paths, so the mirror still matches the card.

`config.txt` and `profile_info.txt` are model-owned and are rewritten from the model; lost lines are **not** appended back. They are listed in the notice instead, because appending them verbatim could duplicate or contradict lines the model writes (a `z<N>` for a key the user added, a `SWCOLOR_<N>` for a removed key, the bad line itself) and the firmware's handling of that is untested.

### 6.5 Confirm before deleting profiles (guardrail)

Save plans the sync before running it (`file_sync.plan_sync`, the same ops `duckypad_file_sync` would run). `save_flow.confirm_profile_deletes` passes the plan to `profile_delete_confirm.profile_changes`: a profile counts as removed when the plan deletes a top-level `profile_*` folder (prefix case-insensitive, as the sync whitelist), or deletes files inside one (a folder emptied around a protected file, §6.4), and the new backup has no entry of that exact name. A root file op (`rmf PROFILE_INFO.TXT` replaced by the model's `profile_info.txt`, a stray `profile_notes.txt`) is not a profile folder and asks nothing. Edits inside a kept profile and new profiles alone ask nothing. When something is removed, Save asks Yes/No ("Delete profiles?", warning icon, **No** is the default button so Enter does not delete) listing the removed names (cut at 12 with "...and N more"), naming the target ("duckyPad", or "folder" in local-folder mode). A rename is planned as delete + create; the names cannot be paired cheaply, so when the plan also adds profiles the text lists them and says that a renamed profile shows up this way.

- **Yes**: `file_sync.apply_sync(plan, ...)` runs the plan unchanged, then the usual eject/reset/mirror tail.
- **No**: status "Save cancelled"; no device write, no eject or reset, no HID mirror refresh, and `AppState.session.skipped_on_load` releases nothing. The new backup is already written by then and is kept: the plan compares the device with that backup, so it must exist before the question, and it holds exactly the edits the user is keeping in the app. A Pro that Save had to switch into USB mass storage for this plan stays mounted, as after Connect. The §6.7 question is not asked.
- **Known, accepted behaviour** (owner decision): the once-per-load notice of §6.4 is shown before this question, so a No uses it up: the next Save of the same load does not show it again, although nothing reached the device. The protection itself does not depend on the notice: every later Save still keeps the skipped paths.

### 6.6 Back up the device before the sync (guardrail)

After the plan (and the §6.5 and §6.7 questions, if any) and before the first device write, `save_flow.back_up_device` copies the sync's device root (`plan.device_root`, i.e. `AppState.session.root_path`) to `profile_backups/<backup name>_device_before_save/`, next to the new backup of the same Save (`device_backup.free_device_backup_path`; the name is `profile_store.make_backup_dir_name` plus the suffix). Each Save gets its own new backup folder: `save_flow.make_backup_dir_name` moves to the next second no folder has (B179). When the device copy's name is still taken, it goes to `<backup name>_2_device_before_save/` (then `_3`, ...) instead of failing. The status line shows "Backing up current profiles..." meanwhile. The source per mode:

- duckyPad Pro (USB mass storage): the mounted drive.
- duckyPad 2020 (HID): the `hid_dump` mirror, i.e. the card as dumped at Connect, or as `refresh_hid_mirror` left it after the last Save. It is not read from the card again, but it follows every HID op (B119). A file whose op failed has unknown content on the card, so the mirror has a placeholder there. The copy leaves such a file out (B148, `stopped_save.is_placeholder`); the old version is in the copy that the failed Save made.
- Local folder: the folder.

Only the top-level names the sync may touch are copied (`sync_plan.is_duckypad_file`: `profile_*`, `dpkm_*`, `config.txt`, `key*`, `profile_info.txt`, `user_header.txt`, nothing containing `keymaps`), each with everything inside it. So every file the sync can delete or overwrite is in the copy, including the paths a load skipped (B4, §6.4) and extra files inside profile folders (an rmdir removes them too). System entries at a drive root (`System Volume Information`, `$RECYCLE.BIN`, `.Trashes`, `.Spotlight-V100`, `.fseventsd`, other dotfiles) are never whitelisted and never copied. The device is only read.

If the copy fails (device root unreadable or disk full), Save shows "Could not back up the duckyPad before saving: <error>" ("folder" in local-folder mode, `device_backup.backup_failed_text`), sets "Save cancelled" and stops. No free name after 100 tries also stops it, with a text that says the files kept changing (§6.8); an existing copy is never merged into. There is no sync, no eject or reset, no HID mirror refresh, `AppState.session.skipped_on_load` releases nothing. The new backup and any partial device copy stay. A No in §6.5 stops before this step, so a cancelled Save makes no device copy.

### 6.7 Old key files of a reassigned key or an abandoned profile (B4)

The sync keeps every key file the load skipped (§6.4), for example `profile_X/key3-release.txt` and `key3-release.dsb` left on the card by an old key 3 that has no `z3` line in `config.txt`. If the user then assigns key 3 in the app, Save writes `z3`, `key3.txt` and `key3.dsb`, but no release files when the new key has no on-release script. The kept `key3-release.*` files would then belong to the new key, and the firmware may run the old on-release macro when it is released. The same happens with a profile folder that a stopped Save left (B114): when the user makes a profile of that name with fewer keys, Save lists the folder and the firmware runs the abandoned keys too.

After the §6.5 question (if any) and before the device backup of §6.6, `save_flow.ask_stale_key_files` calls `stale_key_files.find_stale(protected, plan.device_root, plan.model_root)`. A file is stale when all of these hold:

- it is protected: listed directly (`profile_X/key<N>[-release].txt/.dsb`), or inside a protected profile folder (one not in `profile_info.txt`) that the new model tree also has, because the user made a profile of that name;
- it is a `key<N>`, `key<N>-release` `.txt` or `.dsb` file and is still on the device root of this Save (Pro drive, 2020 `hid_dump` mirror, local folder);
- the new model tree holds key N in the same profile folder (`key<N>.txt` or `key<N>.dsb`), or the whole folder is protected (then any key number counts, because the firmware runs every `key<N>.dsb` in it);
- the new model tree does not hold that file itself. A file the model writes is overwritten by the sync and then released (`LoadReport.released_by`, §6.4), so it is never asked about.

A stale file that is a symlink never gets this far: `save_scope.SaveScope` counts these files as ones Save could delete, so Save refuses them (B110): before it writes anything for a local folder or HID mirror, and for a Pro after the new backup and before anything reaches the drive.

Files the user already kept since the last load (`AppState.session.skipped_on_load.kept`) are left out. When any remain, Save asks Yes/No ("Delete old key files?", warning icon, **No** is the default button) with one line per profile, key and kind, for example `Profile X, key 3: old on-release macro (key3-release.dsb, key3-release.txt)` ("old macro" for `key<N>.txt/.dsb`), cut at 12 with "...and N more", naming the target ("duckyPad", or "folder" in local-folder mode).

- **Yes**: `stale_key_files.release` removes those paths from the protected set (a protected folder is replaced by its other entries on the device, each still protected) and Save plans the sync again with the smaller set, so the new plan deletes the stale files and nothing else that was protected. The device backup of §6.6 then runs on the same device root before any device write, so the deleted files are in `<backup name>_device_before_save/`. Exception (B148): a file whose content the 2020 mirror lost when an earlier Save stopped is a placeholder and is in no new copy. The question names such files and points to the copy that the stopped Save made first. After a finished sync `AppState.session.skipped_on_load.synced(backup, deleted)` drops them from the report, and on HID `refresh_hid_mirror` gets the smaller set, so the mirror does not get them back. A failed sync releases nothing: the next Save asks again.
- **No**: the files stay on the device. `AppState.session.skipped_on_load.keep(paths)` records the answer, so later Saves of the same load do not ask about these paths again; a file that becomes stale later (another key reassigned) is still asked about. The next load (Connect or opening a folder) forgets the answers.

Both questions come before any device write: a No to §6.5 cancels the Save before this question, and this question never cancels the Save. The same flow runs for USB mass storage, HID and local-folder mode. Not covered: key files whose name is not lower-case `key<N>` (the load lists them as unrecognized and they stay protected), and files in sub-folders of a profile (the sync never deletes those).

### 6.8 Files changed on disk outside the app (dpc-267)

For a local folder and a pad copy, Save asks before it replaces, deletes or brings back a profile file that was edited, added or deleted on disk (by an editor, or Git in a terminal) since the app last read or wrote it. `Session.disk` holds the digest of each file as of the last load (`LoadedTree.files`) or Save. After every other question, `disk_guard.back_up_and_confirm` reads the folder again and compares the files the plan touches, then runs the device backup (§6.6) and reads the folder once more. A file has one record whatever the case of its name (`file_key`), so a profile renamed from `Coding` to `coding` keeps no old record.

- **Overwrite**: the folder backup of §6.6 keeps the files as they were at the answer, then Save goes on. A file that changed while the question was open or while the backup was made is asked about again, and the folder is backed up again (`<name>_2_device_before_save`), so the version Save overwrites is in a backup.
- **Cancel save** (the default button, also when the window is gone): status "Save cancelled", nothing in the folder changes. A backup made before the answer stays. The next Save asks again.
- **Asks nothing**: a file the plan leaves alone, a file that now equals the model, a change of line endings only (CRLF or LF), `.dsb` and `.sps` files, hidden files, and what the app wrote itself, also in a Save that stopped between two files.
- A change that Save did not touch stays unknown to the app, so the Save that would touch it asks.

A file that a stopped Save left half written (a full disk) is as neither the app nor another program made it, so the next Save asks about it too.

An edit made after the last check, in the moment before the sync writes that file, is not seen. A connected duckyPad is not checked.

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
- "Backups" (`open_app_folder` with `folder` `backups`, the core's `operations.Operations`): info box "All your backups are here! Copy back to SD card to restore" (`operations.BACKUPS_TEXT`), then opens the folder (`backup_folder.open_backup_folder`: `open` on macOS, `xdg-open` on Linux, `web_links.open_url_safe` (`webbrowser.open`) on Windows).
- Restore is manual: copy a backup to the SD card, or Connect -> no device -> choose the backup folder (local-dir flow; but note that Save then syncs **into that backup folder in place**).

## 8. Import and export

**Import** (`import_profile`: `save_flow.import_profile`, with the core's Save ports wrapped by `offload.offload_save`; logic in `profile_transfer.import_profile_zip`):

1. With 63 profiles already (B106; 31 on a 2020, B103), Import shows `save_flow.import_full_text` and stops (B12). Otherwise an info box "Select a duckyPad_Profile.zip file", then the file dialog; `shared.unzip_to_own_directory(file, temp_dir)` (resets `temp_dir`; limits 256 entries, 1 MB/file, 10 MB total; path-traversal check, a `commonpath` containment test (B39), `shared.is_safe_path`). Errors -> `ProfileImportError` ("Import Failed: ..." for the errors in `profile_transfer._UNZIP_ERRORS`, any other error propagates, B97; "Profile not found" when no `profile*` folder exists).
2. `shared.get_profile_dir` takes the first directory (in `os.listdir` order) whose name starts with `profile`.
3. `profile_reader.import_profile_single` (a zip has the Pro layout for both models); `model_fit.import_refusal` refuses a zip whose comment, written by Export, names the other model, and on a 2020 an unmarked zip with a key a 2020 lacks (dpc-7yv); name None -> "Invalid Profile" (practically unreachable, since step 2 already requires the `profile` prefix).
4. `AppState.session.profiles.append`, one undo step "import profile". B12: a profile whose name clashes with one in the list (ignoring case and trailing dots/spaces, `profile_names.is_name_taken`) is not appended, with `save_flow.IMPORT_CLASH_TEXT`. A name over 15 bytes is accepted, so that it can be renamed; Save refuses it until then (B105). Dots and spaces at the end of the name are dropped, and a name of nothing else is refused with `save_flow.IMPORT_NO_NAME_TEXT` (B120).

**Export** (`export_profiles`: the page picks the profiles, the core runs `export_flow.save_and_zip`):

1. The page's profile picker sends the rows; without a `folder` the core asks `askdirectory` ("Export Location"); Cancel does nothing.
2. `export_flow.save_and_zip` waits for a running startup stdlib fetch, as Save does (§6). Then `save_flow.save_profile_to_temp_dir`: a name that ends in a dot or a space is refused with `untrimmed_names_text` (B120); then `rmtree(temp_dir)` and `save_everything(temp_dir, DuckyPadDevice with device_type forced to dp24)` for **all** profiles; a compile error in any profile blocks the export ("Profile Export Failed"); every `profile.path` now points into `temp_dir`.
3. `profile_transfer.zip_profiles`: `duckyPad_Profile_<name>.zip` per selected profile, then "Export Complete!" with an offer to open the folder.

## 9. Multiple devices

- Scan sorted by serial (`hid_common.scan_duckypads`); 2 or more asks the page to pick one (a `Question` with `DeviceChoice` rows, `fw_label.device_choice`) listing model, serial and firmware.
- Only one device is edited at a time; `AppState.session.device` is overwritten on each Connect.
- Reset rescans and matches by serial (`hid_op.duckypad_hid_sw_reset`). The Pro's firmware puts only the low 16 bits of the serial in the MSC label (B45), so two Pros sharing them would be ambiguous. `DUCKYPAD_MS_MOUNTPOINT` overrides the label for every device.

## 10. Where errors are swallowed

| Location | Behaviour |
|---|---|
| `ds_stdlib.fetch_update`; `startup_checks.load_stdlib` | Network and file errors returned as `stdlib_fetch_result` and logged; `load_stdlib` then keeps the cached stdlib |
| `background.BackgroundCalls.start` | Any exception of a startup call is printed by `threading.excepthook`: the cached stdlib stays, or the app label shows "Unknown" |
| `check_update.get_pc_app_update`, `check_update._check_firmware` | Network and payload errors (`NetworkError`, `ValueError`, `LookupError`, `TypeError`, `AttributeError`) logged -> 2 ("Unknown") |
| `hid_common.get_all_dp_info`, `hid_common.scan_duckypads` | Non-OK (BUSY/ERROR/EOF) devices skipped; scan exception -> `None` |
| `hid_common.duckypad_sync_rtc` | RTC reply printed, not checked (HID file op replies are checked, B9) |
| `profile_reader._read_config` | Config parse stops at the first bad line. A missing file loads as an empty profile; one that cannot be read is a `ProfileLoadError` (B172) |
| `profile_reader.get_script` | Missing script -> `""`. An unreadable one raises and the key is left out of the model and protected from the sync, logged at WARNING (`profile_reader._read_script_or_none`, B57) |
| `profile_store.read_user_header`, `profile_store._load_user_header`; `connect_flow.select_root_folder` | A missing header loads empty, and an unreadable one loads empty, is logged and is protected through the load report (B16) |
| `connect_flow._show_first_profile` (`ui_ports.GRID_ERRORS`: `LookupError`, `TypeError`, `ValueError`) | Selecting or showing the first profile after a load fails: the error goes to the console (`select_root_folder: ...`) and the load still counts. Other errors propagate |
| `compile_service.compile_all_scripts` (`_error_text`, `compile_save_listing`) | The Save dialog names the line and the compiler message (B21, B63); "Compile failed" only when the compiler gives no message |
| `profile_store._key_configs`, `profile_store._write_profile` | 2020-unmappable keys skipped (Save asks about them first, B69; only a hand-edited zip brings one in, dpc-a9w) |
| `save_flow._ready_target` | B175: a Pro's drive is always looked up again by label (`msc_drive`, no reboot while it is mounted) and Save uses the path it finds, so another drive at the old Windows letter is never the target. B18: a gone Pro drive is remounted and Save uses the returned path; a remount timeout or a gone local folder / HID mirror cancels Save with an error dialog (`DRIVE_TIMEOUT_TEXT` / `TARGET_GONE_TEXT` / `MIRROR_GONE_TEXT`) before any device write. The first two say to press Save again, the last how to keep the edits over the Connect a 2020 needs (B142) |
| `save_flow._same_target` | B189: after the last question and before the device backup, a Pro's drive is looked up by label again (`msc_drive`); at another path, or gone, Save stops with `DRIVE_CHANGED_TEXT` before anything reaches the Pro or the drive now at its path. A local folder and the HID mirror are not looked up |
| `save_flow.save_click` | Sync/eject/reset `DuckypadError` (with `HidRequestError`, a HID path with a character above 255, B74) / `OSError` (with a HID path over 55 characters) other than `DeviceError`, `MirrorUpdateError`, `SyncDeleteError` and `EjectTimeoutError` shown in a `showinfo` with `save_errors.save_failed_text(e)`, traceback on the console (`DeviceError`, B9, `MirrorUpdateError`, B119, and `SyncDeleteError`, B56, set the status to "Save failed" and show a "Save failed" error dialog with `save_errors.save_failed_text(e)`); any other error propagates |
| `hid_op.eject_drive` | macOS, Linux: a missing tool or a non-zero exit of the unmount is logged at WARNING when the drive was flushed before (B174). Windows: so is a drive that was flushed but not dismounted (B76). Save goes on with the reboot and "Done!". An eject that still runs after 30 s is not swallowed: `EjectTimeoutError`, status "Saved, but not ejected", warning "Do not unplug yet", no reboot (§6.3) |
| `shared.delete_path` | Ignores errors. The sync's copies and deletes on the device do not use it (B56); `profile_store` uses it for old key files, and `file_sync.refresh_hid_mirror` for the old and the failed `hid_dump` mirror |
| `dp20_dumpsd._read_misses` | Fetches `profile_info.txt`, then `user_header.txt` through `dp20_dumpsd._dump_optional_file`, which skips the header when the card has none (B15) |

## 11. Push from the command line (F13, `dpconfig.entrypoints.cli.push.push`)

`python -m dpconfig.entrypoints.cli push <folder>` (from `src/`, with `uv run`) is Connect, then Save, with the profile folder as the model and no window.

1. Load the folder (`profile_store.load_tree` through `ConnectDeps.load_tree`). A missing folder, a `ProfileLoadError`, no profile in it, an unknown `--model`, a `--profile` the folder lacks, `--to-folder` without `--model` or not a folder, a folder or `--to-folder` that says it is for another model than `--model`, a `--folder-model` that the folder contradicts (dpc-7yv), and a folder load that left out a key, a profile folder or a line (anything in its `LoadReport` but a `SkipReason.UNRECOGNIZED` path) without `--allow-skipped` stop the push before any device step (exit code 2).
2. Connect exactly as §2, with headless ports (`cli.headless`): the scan keeps only the duckyPads that `--model` and `--serial` allow; several left is an error, never a pick; a single one of another model than the folder is for is refused right there, before its USB storage mode or SD dump; none, or a failed scan, answers Cancel to the "not found" question, so a push never falls back to a folder; the firmware gate refuses a firmware outside the window (its "see how to update" question answers Cancel), also with `--yes`. A Pro is put in USB storage mode and its drive is loaded, a 2020's SD card is dumped. With `--to-folder <dir>` the target is that folder instead, loaded as §3 with the model from `--model` and no question; it also loads without a `profile_info.txt`, so a push can complete one that stopped (dpc-3tz).
3. Load the folder again as the model it is for (`--folder-model`, else what the folder says, else the target's; a 2020 refuses a key past 15) and check its `LoadReport` again, as in step 1 (a 2020 target loads it in another layout). Log every path and lost line the app does not read as "not pushed". The folder's profiles replace the model's; its user header too, also an empty one, unless its `user_header.txt` is missing or unreadable (then the target's stays). The target's load report stays, so the paths that load skipped stay protected (B4, §6.4). With `--allow-skipped`, the folder's skipped key files (each with its key's other three files) and profile folders are added to that report, so Save keeps the target's copies.
4. Load the cached stdlib (no fetch), then `save_flow.save_click` as §6, with `profile_name=--profile`. Every question that guards data (§6.5 profile deletes, §6.7 stale key files, §6.4 folders that were not loaded, dropped keys of B69) is refused without `--yes`: No, or for the stale key files question a `ChoiceUnansweredError`, since its No goes on writing (D17); either way Save is cancelled before any device write. With `--yes` each is answered Yes. The skipped-items notice and every message go to the console.
5. Exit code 0 only after "Done!" (then the backups are pruned as §7); 1 for a push that stopped (a refused question, an error dialog, no target loaded, the eject warning), listing the refused questions.

## 12. Firmware update (F17, the new app's button and `flash`)

This section is what the flash does to the loaded session in the new app (`core_process.operations.Operations.flash_firmware`).

1. The flush runs first, as for every operation, so the unsaved check below sees every edit.
2. The target is the connected duckyPad (model and serial) while one is connected, else the one the scan finds. A connected pad that is gone is refused by name, also with another pad plugged in; nothing is written.
3. Before the first write to the connected Pro, with unsaved changes: "Unsaved changes" (`firmware.UNSAVED_TEXT`). No writes nothing and changes nothing. While a pad copy is open (F8), the editor holds no pad, and the same question is asked before the first write to any pad when the copy has unsaved edits (`firmware.COPY_UNSAVED_TEXT`, owner decision 2026-12-16); Yes flashes and leaves the copy, its edits and Save as they were.
4. Once the copy to the connected Pro's card started, whether the flash then ends well or not, the grid resets as after a failed Connect (`CoreGrid.ui_reset`, `State.editable` False). The profiles stay loaded; every edit, Import and Export is refused, and Save shows `operations.NOT_SAVABLE_TEXT` and writes nothing, until the next Connect or folder load. The firmware label reads "Firmware: Unknown". Reason: Save finds a Pro's drive by its label and checks no firmware, so without this a Save after a flash to a firmware outside the window would write bytecode compiled for the old one.
5. A flash that wrote nothing (a refusal, a No, a 2020's manual steps, a failure before the copy) or one with no pad connected leaves the profiles, the connection, the label and Save as they were (the label goes after a write to an unconnected pad).

## 13. Deploy (F8, `deploy_flow.deploy`)

Deploy writes the open pad copy to its pad. The core's `pad_copies.PadCopies.deploy` runs it after the flush, with the stages of `push` (`push_stages.prepare` and `push_stages.write`) and the core's own dialogs and status ports, so every guard of §6 runs once, in today's order.

1. No open copy, a copy whose files did not load after a pull (`Session.saved` is None), a copy whose `pad.json` is missing or unreadable, or one not linked to a pad: an error (`deploy_flow.NO_COPY_TEXT`, `deploy_flow._NOT_LOADED_TEXT`, `deploy_flow._UNREADABLE_TEXT`, `deploy_flow.NOT_LINKED_TEXT`) and nothing is written.
2. With unsaved edits, Deploy saves the copy first (§6, a pad copy). A Save that does not end in "Done!" stops Deploy before the pad.
3. Wait for a running stdlib fetch (`startup_checks.finish_stdlib_fetch`).
4. `push_stages.prepare`: load the copy, then Connect with the scan limited to the copy's model and serial. No match: "Connect failed" with "Connect <pad name> to deploy." (`pad_copies.PadNotConnectedError`) and nothing is written. The firmware gate runs at every Deploy. The pad's tree loads with its load report, so its skipped paths stay protected (B4).
5. The pad as loaded is compared with L. The profiles that differ are listed first in the Save preview: "Changed on the duckyPad since your last Deploy" (`SavePreview.pad_changed`). The preview, titled "Deploy these changes?", shows when "Show Deploy preview" is on or when that list is not empty.
6. `push_stages.write`: `save_flow.save_click` on the pad with the copy as the model and the selected profile as `profile_name`. "Delete profiles?" (§6.5) is asked here; so are the stale key files question, the device backup and the rest of §6.
7. After "Done!" (or "Saved, but not ejected"), `pad.json` gets the new L: the copy's digests, the time and the backup name. The Deploy line reads "On the pad".
8. A Deploy that stopped after the sync started (`save_flow` left the target unknown) sets L to interrupted, so the next Connect asks (§2.1, case D). A Deploy that stopped before the sync leaves L as it was.
9. The editor stays on the copy. Deploy never loads the pad into the editor.

Deploy is offered while a linked copy is open and loaded (`State.editable`) and its pad is connected. Otherwise the button and the palette command are off, and the button's tooltip says why. An opened folder has no Deploy: Import it into a pad copy, or use `push`.
