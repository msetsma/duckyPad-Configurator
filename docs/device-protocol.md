# Device protocol (USB HID and mass storage)

Paths are under `src/`. Firmware is not in this repo. Device-side semantics were first inferred from what the PC sends and expects; since step 5 the 2020 file-command and SD-walk rules are taken from the firmware source (dekuNukem/duckyPad `firmware/evo/Src/hid_task.c`, §3). Anything else is marked UNCERTAIN.

## 1. Files involved

| File | Role |
|---|---|
| `hid_common.py` | Enumeration, info query (opcode 0), `get_empty_pc_to_duckypad_buf`, `hid_txrx`, RTC sync (`0x1A`), `dp_type` (110-132; moved to `device_model.py` as `DuckyPadDevice` with `DP_MODEL_*` in step L1a) |
| `shared.py:121-135` (since step L1b `hid_transport.py:73-85`) | `HID_COMMAND_*` constants, `HID_READ_FILE_PATH_SIZE_MAX = 55` (the 64-byte HID buffer sizes `PC_TO_DUCKYPAD_HID_BUF_SIZE` / `DUCKYPAD_TO_PC_HID_BUF_SIZE` live only in `hid_common.py:29-30` since S1) |
| `hid_transport.py` | (step 5) One frame builder (`make_frame`, `text_payload`), `exchange` (write + read with a 5 s timeout), `request` (BUSY retry + status check); raises `domain_errors.DeviceError` subclasses |
| `hid_op.py` | SW reset / MSC reboot, drive find and eject, HID file write/delete/mkdir/rmdir (`do_hid_fileop`, through `hid_transport.request`) |
| `sync_plan.py` | Builds the op list (pure planner; was `my_compare.py` before S3; since step L1d `plan_sync_ops` reads no file and plans from a `TreeScan`) |
| `sync_scan.py` | (step L1d) Reads the two trees for the planner: `compare_dir`, MD5 `is_file_different`, `scan_trees`; `get_file_sync_ops` = scan, then `sync_plan.plan_sync_ops` |
| `sync_exec.py` | Executors: `apply_ops_msc` (file copy) and `apply_ops_hid` (HID ops, progress per op) |
| `file_sync.py` | Dispatches a Save by connection type; `duckypad_file_sync_hid` (plan + HID executor) |
| `dp20_dumpsd.py` | 2020 SD walk (`DUMP_SD`), file read (`OPEN_FILE_FOR_READING` + `READ_FILE`) |
| `scan_md5.py` | MD5 cache from recent backups |
| `duckypad_config.py` | Connect flow (544-598), MSC wait (440-467; since step 7.8 `ui_dialogs.msc_drive_path` behind the GUI wrapper), Save (1029-1051) |

Which transport is used for what:

| | duckyPad Pro (24) | duckyPad 2020 (20) |
|---|---|---|
| Discovery, firmware version, model, serial | HID opcode 0 | HID opcode 0 |
| RTC sync | HID `0x1A` | HID `0x1A` (UNCERTAIN whether 2020 firmware implements it; reply only printed) |
| Read profiles | USB MSC drive | HID `DUMP_SD` + file reads |
| Write profiles | USB MSC drive (`shutil`) | HID file ops 14-19 |
| Reboot after save | HID opcode 20 | HID opcode 20 |

## 2. Enumeration (`hid_common.py:5-25`, info query 35-71)

`get_duckypad_path()` filters `hid.enumerate()`:

| Filter | Value |
|---|---|
| Vendor ID | `0x0483` (STMicroelectronics) |
| Product ID | `0xd11c` (2020, `dp20_pid`) or `0xd11d` (Pro, `dpp_pid`) |
| `usage` | `== 58` (0x3A), **Windows only** |

On macOS/Linux every interface with a matching VID/PID is returned (may include keyboard/mouse interfaces that cannot be opened without permissions). Paths are de-duplicated with a set.

`get_all_dp_info()` (45-60) opens each path, writes a 64-byte buffer that is all zero except `buf[0]=5` (so opcode 0), reads 64 bytes, closes. A reply with `result[2] != 0` is skipped silently.

Info reply, decoded by `make_dp_info_dict` (35-43):

| Byte | Meaning |
|---|---|
| 0-1 | Not read (byte 0 is probably the report ID; UNCERTAIN) |
| 2 | Status: 0 OK, 1 ERROR, 2 BUSY, 3 EOF |
| 3, 4, 5 | Firmware major, minor, patch -> `fw_version "a.b.c"` |
| 6 | Model: 20 or 24 -> `dp_model` |
| 7-10 | Serial, uint32 big-endian -> `serial` `%08X` |

`scan_duckypads()` (62-71) returns `[]` if no paths, **`None` if any exception occurs** (one bad interface aborts the whole scan), else the list sorted by serial. The model is taken from byte 6, not from the PID.

### 2.1 After the scan (`duckypad_config.py:544-598`)

- 0 devices: "duckyPad not found!" dialog, then optional local-folder picker. Several devices: `ask_user_to_select_a_duckypad` list (477-509; since step 7.8 a wrapper over `ui_dialogs.pick_duckypad`).
- Firmware gate `is_dp_fw_valid` (`duckypad_config.py`; since step 7.7 `fw_gate.is_dp_fw_valid`, Tk-free, over `ui_ports.FwGatePorts`): Pro and 2020 both need `3.0.0 <= fw <= 3.10.0`. Since step 7.3 the window and the pure check live in `fw_window` (`FW_WINDOWS`, `check`, `FwStatus`; before that `MIN_/MAX_*_FIRMWARE_VERSION` and `FW_*` in `duckypad_config.py`); `is_dp_fw_valid` keeps the too-old / too-new dialogs. An unknown model returns `FwStatus.UNKNOWN` without a dialog, which also aborts the connect.
- `duckypad_sync_rtc(hid_path)` (580), `time.sleep(0.1)`, then branch on `dp_model`: 24 -> MSC (§6), 20 -> HID dump (§5).

`dp_type` state (`hid_common.py:113-123`; since step L1a `device_model.DuckyPadDevice`, same fields), held in `THIS_DUCKYPAD` (since step 7.5a: `APP_STATE.device`):

| Field | Values |
|---|---|
| `device_type` | `dp20 = 20`, `dp24 = 24`, `unknown = 255` |
| `connection_type` | `local_dir = 2` (set at connect start, 546), `usbmsc = 3` (Pro, 590), `hidmsg = 4` (2020, 597), `unknown = 255` |
| `info_dict` | the selected `make_dp_info_dict` result (577) |

## 3. Report format

- 64 bytes each way (`PC_TO_DUCKYPAD_HID_BUF_SIZE`, `DUCKYPAD_TO_PC_HID_BUF_SIZE`; defined once, `hid_common.py:29-30` (the duplicate in `shared.py` was removed in S1); `hid_transport.FRAME_SIZE` since step 5).
- Request: `buf[0] = 5` (report ID; the code comment calls it "HID Usage ID"), `buf[1]` = chunk length for `WRITE_FILE` else 0, `buf[2]` = opcode, `buf[3..63]` = arguments. Since step 5 one builder makes every file-op, dump, read and reset frame: `hid_transport.make_frame(opcode, payload, length)` (payload at most 61 bytes, else `ValueError`).
- Paths are written one `ord(c)` per byte starting at `buf[3]` (`hid_transport.text_payload`); the zeroed buffer supplies the NUL terminator. Max length 55 (`HID_READ_FILE_PATH_SIZE_MAX`), checked in `hid_op.make_hid_file_path` (on the full `/`-prefixed path, raises `OSError`) and `dp20_dumpsd._open_for_reading`. A character above 255 would presumably fail when hidapi converts the list to bytes (UNCERTAIN: depends on the hidapi binding).
- Response: `resp[2]` = status (or chunk length for `READ_FILE`, or the FatFs `f_open` result for `OPEN_FILE_FOR_READING`), payload from `resp[3]`. `DUMP_SD` instead uses `resp[1]` as an op type.
- Since step 5 (B11, device part) every read passes a timeout, `hid_transport.READ_TIMEOUT_MS` = 5000. `hid_transport.exchange` is one write then one `read(64, 5000)`; an empty reply raises `DeviceTimeoutError`. `hid_transport.request` adds the status check (B9): BUSY is resent every 50 ms for up to 10 s (`DeviceBusyError` after that), any other status but OK raises `DeviceReplyError`. `READ_FILE` and `DUMP_SD` replies go through `exchange` only, because their byte 2 is data. `hid_common.hid_txrx` (RTC only) and the dump loop read with the same timeout. Before step 5 every read blocked until data arrived, so a silent device hung the UI.

Firmware behaviour the PC code relies on, from the 2020 firmware source (dekuNukem/duckyPad `firmware/evo/Src/hid_task.c`, read 2026-11-30):

- While a key's macro runs (`is_busy`), every command is answered BUSY and not run.
- `OPEN_FILE_FOR_WRITING` opens with `FA_CREATE_ALWAYS | FA_WRITE`, so it truncates an existing file. The sync therefore copies a changed file over the old one without deleting it first (B10).
- `DELETE_FILE` ignores `f_unlink`'s result and always answers OK; `CREATE_DIR` answers ERROR when `f_mkdir` fails (an existing folder included); `DELETE_DIR` deletes recursively (`delete_node`) and answers ERROR when that fails.
- The SD walk covers only the `/profile_<name>` folders of the profiles the firmware loaded, skips sub-folders, and sends `NEW_DIR` before a folder's files. Root files are never walked.

### Status codes (`hid_common.py:30-33`; firmware `hid_task.h`)

| Name | Value | Used |
|---|---|---|
| `HID_RESPONSE_OK` | 0 | Info query, open-for-read (FatFs `FR_OK`), every file op since step 5 |
| `HID_RESPONSE_ERROR` | 1 | `GENERIC_ERROR` in the firmware; raises `DeviceReplyError` (step 5) |
| `HID_RESPONSE_BUSY` | 2 | A macro is running; `hid_transport.request` resends (step 5) |
| `HID_RESPONSE_EOF` | 3 | Never checked; `READ_FILE` signals EOF by chunk length 0 |
| (firmware only) | 4, 5, 6 | `NO_PROFILE`, `INVALID_ARG`, `UNKNOWN_CMD`; raise `DeviceReplyError` on a file op |

## 4. Opcode table

| Opcode | Name | Request (after `buf[0]=5`) | Response handling | Caller |
|---|---|---|---|---|
| 0 | Get info (implicit) | all zero | §2; read with a timeout since step 5 | `hid_common._query_info` |
| 11 | `HID_COMMAND_READ_FILE` | `[2]=11` | `[2]` = chunk length (0 = EOF), data at `[3:3+len]` | `dp20_dumpsd._read_open_file` |
| 14 | `HID_COMMAND_OPEN_FILE_FOR_WRITING` | `[2]=14`, `[3..]` path | checked (step 5) | `hid_op.hid_write_file` |
| 15 | `HID_COMMAND_WRITE_FILE` | `[1]` = len (<= 60), `[2]=15`, `[3..62]` data | checked (step 5) | `hid_op.hid_write_file` |
| 16 | `HID_COMMAND_CLOSE_FILE` | `[2]=16` | checked (step 5) | `hid_op.hid_write_file` |
| 17 | `HID_COMMAND_DELETE_FILE` | `[2]=17`, path | checked (step 5; the firmware always answers OK) | `hid_op.do_hid_fileop` |
| 18 | `HID_COMMAND_CREATE_DIR` | `[2]=18`, path | checked (step 5) | `hid_op.do_hid_fileop` |
| 19 | `HID_COMMAND_DELETE_DIR` | `[2]=19`, path | checked (step 5); the firmware deletes recursively | `hid_op.do_hid_fileop` |
| 20 | `HID_COMMAND_SW_RESET` | `[2]=20`, `[3]=1` to reboot into USB MSC, else 0 | write only, no read | `hid_op.duckypad_hid_sw_reset` |
| 26 (`0x1A`) | Set RTC (magic number, not in `shared.py`) | `[3..6]` unix time u32 LE, `[7..8]` UTC offset minutes i16 LE | printed, not checked (older firmware may not know it); read with a timeout | `hid_common.duckypad_sync_rtc` |
| 32 | `HID_COMMAND_DUMP_SD` | `[2]=32`, same buffer resent each step | §5 | `dp20_dumpsd._walk_sd` |
| 33 | `HID_COMMAND_OPEN_FILE_FOR_READING` | `[2]=33`, path | `[2]` = FatFs result: 0 opened, else `OSError` (`user_header.txt`: 4 or 5 = no file, skipped) | `dp20_dumpsd._open_for_reading` |

`duckypad_hid_sw_reset(dp_dict, reboot_into_usb_msc_mode)` rescans and matches by `serial`, because the HID path can change after a reboot. If the device is not found it returns silently. When several paths share the serial (possible on macOS/Linux, where `usage` is not filtered) only the first is used.

## 5. 2020 SD dump (`dp20_dumpsd.dump_sd`)

1. `shutil.rmtree(hid_dump_path, ignore_errors=True)`.
2. `scan_md5.get_md5_dict(backup_path)`: hash every file in the 5 newest `duckyPad_backup*` and 5 newest `duckyPad_Pro_backup*` folders, skipping the `*_device_before_save` copies `device_backup` makes before each Save (reverse lexical sort works because of ISO timestamps) -> `{md5hex: local path}` (`scan_md5.py:18-32`). Uses `hashlib.file_digest` (Python 3.11+).
3. Loop (`_walk_sd`): send `DUMP_SD`, read 64 bytes with the 5 s timeout. Length != 64 (a short reply or no reply) -> close and return False (UI shows "Empty HID response!"). Dispatch on `resp[1]`:

| `resp[1]` | Op | Layout | Action |
|---|---|---|---|
| 0 | `ACK` | - | resend |
| 1 | `NEW_DIR` | `[2..]` NUL-terminated dir name | set current dir |
| 2 | `FILE_CONTENT` | `[2]` = name end - 1, `[3]` = content end - 1; name at `[4 : resp[2]+1]` (NUL-terminated), content at `[resp[2]+1 : resp[3]+1]` | write small file inline |
| 3 | `FILE_MD5` | `[2:18]` MD5, `[18..]` NUL-terminated name | cache hit: copy local backup file; miss: queue |
| 4 | `EOT` | - | stop |

4. For each queued miss, then `/profile_info.txt`: `OPEN_FILE_FOR_READING` then `READ_FILE` until length 0 (`hid_dump_file`); save under `hid_dump/<dir>/`.
5. `/user_header.txt` (B15, fixed in step 5): fetched the same way, skipped when the open answers `FR_NO_FILE` (4) or `FR_NO_PATH` (5). Before step 5 it was listed in a 3-tuple whose third item was never read, so the header never reached the mirror (the walk never covers root files).

Failure modes: missing NUL -> `ValueError` from `.index(0)`; open failure -> `OSError`; a silent device during a file read -> `DeviceTimeoutError`, which `connect_flow.connect_button_click` (step 7.6) shows in a "Connect failed" dialog (the other two still propagate as before). The handle is closed in every case since step 5 (it used to leak). No guard against an endless ACK stream. A file record before the first `NEW_DIR` raises `OSError('SD walk sent a file before its folder')` (B49, fixed in step 5; the firmware always sends `NEW_DIR` first). Names are decoded with `chr()` per byte, so non-ASCII names come out as Latin-1 code points (UNCERTAIN what encoding the firmware sends). The MD5 cache matches on content only, so a hit may copy a file from a backup that had a different name or profile; this is correct because only the bytes are reused.

```mermaid
sequenceDiagram
    participant UI as connect_flow.connect_button_click
    participant D as dp20_dumpsd.dump_sd
    participant C as scan_md5
    participant P as duckyPad 2020
    UI->>D: dump_sd(hid_path, hid_dump_path, backup_path)
    D->>D: rmtree(hid_dump_path)
    D->>C: get_md5_dict(backup_path)
    C-->>D: {md5: local_file}
    loop until EOT
        D->>P: [5,0,32,0...] DUMP_SD
        P-->>D: 64 bytes, op = resp[1]
        alt NEW_DIR
            D->>D: current_dir = name
        else FILE_CONTENT
            D->>D: write inline bytes
        else FILE_MD5 hit
            D->>D: copy cached backup file
        else FILE_MD5 miss
            D->>D: queue (dir, name)
        end
    end
    loop each miss + profile_info.txt
        D->>P: [5,0,33,path] OPEN_FILE_FOR_READING
        P-->>D: resp[2]==0 else OSError
        loop until len==0
            D->>P: [5,0,11] READ_FILE
            P-->>D: [_,_,len,data...]
        end
    end
    D-->>UI: True
```

## 6. Pro mass-storage mode (`duckypad_config.py:440-467`, `hid_op.py:34-71`)

1. Volume label: `DUCKYPAD_MS_MOUNTPOINT` if set, else `f"DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}"`, i.e. model plus the low 16 bits of the serial, e.g. `DP24_1A2B` (446).
2. `hid_op.get_duckypad_drive(label)`. If already mounted, use it.
3. Else `duckypad_hid_sw_reset(info, reboot_into_usb_msc_mode=1)`, then poll every 0.5 s with `root.update()` and a countdown until `DUCKYPAD_MS_TIMEOUT` (default 20 s). Timeout -> None -> "duckyPad didn't show up in time!".

Drive lookup and eject by OS:

| | Windows | macOS | Linux |
|---|---|---|---|
| Find drive | `psutil.disk_partitions()` with `removable` in opts and `fat` in fstype, then `win32api.GetVolumeInformation(mountpoint)[0]` contains label (case-insensitive) | first partition whose **mountpoint** contains label | same as macOS |
| Eject | `time.sleep(1)` only ("good enough for windows") | `os.system("diskutil unmountDisk force <path>")` | `os.system("umount -l <path>")` |

`win32api` comes from `pywin32`, which `requirements.txt` installs on Windows only (`sys_platform == "win32"` marker; missing before the B23 fix). Since step 5 (B19) the macOS/Linux eject runs `diskutil unmountDisk force <path>` / `umount -l <path>` through `subprocess.run` with an argument list (no shell; tool found with `shutil.which`), so spaces and shell metacharacters in the mount path stay part of it; a failure is logged, not shown.

## 7. Writing changes (sync)

`save_click` (since step 7.7 `save_flow.save_click`) calls `file_sync.plan_sync(APP_STATE.root_path, backup, protected)` (through `ports.deps.plan_sync`) (returns a frozen `SyncPlan`) and asks about profile deletes (`profile_delete_confirm`). It then asks about stale key files (`stale_key_files`); on Yes it plans again with those paths released. Next it copies the device tree to `<backup>_device_before_save/` (`device_backup`; `<backup>_<n>_device_before_save/`, n = 2, 3..., when that name is taken; a failure stops Save). Last it runs `file_sync.apply_sync(plan, APP_STATE.device, progress)` (`file_sync.py`; `duckypad_file_sync` = plan + apply with no question, which nothing in `src/` calls now (the sync tests still do); `my_compare.py:161-166` before S1):

- `connection_type == hidmsg` -> `file_sync._apply_hid(info_dict['hid_path'], plan, progress)` -> `sync_exec.apply_ops_hid` (returns 0 without opening the device when the plan is empty; `file_sync.duckypad_file_sync_hid` wraps the same for plan + apply; `hid_op.duckypad_file_sync_hid` before S3) (HID path cached at connect time, not rescanned).
- otherwise (`usbmsc` **and** `local_dir`) -> `sync_scan.get_file_sync_ops` (`sync_plan.get_file_sync_ops` before step L1d) + `sync_exec.apply_ops_msc` (`execute_sync_ops_msc` before S3; plain filesystem). A local folder opened via "no device" is therefore updated in place.

### 7.1 Op list (`my_compare.py:37-144` at `e8d5d58`; `sync_plan.py` since S3; since step L1d `sync_scan.py` reads the trees, `sync_plan.py` plans)

Since step L1d the reads (`compare_dir`, the MD5 compare, the listings of new folders and of removed folders emptied around protected paths) are in `sync_scan.scan_trees`, which returns a frozen `sync_plan.TreeScan`; `sync_plan.plan_sync_ops(scan)` builds the op list from it without touching a file. `sync_scan.get_file_sync_ops(orig, new, protected)` runs both and replaces `sync_plan.get_file_sync_ops`; the op lists are unchanged.

- `compare_dir(orig, new)` is one level deep: new-only -> add/create; orig-only -> delete; in both -> MD5 compare (changed files appear in both delete and add); directories in both are diffed one level further. All lists filtered by `is_duckypad_file` (see [data-model.md §7](data-model.md)).
- Order (since step 5, B10; was `rmf`, `cpf`, `rmdir`, `mkdir` per folder): removals whose name equals an added name ignoring case; then every write: top-level `mkdir`, top-level `cpf`, a `cpf` for each file inside a new directory (one level), the `cpf` inside kept directories; then the other removals (`rmf`, `rmdir`; kept directories, then top level); then the `state.sps` deletes. A changed file gets only a `cpf`: both `shutil.copy` and the firmware's open-for-write truncate (§3). Names are sorted, so the order is the same on every run.
- Inside a directory present on both sides the plan is one level deep (B36, fixed in step 5): the second-level diff clears `dirs_to_create`, `dirs_to_delete` and `dir_in_both_not_checked`, so nested sub-directories are neither created nor deleted. (The original code cleared a misspelled `dirs_to_add` key, so a nested folder got an `mkdir` and no files.)
- `get_remove_sps_ops` adds one `rmf state.sps` for every op whose device-side folder name starts with `profile`, i.e. ops inside an existing profile folder. The device-side folder is `source_parent` for `rmf`/`rmdir`/`mkdir` and `destination_parent` for `cpf` (B14, fixed in step 5: it used `source_parent`, the **backup** folder, for copies, so on MSC a profile whose only change was *new* files kept its stale `state.sps`, and HID got the same delete twice).
  - Top-level ops have the root folder as `source_parent`. If that root folder's own name starts with `profile` (possible only for a user-picked local folder, e.g. `profiles_backup`), every top-level op also adds a `rmf state.sps` at the root. Harmless, but shows the test is on the folder name, not on depth (`my_compare.py:170-172`).
- **Protected paths** (B4, data-loss pass): `get_file_sync_ops(orig, new, protected)` (`sync_scan` since step L1d) takes the relative paths the load skipped (`load_report`). It drops every `rmf`/`rmdir` whose `local_dir`/`source_path` is a protected path or lies inside a protected folder (`state.sps` deletes included; `cpf` and `mkdir` are kept), and replaces the `rmdir` of a folder that holds a protected path by `rmf`/`rmdir` of its other entries (`local_dir` = that folder), so the folder stays with only the protected entries. A `state.sps` delete identical to one of those is not repeated. With no protected paths the op list is exactly the unprotected one.
- Files inside a **new** top-level folder are copied without the `is_duckypad_file` filter (`my_compare.py:119-129`); only the folder name itself is filtered. Sub-folders of a new folder are skipped (B36, step 5; they used to get a `cpf` of the folder, which failed). Harmless while the source is always a freshly serialized backup.
- `compare_dir` compares names case-sensitively (Python sets), while FAT and NTFS are case-insensitive. A profile renamed only in case yields `rmdir profile_Foo` and `mkdir profile_foo` with fresh copies; the planner puts a removal whose name matches an added name ignoring case before the writes, so the result is still correct (`test_case_only_rename_removes_first`).

### 7.2 HID execution (`sync_exec.apply_ops_hid`, `hid_op.do_hid_fileop`)

One `hid.device()` opened for the whole sync and closed in `finally` (since step 5). Per op, each request through `hid_transport.request`:

- `rmf` -> 17 with path; `rmdir` -> 19; `mkdir` -> 18.
- `cpf` -> 14 with path; file split into 60-byte chunks, each sent as `[5, len, 15, data...]`; then 16. An empty file sends 0 write packets.
- Device path = `'/' + local_dir/source_path` with every `\` turned into `/` and leading slashes stripped (B47, fixed in step 5: on Windows it used to send `/profile_x\key1.dsb`).
- Every reply is checked (B9, fixed in step 5): BUSY is resent for up to 10 s, any other status but OK raises `DeviceReplyError`, no reply in 5 s raises `DeviceTimeoutError`. The sync stops at that op; `save_click` shows "Save failed" with the error text and does not reboot the device or refresh the HID mirror.

```mermaid
sequenceDiagram
    participant S as save_flow.save_click
    participant M as file_sync
    participant H as hid_op
    participant P as duckyPad 2020
    S->>M: plan_sync(hid_dump, backup, protected): sync_scan.get_file_sync_ops()
    S->>S: confirm deletes, stale key files, device backup
    S->>M: apply_sync(plan, APP_STATE.device)
    M->>H: sync_exec.apply_ops_hid -> hid_op.do_hid_fileop per op
    loop each op
        alt rmf
            H->>P: [5,0,17,"/path"]
        else cpf
            H->>P: [5,0,14,"/path"]
            loop 60-byte chunks
                H->>P: [5,len,15,data]
            end
            H->>P: [5,0,16]
        else rmdir / mkdir
            H->>P: [5,0,19|18,"/dir"]
        end
        P-->>H: reply: OK, BUSY (resend) or error (DeviceReplyError, stop)
    end
    S->>H: duckypad_hid_sw_reset(info) [5,0,20,0]
    S->>S: file_sync.refresh_hid_mirror: hid_dump = backup + protected paths (B4)
```

## 8. Robustness summary

- Every HID read has a 5 s timeout since step 5 (B11, device part; `hid_transport.READ_TIMEOUT_MS`).
- File-op replies are checked and BUSY is resent since step 5 (B9); the RTC reply is still not checked.
- Every device handle is closed in `finally` since step 5.
- All on the Tk thread; progress via `root.update()` (B11, step 8).
- Windows: a scan exception (`None`) produced no dialog at all (`duckypad_config.py:548-558` handled only darwin and linux). Fixed in step 2 (B17): `connect_prompts` gives every platform a dialog.
- Sync is not atomic, but since step 5 every write runs before the removals and a changed file is copied over in place (B10).
- `save_click` (`save_flow._ready_target`, `save_flow.py:187-207`; B18 fixed): if `APP_STATE.root_path` is no longer a directory and the session is a Pro over MSC (drive gone), it calls `put_duckypad_in_msc_mode_and_get_drive_path` and makes the returned path the new `APP_STATE.root_path`, so the plan, the device backup, the sync and the eject all use the drive where it came back (it may be a new mount point). If the drive does not come back (`None`), Save shows `DRIVE_TIMEOUT_TEXT` and stops before the plan. A local folder or 2020 HID mirror that is gone is never rebooted into MSC: Save shows `TARGET_GONE_TEXT` and stops. Before the fix the returned path was discarded and the sync ran against the old path; a local folder with no `info_dict` raised `TypeError`.
- Pro save order (`duckypad_config.py:1037-1046`): MSC sync, `eject_drive`, then `duckypad_hid_sw_reset(info)` with `[3]=0` (normal reboot). 2020 save: HID sync, then the same reset.
- MSC `rmdir` and `rmf` went through `shared.delete_path` (`shared.py:187-195`), which deletes recursively (`shutil.rmtree`) and swallows every exception (prints only; B56). Since the bug sweep they go through `sync_exec._delete_planned`: a delete the OS refuses, or any delete after the drive or local folder is gone, raises `SyncDeleteError` and stops the sync; a folder delete removes what it can first. On HID, `rmdir` is a single opcode 19.
- `file_sync._apply_hid` (behind `apply_sync`, which Save uses, and `duckypad_file_sync_hid`, which nothing in `src/` calls now) returns 0 before opening the device when there are no ops, else `None`; `apply_sync` ignores the value.
- After a successful 2020 save the local mirror is replaced by the backup plus the protected paths (assumed, not re-read). A failed HID save leaves the mirror as it was, so it no longer hides the divergence; the error text asks the user to press Connect before saving again.

`resources/dumpsd_standalone.py` is an older copy of the dumper without the MD5 cache (every `FILE_MD5` entry is treated as a miss; the forced fetch is the 2-tuple `('', profile_info_dot_txt)`) that runs `dump_sd(..., "wtf")` on import (`dumpsd_standalone.py:139`); it imports `hid_common` and `shared`, so it needs `src/` on `sys.path`. `resources/_scrap.py:~987-1034` holds an older threaded HID design (`t1_worker`, `HID_NOP`/`HID_DUMP`/`HID_SAVE`, `hid_op.is_dp_ready`, `duckypad_hid_init`/`duckypad_hid_close`), none of which exists in `src/` now.
