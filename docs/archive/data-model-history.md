# Archive: history from docs/data-model.md

Moved out of [docs/data-model.md](../data-model.md) on 2026-12-03. History of finished work, not current guidance.

## Introduction

History: at `e8d5d58` most constants this file names lived in `shared.py` (paths at 22-28, slot constants and limits at 84-114, `dp_file_op` at 139-182). Step L1b moved the slot ranges, limits, `KEY_NAME_MAX_CHAR_PER_LINE`, the file names and the `USE_UH` / `USE_STDLIB` tags (now `USER_HEADER_SOURCE_TAG_NO_SPACE` / `STDLIB_SOURCE_TAG_NO_SPACE`) to `dp_constants`, `dp_file_op` to `file_op.DpFileOp` and `make_final_script` to `compile_service`. Step L1c left only the model classes in `duck_objs`; the file readers (`read_config`, `load_from_path`, `get_script`, `build_profile*`, `read_profile_order_*`, `import_profile_single`) are module functions in `profile_reader`.

## 1. In-memory objects

Old names: `device_model.DuckyPadDevice` was `hid_common.dp_type` until step L1a, and `file_op.DpFileOp` was `shared.dp_file_op` until step L1b.

## 2. Key-slot index space (`dp_constants`)

Before the B37 fix it also took 68, one past the end.

At `e8d5d58` this was `key_button_list`, appended at `duckypad_config.py:1548-1554`, 1598-1655 and 2112-2119.

## 3. On-disk layout

Before B54, `profile_info.txt` and `user_header.txt` were written with the locale encoding and platform newline (cp1252 + CRLF on Windows), and `config.txt` / `profile_info.txt` / `user_header.txt` were read with the locale encoding (`duck_objs.py:54`, `:143`, `duckypad_config.py:395` at `e8d5d58`).

## 6. Name rules and limits

Profile count row: Before step 7.12 only New checked it (`duckypad_config.py:792` at `e8d5d58`)

Profile name length row: 16 before

Profile name length row: (was `duckypad_config.py:805`, 840, 859 at `e8d5d58`)

Profile name chars row: (was `duckypad_config.py:780-788` at `e8d5d58`)

Key label row: (was `get_clean_key_name_2lines` 1677-1689 and `key_rename_click` 1691-1708 at `e8d5d58`)

`.dsb` size row: was `duckypad_config.py:907` at `e8d5d58`

History: at `e8d5d58` the zip limits were at `shared.py:225-258`, and the comment on `MAX_TOTAL_UNCOMPRESSED_SIZE` said "50 MB" for a 10 MB value. Commit #47 removed that stale comment.

Duplicate profile names paragraph: (they did not at `duckypad_config.py:807`, 841, 1937 at `e8d5d58`)

## Inline history notes (sentence-level pass, 2026-12-03)

### Data model and on-disk format (introduction)

- ; line numbers appear only for history and are at `e8d5d58`

### 1. In-memory objects

- (B26 fixed in step 4)

### 1.1 `dp_key` (`duck_objs.dp_key`)

- Heading: `; at `e8d5d58` `duck_objs.py:4-32``
- (was `save_everything`, `duckypad_config.py:977-978` at `e8d5d58`)
- ; was `get_clean_key_name_2lines`, `duckypad_config.py:1677-1689` at `e8d5d58`
- `B68 fixed` -> `B68` (format_key_lines)
- ; it used to write the literal line `z<N> None`, which the next load named `'None'`
- `B68 fixed` -> `B68` (key_name_text)
- ; was `duckypad_config.py:1482-1488` at `e8d5d58`
- Before step 4 it was 0-based after load and kept the 2020 slot after the conversion (B26, fixed).
- ; was `compile_all_scripts`, `duckypad_config.py:886-915` at `e8d5d58`
- Since step 2 (B5, B48) 
- Before step 2 the release array was only assigned when the release script was non-empty (`duckypad_config.py:900-906` at `e8d5d58`) and never reset.
- (B77, fixed) -> (B77)
- (was `shared.py:72-79` at `e8d5d58`)
- ; was `allow_abort_click` / `dont_repeat_click`, `duckypad_config.py:1757-1773` at `e8d5d58`

### 1.2 `dp_profile` (`duck_objs.dp_profile`; its readers are in `profile_reader`)

- Heading: `; at `e8d5d58` `duck_objs.py:46-139``
- Heading: ` since step L1c`
- ; was `duckypad_config.py:876` at `e8d5d58`
- ; was `load_from_path`, `duck_objs.py:105` at `e8d5d58`
- the test-only `add_key_if_doesnt_exist` was deleted

### 1.3 Other objects

- at `e8d5d58` (`duck_objs.py:204-207`) it had mutable defaults `user_header_line_list=[], stdlib_line_list=[]` shared by every instance (B35; fixed in the bug sweep: the defaults are `None` and each instance gets its own empty lists)
- (was `this_global_setting`, `duckypad_config.py:217` at `e8d5d58`)
- ; was `load_user_header`, `duckypad_config.py:393-400` at `e8d5d58`
- Since the bug sweep (B16) 
- (was `hid_common.dp_type`, `hid_common.py:113-132` at `e8d5d58`; same fields)
- fixed in the bug sweep: a failed Connect that fell back to a local folder used to keep the old device's `info_dict`
- (was `duckypad_config.py:576-577` at `e8d5d58`)
- (was `shared.dp_file_op`, `shared.py:139-182` at `e8d5d58`)
- since B80

### 3. On-disk layout

- ; was `duck_objs.py:110` and `duckypad_config.py:978`, 999 at `e8d5d58`
- ; was `os.path.splitext`, `duckypad_config.py:996-999` at `e8d5d58`
- (B77 fixed, see §1.1) -> (B77, see §1.1)
- since B54, `9b6ca72`
- ; was `my_compare.py:9-20` at `e8d5d58`

### 3.1 Profile discovery (`profile_reader`)

- Heading: `; at `e8d5d58` `duck_objs.py:141-197``
- (was `duck_objs.build_profile`, `duck_objs.py:193-197` at `e8d5d58`)
- 1..63 on a Pro since B106, 1..31 on a 2020; 1..64 before
- B3, fixed in step 2; it used to skip `n >= 64` and drop the 64th, `duck_objs.py:152` at `e8d5d58`
- (B65, fixed in the bug sweep) -> (B65)
- It used to fall back to legacy discovery, and the next Save tried to write a `profile_info.txt` file where the folder is.
- ; before step 4 a folder named exactly `profile` raised `IndexError`
- was the method `dp_profile.load_from_path`, `duck_objs.py:99-112` at `e8d5d58`; it now returns a new profile
- before the data-loss pass the next save deleted it from the device (B4), now
- used to load as `''` too, so the next Save wrote an empty script over it (B57). Since the bug sweep
- since step L1c 
- ; was `duckypad_config.py:411-412` at `e8d5d58`

### 3.2 App-local storage

- ; was `duckypad_config.py:1024-1027` at `e8d5d58`
- ; was `duckypad_config.py:1955` at `e8d5d58`
- ; was `duckypad_config.py:1940-1946` at `e8d5d58`

### 4. `config.txt` grammar

- (step 4)
- (it was the method `dp_profile.read_config` before step L1c)
- fixed in step 4; it used to wrap to slot `(N - 1) mod 68`, so `z-67` took over key 1 and Save overwrote `key1.txt`
- ; was `save_everything` (`duckypad_config.py:917-1022` at `e8d5d58`)
- B68 fixed, was `z<N> None`
- (B55 fixed) -> (B55)

### 5. duckyPad 2020 vs Pro

- ; was `duckypad_config.py:593-596` at `e8d5d58`
- ; was 585-589
- ; was `duckypad_config.py:1043-1046` at `e8d5d58`
- ; was 1038-1042
- ; was `duckypad_config.py:1661-1663` at `e8d5d58`
- (B50, fixed) -> (B50)
- ; was `place_obsw_buttons_landscape`, `duckypad_config.py:1567-1596` at `e8d5d58`
- ; was `hide_relf`, `duckypad_config.py:1405-1407` at `e8d5d58`
- Expansion frame row: Was **still shown and editable** but not saved (B13, `duckypad_config.py:2066-2067` at `e8d5d58`). Since step 7.11
- Pro column 4 row: Was shown and editable but not saved (B13). Since step 7.11

### 5.1 Key mapping (`key_layout`)

- Heading: `; at `e8d5d58` `duckypad_config.py:865-871`, 381-391`
- ; was `duckypad_config.py:428-429` at `e8d5d58`
- Since step 4 
- (B26 fixed); before, the key kept its 0-based 2020 index.
- ; was `duckypad_config.py:950-951, 975-976` at `e8d5d58`
- Since step 7.11 (B13) 
- since the B69 fix 
- ; was `duckypad_config.py:414-420` at `e8d5d58`
- (was `dp_type()`, `duckypad_config.py:1982-1983` at `e8d5d58`)
- ; was `duck_objs.py:199-202` at `e8d5d58`

### 6. Name rules and limits

- Since the B12 fix, 
- Since step 7.12 

### 7. Diff and sync model

- (was `save_click`, `duckypad_config.py:1029-1051` at `e8d5d58`)
- (was `my_compare.py:9-29` at `e8d5d58`)
- (since step L1d; was `get_file_sync_ops`, `my_compare.py:113-144` at `e8d5d58`)
- Since step 5 (B14 fixed) 
- Before step 5 the delete for an added file targeted the backup folder (`my_compare.py:88-96` at `e8d5d58`).
- Before the data-loss pass anything the loader dropped (unparsed config lines, key files without a config line, unlisted profile folders) was deleted from the device on the next Save (B4). Now
- since the bug sweep also
- Since the data-loss pass 
- since step 5 (B15 fixed) 
- Before, it was never fetched
- , so the header loaded empty.
