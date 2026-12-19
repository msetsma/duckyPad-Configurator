# duckyPad Configurator: engineering documentation

Current-code references name the module and symbol (for example `save_flow._ready_target`) or a file path; line numbers appear only for history and are at `e8d5d58`.

This folder documents how the duckyPad Configurator works (the new app's version is in `app/package.json`). It describes behaviour as implemented, including bugs. Paths are relative to `src/` unless another directory is named. Anything not verifiable from this repo (mostly firmware behaviour) is marked **UNCERTAIN**.

## Index

| Doc | What it covers |
|---|---|
| [architecture.md](architecture.md) | Module map, dependency graph, star-import web, runtime model (the core's flow thread, one worker job at a time, startup network calls on daemon threads), global state |
| [device-protocol.md](device-protocol.md) | USB HID enumeration, 64-byte report format, opcode table, SD dump, file write, MSC (mass storage) mode, OS quirks |
| [user-flows.md](user-flows.md) | Launch, Connect, load, edit (incl. script-editor gotchas, §4.1), live syntax check, Save (compile + backup + diff sync), backups, import/export, with sequence diagrams |
| [mcp-server.md](mcp-server.md) | Feature F4: the MCP server (`dpconfig.entrypoints.mcp_server`) an agent uses to compile duckyScript and read and write profile trees in local folders, never a device; how to run and register it, its tools and write rules |
| [device-test-session.md](device-test-session.md) | One ordered session of every check still owed a real duckyPad or the owner's machine: setup, steps, expected results, what each result closes |
| [logging.md](logging.md) | Feature F16: the log format, files and levels of the core process, `push` and the MCP server, Save step times, what never goes into a log |
| [firmware-update.md](firmware-update.md) | Feature F17: the `flash` command and the new app's firmware button, research, recovery, device checklist. Kept: `service_layer.flash` shows its recovery and DFU sections to users |
| [roadmap.md](roadmap.md) | Background of the F features (status and order are in beads), the dependency graph of work that can run side by side, next free feature ID |
| [testing.md](testing.md) | Source of truth for testing: the fast checks before each push, the big suites and release checks before a release |
| [plan-f24-ux-overhaul.md](plan-f24-ux-overhaul.md) | The proposed plan for F24, the UX overhaul: design steps D1 to D4 with owner gates, then PRs U0 to U8 with their order, files and verification |
| [plan-f8-offline-save-deploy.md](plan-f8-offline-save-deploy.md) | F8 design and step plan: the local pad copy, Connect, Save and Deploy, marks, owner decisions of 2026-12-15 |
| [tech-debt.md](tech-debt.md) | Background of the B bugs that are still open (status is in beads), bugs fixed in code that still owe a device test, open structural remainders, next free bug ID |
| [archive/](archive/) | History of finished work, not current guidance: [tech-debt-fixed.md](archive/tech-debt-fixed.md) (every fixed, closed or accepted bug, the finished refactor order, the old test-gap map) and the done plans of step 7 ([UI split](archive/step7-ui-split-plan.md)), step L ([layered layout](archive/step-l-layered-layout-plan.md)) and step 8 ([concurrency](archive/step8-concurrency-plan.md)). Read only when a task needs that history |
| [../tests/README.md](../tests/README.md) | Test suites, golden files, regeneration rules, hardware and local-only tests |
| [f2-new-ui/core-protocol.md](f2-new-ui/core-protocol.md) | F2 new UI: the message protocol between the Tauri shell and the bundled Python core, and its client rules. See the [Windows test build](../app/README.md#try-a-windows-test-build) to try local folders. |

## Stacked pull requests

Use a stack when one reviewable change depends on another. For example, a new core command and its protocol tests can form the first PR, with the React control that calls it in the second. Independent features each target `master` directly.

1. Open the first PR against `master` in `msetsma/duckyPad-Configurator`. Push every branch in the stack to `origin`.
2. Branch from the first PR's head for the dependent change. Open the second PR against that head branch. For more layers, repeat with the preceding branch as the base.
3. Use GitHub's offer to turn the PR chain into a stack. Check each layer's **Files changed** tab for only that layer's changes. If a lower layer changes, use **Rebase stack** when GitHub offers it and verify the affected layers again.

Landing a layer through GitHub's stack controls also lands its eligible predecessors. Select the bottom PR to land just the foundation. [GitHub's stacked PR reference](https://docs.github.com/en/pull-requests/reference/stacked-pull-requests)

## System overview

The Configurator is a desktop app, the new app in `app/` (a Tauri shell and a React page) over a Python 3 core process (`dpconfig.entrypoints.core_process`, started by the shell; [core-protocol.md](f2-new-ui/core-protocol.md)), that edits the macro profiles of two macropads: the original **duckyPad (2020)**, 15 keys, and the **duckyPad Pro (2024)**, 20 keys plus 2 rotary encoders and up to 4 expansion modules. Profiles live as plain text files on the device's SD card (`profile_info.txt`, `profile_<name>/config.txt`, `key<N>.txt`). On Save, the app compiles each key's **duckyScript** source into **DSVM bytecode** (`key<N>.dsb`) with a compiler installed from our fork `msetsma/DuckStack` (a fork of `duckyPad/DuckStack`). It writes a complete timestamped backup tree to the user's app-data folder (`save_flow.save_everything`, which calls `profile_store.write_profile_tree`), diffs that tree against the device's current files by MD5 (`sync_scan.get_file_sync_ops`, which reads both trees with `sync_scan.scan_trees` and plans with the pure `sync_plan.plan_sync_ops`; only names matching `sync_plan.DUCKYPAD_FILE_WHITELIST`, and only the root plus one directory level, are compared), and applies only the differences, plus a delete of `state_dpp.sps` in every profile folder touched (`sync_plan.get_remove_sps_ops`). A Pro is reached by rebooting it into **USB mass-storage mode** and copying files to the mounted drive; after the copy the app ejects the drive and sends a plain HID reset (`save_flow._reboot_device`). A 2020 is reached purely over **USB HID**: its SD card is first dumped to a local mirror (`hid_dump/`), and changes are written back file by file with HID file commands (`file_sync.duckypad_file_sync_hid`, executor `sync_exec.apply_ops_hid`); after that the app resets the device and replaces `hid_dump/` with the new backup tree (also `save_flow._reboot_device`). A third mode, **local folder** (`connection_type = local_dir`, set in `connect_flow`), is used when no device is found or the user picks a folder: Save then syncs the backup into that folder with plain file copies (`file_sync.duckypad_file_sync`). The device firmware (not in this repo) runs the `.dsb` files in its stack VM. The same core runs without a window as the `push` and `flash` commands, and the MCP server compiles and edits local profile folders. The Tk app (4.1.x) was removed on 2026-12-10.

Startup and connect in brief: the shell starts the core, which loads the cached stdlib and starts its fetch and the app update check on daemon threads (launch flow in `user-flows.md`); the blocking calls of Connect, Save, Import and Export run as one worker job at a time (`worker.JobRunner`), and Save and Export wait for that fetch through `startup_checks.finish_stdlib_fetch` (`background.BackgroundCalls`). The core runs one operation at a time and refuses edits meanwhile. Connect (`connect_flow.connect_button_click`, from the core's `operations.Operations`; a Connect that loads nothing restores the previous target, B6) scans HID, checks the firmware is within `3.0.0`..`3.10.0` (`fw_window.FW_WINDOWS`, compared by `fw_window.check` behind `fw_gate`), syncs the RTC, then takes the Pro or 2020 path above. Profiles loaded from a 2020 layout are remapped into Pro slot order (`key_layout.dp20_keylist_to_dp24`, called from `profile_store.load_tree`) and mapped back on save (`key_layout.get_appropriate_key_index` with `key_layout.DP24_TO_DP20_LOOKUP_1IDX`).

> [!NOTE]
> The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens.

> [!NOTE]
> Firmware forks: the firmware changes this app needs (F14, F3, and the unattended install for F17) are made in the owner's forks, not in this repo. The owner maintains them and writes their changes; the app-side work stays in [roadmap.md](roadmap.md).
>
> - duckyPad Pro: [msetsma/duckyPad-Pro](https://github.com/msetsma/duckyPad-Pro) (of `dekuNukem/duckyPad-Pro`), plan [`doc/fork_plan.md`](https://github.com/msetsma/duckyPad-Pro/blob/master/doc/fork_plan.md).
> - duckyPad 2020: [msetsma/duckyPad](https://github.com/msetsma/duckyPad) (of `dekuNukem/duckyPad`), plan [`firmware/fork_plan.md`](https://github.com/msetsma/duckyPad/blob/master/firmware/fork_plan.md).

## Top-level architecture

```mermaid
flowchart LR
    subgraph PC["PC: new app + core process (one flow thread, one worker job at a time)"]
        GUI["New app (app/)<br/>Tauri shell + React page<br/>JSON lines to the core"]
        MODEL["In-memory model<br/>AppState.session.profiles: list of dp_profile<br/>each keylist[68] of dp_key<br/>dpconfig/domain/duck_objs.py,<br/>read by dpconfig/adapters/profile_reader.py"]
        COMP["DSVM compiler<br/>dsvm_preprocessor, dsvm_ds2py, ast.parse,<br/>dsvm_optimizer (AST), dsvm_myast walk,<br/>dsvm_optimizer (asm), dsvm_make_bytecode"]
        STD["stdlib + user header<br/>dpconfig/adapters/ds_stdlib.py (GitHub fetch, 12 h cache)<br/>user_header.txt"]
        BK["Backup tree<br/>app-data dir (Windows: APPDATA/dekuNukem/duckypad_config)<br/>profile_backups/duckyPad*_backup_TS/"]
        DIFF["Diff + sync planner<br/>dpconfig/adapters/sync_scan.py (tree reads, MD5),<br/>dpconfig/domain/sync_plan.py (pure planner, whitelist),<br/>dpconfig/adapters/sync_exec.py,<br/>dpconfig/service_layer/file_sync.py"]
        HID["HID layer<br/>dpconfig/adapters/: hid_common.py,<br/>hid_transport.py, hid_find.py, hid_open.py,<br/>hid_op.py, dp20_dumpsd.py"]
        UPD["Update checks<br/>dpconfig/adapters/check_update.py (GitHub API),<br/>dpconfig/domain/version_order.py (version keys)"]
    end
    subgraph DEV["duckyPad device"]
        FW["Firmware<br/>(not in repo)<br/>DSVM interpreter"]
        SD["SD card<br/>profile_info.txt, user_header.txt,<br/>profile_X/config.txt, keyN.txt/.dsb"]
    end
    GUI <--> MODEL
    MODEL -->|"Save: compile every key"| COMP
    STD --> COMP
    COMP -->|"bin_array"| MODEL
    MODEL -->|"save_everything"| BK
    BK --> DIFF
    DIFF -->|"Pro: shutil.copy to mounted drive"| SD
    DIFF -->|"2020: HID file ops 14-19"| HID
    HID <-->|"64-byte HID reports, VID 0x0483"| FW
    HID -->|"2020 load: DUMP_SD (32) to hid_dump/"| MODEL
    SD -->|"Pro load: profile_reader.build_profile on drive"| MODEL
    LOCAL["Local folder<br/>(connection_type local_dir)"] -->|"profile_reader.build_profile"| MODEL
    DIFF -->|"local_dir: shutil.copy"| LOCAL
    FW <--> SD
    UPD --> GUI
```

## Glossary

| Term | Meaning |
|---|---|
| **duckyPad** | Family of open-source macropads by dekuNukem. Keys run duckyScript macros. |
| **DP20 / duckyPad 2020 / "OG"** | Original model, 15 keys (3x5). Model byte `20` (`device_model.DP_MODEL_OG_DUCKYPAD`; read from `hid_msg[6]` in `hid_common.make_dp_info_dict`), USB PID `0xd11c` (`hid_common.dp20_pid`). Accessed over HID only (`connection_type = hidmsg`). |
| **DPP / DP24 / duckyPad Pro** | 2024 model, 20 keys (4x5), 2 rotary encoders, expansion modules. Model byte `24` (`device_model.DP_MODEL_DUCKYPAD_PRO`), PID `0xd11d` (`hid_common.dpp_pid`). Both share VID `0x0483`; on Windows only the interface with `usage == 58` is used (`hid_common.get_duckypad_path`). Accessed as a USB mass-storage drive (`connection_type = usbmsc`). Internally the code calls it `dp24`. |
| **duckyScript (DS)** | Macro language derived from the USB Rubber Ducky language, extended (variables, IF/WHILE, functions, OLED, LEDs). Version 3 here (changelog at the top of `dsvm_make_bytecode.py` in the compiler fork `msetsma/DuckStack`). |
| **DSVM** | duckyScript Virtual Machine: the stack VM in the firmware that executes compiled bytecode. Bytecode version `dsvm_make_bytecode.DS_VM_VERSION = 2`. |
| **`.dsb`** | duckyScript binary: compiled bytecode file, one per key and per press/release (`key<N>.dsb`, `key<N>-release.dsb`; written by `profile_store._write_key_files`). `key<N>.dsb` is always written; the release `.txt`/`.dsb` only when the release script is non-empty. Compiled size must be below `dsvm_common.MAX_BIN_SIZE`. |
| **DuckStack** | Upstream GitHub repo (`duckyPad/DuckStack`, folder `ds_compiler`) of the compiler. The `dsvm_*` modules are installed from our fork `msetsma/DuckStack`, which adds our compiler fixes, as the package `duckstack-compiler` at a pinned commit. |
| **Profile** | A named set of key assignments and colours; one folder `profile_<name>/` on the SD card. Up to 63, or 31 on a 2020 (`profile_limit.max_profile_count`, B103, B106). `profile_info.txt` lists them as `<1-based index> <name>` lines (`profile_codec.format_profile_info`, written by `profile_store.write_profile_tree`). |
| **Key / slot / switch** | One input that can carry a macro. In memory a profile has 68 slots (`dp_constants.MAX_KEY_COUNT`): 20 switches (0-19), 6 encoder actions (20-25), 10 unused spare-GPIO slots (26-35), 32 expansion channels (36-67) (computed from the counts in `dp_constants`; `key_slots.SLOT_ORDER` holds the same ranges). On disk keys are 1-based (`key1.txt`...); a 2020 uses `key1`..`key15` via `key_layout.DP24_TO_DP20_LOOKUP_1IDX`. |
| **RE** | Rotary encoder (Pro only). Each has CW, CCW and push actions (slots 20-25). "Half-step" (`UPPER_HS 1`/`LOWER_HS 1` lines in `config.txt`, read and written by `profile_codec`) is an encoder resolution setting. |
| **Expansion module / channel** | Add-on boards for the Pro; 4 modules x 8 channels = slots 36-67 (`dp_constants.MAX_EXPANSION_MODULE_COUNT`, `dp_constants.CHANNELS_PER_EXPANSION_MODULE`, `dp_constants.EXP_BUTTON_START`). |
| **On press / on release** | Each key has two scripts: `key<N>.txt` (press) and `key<N>-release.txt` (release) (`profile_store._write_key_files`). |
| **User header (UH)** | Shared duckyScript (`user_header.txt` at SD root) a key pulls in with the line `USE_UH` (`dp_constants.USER_HEADER_SOURCE_TAG_NO_SPACE`). Written on Save only when non-empty, otherwise deleted (`profile_store._write_user_header`). Edited in the new app's header editor (the core's `StoreHeader`, `header_check`). |
| **stdlib / DPDS** | duckyPad duckyScript standard library, downloaded from `duckyPad/DPDS-Standard-Library` (`releases/duckypad_stdlib_latest.txt`, `ds_stdlib.stdlib_url`) and cached as `dpds_libs/dpds_stdlib_<unixtime>.txt`; re-fetched at startup only if the newest copy is at least 12 h old (`ds_stdlib.STDLIB_CHECK_INTERVAL_HOURS`) or stamped after now (B194), or on demand with "Fetch Latest" (`startup_checks.fetch_latest_stdlib`, `force_fetch=True`). If no copy exists, an embedded default (`ds_stdlib.default_stdlib_code`) is written first (`ds_stdlib.ensure_dpds_stdlib`). Pulled in with `USE_STDLIB` (`dp_constants.STDLIB_SOURCE_TAG_NO_SPACE`). |
| **MSC** | USB Mass Storage Class. The Pro reboots into it on HID command 20 (`hid_transport.HID_COMMAND_SW_RESET`) with `buf[3]=1` (`hid_op.duckypad_hid_sw_reset` with `reboot_into_usb_msc_mode`); the app then polls up to `DUCKYPAD_MS_TIMEOUT` seconds (default 20, `app_config.DEFAULT_MSC_TIMEOUT_S`) for a volume labelled `DP<model>_<XX><YY>`, i.e. `DP24_XXYY`, where XX/YY are `hid_msg[9]`/`hid_msg[10]` in hex (`drive_wait.msc_disk_label`; the wait is `drive_wait.msc_drive_path` over a frozen `drive_wait.MscWait`). Env var `DUCKYPAD_MS_MOUNTPOINT` overrides the label; both env vars are read by `app_config.AppConfig.from_env`. If the drive is already mounted no reboot is sent. Filesystem type (FAT) is UNCERTAIN: not stated in this repo. |
| **HID dump / `hid_dump/`** | Local mirror of a 2020's SD card, built by `dp20_dumpsd.dump_sd`, which wipes the folder, walks the card with `HID_COMMAND_DUMP_SD` (32), reuses file content from existing backups when the device-reported MD5 matches (`scan_md5.get_md5_dict`), and reads misses with `HID_COMMAND_OPEN_FILE_FOR_READING` (33) + `HID_COMMAND_READ_FILE` (11) (opcodes in `hid_transport`). It serves as the "device" side of the diff. |
| **`state_dpp.sps`** | The per-profile state file firmware 3.x writes (LOOP counts and the key colours scripts set). The configurator adds a delete of `state_dpp.sps` for every `profile*` folder that has any sync op (`sync_plan.get_remove_sps_ops`; upstream changelog 3.1.1). |
| **`dp_type` / `DuckyPadDevice` / `AppState.session.device`** | The object (`device_model.DuckyPadDevice`, whose `str()` still starts `dp_type(`) holding the connected model (`device_type`) and access method (`connection_type`): `local_dir`=2, `usbmsc`=3, `hidmsg`=4, `unknown`=255 (`device_model`). |
| **`DpFileOp`** | One planned sync operation (copy, delete, create or delete a folder). It is `file_op.DpFileOp`, whose `str()` still starts `dp_file_op(`. |
| **Backup** | Every Save writes a full copy to `profile_backups/duckyPad[_Pro]_backup_<YYYY-MM-DDTHH-MM-SS>/` (`profile_store.make_backup_dir_name`, called through `save_flow.make_backup_dir_name`) under platformdirs `user_data_dir('duckypad_config', 'dekuNukem', roaming=True)` (`shared.app_save_path`; on Windows `%APPDATA%\dekuNukem\duckypad_config`). That copy is also the source of the device sync. |
| **ds_line** | Compiler's line object (`dsvm_common.ds_line`): `content`, `orig_lnum_sf1` (source line, 1-based; negative for imported lines), `py_lnum_sf1`, `indent_level`, `source_fn`. Imported lines (UH/stdlib) are made negative by `dsvm_make_bytecode.flip_import_line_number` at the start of each compile. The flip multiplies by -1 in place, so reusing one import dict for two compiles would flip the sign back. Every compile flips a fresh copy: `compile_service.compile_save_listing` compiles each script with its own `copy.deepcopy` of the import dict (built once per Save), and `dsvm_make_bytecode._make_dsb` deep-copies the dict it is given as well. |
| **sf1** | "Starting from 1" (1-based) in variable names. |
