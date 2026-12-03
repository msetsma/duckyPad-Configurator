# Archive: history from docs/device-protocol.md

Moved out of [docs/device-protocol.md](../device-protocol.md) on 2026-12-03. History of finished work, not current guidance.

## 7. File sync (`file_sync.duckypad_file_sync` wrappers)

History: at `e8d5d58` Save called `my_compare.duckypad_file_sync` (`my_compare.py:161-166`), which planned and applied in one call, and the HID branch was `hid_op.duckypad_file_sync_hid` (`hid_op.py:141` at `e8d5d58`); `my_compare` existed until S3, which split it into `sync_plan` and `sync_exec`.

## 7.1 Op list

Heading suffix: "; at `e8d5d58` `my_compare.py:37-144`"

Opening of the first paragraph: "Since step L1d the reads (...) are in `sync_scan.scan_trees`"

End of the same paragraph: `sync_scan.get_file_sync_ops(orig, new, protected)` runs both and replaces `sync_plan.get_file_sync_ops`; the op lists are unchanged.

## `resources/dumpsd_standalone.py` and `resources/_scrap.py`

`resources/_scrap.py` (deleted 2026-12-03; the block around `t1_worker`, lines 987-1034 at `e8d5d58`) held an older threaded HID design (`t1_worker`, `HID_NOP`/`HID_DUMP`/`HID_SAVE`, `hid_op.is_dp_ready`, `duckypad_hid_init`/`duckypad_hid_close`), none of which exists in `src/` now.

## Inline history notes (sentence-level pass, 2026-12-03)

### Device protocol (USB HID and mass storage)

- ; line numbers appear only for history and are at `e8d5d58`
- were first inferred
- since step 5

### 1. Files involved

- (in `dpconfig/adapters/` since step L3) (on the `hid_common` row)
- At `e8d5d58` it also held `dp_type` (`hid_common.py:113-132`), which step L1a moved to `device_model`
- (step L1a; in `dpconfig/domain/` since step L2)
- was `hid_common.dp_type`;
- (step 5; in `dpconfig/adapters/` since step L3)
- Since step L1b
- (at `e8d5d58` in `shared.py:122-137`)
- (in `dpconfig/adapters/` since step L3) (on the `hid_op` row)
- (step L1b; in `dpconfig/domain/` since step L2)
- was `shared.dp_file_op`;
- step 8.4, (on `EjectTimeoutError`)
- was `my_compare.py` before S3;
- since step L1d
- ; in `dpconfig/domain/` since step L2
- (moved from `file_sync` in step L2)
- (step L1d; in `dpconfig/adapters/` since step L3)
- (in `dpconfig/adapters/` since step L3) (on the `sync_exec` row)
- (`apply_ops_msc` since step 8.6)
- (in `dpconfig/service_layer/` since step L4a) (on the `file_sync` row)
- (in `dpconfig/adapters/` since step L3) (on the `device_backup` row)
- (in `dpconfig/adapters/` since step L3) (on the `dp20_dumpsd` row)
- (in `dpconfig/adapters/` since step L3) (on the `scan_md5` row)
- (in `dpconfig/service_layer/` since step L4a) (step 7.6)
- (in `dpconfig/service_layer/` since step L4a) (step 7.7) (on the `fw_gate` row)
- (in `dpconfig/entrypoints/tk/` since step L5a) (step 7.8)
- (step 8.4; in `ui_dialogs` since step 7.8 before that)
- (in `dpconfig/service_layer/` since step L4a) (step 7.7) (on the `save_flow` row)
- At `e8d5d58` it held the Connect flow (544-598), the MSC wait (440-467) and Save (1029-1051) itself

### 2. Enumeration (`hid_common.get_duckypad_path`, info query `hid_common.get_all_dp_info`)

- History: at `e8d5d58` the enumeration was `hid_common.py:5-25`, the info query 35-71, and the info read had no timeout.

### 2.1 After the scan (`connect_flow.connect_button_click`, `connect_flow._connect_and_load`; at `e8d5d58` `duckypad_config.py:544-598`)

- Heading suffix: "; at `e8d5d58` `duckypad_config.py:544-598`"
- ; was `duckypad_config.py:477-509` at `e8d5d58`
- since step 7.7 (Tk-free)
- Since step 7.3
- ; before that `MIN_/MAX_*_FIRMWARE_VERSION` and `FW_*` in `duckypad_config.py`
- (was `hid_common.dp_type`, `hid_common.py:113-123` at `e8d5d58`; same fields)
- (was the global `THIS_DUCKYPAD` before step 7.5a)
- fixed in the bug sweep: a failed Connect that fell back to a local folder used to keep the old device's `info_dict`
- At `e8d5d58` the assignments were at `duckypad_config.py:546` (`local_dir`), 576-577 (`device_type`, `info_dict`), 590 (`usbmsc`) and 597 (`hidmsg`).

### 3. Report format

- since step 5 (on `hid_transport.FRAME_SIZE`)
- History: at `e8d5d58` the two sizes were defined twice, in `hid_common.py:27-28` and `shared.py:135-136`; S1 removed the copy in `shared.py`.
- Since step 5 (one frame builder)
- , fixed (B74)
- Since step 5 (read timeout)
- Before step 5 every read blocked until data arrived, so a silent device hung the UI.

### Status codes (`hid_common.HID_RESPONSE_*`; firmware `hid_task.h`)

- since step 5 (status OK on every file op)
- (step 5) (ERROR raises `DeviceReplyError`)
- (step 5) (BUSY resend)
- At `e8d5d58` the four codes were at `hid_common.py:30-33`.

### 4. Opcode table

- since step 5 (opcode 0 read timeout)
- (step 5) after "checked", on opcodes 14, 15, 16 and 18
- step 5; (opcode 17)
- (step 5) (opcode 19)

### 5. 2020 SD dump (`dp20_dumpsd.dump_sd`)

- , fixed in step 5 (B15)
- Before step 5 it was listed in a 3-tuple whose third item was never read, so the header never reached the mirror (the walk never covers root files).
- ; was a `ValueError` (missing NUL)
-  fixed; was `OSError` (B109)
- (step 7.6)
- since B170
- since step 5 (it used to leak)
- , fixed in step 5 (B49)

### 6. Pro mass-storage mode (`drive_wait.msc_drive_path`, `hid_op`; at `e8d5d58` `duckypad_config.py:440-467`, `hid_op.py:14-72`)

- Since step 8.4 (`offload_drive_wait`)
- missing before the B23 fix
- Since step 5 (B19)
- since B174
- Since step 8.4 (`_run_eject`)
- ; `subprocess.run` with no limit before
- Before step 5 both commands ran through `os.system` with the path unquoted (`hid_op.py:65-72` at `e8d5d58`).
- B76 was the Windows part of B19, a fixed 1 s sleep. It is fixed in code
- Before B174 a failed or missing unmount was only logged, and Save rebooted the Pro and showed "Done!".

### 7. Writing changes (sync)

- since step 7.7;
- , fixed (B93)
- `execute_sync_ops_msc` before S3;
- The second was always so. The first is new only for a new path, where Save failed before.

### 7.1 Op list (`sync_scan` reads the trees, `sync_plan` plans)

- since step 5,
- ; was `rmf`, `cpf`, `rmdir`, `mkdir` per folder
- , fixed in step 5 (B36, nested folders)
- (The original code cleared a misspelled `dirs_to_add` key, so a nested folder got an `mkdir` and no files.)
- , fixed in step 5: it used `source_parent`, the **backup** folder, for copies, so on MSC a profile whose only change was *new* files kept its stale `state_dpp.sps`, and HID got the same delete twice
- Before this fix every top-level op then also planned a `rmf state_dpp.sps` at the root, without a question and without a copy in `_device_before_save` (`my_compare.py:170-172` at `e8d5d58`; only for a lower-case `profile` there).
- , data-loss pass (B4)
- `my_compare.py:119-129` at `e8d5d58`; now
- , step 5; they used to get a `cpf` of the folder, which failed (B36)

### 7.2 HID execution (`sync_exec.apply_ops_hid`, `hid_op.do_hid_fileop`)

- (since step 5) (device closed in `finally`)
- , fixed in step 5: on Windows it used to send `/profile_x\key1.dsb` (B47)
- , fixed in step 5 (B9)

### 8. Robustness summary

- since step 5 (5 s timeout)
- since step 5 (BUSY resent)
- since step 5 (handles closed)
- since step 8.3
- Since step 8.4 (scan, RTC, reset, eject, drive wait on the worker)
- Since step 8.1
- ([step8-concurrency-plan.md](step8-concurrency-plan.md))
- Windows: a scan exception (`None`) produced no dialog at all (`duckypad_config.py:548-558` at `e8d5d58` handled only darwin and linux). Fixed in step 2 (B17)
- since step 5 (writes before removals)
-  fixed (B18)
- Before the fix the returned path was discarded and the sync ran against the old path; a local folder with no `info_dict` raised `TypeError`.
- ; was `duckypad_config.py:1037-1046` at `e8d5d58`
- , step 8.4 (eject timeout)
- MSC `rmdir` and `rmf` went through `shared.delete_path` (`shared.py:190-198` at `e8d5d58`), which deleted recursively (`shutil.rmtree(..., ignore_errors=True)`) and swallowed every exception (printed only; B56). Since the bug sweep
- , fixed (B101)
