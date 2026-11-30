# Device protocol (USB HID and mass storage)

Paths are under `src/`. Firmware is not in this repo, so device-side semantics are inferred from what the PC sends and expects; anything else is marked UNCERTAIN.

## 1. Files involved

| File | Role |
|---|---|
| `hid_common.py` | Enumeration, info query (opcode 0), `get_empty_pc_to_duckypad_buf`, `hid_txrx`, RTC sync (`0x1A`), `dp_type` (110-132) |
| `shared.py:122-137` | `HID_COMMAND_*` constants, buffer sizes, `HID_READ_FILE_PATH_SIZE_MAX = 55` |
| `hid_op.py` | SW reset / MSC reboot, drive find and eject, HID file write/delete/mkdir/rmdir (`do_hid_fileop`) |
| `sync_plan.py` | Builds the op list (pure planner; was `my_compare.py` before S3) |
| `sync_exec.py` | Executors: `apply_ops_msc` (file copy) and `apply_ops_hid` (HID ops, progress per op) |
| `file_sync.py` | Dispatches a Save by connection type; `duckypad_file_sync_hid` (plan + HID executor) |
| `dp20_dumpsd.py` | 2020 SD walk (`DUMP_SD`), file read (`OPEN_FILE_FOR_READING` + `READ_FILE`) |
| `scan_md5.py` | MD5 cache from recent backups |
| `duckypad_config.py` | Connect flow (544-598), MSC wait (440-467), Save (1029-1051) |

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

- 0 devices: "duckyPad not found!" dialog, then optional local-folder picker. Several devices: `ask_user_to_select_a_duckypad` list (477-509).
- Firmware gate `is_dp_fw_valid` (516-536): Pro and 2020 both need `3.0.0 <= fw <= 3.10.0` (`MIN_/MAX_DUCKYPAD_PRO_FIRMWARE_VERSION`, `MIN_/MAX_DUCKYPAD_2020_FIRMWARE_VERSION`, 208-211). An unknown model returns `FW_UNKNOWN`, which also aborts the connect.
- `duckypad_sync_rtc(hid_path)` (580), `time.sleep(0.1)`, then branch on `dp_model`: 24 -> MSC (§6), 20 -> HID dump (§5).

`dp_type` state (`hid_common.py:113-123`), held in `THIS_DUCKYPAD`:

| Field | Values |
|---|---|
| `device_type` | `dp20 = 20`, `dp24 = 24`, `unknown = 255` |
| `connection_type` | `local_dir = 2` (set at connect start, 546), `usbmsc = 3` (Pro, 590), `hidmsg = 4` (2020, 597), `unknown = 255` |
| `info_dict` | the selected `make_dp_info_dict` result (577) |

## 3. Report format

- 64 bytes each way (`PC_TO_DUCKYPAD_HID_BUF_SIZE`, `DUCKYPAD_TO_PC_HID_BUF_SIZE`; defined twice, `hid_common.py:27-28` and `shared.py:135-136`).
- Request: `buf[0] = 5` (report ID; the code comment calls it "HID Usage ID"), `buf[1]` = chunk length for `WRITE_FILE` else 0, `buf[2]` = opcode, `buf[3..63]` = arguments.
- Paths are written one `ord(c)` per byte starting at `buf[3]` (`write_str_into_buf`, `hid_op.py:81-83`; the 2020 reader has its own copy at `dp20_dumpsd.py:44-45`); the zeroed buffer supplies the NUL terminator. Max length 55 (`HID_READ_FILE_PATH_SIZE_MAX`), checked in `hid_op.py:77` (`make_hid_file_path`, on the full `/`-prefixed path, raises `OSError`) and `dp20_dumpsd.py:34`. A character above 255 would presumably fail when hidapi converts the list to bytes (UNCERTAIN: depends on the hidapi binding).
- Response: `resp[2]` = status (or chunk length for `READ_FILE`), payload from `resp[3]`. `DUMP_SD` instead uses `resp[1]` as an op type.
- `hid_txrx(buf, dev)` (`hid_common.py:78-83`) is one write then one blocking `read(64)`. hidapi's `read` without a timeout blocks until data arrives, so a silent device hangs the UI.

### Status codes (`hid_common.py:30-33`)

| Name | Value | Used |
|---|---|---|
| `HID_RESPONSE_OK` | 0 | Info query, open-for-read (literal `0`) |
| `HID_RESPONSE_ERROR` | 1 | Never checked |
| `HID_RESPONSE_BUSY` | 2 | Never checked (an older readiness check, `hid_op.is_dp_ready()`, survives only in `resources/_scrap.py:1000`; that function no longer exists in `src/hid_op.py`) |
| `HID_RESPONSE_EOF` | 3 | Never checked; `READ_FILE` signals EOF by chunk length 0 |

## 4. Opcode table

| Opcode | Name | Request (after `buf[0]=5`) | Response handling | Caller |
|---|---|---|---|---|
| 0 | Get info (implicit) | all zero | §2 | `hid_common.py:45-60` |
| 11 | `HID_COMMAND_READ_FILE` | `[2]=11` | `[2]` = chunk length (0 = EOF), data at `[3:3+len]` | `dp20_dumpsd.py:53-63` |
| 14 | `HID_COMMAND_OPEN_FILE_FOR_WRITING` | `[2]=14`, `[3..]` path | ignored | `hid_op.py:97-101` |
| 15 | `HID_COMMAND_WRITE_FILE` | `[1]` = len (<= 60), `[2]=15`, `[3..62]` data | ignored | `hid_op.py:105-112` |
| 16 | `HID_COMMAND_CLOSE_FILE` | `[2]=16` | ignored | `hid_op.py:114-116` |
| 17 | `HID_COMMAND_DELETE_FILE` | `[2]=17`, path | ignored | `hid_op.py:121-125` |
| 18 | `HID_COMMAND_CREATE_DIR` | `[2]=18`, path | ignored | `hid_op.py:133-137` |
| 19 | `HID_COMMAND_DELETE_DIR` | `[2]=19`, path | ignored (UNCERTAIN whether firmware deletes recursively; the diff emits `rmdir` for whole removed profile folders without deleting their files first) | `hid_op.py:128-132` |
| 20 | `HID_COMMAND_SW_RESET` | `[2]=20`, `[3]=1` to reboot into USB MSC, else 0 | write only, no read | `hid_op.py:13-32` |
| 26 (`0x1A`) | Set RTC (magic number, not in `shared.py`) | `[3..6]` unix time u32 LE, `[7..8]` UTC offset minutes i16 LE | printed, not checked | `hid_common.py:91-108` |
| 32 | `HID_COMMAND_DUMP_SD` | `[2]=32`, same buffer resent each step | §5 | `dp20_dumpsd.py:69-135` |
| 33 | `HID_COMMAND_OPEN_FILE_FOR_READING` | `[2]=33`, path | `[2]` must be 0, else `OSError` | `dp20_dumpsd.py:33-50` |

`duckypad_hid_sw_reset(dp_dict, reboot_into_usb_msc_mode)` rescans and matches by `serial`, because the HID path can change after a reboot (`hid_op.py:15-23`). If the device is not found it returns silently. When several paths share the serial (possible on macOS/Linux, where `usage` is not filtered) only the first is used (`hid_op.py:30`).

## 5. 2020 SD dump (`dp20_dumpsd.dump_sd`, 69-135)

1. `shutil.rmtree(hid_dump_path, ignore_errors=True)`.
2. `scan_md5.get_md5_dict(backup_path)`: hash every file in the 5 newest `duckyPad_backup*` and 5 newest `duckyPad_Pro_backup*` folders (reverse lexical sort works because of ISO timestamps) -> `{md5hex: local path}` (`scan_md5.py:18-30`). Uses `hashlib.file_digest` (Python 3.11+).
3. Loop: send `DUMP_SD`, read 64 bytes. Length != 64 -> close and return False (UI shows "Empty HID response!"). Dispatch on `resp[1]`:

| `resp[1]` | Op | Layout | Action |
|---|---|---|---|
| 0 | `ACK` | - | resend |
| 1 | `NEW_DIR` | `[2..]` NUL-terminated dir name | set current dir |
| 2 | `FILE_CONTENT` | `[2]` = name end - 1, `[3]` = content end - 1; name at `[4 : resp[2]+1]` (NUL-terminated), content at `[resp[2]+1 : resp[3]+1]` | write small file inline |
| 3 | `FILE_MD5` | `[2:18]` MD5, `[18..]` NUL-terminated name | cache hit: copy local backup file; miss: queue |
| 4 | `EOT` | - | stop |

4. Append `('', profile_info_dot_txt, user_header_dot_txt)` to the miss queue (125). Only `item[1]` is read, so `profile_info.txt` is always fetched but `user_header.txt` is **not** force-fetched (bug; whether the walk reports root files itself is UNCERTAIN).
5. For each queued miss: `OPEN_FILE_FOR_READING` then `READ_FILE` until length 0 (`hid_dump_file`, 33-67); save under `hid_dump/<dir>/`.

Failure modes: missing NUL -> `ValueError` from `.index(0)`; open failure -> `OSError`; neither is caught by `connect_button_click`; device handle leaks. No guard against an endless ACK stream. `current_dir` starts as `None` (70): a `FILE_CONTENT` record before the first `NEW_DIR` raises `AttributeError` in `save_to_file` (`None.lstrip`, 24), and an MD5 miss before it is fetched as `/None/<name>` (tech-debt B49; whether the firmware always sends `NEW_DIR` first is UNCERTAIN). Names are decoded with `chr()` per byte, so non-ASCII names come out as Latin-1 code points (UNCERTAIN what encoding the firmware sends). The MD5 cache matches on content only, so a hit may copy a file from a backup that had a different name or profile; this is correct because only the bytes are reused.

```mermaid
sequenceDiagram
    participant UI as connect_button_click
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

`win32api` comes from `pywin32`, which `requirements.txt` installs on Windows only (`sys_platform == "win32"` marker; missing before the B23 fix). The `os.system` paths are unquoted (breaks on spaces; shell injection via `DUCKYPAD_MS_MOUNTPOINT`).

## 7. Writing changes (sync)

`file_sync.duckypad_file_sync(orig=device_root, modified=backup, THIS_DUCKYPAD)` (`file_sync.py`; `my_compare.py:161-166` before S1):

- `connection_type == hidmsg` -> `file_sync.duckypad_file_sync_hid(info_dict['hid_path'], ...)` (`hid_op.duckypad_file_sync_hid` before S3) (HID path cached at connect time, not rescanned).
- otherwise (`usbmsc` **and** `local_dir`) -> `sync_plan.get_file_sync_ops` + `sync_exec.apply_ops_msc` (`execute_sync_ops_msc` before S3; plain filesystem). A local folder opened via "no device" is therefore updated in place.

### 7.1 Op list (`my_compare.py:37-144` at `e8d5d58`; `sync_plan.py` since S3)

- `compare_dir(orig, new)` is one level deep: new-only -> add/create; orig-only -> delete; in both -> MD5 compare (changed files appear in both delete and add); directories in both are diffed one level further. All lists filtered by `is_duckypad_file` (see [data-model.md §7](data-model.md)).
- `make_file_op` emits, in order: `rmf` (deletes), `cpf` (adds), `rmdir`, `mkdir`. For new directories, `get_file_sync_ops` then appends a `cpf` for each file inside (one level). Note that at the top level `mkdir` comes after the root-level `cpf`s but before the new folder's file copies, so the order is valid.
- For directories present on both sides, the second-level diff sets `subdir_diff_dict["dirs_to_add"] = []` (136); the real key is `dirs_to_create`, so nested sub-directories would still get `mkdir` (no files copied). Harmless while profile folders have no sub-folders.
- `get_remove_sps_ops` (168-180) adds one `rmf state.sps` for every op whose `source_parent` folder name starts with `profile`, i.e. ops inside an existing profile folder:
  - For a delete, `source_parent` is the device profile folder: correct.
  - For a copy, `source_parent` is the **backup** profile folder. On MSC, `execute_sync_ops_msc` then deletes `backup/profile_x/state.sps` (does not exist; no-op) instead of the device's. So on MSC, a profile whose only change is *new* files keeps its stale `state.sps`; any changed or deleted file also produces the correct device-side delete.
  - On HID the path is built from `local_dir` + `source_path` only (`make_hid_file_path`, `hid_op.py:74-80`), so both variants target `/profile_x/state.sps` on the device: correct.
  - Top-level ops have the root folder as `source_parent`. If that root folder's own name starts with `profile` (possible only for a user-picked local folder, e.g. `profiles_backup`), every top-level op also adds a `rmf state.sps` at the root. Harmless, but shows the test is on the folder name, not on depth (`my_compare.py:170-172`).
- **Protected paths** (B4, data-loss pass): `get_file_sync_ops(orig, new, protected)` takes the relative paths the load skipped (`load_report`). It drops every `rmf`/`rmdir` whose `local_dir`/`source_path` is a protected path or lies inside a protected folder (B10 deletes of changed files and `state.sps` deletes included; `cpf` and `mkdir` are kept), and replaces the `rmdir` of a folder that holds a protected path by `rmf`/`rmdir` of its other entries (`local_dir` = that folder), so the folder stays with only the protected entries. A `state.sps` delete identical to one of those is not repeated. With no protected paths the op list is exactly the old one.
- Files inside a **new** top-level folder are copied without the `is_duckypad_file` filter (`my_compare.py:119-129`); only the folder name itself is filtered. Harmless while the source is always a freshly serialized backup.
- `compare_dir` compares names case-sensitively (Python sets), while FAT and NTFS are case-insensitive. A profile renamed only in case yields `rmdir profile_Foo` followed by `mkdir profile_foo` and fresh copies; because `rmdir` runs before `mkdir` (`make_file_op` order), the result is still correct.

### 7.2 HID execution (`hid_op.py:96-153`)

One `hid.device()` opened for the whole sync (no `try/finally`). Per op:

- `rmf` -> 17 with path; `rmdir` -> 19; `mkdir` -> 18.
- `cpf` -> 14 with path; file split into 60-byte chunks, each sent as `[5, len, 15, data...]`; then 16. An empty file sends 0 write packets.
- Device path = `'/' + os.path.join(local_dir, source_path).lstrip('\\/')`. On Windows this contains a backslash (`/profile_x\key1.dsb`); presumably the firmware's FAT library accepts both separators (UNCERTAIN).
- No response is checked, no retries. A failed write still ends in "Done!".

```mermaid
sequenceDiagram
    participant S as save_click
    participant M as file_sync
    participant H as hid_op
    participant P as duckyPad 2020
    S->>M: duckypad_file_sync(hid_dump, backup, THIS_DUCKYPAD)
    M->>M: duckypad_file_sync_hid: sync_plan.get_file_sync_ops()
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
        P-->>H: reply (ignored)
    end
    S->>H: duckypad_hid_sw_reset(info) [5,0,20,0]
    S->>S: file_sync.refresh_hid_mirror: hid_dump = backup + protected paths (B4)
```

## 8. Robustness summary

- No HID read timeouts anywhere (`hid_common.py:53,81`; `dp20_dumpsd.py:48,59,85`).
- No retries, no busy handling, write replies ignored.
- No `try/finally` / context managers around device handles.
- All on the Tk thread; progress via `root.update()`.
- Windows: a scan exception (`None`) produced no dialog at all (`duckypad_config.py:548-558` handled only darwin and linux). Fixed in step 2 (B17): `connect_prompts` gives every platform a dialog.
- Sync is not atomic: changed files are deleted before being re-written.
- `save_click` (`duckypad_config.py:1035-1036`): if `dp_root_folder_path` is no longer a directory (Pro drive gone), it calls `put_duckypad_in_msc_mode_and_get_drive_path` but **discards the returned path**, then syncs to the old path anyway. If the drive comes back under a different mount point the sync fails (caught, shown as a dialog).
- Pro save order (`duckypad_config.py:1037-1046`): MSC sync, `eject_drive`, then `duckypad_hid_sw_reset(info)` with `[3]=0` (normal reboot). 2020 save: HID sync, then the same reset.
- MSC `rmdir` and `rmf` go through `shared.delete_path` (`shared.py:190-198`), which deletes recursively (`shutil.rmtree`) and swallows every exception (prints only). On HID, `rmdir` is a single opcode 19.
- `file_sync.duckypad_file_sync_hid` returns 0 before opening the device when there are no ops (`hid_op.py:142-143`), else `None`; the caller ignores the value.
- After a 2020 save the local mirror is replaced by the backup (assumed, not re-read), so a partly failed write leaves the mirror and device out of step until the next Connect.

`resources/dumpsd_standalone.py` is an older copy of the dumper without the MD5 cache (every `FILE_MD5` entry is treated as a miss; the forced fetch is the 2-tuple `('', profile_info_dot_txt)`) that runs `dump_sd(..., "wtf")` on import (`dumpsd_standalone.py:139`); it imports `hid_common` and `shared`, so it needs `src/` on `sys.path`. `resources/_scrap.py:~987-1034` holds an older threaded HID design (`t1_worker`, `HID_NOP`/`HID_DUMP`/`HID_SAVE`, `hid_op.is_dp_ready`, `duckypad_hid_init`/`duckypad_hid_close`), none of which exists in `src/` now.
