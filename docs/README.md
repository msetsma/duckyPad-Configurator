# duckyPad Configurator: engineering documentation

This folder documents how the duckyPad Configurator works today. It was written by reading the code (snapshot: branch `docs/audit-repo-architecture`, commit `e8d5d58`, app version string `4.0.2`). It describes behaviour as implemented, including bugs. Line citations are `file:line` relative to `src/` unless another directory is named. Anything not verifiable from this repo (mostly firmware behaviour) is marked **UNCERTAIN**.

## Index

| Doc | What it covers |
|---|---|
| [architecture.md](architecture.md) | Module map, dependency graph, star-import web, runtime model (single Tk thread), global state |
| [data-model.md](data-model.md) | `dp_key` / `dp_profile` / `dp_type` (`device_model.DuckyPadDevice` since step L1a) / `dp_file_op`, key-slot index space, SD card layout, `config.txt` grammar, 2020 vs Pro key mapping |
| [device-protocol.md](device-protocol.md) | USB HID enumeration, 64-byte report format, opcode table, SD dump, file write, MSC (mass storage) mode, OS quirks |
| [duckyscript-compiler.md](duckyscript-compiler.md) | duckyScript language as implemented (incl. key-code table and reserved names), preprocess -> Python -> `ast` pipeline, codegen, instruction set, memory map, `.dsb` format, optimizer |
| [user-flows.md](user-flows.md) | Launch, Connect, load, edit (incl. script-editor gotchas, §4.1), live syntax check, Save (compile + backup + diff sync), backups, import/export, with sequence diagrams |
| [build-and-release.md](build-and-release.md) | Running from source on Windows, dependencies, PyInstaller builds, versioning, update checks, repo scripts, git history |
| [tech-debt.md](tech-debt.md) | Ranked bugs and risks (B1..B66) with citations, refactor seams, suggested safe refactor order, test gap, deferred features |
| [step7-ui-split-plan.md](step7-ui-split-plan.md) | Step 7 (UI split): end-state modules, PR-sized slices 7.1..7.12, slice specs, owner decisions, review corrections |
| [step-l-layered-layout-plan.md](step-l-layered-layout-plan.md) | Step L (after step 7, before step 8): move `src/` into a domain / adapters / service_layer / entrypoints package; blockers, slices L0..L6, open questions |
| [../tests/README.md](../tests/README.md) | Test suites, golden files, regeneration rules, hardware and local-only tests |

## System overview

The Configurator is a single-process Python 3 / Tkinter desktop app (`src/duckypad_config.py`, 2010 lines on branch `refactor/extract-core`, which had no `main()`; since step 7.10 it has a real `main()`) that edits the macro profiles of two macropads: the original **duckyPad (2020)**, 15 keys, and the **duckyPad Pro (2024)**, 20 keys plus 2 rotary encoders and up to 4 expansion modules. Profiles live as plain text files on the device's SD card (`profile_info.txt`, `profile_<name>/config.txt`, `key<N>.txt`). On Save, the app compiles each key's **duckyScript** source into **DSVM bytecode** (`key<N>.dsb`) with a compiler vendored from the `duckyPad/DuckStack` repo. It writes a complete timestamped backup tree to the user's app-data folder (`save_everything`, `duckypad_config.py:895`, which calls `profile_store.write_profile_tree`), diffs that tree against the device's current files by MD5 (`sync_plan.get_file_sync_ops`, `sync_plan.py:194-204`; since step L1d `sync_scan.get_file_sync_ops`, which plans with the pure `sync_plan.plan_sync_ops`; only names matching `DUCKYPAD_FILE_WHITELIST`, `sync_plan.py:35-37`, and only the root plus one directory level are compared), and applies only the differences, plus a delete of `state.sps` in every profile folder touched (`sync_plan.get_remove_sps_ops`, `sync_plan.py:207-223`). A Pro is reached by rebooting it into **USB mass-storage mode** and copying files to the mounted drive; after the copy the app ejects the drive and sends a plain HID reset (`duckypad_config.py:924-928`). A 2020 is reached purely over **USB HID**: its SD card is first dumped to a local mirror (`hid_dump/`), and changes are written back file by file with HID file commands (`file_sync.duckypad_file_sync_hid`, `file_sync.py:20-31`, executor `sync_exec.apply_ops_hid`); after that the app resets the device and replaces `hid_dump/` with the new backup tree (`duckypad_config.py:929-932`). A third mode, **local folder** (`connection_type = local_dir`, `duckypad_config.py:581`), is used when no device is found or the user picks a folder: Save then syncs the backup into that folder with plain file copies (`file_sync.duckypad_file_sync`, `file_sync.py`). The device firmware (not in this repo) runs the `.dsb` files in its stack VM.

Startup and connect in brief: on branch `refactor/extract-core` the module built the whole Tk UI at import time, ensured and refreshed the stdlib (`duckypad_config.py:309-311`) and checked GitHub for an app update (`duckypad_config.py:1790`); since step 7.10 importing it builds nothing, and `main()` runs `start_gui()`, which loads the stdlib and then builds the window with `ui_app.build_app`, whose footer runs the update check (launch flow in `user-flows.md`); there is no threading anywhere in `src/`. Connect (since step 7.6 `connect_flow.connect_button_click`, `connect_flow.py:148-252`, behind the GUI wrapper `duckypad_config.connect_button_click`; a Connect that loads nothing restores the previous target, B6) scans HID, checks the firmware is within `3.0.0`..`3.10.0` (`duckypad_config.py:264-267`), syncs the RTC, then takes the Pro or 2020 path above. Profiles loaded from a 2020 layout are remapped into Pro slot order (`key_layout.dp20_keylist_to_dp24`, `key_layout.py:39-52`, called from `profile_store.load_tree`) and mapped back on save (`key_layout.get_appropriate_key_index` with `DP24_TO_DP20_LOOKUP_1IDX`, `key_layout.py:20-36`). The two paragraphs above cite branch `refactor/extract-core`; the rest of this folder cites `e8d5d58` unless a doc says otherwise.

## Top-level architecture

```mermaid
flowchart LR
    subgraph PC["PC: duckypad_config.py (single Tk thread)"]
        GUI["Tk GUI<br/>widgets + event handlers<br/>duckypad_config.py"]
        MODEL["In-memory model<br/>APP_STATE.profiles: list of dp_profile<br/>each keylist[68] of dp_key<br/>duck_objs.py"]
        COMP["DSVM compiler<br/>dsvm_preprocessor, dsvm_ds2py, ast.parse,<br/>dsvm_optimizer (AST), dsvm_myast walk,<br/>dsvm_optimizer (asm), dsvm_make_bytecode"]
        STD["stdlib + user header<br/>ds_stdlib.py (GitHub fetch, 12 h cache)<br/>user_header.txt"]
        BK["Backup tree<br/>app-data dir (Windows: APPDATA/dekuNukem/duckypad_config)<br/>profile_backups/duckyPad*_backup_TS/"]
        DIFF["Diff + sync planner<br/>sync_scan.py (tree reads, MD5),<br/>sync_plan.py (pure planner, whitelist),<br/>sync_exec.py, file_sync.py"]
        HID["HID layer<br/>hid_common.py, hid_op.py,<br/>dp20_dumpsd.py"]
        UPD["Update checks<br/>check_update.py (GitHub API),<br/>version_order.py (version keys)"]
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
    SD -->|"Pro load: build_profile on drive"| MODEL
    LOCAL["Local folder<br/>(connection_type local_dir)"] -->|"build_profile"| MODEL
    DIFF -->|"local_dir: shutil.copy"| LOCAL
    FW <--> SD
    UPD --> GUI
```

## Glossary

| Term | Meaning |
|---|---|
| **duckyPad** | Family of open-source macropads by dekuNukem. Keys run duckyScript macros. |
| **DP20 / duckyPad 2020 / "OG"** | Original model, 15 keys (3x5). Model byte `20` (`DP_MODEL_OG_DUCKYPAD`, `hid_common.py:110`, in `device_model.py` since step L1a; read from `hid_msg[6]`, `hid_common.py:38`), USB PID `0xd11c` (`dp20_pid`, `hid_common.py:5`). Accessed over HID only (`connection_type = hidmsg`). |
| **DPP / DP24 / duckyPad Pro** | 2024 model, 20 keys (4x5), 2 rotary encoders, expansion modules. Model byte `24` (`DP_MODEL_DUCKYPAD_PRO`, `hid_common.py:111`, in `device_model.py` since step L1a), PID `0xd11d` (`dpp_pid`, `hid_common.py:6`). Both share VID `0x0483` (`hid_common.py:16`); on Windows only the interface with `usage == 58` is used (`hid_common.py:18`). Accessed as a USB mass-storage drive (`connection_type = usbmsc`). Internally the code calls it `dp24`. |
| **duckyScript (DS)** | Macro language derived from the USB Rubber Ducky language, extended (variables, IF/WHILE, functions, OLED, LEDs). Version 3 here (`dsvm_make_bytecode.py:17-20`). See [duckyscript-compiler.md](duckyscript-compiler.md). |
| **DSVM** | duckyScript Virtual Machine: the stack VM in the firmware that executes compiled bytecode. Bytecode version `DS_VM_VERSION = 2` (`dsvm_make_bytecode.py:35`). |
| **`.dsb`** | duckyScript binary: compiled bytecode file, one per key and per press/release (`key<N>.dsb`, `key<N>-release.dsb`; `duckypad_config.py:996-999`). `key<N>.dsb` is always written; the release `.txt`/`.dsb` only when the release script is non-empty. Compiled size must be below `MAX_BIN_SIZE` (`dsvm_common.py:575`). |
| **DuckStack** | Upstream GitHub repo (`duckyPad/DuckStack`, folder `ds_compiler`) of the compiler. The `dsvm_*.py` files are copied from our fork `msetsma/DuckStack` (`resources/_pull_dsvm.py`), which adds our compiler fixes. |
| **Profile** | A named set of key assignments and colours; one folder `profile_<name>/` on the SD card. Up to 64 (`MAX_PROFILE_COUNT`, `shared.py:113`). `profile_info.txt` lists them as `<1-based index> <name>` lines (`duckypad_config.py:929`). |
| **Key / slot / switch** | One input that can carry a macro. In memory a profile has 68 slots (`MAX_KEY_COUNT`, `shared.py:114`): 20 switches (0-19), 6 encoder actions (20-25), 10 unused spare-GPIO slots (26-35), 32 expansion channels (36-67) (`shared.py:108-114`). The docstring at `shared.py:84-89` says expansion is 36 to 65, which disagrees with the computed 36-67. On disk keys are 1-based (`key1.txt`...); a 2020 uses `key1`..`key15` via `dp24_to_dp20_lookup_1idx` (`duckypad_config.py:865`). |
| **RE** | Rotary encoder (Pro only). Each has CW, CCW and push actions (slots 20-25). "Half-step" (`UPPER_HS 1`/`LOWER_HS 1` lines in `config.txt`, `duckypad_config.py:967-970`) is an encoder resolution setting. |
| **Expansion module / channel** | Add-on boards for the Pro; 4 modules x 8 channels = slots 36-67 (`shared.py:15-17`). |
| **On press / on release** | Each key has two scripts: `key<N>.txt` (press) and `key<N>-release.txt` (release) (`duckypad_config.py:977-978`). |
| **User header (UH)** | Shared duckyScript (`user_header.txt` at SD root) a key pulls in with the line `USE_UH` (`shared.py:119`). Written on Save only when non-empty, otherwise deleted (`duckypad_config.py:931-939`). Edited with the "Edit Headers" window. |
| **stdlib / DPDS** | duckyPad duckyScript standard library, downloaded from `duckyPad/DPDS-Standard-Library` (`releases/duckypad_stdlib_latest.txt`, `ds_stdlib.py:113`) and cached as `dpds_libs/dpds_stdlib_<unixtime>.txt`; re-fetched at startup only if the newest copy is at least 12 h old (`STDLIB_CHECK_INTERVAL_HOURS`, `ds_stdlib.py:114`), or on demand from the header window (`duckypad_config.py:1191`). If no copy exists, an embedded default (`default_stdlib_code`, `ds_stdlib.py:8-53`) is written first. Pulled in with `USE_STDLIB` (`shared.py:118`). |
| **MSC** | USB Mass Storage Class. The Pro reboots into it on HID command 20 (`HID_COMMAND_SW_RESET`) with `buf[3]=1` (`hid_op.py:27-29`); the app then polls up to `DUCKYPAD_MS_TIMEOUT` seconds (default 20) for a volume labelled `DP<model>_<XX><YY>`, i.e. `DP24_XXYY`, where XX/YY are `hid_msg[9]`/`hid_msg[10]` in hex (`duckypad_config.py:440-467`). Env var `DUCKYPAD_MS_MOUNTPOINT` overrides the label (`duckypad_config.py:214-215`). If the drive is already mounted no reboot is sent. Filesystem type (FAT) is UNCERTAIN: not stated in this repo. |
| **HID dump / `hid_dump/`** | Local mirror of a 2020's SD card, built by `dp20_dumpsd.dump_sd` (`dp20_dumpsd.py:69-135`), which wipes the folder, walks the card with `HID_COMMAND_DUMP_SD` (32), reuses file content from existing backups when the device-reported MD5 matches (`scan_md5`), and reads misses with `HID_COMMAND_OPEN_FILE_FOR_READING` (33) + `HID_COMMAND_READ_FILE` (11). It serves as the "device" side of the diff. |
| **`state.sps`** | A per-profile file written by firmware (contents UNCERTAIN, presumably saved VM/loop state). The configurator adds a delete of `state.sps` for every `profile*` folder that has any sync op (`get_remove_sps_ops`, `my_compare.py:168-180`; changelog 3.1.1, `duckypad_config.py:157-158`). |
| **`dp_type` / `DuckyPadDevice` / `APP_STATE.device`** | The object (`THIS_DUCKYPAD` before step 7.5a; class `hid_common.dp_type` until step L1a moved it to `device_model.DuckyPadDevice`, whose `str()` still starts `dp_type(`) holding the connected model (`device_type`) and access method (`connection_type`): `local_dir`=2, `usbmsc`=3, `hidmsg`=4, `unknown`=255 (`hid_common.py:113-124`). |
| **Backup** | Every Save writes a full copy to `profile_backups/duckyPad[_Pro]_backup_<YYYY-MM-DDTHH-MM-SS>/` (`make_backup_dir_name`, `duckypad_config.py:1024-1027`) under platformdirs `user_data_dir('duckypad_config', 'dekuNukem', roaming=True)` (`shared.py:22-25`; on Windows `%APPDATA%\dekuNukem\duckypad_config`). That copy is also the source of the device sync. |
| **ds_line** | Compiler's line object: `content`, `orig_lnum_sf1` (source line, 1-based; negative for imported lines), `py_lnum_sf1`, `indent_level`, `source_fn` (`dsvm_common.py:647-659`). Imported lines (UH/stdlib) are made negative by `flip_import_line_number` (`dsvm_make_bytecode.py:572-577`) at the start of each compile. The flip multiplies by -1 in place, so reusing one import dict for two compiles would flip the sign back. At `e8d5d58`, `compile_all_scripts` passed one dict to both the press and the release compile (`duckypad_config.py:895-903`), so release-script imports ended up positive again (B2). Since step 2, `compile_service._compile_line_objs` gives every compile its own `copy.deepcopy` of the import dict (built once per Save since step 6), so each compile flips a fresh copy. |
| **sf1** | "Starting from 1" (1-based) in variable names. |
