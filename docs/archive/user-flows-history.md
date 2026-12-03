# Archive: history from docs/user-flows.md

Moved out of [docs/user-flows.md](../user-flows.md) on 2026-12-03. History of finished work, not current guidance.

## 1. Launch

Since step 7.10 everything below step 6 runs in `main()`, not at import; the order is unchanged, except that since step L5b the version constant is set last at import (the shim imports `tk_gui` first).

Before step L1b `shared.py` ran this during the first import of the block (`shared.py:4` at `e8d5d58`)

| 2 | (removed 2026-12-02) | Until the compiler became a pinned package, `app_bootstrap.configure_process` printed a "NOTE TO MYSELF" reminder to copy the latest compiler (`shared.py:12` at `e8d5d58`). | - |

(one flat `AppState` until step L4b moved the five model fields to `session.Session`; `dp_type()` until step L1a moved the class to `device_model`; step 7.5a: one model object instead of the globals `THIS_DUCKYPAD`, `this_global_setting`, `profile_list`, `dp_root_folder_path`, `skipped_on_load`; the last three were created after `Tk()` before)

; was `'4.0.2'`

(`dpds_stdlib_<now>.txt` until step 8.5, B111)

; until then it blocked startup, before the load of step 11

timeout 5 s (30 s until step 6; "Fetch Latest"

## 4.1 Script editor behaviour (gotchas)

| **Phantom on-release script** (fixed in step 2, see tech-debt B48) | `on_release_rb_click` (1844-1854) cleared the box and inserted the (empty) release text while the radio was already 1 | For a key with no release script, merely clicking "On Release" set `script_on_release = "\n"`. The radio label still looked "empty" (green only when `len > 1`, 1104-1107, 1809-1812), but `compile_all_scripts` tested `len(script_on_release.lstrip(" \t")) > 0` (900), which is true for `"\n"`. Save then wrote `key<N>-release.txt` (one newline, 988-994) and a 4-byte `key<N>-release.dsb` = `ff 02 00 0b` (VMVER 2, HALT; compiled and checked in this audit). What the firmware does with an empty release script is UNCERTAIN. Now `store_edit` stores `""` and Save tests `script_text.is_blank_script`. See tech-debt B48 |

```mermaid
sequenceDiagram
    actor U as User
    participant RB as On Release radio
    participant TX as script_textbox
    participant K as dp_key
    U->>RB: click (var becomes 1)
    RB->>TX: delete(1.0, end), insert(script_on_release = "")
    TX-->>TX: <<Modified>> queued
    TX->>K: script_textbox_modified: script_on_release = get(1.0, END) = "\n"
    Note over K: Before step 2, Save treated "\n" as non-empty and wrote key<N>-release.txt + .dsb. Now the handler stores "" and Save treats a blank script as empty (B48)
```

## 6. Save (intro) and 6.1, 6.2

Since refactor step S2 the logic below lives in Tk-free modules: §6.1 in `compile_service.compile_all_scripts` (per key `compile_service.compile_key`), steps 2-5 of §6.2 in `profile_store.write_profile_tree` (with `key_layout.get_appropriate_key_index`), §7's folder name in `profile_store.make_backup_dir_name`, and §8's unzip/zip steps in `profile_transfer`. Since S3 the sync in §6.3 is `sync_plan` (planner) plus `sync_exec` (executors). The GUI (since step 7.7 `save_flow` through `ui_ports.SavePorts`) keeps the dialogs, the status line and the order of operations described here. Bare line numbers inside §6.1 and §6.2 are at `e8d5d58`; the bug IDs are tagged at the new locations.

(was GUI 886-915 at `e8d5d58`)

(step 7.7, was GUI 917-1022 at `e8d5d58`; body in `profile_store.write_profile_tree`)

(`shared.py:72-79` at `e8d5d58`; moved to `compile_service` in step L1b; prepends flag lines)

Before the fix a failed result showed only "Compile failed", and a raised error its text with no line.

## 10. Where errors are swallowed

| `dp20_dumpsd._read_misses` (was `dp20_dumpsd.py:125` at `e8d5d58`) | **Fixed in step 5 (B15).** At `e8d5d58` the 3-tuple `('', profile_info.txt, user_header.txt)` was read as `(dir, name)`, so only `profile_info.txt` was fetched and `user_header.txt` was never dumped. Now `_read_misses` fetches `profile_info.txt` and then `user_header.txt` through `dp20_dumpsd._dump_optional_file`, which skips it when the card has none |

## Inline history notes (sentence-level pass, 2026-12-03)

### User flows (intro)

- ; line numbers appear only for history and are at `e8d5d58`
- steps 8.3 and 8.4,
- step 8.5,
- step 8.1,
- steps 8.3 and 8.4,
- Since step 8.5
- Since refactor steps S2 and S3
- , step L1c
- since step L1d
- , step 7.6
- , step 7.7
- , step 7.7
- , step 7.9b
- , step 7.9c
- , step 7.9d
- , step 7.9e
- ; step L4b
- ; steps 7.5a/7.5b

### 1. Launch

- since B25
- (step 7.10)
- since 2026-12-02
- since step L1b
- step 8.5,
- , step 8.5
- , step 8.1

### 2. Connect (`connect_flow.connect_button_click` and its helpers; called by the GUI wrapper `tk_gui.connect_button_click` with the ports `tk_gui.connect_ports` builds per click)

- (B17 fixed)
- (B142, fixed)
- (step 8.1)
- until step 2 there was no branch and Connect silently did nothing (B17). Now
- since the bug sweep
- in `check_update` before step L1d,
- `versiontuple` used to raise on it.
- , step 7.7
- the 2020 check had no timeout and could freeze the UI until step 2
- Since step 8.4
- (in `ui_dialogs` until step 8.4)
- , step 5
- , fixed in the bug sweep
- Since B170
- Since the data-loss pass (B6)
- , fixed in the data-loss pass
- since the bug sweep
- Before the fix the record stayed `unknown`/`local_dir`, so a Save used the 2020 layout and a plain folder sync, deleting Pro-only keys from a still-mounted Pro drive.

### 3. Open a local folder (no device)

- `duck_objs.build_profile` before step L1c;
- fixed in the bug sweep
- ; since the bug sweep, B16 fixed
- Before, any error, including a missing file, kept the **previous** header in memory
- (was `convert_key_order_dp20_to_dp24`)
- as before; since step 7.6

### 4. Edit (in memory only)

- (`profile_list` before step 7.5a)
- (steps 8.1, 8.3)
- (B40, fixed)
- (B144, fixed)
- lines 1254 and 1825 at `e8d5d58`
- (step 7.9e)
- (step 7.9b)
- , fixed in step 7.12
- (step 7.9b)
- , fixed in step 7.12
- (step 7.9b)
- (step 7.9b)
- (B40, fixed)
- (step 7.9b)
- (step 7.9e)
- step 7.9e;
- (step 7.9d)
- (B50, fixed)
- (step 7.9c)
- (step 7.9c)
- (step 7.9c)
- (step 7.9d)
- (step 7.9d)
- (step 7.9e)
- (was `exp_page_update`; step 7.9e)
- Since step 7.11 (B13)
- lines 1197-1316 at `e8d5d58`; since step 7.8
- since 7.8
- ; was `check_user_header_syntax`
- ; was `stdlib_fetch_click`, lines 1190-1195 at `e8d5d58`

### 4.1 Script editor behaviour (gotchas)

- (step 7.9c; was lines 1819-1821, bound at 1829, at `e8d5d58`)
- since step 7.9c; was lines 1800-1817 at `e8d5d58`
- (the line numbers in this table are at `e8d5d58`)
- 1074-1077, 1102-1103; now
- 1813-1817; now
- (B48, fixed)
- `compile_all_scripts` compiled `script.lstrip(" \t").split('\n')` (892, 901; now `compile_service.save_line_objs`); `check_syntax` compiled the raw `script.split('\n')` (1870-1872; since step 7.9c `script_editor_flow.check_syntax`)
- (B67, fixed)
- since step 7.8
- ; was lines 276-323 at `e8d5d58`
- since 7.8
- since step 7.3
- ; was `get_monospace_font`, lines 257-267 at `e8d5d58`
- ; lines 1550, 1598-1648 and 2115 at `e8d5d58`
- , the old `key_button_list`
- since step 7.9e; was `search_button`, lines 1442-1450 at `e8d5d58`, which scanned every widget
- Since step 7.11 (B13)
- Before that fix such a key was silently not saved (see data-model §5.1);
- now
- until B82 was fixed their labels were placed at `(999, 999)` scaled
- ; lines 2070-2074 at `e8d5d58`
- (the old disable/enable calls were commented out, lines 357-358 and 617-618 at `e8d5d58`, and the refactor did not bring them back)
- since step 7.9e
- ; was lines 708-734 at `e8d5d58`
- since step 7.9e; was lines 1424-1432 at `e8d5d58`
- since step 7.4; was `place_obsw_buttons_landscape`, line 1567 at `e8d5d58`
- (step 7.5b; was the global `last_rgb`)
- ; line 1735 at `e8d5d58`
- since step 7.9d; lines 1763 and 1772 at `e8d5d58`
- (`shared.py:72-79` at `e8d5d58`)

### 5. Live syntax check (`script_editor_flow.check_syntax` since step 7.9c; GUI wrapper `tk_gui.check_syntax`)

- since step 7.9c
- (step 7.5b; was `last_check_syntax_listing`)
- , fixed in step 2
- since the B2 fix in step 2

### 6. Save (`save_flow.save_click` and its helpers; called by the GUI wrapper `tk_gui.save_click` with the ports `tk_gui.save_ports` builds per click)

- Since step 8.5
- (step 8.6)
- (B18 fixed)
- (step 8.4)
- (step 8.4)
- step 7.7;
- since B74

### 6.1 `compile_service.compile_all_scripts`

- , fixed in step 2
- Since the bug sweep (B21, B63 fixed)

### 6.2 `save_flow.save_everything(state, ports, save_path, dp_obj)` (body in `profile_store.write_profile_tree`)

- (step 8.6)
- since step 8.2
- (step 8.6; before, the old status text stayed)
- since the B69 fix Save has asked about them first
- since step 8.1
- (step 7.7; was the GUI's `_show_save_status`)

### 6.3 Sync

- since step L1d; was `my_compare.get_file_sync_ops`, `my_compare.py:113-180` at `e8d5d58`
- (MSC and local folder since step 8.6)
- since step 5
- Since the bug sweep (B56 fixed)
- since step 8.4
- , step 8.4
- Before step 8.4 Save waited without a limit.

### 6.4 What the load skipped (B4, fixed in the data-loss pass)

- , fixed in the data-loss pass
- , bug sweep
- (`sync_plan.get_file_sync_ops` before step L1d)

### 6.5 Confirm before deleting profiles (guardrail, data-loss pass)

- , data-loss pass

### 6.6 Back up the device before the sync (guardrail, data-loss pass)

- , data-loss pass

### 6.7 Old key files of a reassigned key or an abandoned profile (B4, data-loss pass)

- , data-loss pass
- (the behaviour before this question)

### 7. Backups

- Since the data-loss pass
- ; lines 1053-1060 at `e8d5d58`

### 8. Import and export

- , step 7.7
- , since step 8.1,
- , fixed in step 7.12
- since B39
- fixed
- `duck_objs` before step L1c;
- (fixed in step 7.12)
- since step 7.8
- since step 8.1
- step 8.5,
- (step 7.7)

### 9. Multiple devices

- since step 7.8
- ; was lines 477-509 at `e8d5d58`
- (`THIS_DUCKYPAD` before step 7.5a)

### 10. Where errors are swallowed

- (step 8.5)
- since step 5
- (was `duck_objs.py:95-97` at `e8d5d58`)
- (was `duck_objs.py:37-44` at `e8d5d58`)
- Since the bug sweep (B57 fixed)
- , `duck_objs` before step L1c
- ; before, it loaded as `""` and was saved back empty
- Since the bug sweep (B16 fixed)
- ; before, both kept the previous header
- (step 7.6; was `except Exception`)
- Fixed in the bug sweep (B21, B63):
- since the B69 fix
- fixed
- since the bug sweep
- (step 7.7; was `except Exception`)
- Since step 8.4
- since the bug sweep (B56) the sync no longer calls it
