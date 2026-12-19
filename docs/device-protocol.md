# Device protocol (USB HID and mass storage)

Current-code references name the module and symbol.

Paths are under `src/`. Firmware is not in this repo. Device-side semantics are inferred from what the PC sends and expects; the 2020 file-command and SD-walk rules are taken from the firmware source (dekuNukem/duckyPad `firmware/evo/Src/hid_task.c`, §3). Anything else is marked UNCERTAIN.

## 1. Files involved

| File | Role |
|---|---|
| `dpconfig/adapters/hid_common.py` | Enumeration (`get_duckypad_path`), info query (opcode 0, `query_info` through `hid_transport.exchange`), `scan_duckypads`, `make_dp_info_dict`, `get_empty_pc_to_duckypad_buf`, `hid_txrx`, RTC sync (`duckypad_sync_rtc`, opcode `0x1A`), the 64-byte buffer sizes `PC_TO_DUCKYPAD_HID_BUF_SIZE` / `DUCKYPAD_TO_PC_HID_BUF_SIZE` and the `HID_RESPONSE_*` status codes |
| `dpconfig/domain/device_model.py` | `DuckyPadDevice` (its `str()` still starts `dp_type(`), `DP_MODEL_OG_DUCKYPAD` (20) and `DP_MODEL_DUCKYPAD_PRO` (24); hid-free |
| `dpconfig/adapters/hid_transport.py` | One frame builder (`make_frame`, `text_payload`), `exchange` (write + read with a 5 s timeout), `request` (BUSY retry + status check); raises `domain_errors.DeviceError` subclasses. Also the `HID_COMMAND_*` opcodes and `HID_READ_FILE_PATH_SIZE_MAX = 55` |
| `dpconfig/adapters/hid_op.py` | SW reset / MSC reboot, drive find and eject, HID file write/delete/mkdir/rmdir (`do_hid_fileop`, through `hid_transport.request`) |
| `dpconfig/adapters/hid_open.py` | (F6) `open_path`, the one HID open of the app: non-exclusive on macOS (§2.2) |
| `dpconfig/adapters/hid_find.py` | (B154) Finds the 2020 of the last Connect again before a HID sync (§7) |
| `dpconfig/domain/file_op.py` | `DpFileOp`, one sync step (its `str()` still starts `dp_file_op(`) |
| `dpconfig/domain/domain_errors.py` | `DeviceError` and its subclasses `DeviceTimeoutError`, `DeviceBusyError`, `DeviceReplyError`, `DeviceUnreachableError`, `DeviceChangedError` (B154), `NotConnectedError`, and `FolderTakenError` (a `DeviceReplyError`, §7.2); `SyncDeleteError` (B56); `EjectTimeoutError` (not a `DeviceError`) |
| `dpconfig/domain/sync_plan.py` | Builds the op list (pure planner; `plan_sync_ops` reads no file and plans from a `TreeScan`) and holds the frozen `SyncPlan` record |
| `dpconfig/adapters/sync_scan.py` | Reads the two trees for the planner: `compare_dir`, MD5 `is_file_different`, `scan_trees`; `get_file_sync_ops` = scan, then `sync_plan.plan_sync_ops` |
| `dpconfig/adapters/sync_exec.py` | Executors: `apply_ops_msc` (file copy and deletes through `_delete_planned`) and `apply_ops_hid` (HID ops); both report progress per op |
| `dpconfig/service_layer/file_sync.py` | `plan_sync` (plans once, for every connection type) and `apply_sync` (runs a plan, dispatched by connection type); `refresh_hid_mirror`; the older one-call wrappers `duckypad_file_sync` and `duckypad_file_sync_hid` |
| `dpconfig/adapters/device_backup.py` | Copies the device's current tree to `<backup>_device_before_save/` before each sync; a failure stops Save |
| `dpconfig/adapters/dp20_dumpsd.py` | 2020 SD walk (`DUMP_SD`), file read (`OPEN_FILE_FOR_READING` + `READ_FILE`) |
| `dpconfig/adapters/scan_md5.py` | MD5 cache from recent backups |
| `dpconfig/service_layer/connect_flow.py` | Connect: scan, device pick, firmware gate call, RTC sync, then load (`_load_pro` over MSC, `_load_dp20` over the HID dump) |
| `dpconfig/service_layer/fw_gate.py` | The firmware gate `is_dp_fw_valid` and its dialogs, over `ui_ports.FwGatePorts`; the window itself is `fw_window.FW_WINDOWS` |
| `dpconfig/entrypoints/core_process/fw_label.py` | The device picker's rows (`device_choice`); the picker is a question to the new app's page |
| `dpconfig/service_layer/drive_wait.py` | The MSC wait `msc_drive_path` over a frozen `MscWait` |
| `dpconfig/service_layer/save_flow.py` | Save: backup tree, `_ready_target` (B18, B175), plan, confirmations, device backup, sync, eject and reboot |
| `dpconfig/entrypoints/core_process/operations.py` | The core's Connect and Save: they build the ports per command, with the device calls from `device_wiring` (the CLI's `push` does the same) |

Which transport is used for what:

| | duckyPad Pro (24) | duckyPad 2020 (20) |
|---|---|---|
| Discovery, firmware version, model, serial | HID opcode 0 | HID opcode 0 |
| RTC sync | HID `0x1A` | HID `0x1A` (implemented in 2020 firmware 3.0.4, `hid_task.c`; reply only printed) |
| Read profiles | USB MSC drive | HID `DUMP_SD` (32) + file reads (`OPEN_FILE_FOR_READING` 33, `READ_FILE` 11) |
| Write profiles | USB MSC drive (`shutil`) | HID file ops, opcodes 14-19 |
| Reboot after save | HID opcode 20 | HID opcode 20 |

## 2. Enumeration (`hid_common.get_duckypad_path`, info query `hid_common.get_all_dp_info`)

`get_duckypad_path()` filters `hid.enumerate()`:

| Filter | Value |
|---|---|
| Vendor ID | `0x0483` (STMicroelectronics) |
| Product ID | `0xd11c` (2020, `dp20_pid`) or `0xd11d` (Pro, `dpp_pid`) |
| `usage` | `== 58` (0x3A), **Windows only** |

On macOS/Linux every interface with a matching VID/PID is returned (may include keyboard/mouse interfaces that cannot be opened without permissions). Paths are de-duplicated with a set.

`get_all_dp_info()` calls `query_info` per path: it opens the path, sends a 64-byte buffer that is all zero except `buf[0]=5` (so opcode 0) through `hid_transport.exchange`, and closes the handle in `finally`. `exchange` reads with the 5 s timeout and raises `DeviceTimeoutError` when the reply is 2 bytes or shorter (no status byte). A reply with `result[2] != 0` is skipped silently.

Info reply, decoded by `make_dp_info_dict`:

| Byte | Meaning |
|---|---|
| 0-1 | Not read (byte 0 is the report ID, 4) |
| 2 | Status: 0 OK, 1 ERROR, 2 BUSY, 3 EOF |
| 3, 4, 5 | Firmware major, minor, patch -> `fw_version "a.b.c"` |
| 6 | Model: 20 or 24 -> `dp_model` |
| 7-10 | Serial, uint32 big-endian -> `serial` `%08X`. The 2020 sends it little-endian, so its displayed serial is byte-reversed; it still identifies the device |
| 11 | Current profile number. Read on a 2020 only (B158, §7): 0 until it has loaded its first profile |
| 12-19 | Not read: sleeping flag, RTC valid (meaningless on a 2020, which stores the function instead of its result), UTC offset i16 LE (14-15), unix time u32 LE (16-19) |
| 20 | Capability bits of a firmware fork build -> `capabilities` (`hid_common.INFO_CAPABILITIES_BYTE`); 0 on stock firmware. Not acted on yet (F14) |
| 21 | Fork API version -> `fork_api` (`hid_common.INFO_FORK_API_BYTE`); 0 on stock firmware. A reply shorter than 22 bytes gives 0 for both |

The firmware gate (`fw_window.check_device`, used by Connect's `fw_gate.is_dp_fw_valid`, the device picker and `flash`'s check after the restart) places stock firmware (`fork_api` 0) by the version window `fw_window.FW_WINDOWS`. A fork build numbers its versions on its own (owner decision 2026-12-10), so it is placed by `fork_api` only: OK up to `fw_window.FORK_API_MAX` (1), too new above it, whatever its version. The firmware update check (`check_update.get_firmware_update_status`) answers unknown for a fork build without a request, since upstream's releases say nothing about it (B187).

`scan_duckypads()` returns `[]` if no paths, **`None` if any exception occurs** (one bad interface aborts the whole scan; this includes a `DeviceTimeoutError` from a device that does not answer the info query in 5 s), else the list sorted by serial. The model is taken from byte 6, not from the PID.

### 2.1 After the scan (`connect_flow.connect_button_click`, `connect_flow._connect_and_load`)

- 0 devices: "duckyPad not found!" dialog, then optional local-folder picker. Several devices: a picker list (a question to the page, with `fw_label.device_choice` rows; `push` never picks). A scan that returns `None` shows the per-platform dialog of `connect_prompts` (B17).
- Firmware gate `fw_gate.is_dp_fw_valid` (over `ui_ports.FwGatePorts`; Connect reaches it through `ConnectDeps.fw_compatible`): Pro and 2020 both need `3.0.0 <= fw <= 3.10.0`. The window and the pure check live in `fw_window` (`FW_WINDOWS`, `check`, `FwStatus`); `is_dp_fw_valid` keeps the too-old / too-new dialogs. An unknown model returns `FwStatus.UNKNOWN`, which also aborts the connect; the core then shows `fw_label.UNKNOWN_MODEL_TEXT` (DV-9).
- 2020 only: `hid_find.wait_for_start(info)`, 5 s when the info reply says that it may be starting (B158, §7).
- `hid_common.duckypad_sync_rtc(hid_path)`, a 0.1 s sleep, then branch on `dp_model`: 24 -> MSC (§6, `connect_flow._load_pro`), 20 -> HID dump (§5, `connect_flow._load_dp20`).

`device_model.DuckyPadDevice` state, held in `AppState.session.device`:

| Field | Values |
|---|---|
| `device_type` | `dp20 = 20`, `dp24 = 24`, `unknown = 255` |
| `connection_type` | `local_dir = 2` (set at connect start), `usbmsc = 3` (Pro), `hidmsg = 4` (2020), `unknown = 255` |
| `info_dict` | the selected `make_dp_info_dict` result; `None` from the connect start until a device is selected |

`connect_flow._connect_and_load` sets `connection_type = local_dir` and `info_dict = None` together before the scan (B66). It sets `device_type` and `info_dict` again after the firmware gate, and a cancelled or failed Connect restores the previous values (B6).

### 2.2 Opening a path (`hid_open.open_path`, F6)

Every HID open of the app (`hid_common.query_info` and `duckypad_sync_rtc`, `hid_find`, `hid_op.duckypad_hid_sw_reset` and `show_profile`, `dp20_dumpsd.dump_sd`, `sync_exec.apply_ops_hid`) goes through `hid_open.open_path(handle, path)`. On macOS hidapi opens a device exclusively by default (it seizes it), and the exclusive open fails without root. So on macOS the helper first calls `hid_darwin_set_open_exclusive(0)` of hidapi (`hidapi_darwin.h`) through `ctypes`, on the shared object of the `hid` module, which links hidapi statically, and reads the mode back with `hid_darwin_get_open_exclusive`. hidapi keeps one global mode and sets it to exclusive on its first `hid_init()`, which runs when the `hid` module is imported; the helper still sets the non-exclusive mode before every open, to be safe. When the library has no such symbol the helper logs that once and opens with hidapi's default; when the mode does not read back as 0 it logs that and opens anyway. Linux and Windows open as before.

The non-exclusive open works as root and as a normal user, but a normal user also needs the Input Monitoring permission for the app (F2 phase 5.1). Without it the open fails with `OSError: open failed`, the same error as any other failed open, so `scan_duckypads` returns `None` (§2). `connect_prompts.open_failed_hint` gives the Input Monitoring guidance on macOS for the new UI's Connect error, and on Linux the udev rule guidance (`UDEV_RULE_HINT`: the new app's `.deb` and `.rpm` install `tools/hw/41-duckypad.rules` as `/usr/lib/udev/rules.d/41-duckypad.rules`, F2 5.4); without a hint (the CLI's `push`) the per-platform text `scan_failed_text` stays.

## 3. Report format

- 64 bytes each way (`hid_common.PC_TO_DUCKYPAD_HID_BUF_SIZE`, `hid_common.DUCKYPAD_TO_PC_HID_BUF_SIZE`; `hid_transport.FRAME_SIZE`).
- Request: `buf[0] = 5` (report ID; the code comment calls it "HID Usage ID"), `buf[1]` = chunk length for `WRITE_FILE` else 0, `buf[2]` = opcode, `buf[3..63]` = arguments. One builder makes every file-op, dump, read and reset frame: `hid_transport.make_frame(opcode, payload, length)` (payload at most 61 bytes, else `HidRequestError`, B74).
- Paths are written one `ord(c)` per byte starting at `buf[3]` (`hid_transport.text_payload`); the zeroed buffer supplies the NUL terminator. Max length 55 (`hid_transport.HID_READ_FILE_PATH_SIZE_MAX`), checked in `hid_op.make_hid_file_path` (on the full `/`-prefixed path, raises `OSError`) and `dp20_dumpsd._open_for_reading`. Characters 128-255 go out as one byte each. A character above 255 makes `text_payload` raise `HidRequestError` (with the text of the `ValueError` hidapi used to raise for it), and a payload over 61 bytes makes `make_frame` raise it; the request is not sent. On a 2020 Save, `save_flow.save_click` shows its text in a `showinfo` dialog (B74). Names typed in the UI cannot hold such characters (`profile_store.clean_input`); a tree loaded from disk can.
- Response: `resp[2]` = status (or chunk length for `READ_FILE`, or the FatFs `f_open` result for `OPEN_FILE_FOR_READING`), payload from `resp[3]`. `DUMP_SD` instead uses `resp[1]` as an op type.
- Every read passes a timeout (B11, device part), `hid_transport.READ_TIMEOUT_MS` = 5000. `hid_transport.exchange` is one write then one `read(64, 5000)`; a reply of 2 bytes or fewer (no status byte, an empty reply included) raises `DeviceTimeoutError`. `hid_transport.request` adds the status check (B9): BUSY is resent every 50 ms for up to 10 s (`DeviceBusyError` after that), any other status but OK raises `DeviceReplyError`. `READ_FILE` replies go through `exchange` only, because their byte 2 is data. `hid_common.hid_txrx` (RTC only) and the SD dump loop (`dp20_dumpsd._walk_sd`) read with the same timeout directly; in the dump a short or missing reply makes `dump_sd` return False (§5), not `DeviceTimeoutError`.

Firmware behaviour the PC code relies on, from the 2020 firmware source (dekuNukem/duckyPad `firmware/evo/Src/hid_task.c`):

- While a key's macro runs (`is_busy`), every command except 24 and 25 (GV dump and write, not used by the app) is answered BUSY and not run.
- `OPEN_FILE_FOR_WRITING` opens with `FA_CREATE_ALWAYS | FA_WRITE`, so it truncates an existing file. The sync therefore copies a changed file over the old one without deleting it first (B10).
- `DELETE_FILE` ignores `f_unlink`'s result and always answers OK; `CREATE_DIR` answers ERROR (1) for every `f_mkdir` failure, an existing folder included, so the reply does not say why (B113, §7.2); `DELETE_DIR` deletes recursively (`delete_node`) and answers ERROR when that fails.
- `OPEN_FILE_FOR_READING` answers with the FatFs result of `f_open`: 4 (`FR_NO_FILE`) when the folder exists but the file does not, 5 (`FR_NO_PATH`) when the folder is missing or is a file (`follow_path` in `firmware/evo/Middlewares/Third_Party/FatFs/src/ff.c`).
- The SD walk covers only the `/profile_<name>` folders of the profiles the firmware loaded, skips sub-folders, and sends `NEW_DIR` before a folder's files. Root files are never walked. It keeps its place between requests, also when the PC closes the handle: only `EOT` or a reset starts it at the first folder again (B107).

### Status codes (`hid_common.HID_RESPONSE_*`; firmware `hid_task.h`)

| Name | Value | Used |
|---|---|---|
| `HID_RESPONSE_OK` | 0 | Info query, open-for-read (FatFs `FR_OK`), every file op |
| `HID_RESPONSE_ERROR` | 1 | `GENERIC_ERROR` in the firmware; raises `DeviceReplyError` |
| `HID_RESPONSE_BUSY` | 2 | A macro is running; `hid_transport.request` resends |
| `HID_RESPONSE_EOF` | 3 | Not defined in either firmware. Never checked; `READ_FILE` signals EOF by chunk length 0 |
| (firmware only) | 4, 5, 6 | `NO_PROFILE`, `INVALID_ARG`, `UNKNOWN_CMD`; raise `DeviceReplyError` on a file op |

## 4. Opcode table

The opcodes in use are 0 (info), 11, 14-20, 23, 26 (`0x1A`), 32 and 33. The named ones are the `hid_transport.HID_COMMAND_*` constants.

| Opcode | Name | Request (after `buf[0]=5`) | Response handling | Caller |
|---|---|---|---|---|
| 0 | Get info (implicit) | all zero | §2; read with a timeout | `hid_common.query_info` |
| 11 | `HID_COMMAND_READ_FILE` | `[2]=11` | `[1]` = FatFs `f_read` result (0 = `FR_OK`; any other value raises `DeviceReplyError`, B102), `[2]` = chunk length (0 with `[1]` = 0 is EOF; the firmware sends at most 61), data at `[3:3+len]`. A failed read can still carry the bytes read before the failure, so `[1]` is checked first. Same handler in every 2020 firmware source from 3.0.0 to 3.0.4. BUSY is `[1]` = 0, `[2]` = 2 and zeros, the same report as a chunk of two NUL bytes: such a chunk raises `DeviceBusyError` when more data follows it or when the chunk before it was not full (under 61 bytes); otherwise it is data | `dp20_dumpsd._read_chunk`, `_read_open_file` |
| 14 | `HID_COMMAND_OPEN_FILE_FOR_WRITING` | `[2]=14`, `[3..]` path | checked | `hid_op.hid_write_file` |
| 15 | `HID_COMMAND_WRITE_FILE` | `[1]` = len (<= 60), `[2]=15`, `[3..62]` data | checked | `hid_op.hid_write_file` |
| 16 | `HID_COMMAND_CLOSE_FILE` | `[2]=16` | checked | `hid_op.hid_write_file` |
| 17 | `HID_COMMAND_DELETE_FILE` | `[2]=17`, path | checked (the firmware always answers OK) | `hid_op.do_hid_fileop` |
| 18 | `HID_COMMAND_CREATE_DIR` | `[2]=18`, path | checked | `hid_op.do_hid_fileop` |
| 19 | `HID_COMMAND_DELETE_DIR` | `[2]=19`, path | checked; the firmware deletes recursively | `hid_op.do_hid_fileop` |
| 20 | `HID_COMMAND_SW_RESET` | `[2]=20`, `[3]=1` to reboot into USB MSC, else 0 | write only, no read | `hid_op.duckypad_hid_sw_reset` |
| 23 | `HID_COMMAND_GOTO_PROFILE_BY_NAME` (F13) | `[2]=23`, `[3..]` profile name, NUL-terminated, case-sensitive (`strcmp` in the firmware) | `[2]`: 0 switched; 4 `NO_PROFILE` (still booting, or in MSC mode) and 2 BUSY are sent again every 0.5 s until `hid_op.SHOW_PROFILE_TIMEOUT_S` (20 s, then `DeviceTimeoutError`); 5 `INVALID_ARG` (no loaded profile has the name) and any other status raise `DeviceReplyError`. A missing pad or one that does not answer counts as not back yet | `hid_op.show_profile`, after Save's reset (`save_flow.show_profile`) |
| 26 (`0x1A`) | Set RTC (magic number: the literal `0x1A` in `hid_common.duckypad_sync_rtc`, no constant in `hid_transport`) | `[3..6]` unix time u32 LE, `[7..8]` UTC offset minutes i16 LE | printed, not checked (older firmware may not know it); read with a timeout | `hid_common.duckypad_sync_rtc` |
| 32 | `HID_COMMAND_DUMP_SD` | `[2]=32`, same buffer resent each step | §5 | `dp20_dumpsd._walk_sd` |
| 33 | `HID_COMMAND_OPEN_FILE_FOR_READING` | `[2]=33`, path | `[2]` = FatFs result: 0 opened, 2 `DeviceBusyError` (BUSY, the same value as `FR_INT_ERR`), else `DeviceReplyError` (B109; `user_header.txt`: 4 or 5 = no file, skipped) | `dp20_dumpsd._open_for_reading`, `_open_error` |

`duckypad_hid_sw_reset(dp_dict, reboot_into_usb_msc_mode)` rescans and matches by `serial`, because the HID path can change after a reboot. If the device is not found it returns silently. When several paths share the serial (possible on macOS/Linux, where `usage` is not filtered) only the first is used.

A busy device answers opcode 20 with BUSY and does not reset; otherwise it answers OK before the reset. The app does not read either reply. A 2020 ignores `[3]` of opcode 20.

### 4.1 Firmware opcodes the app does not use

`tools/hw/dp_ctl.py` (F13) sends 1 to 4, 21 and 22 from the command line.

From dekuNukem/duckyPad `46dffb33` (2020 3.0.4) and dekuNukem/duckyPad-Pro `a2d6c4ea` (Pro 3.3.5); not tested on a device. Byte numbers are as the host sees them, with the report ID at byte 0.

| Opcode | Command | 2020 | Pro |
|---|---|---|---|
| 1 | Go to profile by number, `[3]` = number in `profile_info.txt` | yes | yes |
| 2, 3 | Previous, next profile | yes | yes |
| 4 | Set one LED: `[3]` index 0-19, `[4..6]` RGB; lost at the next background redraw | defined, no handler (`UNKNOWN_CMD`) | yes |
| 21, 22 | Sleep, wake | yes | yes |
| 24 | Dump GVs: `[3]` = start index; up to 15 u32 LE from `[3]` | yes | yes |
| 25 | Write GVs: repeated `[0x80 + index, u32 LE]` from `[3]`; 32 GVs | yes | yes |

- The Pro has no file opcodes (11, 14-19, 32, 33). Neither firmware has an opcode that runs a macro.
- Until its profiles are loaded, which includes MSC mode, the Pro answers `NO_PROFILE` to everything except 0, 20, 24 and 25.
- After a file command a 2020 stays in File Access Mode, where it runs no keys, until it is reset.
- The Pro's opcodes 24 and 25 use this layout from firmware 3.3.1 (`b17db6dd`); earlier 3.x builds use 16-bit big-endian values. Those builds also read the RTC time and offset of opcode 26 as big-endian, so the app sets a wrong clock on them.

### 4.2 The HID contract fixture (`tests/fixtures/hid_contract/`)

The HID protocol is the contract the firmware forks change (F14, F3, F17), so it is pinned against them. `tests/fixtures/hid_contract/dp20.json` and `pro.json` each hold, for one commit of the firmware fork (`msetsma/duckyPad`, `msetsma/duckyPad-Pro`): the repo, the commit SHA and the source URLs; the `#define HID_COMMAND_*` and `HID_RESPONSE_*` lines of `hid_task.h`, copied verbatim; the info reply's `hid_tx_buf[n] = ...` lines of `hid_task.c` with the offset from a `hid_tx_buf` index to the byte the host reads, and the host bytes of status, version, model and serial; `known_gaps`, the app opcodes the model's firmware lacks, each with the beads issue that closes it (the Pro's nine file opcodes, F14, `dpc-alw`); and `planned`, the fork plan's additions (opcode 27 `RELOAD_PROFILES`, host bytes 20 capability bits and 21 fork API version). Only these facts are copied, never whole upstream files.

`tests/device/test_hid_contract.py` checks against it: every `hid_transport.HID_COMMAND_*` constant, the info query (0), the RTC opcode (`0x1A`), `dp_ctl`'s opcodes and the status codes have the firmware's number, unless listed as a known gap; a known gap the firmware closed fails, so the list shrinks with the fork; the host bytes follow from the firmware lines; `hid_common.make_dp_info_dict` reads version, model and serial from those bytes; and the planned opcode and bytes are still free on that commit or have the planned value.

The Pro fills the version at `hid_tx_buf[2..4]` and the 2020 at `[3..5]`, yet both arrive at host bytes 3 to 5: the 2020's `hid_tx_buf[0]` is the report ID, while the Pro's TinyUSB (`tud_hid_n_report`) puts the report ID in front of `hid_tx_buf`. Its request side matches (the opcode at host byte 2 is `hid_rx_buf[1]`). Not a bug; the fixture records the offset (`tx_buf_to_host_offset`).

To refresh it when a fork moves: fetch the fork, take the new SHA (`git rev-parse origin/master`), copy the changed `#define` and `hid_tx_buf` lines (`git show <sha>:firmware/evo/Inc/hid_task.h`, `firmware/dpp_fw/main/hid_task.h` and the `GET_INFO` handler in `hid_task.c`), update `commit` and the URLs, move a closed gap out of `known_gaps` and a landed addition into the defines and `host_bytes`, then rerun `uv run python -m pytest tests/device/test_hid_contract.py`. A failure is a protocol change: fix the app or the fork, never only the fixture.

Fork builds number their versions on their own and are told apart by the fork API byte (§2), so the window applies to stock firmware only; `tests/services/test_fw_window_versions.py` pins both (B187, fixed).

## 5. 2020 SD dump (`dp20_dumpsd.dump_sd`)

1. `shutil.rmtree(hid_dump_path, ignore_errors=True)`.
2. `scan_md5.get_md5_dict(backup_path)`: hash every file in the 5 newest `duckyPad_backup*` and 5 newest `duckyPad_Pro_backup*` folders, skipping the `*_device_before_save` copies `device_backup` makes before each Save (reverse lexical sort works because of ISO timestamps) -> `{md5hex: local path}`. Uses `hashlib.file_digest` (Python 3.11+).
3. Loop (`_walk_sd`): send `DUMP_SD`, read 64 bytes with the 5 s timeout. Length != 64 (a short reply or no reply) -> close and return False (UI shows "Empty HID response!"). Dispatch on `resp[1]`:

| `resp[1]` | Op | Layout | Action |
|---|---|---|---|
| 0 | `ACK` | - | resend |
| 1 | `NEW_DIR` | `[2..]` NUL-terminated dir name | set current dir |
| 2 | `FILE_CONTENT` | `[2]` = name end - 1, `[3]` = content end - 1; name at `[4 : resp[2]+1]` (NUL-terminated), content at `[resp[2]+1 : resp[3]+1]` | write small file inline |
| 3 | `FILE_MD5` | `[2:18]` MD5, `[18..]` NUL-terminated name | cache hit: copy local backup file; miss: queue |
| 4 | `EOT` | - | stop |

4. For each queued miss, then `/profile_info.txt`: `OPEN_FILE_FOR_READING` then `READ_FILE` until length 0 (`hid_dump_file`); save under `hid_dump/<dir>/`.
5. `/user_header.txt` (B15): fetched the same way (`_dump_optional_file`), skipped when the open answers `FR_NO_FILE` (4) or `FR_NO_PATH` (5).
6. Resumed walk (B107, `_mirror_card`): when a file record came before the first `NEW_DIR` (then steps 4 and 5 are skipped), or a profile that `profile_info.txt` lists with a number from 0 to 31 had no `NEW_DIR` (`_missed_profiles`), empty the mirror and do steps 3 to 5 once more. The walk just ended, so the second one starts at the first folder.
7. Stale profile list (B112, `_refuse_stale_list`): the firmware reads `profile_info.txt` only at start. For each profile the second walk still missed (name up to 15 bytes), open `/profile_<name>/config.txt`. If it opens, raise `DeviceError` (unplug, plug in, Connect); 4, 5, 6 or 11 means the firmware skips the profile anyway. A line that starts with a space is not judged.

Failure modes: missing NUL -> `DeviceReplyError` (B170); a path over 55 characters -> `OSError`; an open failure -> `DeviceReplyError` or `DeviceBusyError` (B109); a silent device during a file read -> `DeviceTimeoutError`. `connect_flow.connect_button_click` shows the `DeviceError` subclasses in a "Connect failed" dialog, and the `OSError`s too (B170). The handle is closed in every case. No guard against an endless ACK stream. A file record before the first `NEW_DIR` raises `OSError('SD walk sent a file before its folder')` when the second walk sends it too (B49; B107: a resumed walk can start with one). Names are decoded with `chr()` per byte, so non-ASCII names come out as Latin-1 code points (UNCERTAIN what encoding the firmware sends). The MD5 cache matches on content only, so a hit may copy a file from a backup that had a different name or profile; this is correct because only the bytes are reused.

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
        P-->>D: resp[2]==0 else DeviceError
        loop until len==0
            D->>P: [5,0,11] READ_FILE
            P-->>D: [_,_,len,data...]
        end
    end
    D-->>UI: True
```

## 6. Pro mass-storage mode (`drive_wait.msc_drive_path`, `hid_op`; at `e8d5d58` `duckypad_config.py:440-467`, `hid_op.py:14-72`)

Connect (`connect_flow._load_pro`) and Save (`save_flow._ready_target`) reach the wait through `ConnectDeps.msc_drive` / `SaveDeps.msc_drive`, which the core builds per call over the frozen `drive_wait.MscWait` of `device_wiring.msc_wait` (mount point, timeout, drive lookup, reset, status line, sleep and clock). `offload.offload_drive_wait` puts the drive lookup (through `MscWait.run_lookup`), the reset and the sleep on the worker. The CLI's `push` and `flash` use the same wait inline.

1. Volume label (`drive_wait.msc_disk_label`): `DUCKYPAD_MS_MOUNTPOINT` (`app_config.ENV_MSC_MOUNTPOINT`) if set, else `f"DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}"`, i.e. model plus the low 16 bits of the serial, e.g. `DP24_1A2B`. This mirrors the label the firmware gives the card at boot (`app_main` in `main.c`: `f_setlabel` with `"DP24_%02x%02x"` of the last two MAC bytes; B45, closed as not a bug).
2. `hid_op.get_duckypad_drive(label)`. If already mounted, use it.
3. Else `duckypad_hid_sw_reset(info, reboot_into_usb_msc_mode=1)`, then poll every `drive_wait.MSC_POLL_S` (0.5 s), showing a countdown in the status line, until `MscWait.timeout_s`. The count is the time left when it is written, never below 0. While one lookup runs on the worker, the job's tick (`_Countdown.tick`) writes the count each time it changed, so it keeps moving during a slow lookup in the new app (B184); a wait that is not offloaded (the CLI's `push`, `flash`) runs the lookup inline and writes the count between lookups only. A lookup that started before the timeout and found nothing gets one more lookup, so a drive that showed up during a slow lookup is still found; the wait can so end up to two lookups and one poll after the timeout. The timeout comes from `DUCKYPAD_MS_TIMEOUT` (`app_config.AppConfig.msc_timeout_s`, default `app_config.DEFAULT_MSC_TIMEOUT_S` = 20 s). Timeout -> None -> "duckyPad didn't show up in time!".

Drive lookup and eject by OS:

| | Windows | macOS | Linux |
|---|---|---|---|
| Find drive | `psutil.disk_partitions()` with `removable` in opts and `fat` in fstype, then `win32api.GetVolumeInformation(mountpoint)[0]` contains label (case-insensitive); a drive that gives no label is skipped (B170) | first partition whose **mountpoint** contains label | same as macOS |
| Eject (`hid_op.eject_drive`) | `win_volume.eject`: flush, lock, flush, dismount; 30 s limit; then 1 s (`_REBOOT_WAIT_S`) before the reboot (B76) | `posix_volume.flush` (`fsync_volume_np`), then `diskutil unmountDisk force <path>`; 30 s limit each (B174) | `posix_volume.flush` (`syncfs`), then `umount -l <path>`, or `umount <path>` when the flush was refused; 30 s limit each (B174) |

`win32api` comes from `pywin32`, which `requirements.txt` installs on Windows only (`sys_platform == "win32"` marker, B23). The macOS/Linux eject runs (B19) with an argument list built by `hid_op._eject_argv` (no shell; the tool is found with `shutil.which`), so spaces and shell metacharacters in the mount path stay part of it; a missing tool or a non-zero exit is logged at WARNING, and it is also shown (B174) when the drive could not be flushed before (below). `hid_op._run_eject` uses `subprocess.Popen` and waits `EJECT_TIMEOUT_S` (30 s). On a timeout it leaves the command running and `eject_drive` raises `EjectTimeoutError`. Save then warns the user not to unplug yet and sends no reset (B76, the Windows part of B19).

The macOS and Linux eject (`hid_op._eject_posix`, B174; not tested on a device).

| Flush (`posix_volume.flush`) | Unmount | Result |
|---|---|---|
| Done | Succeeds, fails or its tool is missing | Ejected; a failure is logged |
| Done | Still runs after 30 s | `EjectTimeoutError`; the edits count as saved |
| Refused (no such call, not supported, no permission) | Succeeds; on Linux plain `umount`, not `-l` | Ejected |
| Refused | Fails, its tool is missing or it still runs after 30 s | `EjectUnconfirmedError` |
| Failed, over 30 s, drive not mounted any more, or drive became read-only | Not started | `EjectUnconfirmedError` |

- The flush comes first because the unmount proves little. Linux ignores write errors in the flush of an unmount (`generic_shutdown_super`), and so does XNU for a forced one (`dounmount` skips `VFS_SYNC`). `umount -l` succeeds at once while another program uses the drive, and the flush then happens later. For the same reason no unmount follows a failed flush: it could succeed and hide the error.
- The flush needs no right to unmount, only to open the drive's root folder. So a Save by a normal Linux user whose unmount fails still ends with "Done!".
- `umount` by a normal user works for a drive the desktop mounted for that user: `udisks2` records `uhelper=udisks2`, and `umount` then runs `umount.udisks2` (same package), which ignores `-l`. That is the same call as `udisksctl unmount`, so `udisksctl` is not used. As root, `umount -l` is a lazy unmount; that is safe only after the flush.
- Linux, `syncfs`: waits for the file data, the FAT and the folder entries of this file system. Since kernel 5.8 it also reports write errors from before the call that no other `syncfs` got; older kernels report almost none. `os.sync` reports no errors and waits for every disk, and BusyBox `sync -f` ignores the result, so neither is used. A FAT volume that Linux remounted read-only after an error makes `syncfs` succeed without a write, so that state counts as a failure.
- macOS, `fsync_volume_np` with the wait and full-sync flags: syncs the whole volume and asks the drive to flush its cache. XNU drops the file system's own write errors here, so only the cache flush can fail; "not supported" there (reported for exFAT) counts as flushed. No other call does better on FAT: `sync` does not wait, and `F_FULLFSYNC` covers one file. Since macOS 14 FAT runs in user space, with no public source for the kernel side.
- The drive is gone (pulled out, or ejected in the file manager during Save): `EjectUnconfirmedError`, as on Windows. Nothing proves that the files are on the card. The check that the path is a mount point comes after the open: on an ordinary folder left behind, `syncfs` would flush another disk and succeed.
- A hung call cannot be stopped, so the flush runs on a daemon thread that is left behind after 30 s.

The Windows eject (`win_volume`, through pywin32's `win32file`), as a normal user:

| Step | Rights | When it is refused |
|---|---|---|
| 1. Open the root folder `X:\` for writing and `FlushFileBuffers` | None beyond writing files. On FAT this flushes the whole volume (Microsoft's `fastfat` sample source; for exFAT inferred) | Go on; the flush in step 4 must then succeed |
| 2. Open `\\.\X:` for reading and writing | Microsoft's general pages ask for admin rights. Its page on device ACLs exempts removable media for the user at the computer, but not a remote session or a policy that forbids it. The drive lookup only finds removable drives | Done if step 1 flushed |
| 3. `FSCTL_LOCK_VOLUME` | The handle of step 2 | Error 5 (files are open): retried for 5 s. Then go on without the lock |
| 4. `FlushFileBuffers` on the volume | The handle of step 2 | Fine if step 1 flushed |
| 5. `FSCTL_DISMOUNT_VOLUME`, only with the lock | The handle of step 2 | Logged |

- A drive that is flushed but not dismounted counts as ejected: Explorer, a virus scanner or the indexer may hold it at every Save. There is no forced dismount, which would break their open files.
- Any other error code from an open or a flush (steps 1, 2 and 4), or no successful flush at all, raises `EjectUnconfirmedError`. A failed lock or dismount is only logged, whatever its code.
- Each call can hang in the kernel, so all run on a daemon thread. After 30 s `EjectUnconfirmedError` is raised (a later error is only logged), and the thread starts no lock or dismount any more.
- `IOCTL_STORAGE_EJECT_MEDIA` is not sent: it would reach the duckyPad's firmware as a new command, and the reboot follows anyway.

## 7. Writing changes (sync)

Planning happens once, in `file_sync.plan_sync`, for every connection type; `file_sync.apply_sync` only runs a finished plan. `save_flow._sync_to_target` (called from `save_flow.save_click`) does this:

1. `save_flow._ready_target` makes sure the target folder is there and, for a Pro, is the drive with its label (B18, B175, §8).
2. `file_sync.plan_sync(AppState.session.root_path, backup, protected)` (through `ports.deps.plan_sync`) runs `sync_scan.get_file_sync_ops` and returns a frozen `sync_plan.SyncPlan`. Nothing is written yet.
3. It asks about profile deletes (`save_flow.confirm_profile_deletes`, `profile_delete_confirm`).
4. It asks about stale key files (`save_flow.ask_stale_key_files`, `stale_key_files`); on Yes it plans again with those paths released.
5. For a Pro, `save_flow._same_target` looks the drive up by its label again; at another path or none, Save stops with `DRIVE_CHANGED_TEXT` before step 6 (B189: the questions wait with no time limit, and another drive can take the Pro's path meanwhile).
6. It copies the device tree to `<backup>_device_before_save/` (`save_flow.back_up_device`, `device_backup`; `<backup>_<n>_device_before_save/`, n = 2, 3..., when that name is taken; a failure stops Save).
7. It runs `file_sync.apply_sync(plan, AppState.session.device, progress)`, then `save_flow._reboot_device`.

`apply_sync` dispatches on `connection_type`:

- `hidmsg` -> `hid_find.find_connected_path(info, device_root, ...)` (B154, below) -> `file_sync._apply_hid(path, plan, progress)` -> `sync_exec.apply_ops_hid`. An empty plan neither scans nor opens the device. `apply_sync` reads the info through `connect_state.connected_info`, so a HID sync with no connected device is a `DeviceError` (B93).
- otherwise (`usbmsc` **and** `local_dir`) -> `sync_exec.apply_ops_msc` (plain filesystem). A local folder opened via "no device" is therefore updated in place.

**Finding the 2020 again (B154, `hid_find`; firmware model and fakes, not tested on a device, macOS and Linux still need a check).** The path from Connect can be gone after a replug or a restart, or belong to another duckyPad.

- Each path from `get_duckypad_path` gets the info query, Connect's path first, until one answers with the serial **and** the model that Connect saw. A path that cannot be opened or does not answer does not hide the right one (unlike `scan_duckypads`). The device record is only read, so the path from Connect stays in it and is only a hint.
- A pass without a match is repeated every 0.5 s for 10 s (`FIND_PACING`; a silent path can add 5 s per pass). That covers a restart and a running macro. Then the error of Connect's path is raised (`DeviceUnreachableError`, `DeviceTimeoutError`, `DeviceBusyError`), else a `DeviceUnreachableError` that names the wanted serial, and what another path answered.
- An OK info reply does not mean that the 2020 has started: in firmware 3.0.4 `main` starts USB before it mounts and reads the card, file commands run in the USB interrupt, and both share `sd_file` and the FatFs buffer. So a duckyPad that was not there at once, or has a new path, gets 5 s (`_START_S`, not measured on a device) and a second look before any file command. BUSY at that look is asked again for up to 10 s; any other fault ends the Save.
- One that answers at once on its old path gets the same 5 s and second look when byte 11 of its info reply is 0 (B158); else no wait. `current_profile_number` is zeroed by every reset, and only `goto_profile_without_updating_rgb_LED` sets it, after `load_profile`, near the end of the start. Firmware 3.0.0 to 3.0.4 are the same here (read at the commits that set each version; newer ones are unknown). The app numbers profiles from 1. No other reply shows the start: BUSY is only set by a key, the sleeping flag is 0 in both states, and byte 13 is 0 (3.0.0) or the address of a function.
- A Save right after a Save needs no clock: the firmware runs the reset command in the USB interrupt, so it answers nothing between that command and the restart, and then says 0.
- Connect does the same once, with the info reply of its scan, before the RTC sync and the dump (`hid_find.wait_for_start`). A `DUMP_SD` before the firmware has read `profile_info.txt` ends in "Fatal Error:10" in the USB interrupt, and the duckyPad hangs until a replug.
- **Limits of the start check (B158):** (1) After the number is set the firmware still draws, writes `dpp_config.txt` and reads `state_dpp.sps`. A file command in that short time (not measured) is not prevented. (2) A start longer than 5 s is not noticed; after the wait the app goes on, also when byte 11 is still 0. (3) A card with a profile number 0 (not written by this app) looks like a start while that profile is active, so each Connect and the next Save wait 5 s; that Save numbers the profiles from 1. So does a duckyPad that could not load any profile. (4) A command from another program that switches the profile during the start can set the number early. (5) Connect uses the reply of its scan, so a restart while a dialog is open is not noticed, and it does not look again after the wait (B158).
- Another firmware version than at Connect is a `DeviceChangedError`: only Connect has the firmware gate, and the card may have been changed with the update.
- On another path than at Connect, `/profile_info.txt` is read and must equal the mirror's, else `DeviceChangedError`. When the mirror's file is a placeholder (a Save stopped at that very file, B119) or missing, nothing shows that the card is the same, so a new path is refused too; the old USB port, or Connect after the Export steps, helps.
- Nothing is written to the card before all of this passed.
- **Not noticed:** a card that was edited outside the app with the same `profile_info.txt`, or any change of the card while the path stays the same. Save then deletes or overwrites by the mirror of Connect, and the `_device_before_save` copy (made from the mirror) does not hold the outside edit. Press Connect after changing the card outside the app.

`file_sync.duckypad_file_sync` (plan + apply with no question) and `file_sync.duckypad_file_sync_hid` (plan + HID apply) are kept, but nothing in `src/` calls them now; the sync tests still do.

### 7.1 Op list (`sync_scan` reads the trees, `sync_plan` plans)

The reads (`compare_dir`, the MD5 compare, the listings of new folders and of removed folders emptied around protected paths) are in `sync_scan.scan_trees`, which returns a frozen `sync_plan.TreeScan`; `sync_plan.plan_sync_ops(scan)` builds the op list from it without touching a file. `sync_scan.get_file_sync_ops(orig, new, protected)` runs both.

- `compare_dir(orig, new)` is one level deep: new-only -> add/create; orig-only -> delete; in both -> MD5 compare (changed files appear in both delete and add); directories in both are diffed one level further. All lists filtered by `is_duckypad_file`.
- Order (B10): `rmdir` of a folder whose name may be the entry of an added name, when it cannot be updated in place (see the last point); then every write: top-level `mkdir`, top-level `cpf` other than `profile_info.txt`, a `cpf` for each file inside a new directory (one level, each `config.txt` after the other files), `profile_info.txt`, the `cpf` inside kept directories; then the other removals (`rmf`, `rmdir`; kept directories, then top level); then the `mvdir` of folders whose spelling changed (B118). The `rmf state_dpp.sps` of a changed profile folder comes right before the first other op in that folder (B104, B119), so a Save after a stopped one leaves no old state file in a folder it finds finished. This is safe at every stop: only LOOP counts and script-set colours are lost, as after every Save of that profile. The 2020 writes no state file meanwhile: from the first file command to the reset its key task stays in `file_access_mode_task`. A file renamed only in case gets its `rmf` right before its `cpf`. A changed file gets only a `cpf`: both `shutil.copy` and the firmware's open-for-write truncate (§3). Names are sorted, so the order is the same on every run.
- Why `profile_info.txt` follows the new folders (B114, `sync_plan._writes`): both firmwares, and the load, take a profile that is listed and has a `config.txt`. A Save stopped before the list is written leaves the old list, and the old folders are still complete, because removals come last. The new folders are then unlisted: the Pro and local-folder load reports and keeps them, the 2020 walk does not show them, and the next Save writes into them (§7.2). In that next Save on a Pro or local folder the folder is on both sides. It counts as new, so its writes come before the list, while the device's `profile_info.txt` does not list it or it has no `config.txt` (`sync_scan._unfinished_dirs`, `TreeScan.unfinished_dirs`). A list that does not decode (cut inside a character) lists nothing: a warning is logged, and the plan rewrites it. Exception: when a top-level folder has to be removed first (its replacement differs only in the case of a letter that is not ASCII), `profile_info.txt` keeps its place before the new files, because the old folder is gone.
- Inside a directory present on both sides the plan is one level deep (B36): the second-level diff clears `dirs_to_create`, `dirs_to_delete` and `dir_in_both_not_checked`, so nested sub-directories are neither created nor deleted.
- `sync_plan.get_remove_sps_ops` adds one `rmf state_dpp.sps` for every op whose device-side folder name starts with `profile`, i.e. ops inside an existing profile folder. The device-side folder (`DpFileOp.device_parent`) is `source_parent` for `rmf`/`rmdir`/`mkdir` and `destination_parent` for `cpf` (B14).
  - Top-level ops (empty `local_dir`) never add one (B149). Their device-side folder is the device root, and a user-picked local folder may itself be named `Profiles` or `profiles_backup`.
- **Protected paths** (B4): `sync_scan.get_file_sync_ops(orig, new, protected)` takes the relative paths the load skipped (`load_report`). `sync_plan.plan_sync_ops` drops every `rmf`/`rmdir` whose `local_dir`/`source_path` is a protected path or lies inside a protected folder (`cpf` and `mkdir` are kept; a `state_dpp.sps` delete is kept only in a folder the model has too, B149), and replaces the `rmdir` of a folder that holds a protected path by `rmf`/`rmdir` of its other entries (`local_dir` = that folder), so the folder stays with only the protected entries. A `state_dpp.sps` delete identical to one of those is not repeated. With no protected paths the op list is exactly the unprotected one.
- Files inside a **new** top-level folder are copied without the `is_duckypad_file` filter (`sync_plan._new_dir_copy_ops`); only the folder name itself is filtered. Sub-folders of a new folder are skipped (B36). Harmless while the source is always a freshly serialized backup.
- `compare_dir` compares names case-sensitively (Python sets), while FAT and NTFS are case-insensitive. `sync_plan.pair_renamed_dirs` then pairs a removed and an added folder that every FAT card takes for one (`profile_names.folder_key`: ASCII case, dots and spaces at the end; B118, B120). The pair is a kept folder: its ops use the device's spelling, and an `mvdir` at the end gives it the model's. A folder that is itself protected is not paired. Protected paths are spelled as on the device first (`respell_path`). Over HID `without_alias_deletes` drops deletes of (in) a second spelling of a folder the model has.

### 7.2 HID execution (`sync_exec.apply_ops_hid`, `hid_op.do_hid_fileop`)

One `hid.device()` opened for the whole sync and closed in `finally`. Per op, each request through `hid_transport.request`:

- `rmf` -> 17 with path; `rmdir` -> 19; `mkdir` -> 18; `mvdir` -> nothing (no such command; `profile_info.txt` holds the new name and FatFs finds the folder under both).
- An `rmdir` that the firmware answers with an error (B119, `sync_exec._require_gone`): the folder may be gone already. The executor opens `config.txt` in it for reading, and goes on only when the answer is 5 (`FR_NO_PATH`). Any other answer raises the `DELETE_DIR` error.
- The local mirror follows each op (B119, `sync_exec._apply_op_and_mirror`). Before an op is sent, the files it changes get content there that no model has (`_mark_unknown`), so after a failed op the next plan writes or deletes there again. After a `mkdir` that reused a folder, the mirror has such a file for each copy into it except `config.txt` (`_mirror_reused_folder`). When the mirror cannot be changed the sync stops with `MirrorUpdateError`. Once the device has opened a file for writing, so that its old content is gone, the placeholder says so (`stopped_save.mark_opened`, B148).
- A `mkdir` that the firmware answers with an error (B113, `sync_exec._reuse_folder`): the folder may be on the card without being in the mirror, for example after a Save that stopped. First the executor compares the name with the top-level names in the mirror and those the plan deletes (in), by `profile_names.name_key`: FatFs ignores case and drops dots and spaces at the end of a name, so an equal name is a live folder, and the `CREATE_DIR` error is raised with nothing in that folder changed. Then it opens `config.txt` in the folder for reading. Result 0 or 4 means the folder exists; any other result raises the `CREATE_DIR` error, so a real failure stops Save. The sync goes on, after an `rmf` of `state_dpp.sps`, only when `config.txt` is missing or is the start of the new one (or equal to it) and no `key<N>[-release].txt/.dsb` (N 1 to 68) exists that the plan does not write. Otherwise nothing in the folder changes and Save stops with a `FolderTakenError` that names the folder; the dialog says to give the profile another name. The check costs up to about 270 requests, and only runs in this case.
- `cpf` -> 14 with path; file split into 60-byte chunks, each sent as `[5, len, 15, data...]`; then 16. An empty file sends 0 write packets.
- Device path (`hid_op.make_hid_file_path`) = `'/' + local_dir/source_path` with every `\` turned into `/` and leading slashes stripped (B47).
- Every reply is checked (B9): BUSY is resent for up to 10 s, any other status but OK raises `DeviceReplyError`, no reply in 5 s raises `DeviceTimeoutError`. The sync stops at that op; `save_flow.save_click` shows "Save failed" with the error text and does not reboot the device or refresh the HID mirror.

```mermaid
sequenceDiagram
    participant S as save_flow.save_click
    participant M as file_sync
    participant H as hid_op
    participant P as duckyPad 2020
    S->>M: plan_sync(hid_dump, backup, protected): sync_scan.get_file_sync_ops()
    S->>S: confirm deletes, stale key files, device backup
    S->>M: apply_sync(plan, AppState.session.device)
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

- Every HID read has a 5 s timeout (B11, device part; `hid_transport.READ_TIMEOUT_MS`).
- File-op replies are checked and BUSY is resent (B9); the RTC reply is still not checked.
- Every device handle is closed in `finally`.
- The 2020 SD dump and the sync run on a worker, one job at a time, so HID calls never overlap; their progress is shown on the core's flow thread (B11). The scan, the RTC, the reset, the eject and the drive wait's calls run on the worker too, on every platform. On macOS this is not tested: hidapi's `hid_init` uses the importing thread's run loop and `hid_enumerate` runs the caller's. hidapi holds the GIL in open and close, so a slow one can still delay the core's main thread. The core refuses every edit and operation meanwhile, so no second operation or edit can start in the middle.
- A scan exception (`None`): `connect_prompts` gives every platform a dialog, Windows included (B17).
- Sync is not atomic, but every write runs before the removals and a changed file is copied over in place (B10), and a new profile is listed only when its folder is complete (B114). A Save that stops inside `profile_info.txt` still leaves a short or empty list.
- `save_flow._ready_target` (B18, B175): for a Pro over MSC it always calls the MSC wait (`ports.deps.msc_drive`, i.e. `put_duckypad_in_msc_mode_and_get_drive_path`), which first looks the drive up by its label (§6) and sends no reboot when it is mounted. The returned path becomes the new `AppState.session.root_path`, so the plan, the device backup, the sync and the eject all use the drive with the Pro's label: another USB drive that took the Pro's old Windows letter, or a folder left at an old mount point, is never the target (B175). When no drive has the label, the wait reboots the Pro into MSC mode and waits (B18); if the drive does not come back (`None`), Save shows `save_flow.DRIVE_TIMEOUT_TEXT` and stops before the plan. A local folder or 2020 HID mirror has no drive label: Save uses it when it is a directory. One that is gone is never rebooted into MSC: Save shows `save_flow.TARGET_GONE_TEXT` (the mirror: `MIRROR_GONE_TEXT`, B142) and stops.
- Pro save order (`save_flow._reboot_device`): MSC sync, `eject_drive`, then `duckypad_hid_sw_reset(info)` with `[3]=0` (normal reboot). An eject timeout (macOS, Linux) or an unconfirmed eject (B76, B174) stops before the reset. 2020 save: HID sync, then the same reset, then `file_sync.refresh_hid_mirror`.
- MSC `rmdir` and `rmf` go through `sync_exec._delete_planned` (B56): a delete the OS refuses, or any delete after the drive or local folder is gone, raises `SyncDeleteError` and stops the sync; a folder delete (`sync_exec.delete_tree`) removes what it can first, then raises for the first failure. `delete_tree` walks the tree bottom-up by hand on purpose: `shutil.rmtree` drops `FileNotFoundError` before it calls `onexc`, so a drive that vanishes mid-delete on Windows would end in "Done!" (B92, closed). A symlink or junction, the planned folder itself or an entry inside it, is removed as a link and its target is left alone (B101). On HID, `rmdir` is a single opcode 19.
- `file_sync._apply_hid` (behind `apply_sync`, which Save uses, and `duckypad_file_sync_hid`, which nothing in `src/` calls now) returns 0 before opening the device when there are no ops, else `None`; `apply_sync` ignores the value.
- After a successful 2020 save the local mirror is replaced by the backup plus the protected paths (assumed, not re-read). During a save the mirror follows each op (B119), so after a failed one the user presses Save again, and the error text says so (`save_errors`, B152).

`resources/dumpsd_standalone.py` (repo root, not under `src/`) is a separate copy of the dumper without the MD5 cache (every `FILE_MD5` entry is treated as a miss; the forced fetch is the 2-tuple `('', profile_info_dot_txt)`) that runs `dump_sd(..., "wtf")` when imported or run (last line of the file). It imports `dpconfig.domain.dp_constants`, `dpconfig.adapters.hid_common` and `dpconfig.adapters.hid_transport`, so it runs with `src/` on `sys.path`.
