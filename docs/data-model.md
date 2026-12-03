# Data model and on-disk format

Current-code references name the module and symbol; line numbers appear only for history and are at `e8d5d58`.

Paths are under `src/`. The same tree layout is used on the SD card, the Pro's mounted drive, the 2020 `hid_dump/` mirror, every backup folder, and the export temp folder (`temp_dir/`). The app-data paths are `shared.app_save_path`, `shared.backup_path`, `shared.hid_dump_path`, `shared.temp_dir_path` and `shared.ext_lib_path`.

History: at `e8d5d58` most constants this file names lived in `shared.py` (paths at 22-28, slot constants and limits at 84-114, `dp_file_op` at 139-182). Step L1b moved the slot ranges, limits, `KEY_NAME_MAX_CHAR_PER_LINE`, the file names and the `USE_UH` / `USE_STDLIB` tags (now `USER_HEADER_SOURCE_TAG_NO_SPACE` / `STDLIB_SOURCE_TAG_NO_SPACE`) to `dp_constants`, `dp_file_op` to `file_op.DpFileOp` and `make_final_script` to `compile_service`. Step L1c left only the model classes in `duck_objs`; the file readers (`read_config`, `load_from_path`, `get_script`, `build_profile*`, `read_profile_order_*`, `import_profile_single`) are module functions in `profile_reader`.

## 1. In-memory objects

Field defaults are in the tables below; the diagram shows only names and types. The class names are those in the code at HEAD.

```mermaid
classDiagram
    class dp_global_settings {
      +list user_header_line_list
      +list stdlib_line_list
    }
    class dp_profile {
      +str path
      +str name
      +list keylist
      +tuple bg_color
      +tuple kd_color
      +bool dim_unused
      +bool is_landscape
      +bool is_upper_re_halfstep
      +bool is_lower_re_halfstep
      +tuple unparsed_config_lines
      +tuple unreadable_key_files
    }
    class dp_key {
      +str path
      +str path_on_release
      +str name
      +str name_line2
      +int index
      +tuple color
      +str script
      +str script_on_release
      +bytes binary_array
      +bytes binary_array_on_release
      +bool allow_abort
      +bool dont_repeat
    }
    class DuckyPadDevice {
      +int device_type
      +int connection_type
      +dict info_dict
    }
    class DpFileOp {
      +str action
      +str local_dir
      +str source_parent
      +str source_path
      +str destination_parent
      +str destination_path
    }
    dp_profile "1" o-- "0..68" dp_key : keylist slots, None means empty
```

Notes on the diagram: `keylist` has 68 slots in Pro layout; `dp_key.index` is always `slot + 1` (B26 fixed in step 4); `DuckyPadDevice.device_type` is 20 / 24 / 255; `DuckyPadDevice.connection_type` is 2 local_dir / 3 usbmsc / 4 hidmsg / 255 unknown; `DpFileOp.action` is `mkdir` / `rmdir` / `cpf` / `rmf`.

Old names: `device_model.DuckyPadDevice` was `hid_common.dp_type` until step L1a, and `file_op.DpFileOp` was `shared.dp_file_op` until step L1b. Their `str()` text still starts `dp_type(` and `dp_file_op(`.

### 1.1 `dp_key` (`duck_objs.dp_key`; at `e8d5d58` `duck_objs.py:4-32`)

| Field | Default | Meaning |
|---|---|---|
| `path`, `path_on_release` | None | Paths of `key<N>.txt` / `key<N>-release.txt`. Not set on load (`profile_reader._key_from_config` builds the key without them); set on save by `profile_store._write_key_files` (was `save_everything`, `duckypad_config.py:977-978` at `e8d5d58`). |
| `name`, `name_line2` | None | Two-line label from `z<N>` / `x<N>` in `config.txt`. Each line is cut to `dp_constants.KEY_NAME_MAX_CHAR_PER_LINE` (7) on edit (`ui_text.clean_key_name_2lines`; was `get_clean_key_name_2lines`, `duckypad_config.py:1677-1689` at `e8d5d58`). A key created only by an `x`/`ab`/`dr`/`SWCOLOR_` line, or by a bare `z<N>`, keeps `name = None` (a bare `z<N>` also ends the read, see §4). Save (`profile_codec.format_key_lines`, B68 fixed) writes no `z<N>` line for it when it writes any other line, else `z<N> ` (empty name, which reads back as `''`); it used to write the literal line `z<N> None`, which the next load named `'None'`. The GUI shows such a key with a blank name: an empty encoder label and the colour title `'Key color for '` (`ui_text.key_name_text`, B68 fixed). On the firmware (Pro `profiles.c` at `b7b861a`, 2020 `firmware/evo/Src/profiles.c` at `f259342`) a missing `z<N>` line, or `z<N> ` with no text, gives an empty name, and an empty first name line dims the key when Dim Unused Keys is on. |
| `index` | None | 1-based number of the key's slot (`slot + 1`) after load (`profile_reader._key_from_config`, called by `profile_reader.load_profile`), after the 2020 -> Pro conversion (`key_layout.dp20_keylist_to_dp24`), after `key_grid_flow.renumber_keys` (GUI wrapper `tk_gui.update_keylist_index`; was `duckypad_config.py:1482-1488` at `e8d5d58`) and after `profile_store.validate_data_objs`. Before step 4 it was 0-based after load and kept the 2020 slot after the conversion (B26, fixed). |
| `color` | None | Per-key RGB; None means use the profile `bg_color`. |
| `script`, `script_on_release` | `''` | duckyScript source. |
| `binary_array`, `binary_array_on_release` | None | Compiled `.dsb` bytes, set during Save (`compile_service.compile_all_scripts`; was `compile_all_scripts`, `duckypad_config.py:886-915` at `e8d5d58`). Since step 2 (B5, B48) `compile_service.compile_key` sets `binary_array_on_release = None` when the release script is blank (`script_text.is_blank_script`), so clearing a release script removes `key<N>-release.txt` and `.dsb` on the next save. Before step 2 the release array was only assigned when the release script was non-empty (`duckypad_config.py:900-906` at `e8d5d58`) and never reset. A key the target has a slot for whose `binary_array` is still None makes `profile_store.write_profile_tree` raise `SaveError` before it writes anything (B77, fixed). |
| `allow_abort`, `dont_repeat` | False | At compile time `compile_service.make_final_script` prepends `$_ALLOW_ABORT = 1` / `$_DONT_REPEAT = 1` (was `shared.py:72-79` at `e8d5d58`). The UI stores the checkbox's Tk `IntVar` value 0/1 (`key_config_flow.set_allow_abort` / `set_dont_repeat`; was `allow_abort_click` / `dont_repeat_click`, `duckypad_config.py:1757-1773` at `e8d5d58`). |

### 1.2 `dp_profile` (`duck_objs.dp_profile`; at `e8d5d58` `duck_objs.py:46-139`; its readers are in `profile_reader` since step L1c)

| Field | Default | `config.txt` keyword |
|---|---|---|
| `path` | None | Folder; rewritten on every save/export to `<target>/profile_<name>` (`profile_store.validate_data_objs`; was `duckypad_config.py:876` at `e8d5d58`) |
| `name` | None | Folder name after the first `_` (`profile_reader.load_profile`; was `load_from_path`, `duck_objs.py:105` at `e8d5d58`) |
| `keylist` | `[None] * MAX_KEY_COUNT` (68) | Indexed by **Pro slot layout**, always, even for a 2020 |
| `bg_color` | `(84,22,180)` (`profile_codec.DEFAULT_BG_COLOR`) | `BG_COLOR r g b` |
| `kd_color` | None | `KEYDOWN_COLOR r g b` (absent = firmware default, UNCERTAIN what that is) |
| `dim_unused` | True | `DIM_UNUSED_KEYS 0` sets False |
| `is_landscape` | False | `IS_LANDSCAPE 1` |
| `is_upper_re_halfstep` / `is_lower_re_halfstep` | False | `UPPER_HS 1` / `LOWER_HS 1` |
| `unparsed_config_lines` | `()` | Not a keyword: the `(line number, text)` pairs of `config.txt` the load did not use, for the load report (B4). Save does not write them back. |
| `unreadable_key_files` | `()` | Not a keyword: the key file names the load could not read; their keys are left out of the model (B57). |

The loader builds each key with `profile_reader._key_from_config`. `dp_profile` has no method to add a key (the test-only `add_key_if_doesnt_exist` was deleted, B100); tests use `profile_support.add_blank_key`.

### 1.3 Other objects

- `dp_global_settings` (`duck_objs.dp_global_settings`): at `e8d5d58` (`duck_objs.py:204-207`) it had mutable defaults `user_header_line_list=[], stdlib_line_list=[]` shared by every instance (B35; fixed in the bug sweep: the defaults are `None` and each instance gets its own empty lists). There is one instance, `APP_STATE.session.settings` (was `this_global_setting`, `duckypad_config.py:217` at `e8d5d58`). Loading a header replaces the list rather than mutating it (`profile_store._load_user_header` and `read_user_header`, used by `profile_store.load_tree`; was `load_user_header`, `duckypad_config.py:393-400` at `e8d5d58`). Since the bug sweep (B16) a folder without a `user_header.txt`, or with one that cannot be read, loads an empty header instead of keeping the previous folder's; an unreadable one is listed in the load report (`SkipReason.UNREADABLE`), so the sync keeps it on the device.
- `device_model.DuckyPadDevice` (was `hid_common.dp_type`, `hid_common.py:113-132` at `e8d5d58`; same fields): `dp20=20` (`device_model.DP_MODEL_OG_DUCKYPAD`), `dp24=24` (`device_model.DP_MODEL_DUCKYPAD_PRO`), `unknown=255`; `local_dir=2`, `usbmsc=3`, `hidmsg=4`, `unknown=255`; `info_dict` is the HID scan dict built by `hid_common.make_dp_info_dict` (`fw_version`, `dp_model`, `serial`, `hid_path`, `hid_msg`). On connect, `connect_flow._connect_and_load` first sets `info_dict = None` together with the `local_dir` reset (B66, fixed in the bug sweep: a failed Connect that fell back to a local folder used to keep the old device's `info_dict`), then sets `device_type` to the raw `dp_model` byte and `info_dict` to the selected device (was `duckypad_config.py:576-577` at `e8d5d58`).
- `file_op.DpFileOp` (was `shared.dp_file_op`, `shared.py:139-182` at `e8d5d58`): one sync step, a frozen dataclass since B80: `action`, `local_dir`, `source_parent` and `source_path` are required `str`, and the two destination fields are None except for a copy. `device_parent` / `device_path` give the device side of any op. The action strings are the `StrEnum` `file_op.FileAction` (B79): `MKDIR="mkdir"`, `RMDIR="rmdir"`, `COPY_FILE="cpf"`, `DELETE_FILE="rmf"`. `==` and `hash` cover all six fields so ops can be de-duplicated in a set (used by `sync_plan.get_remove_sps_ops`).

## 2. Key-slot index space (`dp_constants`)

`MAX_KEY_COUNT = 20 + 6 + 10 + 32 = 68` (`dp_constants.MAX_KEY_COUNT`; `MAX_EXPANSION_CHANNEL = 4 * 8`). Slots are 0-based in memory, 1-based in file names (`key<N>.txt`, `z<N>`, `SWCOLOR_<N>`).

| 0-based slots | 1-based N | Use | Constants |
|---|---|---|---|
| 0-19 | 1-20 | Mechanical switches, 4 columns x 5 rows, row-major | `SW_MATRIX_NUM_COLS=4`, `SW_MATRIX_NUM_ROWS=5`, `MECH_OBSW_COUNT=20` |
| 20-25 | 21-26 | Rotary encoders: RE1 CW, CCW, push; RE2 CW, CCW, push | `BUTTON_RE1_CW=20` .. `BUTTON_RE2_PUSH=25`, `ROTARY_ENCODER_SW_COUNT=6` |
| 26-35 | 27-36 | Spare GPIO, unused (UI creates padding labels, never shown) | `ONBOARD_SPARE_GPIO_COUNT=10` |
| 36-67 | 37-68 | Expansion modules 1-4 x channels 1-8 | `EXP_BUTTON_START=36`, `MAX_EXPANSION_MODULE_COUNT=4`, `CHANNELS_PER_EXPANSION_MODULE=8` |

`dp_constants.is_expansion_button` is true for 36 to 67. Before the B37 fix it also took 68, one past the end.

The UI's slot list (`ui_key_grid.KeyGrid.slots`, built by `ui_key_grid.join_key_grid` in `key_slots.SLOT_ORDER`) is in the same order, so its list position equals the slot. At `e8d5d58` this was `key_button_list`, appended at `duckypad_config.py:1548-1554`, 1598-1655 and 2112-2119.

## 3. On-disk layout

```
<root>/                        SD root | Pro MSC drive | hid_dump/ | profile_backups/<backup>/ | temp_dir/
├── profile_info.txt           profile order, one "<n> <name>" per line (n written 1-based)
├── user_header.txt            optional user header duckyScript (deleted on save if empty)
├── keymaps/                   keyboard layouts (dpkm_<Layout>.txt, UNCERTAIN: inferred from the sync whitelist); owned by the device, never synced
├── profile_<name>/            one per profile, name <= 15 chars (B105)
│   ├── config.txt             labels, flags, colours (section 4)
│   ├── key<N>.txt             on-press source, N = 1-based slot in the TARGET device's numbering
│   ├── key<N>.dsb             compiled on-press bytecode (always written, even for an empty script)
│   ├── key<N>-release.txt     on-release source (written only if not blank; whitespace/newlines only counts as empty, B48)
│   ├── key<N>-release.dsb     compiled on-release bytecode (written if binary_array_on_release is not None)
│   └── state_dpp.sps          written by firmware 3.x; the sync deletes it in every profile folder it changes (see 7)
└── profile<k>_<name>/         legacy naming, read only when profile_info.txt is absent
```

- Release suffix is `-release` with a hyphen (`profile_reader._key_file_names` on load, `profile_store._write_key_files` on save; was `duck_objs.py:110` and `duckypad_config.py:978`, 999 at `e8d5d58`).
- `.dsb` names come from the `.txt` path without its suffix (`profile_store._write_key_files`; was `os.path.splitext`, `duckypad_config.py:996-999` at `e8d5d58`). A key whose `binary_array` is None stops the write before it starts (B77 fixed, see §1.1).
- Encoding (since B54, `9b6ca72`; all through `text_io`):

  | File | Written as | Read as |
  |---|---|---|
  | `profile_info.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `user_header.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `profile_<name>/config.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `key<N>.txt`, `key<N>-release.txt` | UTF-8, LF (the script text as-is) | UTF-8, legacy fallback, universal newlines |
  | `.dsb` | binary | binary (sync MD5 only) |
  | stdlib cache `dpds_stdlib_<time>.txt` (app data, not on the card) | UTF-8, as received / LF | strict UTF-8 |

  The output bytes are the same on every OS. "Legacy fallback": a file that is not valid UTF-8 is decoded with `locale.getpreferredencoding(False)`, or cp1252 when that is UTF-8, which is what older builds wrote on Windows. Before B54, `profile_info.txt` and `user_header.txt` were written with the locale encoding and platform newline (cp1252 + CRLF on Windows), and `config.txt` / `profile_info.txt` / `user_header.txt` were read with the locale encoding (`duck_objs.py:54`, `:143`, `duckypad_config.py:395` at `e8d5d58`).
- The configurator never parses or writes keymap files. Only the sync filter mentions them (`sync_plan.is_duckypad_file`; was `my_compare.py:9-20` at `e8d5d58`). The 2020 `DUMP_SD` may copy them into `hid_dump/` as raw bytes (UNCERTAIN: depends on what the firmware walk sends, `dp20_dumpsd._walk_sd`).

### 3.1 Profile discovery (`profile_reader`; at `e8d5d58` `duck_objs.py:141-197`)

`profile_reader.build_profile(root)` (was `duck_objs.build_profile`, `duck_objs.py:193-197` at `e8d5d58`):

- **With `profile_info.txt`** (`profile_reader.read_profile_order_file`, then `profile_reader._build_profile_with_pfinfo_txt`; the line rule is `profile_codec._parse_profile_order_line`):
  - Each line `"<int> <name>"`. A line that has no name after the number, or whose first word is not an integer, is skipped.
  - Lines with `n > MAX_PROFILE_COUNT (64)` are skipped. Save writes `index+1` (1..63 on a Pro since B106, 1..31 on a 2020; 1..64 before) (`profile_store._write_profile_info`), so all 64 profiles reload (B3, fixed in step 2; it used to skip `n >= 64` and drop the 64th, `duck_objs.py:152` at `e8d5d58`). There is no lower bound: a number of 0 or below is accepted and only sorts the profile first.
  - Stored in a dict keyed by name (duplicates collapse, last number wins), sorted by number.
  - Folder `profile_<name>` must exist, or exactly one free folder that a FAT card takes for it (`profile_reader.listed_folders`: ASCII case, dots and spaces at the end; B118, B120); the profile keeps the listed name. Folders not listed are ignored (B4: the load report lists them and the sync keeps them). Skipped lines are listed as lost lines (`profile_reader.read_profile_order_skips`).
- **If `profile_info.txt` is a folder** (B65, fixed in the bug sweep): `build_profile` raises `domain_errors.ProfileLoadError`; the load fails with an error dialog and loads nothing, and Connect puts the previous target back (B6). It used to fall back to legacy discovery, and the next Save tried to write a `profile_info.txt` file where the folder is.
- **Without it** (legacy, `profile_reader._build_profile_without_pfinfo_txt`): directories `profile<digit>..._<name>`, sorted by the number, first 64. Folders the loader cannot number (`profile`, `profile1x_A`) are skipped (`profile_reader._legacy_profile_number`; before step 4 a folder named exactly `profile` raised `IndexError`, B34).
- `profile_reader.load_profile(path)` (was the method `dp_profile.load_from_path`, `duck_objs.py:99-112` at `e8d5d58`; it now returns a new profile): rejects folders not starting with `profile`; name = text after the first `_`; `profile_reader._read_config`; then loads `key<N>.txt` / `key<N>-release.txt` **only for keys that `config.txt` created** (via a `z<N>`, `x<N>`, `ab`, `dr` or `SWCOLOR_<N>` line), each built by `profile_reader._key_from_config`. A `key<N>.txt` with none of those is ignored; before the data-loss pass the next save deleted it from the device (B4), now the load report lists it and the sync keeps it. A missing script file loads as `''`. A script file that exists but cannot be read (permissions, I/O error, a folder of that name) used to load as `''` too, so the next Save wrote an empty script over it (B57). Since the bug sweep `profile_reader.get_script` raises for it, and `load_profile` leaves that key out of the model: the file goes to `dp_profile.unreadable_key_files`, the key's `config.txt` lines (`ParsedConfig.key_lines`) become lost lines, and the load report lists the file as `SkipReason.UNREADABLE` and the key's other files as `KEY_NOT_LOADED`, so the sync protects them and Save writes nothing over them.
- B71 (accepted 2026-12-02, open): since step L1c `build_profile` and `load_profile` build the profile folder paths and the `profile_info.txt` path with `pathlib`, so on Windows a root given with `/` gives native separators (`E:\profile_info.txt`) where it used to give a mixed path (`E:/profile_info.txt`). Visible only in the B65 dialog text and the loader's log lines; macOS and Linux are unchanged. See [tech-debt.md](tech-debt.md).
- For a 2020 source, `connect_flow.select_root_folder(..., is_dir_for_dp24=False)` makes `profile_store.load_tree` remap the slots with `key_layout.dp20_keylist_to_dp24`. For a local folder the user is asked which model the backup came from (`connect_flow._ask_target_model`; was `duckypad_config.py:411-412` at `e8d5d58`).

### 3.2 App-local storage

See [architecture.md §4.3](architecture.md). Backup folder names: `duckyPad_backup_YYYY-MM-DDTHH-MM-SS` (2020 or unknown) and `duckyPad_Pro_backup_YYYY-MM-DDTHH-MM-SS` (Pro) (`profile_store.make_backup_dir_name`, called through `save_flow.make_backup_dir_name`; was `duckypad_config.py:1024-1027` at `e8d5d58`). Export zip name: `duckyPad_Profile_<name>.zip` (`profile_transfer.zip_profiles`; was `duckypad_config.py:1955` at `e8d5d58`), containing `profile_<name>/` at top level (`shared.zip_directory`). Export first re-saves **all** profiles into `temp_dir/` (`save_flow.save_profile_to_temp_dir`, called by `tk_gui.save_and_zip`; was `duckypad_config.py:1940-1946` at `e8d5d58`).

## 4. `config.txt` grammar

Reader: `profile_codec.parse_config` (step 4); `profile_reader._read_config` only reads the file and applies the result (it was the method `dp_profile.read_config` before step L1c). It strips CR/LF, collapses runs of spaces and matches case-sensitively by **prefix**, first match wins, in this order: `BG_COLOR `, `KEYDOWN_COLOR `, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1`, `LOWER_HS 1` (`profile_codec._COLOR_LINES`, `_FLAG_LINES`), then a first word that starts with `z`, `x`, `ab`, `dr` or `SWCOLOR_` (`profile_codec._key_line_number`). Because the test is a prefix test, a line such as `abc 3` or `drop 3` is read as an `ab` / `dr` line, and `SWCOLOR_x_3 ...` as a colour line for key 3.

The first exception (bad int, index out of range, missing name) ends the read: that line and every later line are not loaded. A key line creates its key before the rest of the line is read. So a bare `z5` (no name) loads key 5 with `name = None` **and** ends the read: every later line of `config.txt` becomes a lost line (B4; `tests/profile/test_profile_codec.py::test_b68_bare_z_line_loads_a_nameless_key_and_ends_the_read`). Key number `N` lands in slot `N - 1`. A key line with `N` of 0 or below (`z0`, `ab 0`, `SWCOLOR_-3 ...`) names no key: it is skipped and reported as a lost line, and the read goes on (B55, fixed in step 4; it used to wrap to slot `(N - 1) mod 68`, so `z-67` took over key 1 and Save overwrote `key1.txt`). Both firmwares ignore such lines too (`atoi` into a `uint8_t`, then a 0 check and a range check, in `profiles.c` of duckyPad-Pro and duckyPad 2020). Numbers above 68 are a bad line that ends the read.

The parser returns frozen records (`ProfileSettings`, `KeyConfig` per slot, `ParsedConfig`); the lines not loaded (unknown words and the bad line plus everything after it) are `ParsedConfig.unparsed_lines`, kept in `dp_profile.unparsed_config_lines` for the load report (B4). A line that writes a profile flag's default value (`DIM_UNUSED_KEYS 1`, `IS_LANDSCAPE 0`, `UPPER_HS 0`, `LOWER_HS 0`, or any other line whose first word is one of those four directives) is not used, but it is not reported as lost either (`profile_codec._DEFAULT_VALUE_DIRECTIVES`), because Save gives the same result by writing nothing.

Writer: `profile_store.write_profile_tree` with the line formatters of `profile_codec` (`format_key_lines`, `format_profile_lines`, `format_color_line`); was `save_everything` (`duckypad_config.py:917-1022` at `e8d5d58`). Order written: per-key `z`/`x`/`ab`/`dr` lines, then profile lines, then `SWCOLOR_N` lines (interleaved with key-file writes).

| Line | Read effect | Written when |
|---|---|---|
| `z<N> <text>` | Create key at slot N-1, set `name` | Every non-None slot that maps to the target device; a key with no name (`name` None) gets no `z<N>` line when it writes an `x`, `ab`, `dr` or `SWCOLOR_` line, else `z<N> ` (empty name; B68 fixed, was `z<N> None`) |
| `x<N> <text>` | `name_line2` | Line 2 non-empty |
| `ab <N>` | `allow_abort = True` | Flag set |
| `dr <N>` | `dont_repeat = True` | Flag set |
| `BG_COLOR r g b` | `bg_color` | Always |
| `KEYDOWN_COLOR r g b` | `kd_color` | `kd_color` not None |
| `DIM_UNUSED_KEYS 0` | `dim_unused = False` | Only when False |
| `IS_LANDSCAPE 1` | `is_landscape` | True |
| `UPPER_HS 1` / `LOWER_HS 1` | encoder half-step | True |
| `SWCOLOR_<N> r g b` | key `color` | `color` not None |

Any line whose first token starts with `z` or `x` is treated as a label line. Space collapsing changes labels containing double spaces. `z0 ...` (or `ab 0`) is skipped as a lost line (B55 fixed); `z69` raises `IndexError` and ends the read.

Example (Pro):

```
z1 Copy
x1 Text
ab 1
z21 VolUp
BG_COLOR 84 22 180
KEYDOWN_COLOR 255 255 255
DIM_UNUSED_KEYS 0
UPPER_HS 1
SWCOLOR_1 238 130 238
```

## 5. duckyPad 2020 vs Pro

| Aspect | duckyPad 2020 (`dp20`, model 20) | duckyPad Pro (`dp24`, model 24) |
|---|---|---|
| Keys | 15 (3 cols x 5 rows) | 20 (4 x 5) + 2 encoders (6 actions) + 32 expansion channels |
| USB PID (VID `0x0483`) | `0xd11c` (`hid_common.dp20_pid`) | `0xd11d` (`hid_common.dpp_pid`) |
| Load path | HID `DUMP_SD` into `hid_dump/` (`connect_flow._load_dp20`; was `duckypad_config.py:593-596` at `e8d5d58`) | Reboot into USB MSC, read the drive (`connect_flow._load_pro`; was 585-589) |
| Save path | HID file ops, then refresh `hid_dump/` from the backup (`save_flow._reboot_device`, `file_sync.refresh_hid_mirror`; was `duckypad_config.py:1043-1046` at `e8d5d58`) | `shutil` copy to the drive, eject, reboot (`save_flow._reboot_device`; was 1038-1042) |
| In-memory layout | Converted to Pro layout on load | Native |
| Key label hint | "7 Letters/1 Line" | "5 Letters/2 Lines" portrait, "4 Letters/2 Lines" landscape (`ui_key_config.KEY_NAME_LIMIT_*`; was `duckypad_config.py:1661-1663` at `e8d5d58`; enforced limit is 7 for both). On a 2020 the name box shows and takes line 1 only; a line 2 the key already has stays in the model, on the key grid and in the saved files (B50, fixed). The serializer writes `x<N>` for a 2020 too (`profile_codec.format_key_lines`); 2020 firmware 3.0.0 to 3.0.4 skips `x` lines |
| "Rotate" / `IS_LANDSCAPE` | Checkbox shown and saved for both models (2020 firmware 3.0.0 to 3.0.4 ignores the line: its parser has no branch for it) | In this app `IS_LANDSCAPE` only changes the on-screen grid; slot numbers and file names are identical in both orientations (`ui_layout.landscape_placements`; was `place_obsw_buttons_landscape`, `duckypad_config.py:1567-1596` at `e8d5d58`) |
| Encoder frame | Hidden, replaced by a "Check out duckyPad Pro" teaser (`ui_key_grid.hide_encoders`, GUI wrapper `tk_gui.hide_relf`; was `hide_relf`, `duckypad_config.py:1405-1407` at `e8d5d58`) | Shown |
| Expansion frame | Was **still shown and editable** but not saved (B13, `duckypad_config.py:2066-2067` at `e8d5d58`). Since step 7.11 hidden and replaced by the same teaser (`ui_key_grid.hide_expansion`) | Shown |
| Pro column 4 | Was shown and editable but not saved (B13). Since step 7.11 taken out of the grid in portrait and landscape and no drag target (`key_grid_flow._place_keys`, `key_grid_flow.find_slot`; the slots come from `key_slots.visible_slots`) | Shown |

### 5.1 Key mapping (`key_layout`; at `e8d5d58` `duckypad_config.py:865-871`, 381-391)

In memory everything uses the Pro layout. A 2020's 3 columns map onto Pro columns 1-3:

| 2020 file N | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pro file N | 1 | 2 | 3 | 5 | 6 | 7 | 9 | 10 | 11 | 13 | 14 | 15 | 17 | 18 | 19 |

- **Load** (`key_layout.dp20_keylist_to_dp24`): `DP20_TO_DP24_LOOKUP_0IDX = {0:0, 1:1, 2:2, 3:4, 4:5, 5:6, 6:8, ..., 14:18}`, keyed on the 2020 key-list slot. It runs when `is_dir_for_dp24 is False`, i.e. a 2020 HID dump or a local folder the user said came from a 2020 (`profile_store.load_tree`; was `duckypad_config.py:428-429` at `e8d5d58`). Since step 4 it sets each moved key's `index` to its new Pro slot + 1 (B26 fixed); before, the key kept its 0-based 2020 index.
- **Save** (`key_layout.get_appropriate_key_index`): if `device_type == dp24`, identity; otherwise `key_layout.DP24_TO_DP20_LOOKUP_1IDX = {1:1, 2:2, 3:3, 5:4, ..., 19:15}`. Pro column 4 (N = 4, 8, 12, 16, 20), encoders (21-26) and expansion (37-68) get None and are **silently skipped** (`profile_store._config_key_lines`, `profile_store._write_key_files_and_colors`; was `duckypad_config.py:950-951, 975-976` at `e8d5d58`). Since step 7.11 (B13) the grid neither shows these slots on a 2020 nor lets a drag drop a key on them, so the UI matches what Save writes; keys that are already there (a Pro tree opened as a 2020 folder) are still dropped, but since the B69 fix Save first asks Yes/No listing them (`dropped_keys`, `save_flow.confirm_dropped_keys`); No cancels Save before anything is written.
- Any `device_type` other than `dp24`, including `unknown` (255), saves in **2020 layout**. In practice `connect_flow.select_root_folder` forces the user to pick dp24 or dp20 when the type is still unknown (`connect_flow._ask_target_model`; was `duckypad_config.py:414-420` at `e8d5d58`).
- Export always uses Pro layout: `export_flow.save_and_zip` builds a temporary `DuckyPadDevice` with `device_type = dp24` (was `dp_type()`, `duckypad_config.py:1982-1983` at `e8d5d58`). Import (`profile_transfer.import_profile_zip`, which calls `profile_reader.import_profile_single`; was `duck_objs.py:199-202` at `e8d5d58`) assumes Pro layout; a profile exported from 2020 data is already in Pro layout, but a hand-made zip of a raw 2020 SD folder would be misread (UNCERTAIN whether anyone does this).

## 6. Name rules and limits

| Limit | Value | Where |
|---|---|---|
| `MAX_PROFILE_COUNT_PRO`, `MAX_PROFILE_COUNT_DP20`, `MAX_PROFILE_COUNT` | 63 (B106), or 31 on a 2020 target (B103; `profile_limit.max_profile_count(device_type)`; Save refuses more). The loader still reads up to `MAX_PROFILE_COUNT` (64), so a 64th profile an older version saved is loaded (B3, see §3.1). Checked by New and Duplicate (`profile_list_flow.add_profile`, `duplicate_selected`: they do nothing when the list is full) and by Import (`save_flow.import_profile`: an error dialog before the file dialog). Before step 7.12 only New checked it (`duckypad_config.py:792` at `e8d5d58`) | `dp_constants`, `profile_limit` |
| Profile name length | 15 UTF-8 bytes, because neither firmware loads a longer name (B105; 16 before). `clean_input(answer, MAX_PROFILE_NAME_LEN)` cuts it in New, Duplicate and Rename, and Save refuses a longer loaded or imported name (`save_flow.has_long_names`) | `dp_constants.MAX_PROFILE_NAME_LEN`; `profile_list_flow` (was `duckypad_config.py:805`, 840, 859 at `e8d5d58`) |
| Profile name chars | printable ASCII 32-126, minus `< > : " / \ \| ? *`; space runs collapsed; result stripped, for a profile name also of dots at the end (B120). Save refuses a loaded name that ends in a dot or a space (`save_flow.has_untrimmed_names`) | `profile_store.clean_input` (was `duckypad_config.py:780-788` at `e8d5d58`) |
| Key label | 2 lines x 7 chars, printable ASCII; line 1 must be non-empty | `dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`, `ui_text.clean_key_name_2lines`, `key_config_flow.rename_key` (was `get_clean_key_name_2lines` 1677-1689 and `key_rename_click` 1691-1708 at `e8d5d58`) |
| `.dsb` size | `MAX_BIN_SIZE = 0xEFFF - 512 - 16 = 60911` bytes | `dsvm_common.MAX_BIN_SIZE`; Save rejects `>=` (`compile_service._is_too_large`; was `duckypad_config.py:907` at `e8d5d58`), like the Pro firmware (`load_dsb`), so the largest file is 60910 bytes; the compiler rejects `>` (`dsvm_make_bytecode`, after the bytecode is assembled; B38). On a 2020 the largest file is 57343 bytes, as its firmware reads no further (`compile_service.MAX_DSB_SIZE_DP20`, B121) |
| Import zip | at most 256 entries, 1 MB per file, 10 MB total | `shared.MAX_FILE_COUNT`, `MAX_FILE_SIZE`, `MAX_TOTAL_UNCOMPRESSED_SIZE`, checked in `shared.unzip_to_own_directory` |

History: at `e8d5d58` the zip limits were at `shared.py:225-258`, and the comment on `MAX_TOTAL_UNCOMPRESSED_SIZE` said "50 MB" for a 10 MB value. Commit #47 removed that stale comment.

Duplicate profile names: names differing only by case, or by trailing dots or spaces, name one folder on FAT/NTFS. Since the B12 fix, Rename rejects such a clash (`profile_names.is_name_taken`) and Save (`profile_store.write_profile_tree`) refuses a model that holds one before it writes anything. Since step 7.12 New, Duplicate (`profile_list_flow.add_profile`, `duplicate_selected`) and Import (`save_flow.import_profile`) refuse a clash too (they did not at `duckypad_config.py:807`, 841, 1937 at `e8d5d58`), and Duplicate and Import respect the profile limit like New. A folder on the device whose name differs from the model's only in ASCII case or in dots and spaces at the end is the same profile for the load and the sync (`profile_names.folder_key`, B118, B120).

## 7. Diff and sync model

Save never edits the device directly. It writes a complete new tree into a fresh backup folder, then makes the device tree match it. The steps in `save_flow.save_click` and `save_flow._sync_to_target` (was `save_click`, `duckypad_config.py:1029-1051` at `e8d5d58`):

1. `save_flow.has_linked_profiles` stops Save when a profile folder is a symlink or junction (B108) or a file Save could write or delete is a symlink (B110), `save_flow.has_too_many_profiles` when the model does not load that many (B103), `save_flow.has_long_names` when a profile name is too long to load (B105); then `save_flow.confirm_dropped_keys` (B69: Yes/No before keys a 2020 has no slot for are left out).
2. `save_flow.save_everything` writes the backup tree; `save_flow.show_skipped_notice_once` then shows the once-per-load notice of what the load skipped (B4).
3. `save_flow._ready_target` checks that the target folder is still there (B18).
4. `file_sync.plan_sync` plans the ops (`sync_scan.get_file_sync_ops`) and returns a frozen `sync_plan.SyncPlan`; nothing is written.
5. `save_flow.confirm_profile_deletes` asks before profiles are deleted (`profile_delete_confirm`).
6. `save_flow.ask_stale_key_files` asks about old key files of a reassigned key (`stale_key_files`); on Yes the plan is made again with those paths released.
7. `save_flow.back_up_device` copies the device tree to `<backup>_device_before_save/` (`device_backup`); a failure stops Save.
8. `file_sync.apply_sync` runs the plan, then `save_flow._reboot_device` ejects and reboots.

Detail and op ordering: [device-protocol.md §7](device-protocol.md) and [user-flows.md §6](user-flows.md).

Sync filter `sync_plan.is_duckypad_file(name)` (was `my_compare.py:9-29` at `e8d5d58`):

- Blacklist first: any name containing `keymaps` (case-insensitive) is never touched.
- Whitelist: name must start (case-insensitive) with `profile_`, `dpkm_`, `config.txt`, `key`, `profile_info.txt` or `user_header.txt`.
- Consequence: `state_dpp.sps` and legacy `profile<k>_x` folders are invisible to the diff; any `profile_*` folder present on the device but not in the backup is deleted, as are `key*` / `config.txt` files inside a kept profile folder that the backup lacks, except paths the load skipped (`LoadReport.protected_paths`, passed as `sync_scan.get_file_sync_ops(..., protected=...)`): those are never deleted, and a folder holding one is emptied around it instead of removed (B4).
- Only the top level and one level of subfolders are compared: `sync_scan.scan_trees` reads those two levels and `sync_plan.plan_sync_ops` plans from them (since step L1d; was `get_file_sync_ops`, `my_compare.py:113-144` at `e8d5d58`).

`state_dpp.sps` deletion (`sync_plan.get_remove_sps_ops`): for every op whose device-side folder (`sync_plan._device_parent`: a copy's `destination_parent`, otherwise `source_parent`) starts with `profile` in any case, one `rmf state_dpp.sps` op on that folder is added (never for a top-level op, whose folder is the device root, B149), one per distinct (local_dir, device folder), sorted. `sync_plan.plan_sync_ops` drops any of these that would delete a protected path (B4). Since step 5 (B14 fixed) a copy's folder is taken from its `destination_parent` (the device), so on MSC and local-folder saves a profile that only gains files also loses the device's `state_dpp.sps`. Before step 5 the delete for an added file targeted the backup folder (`my_compare.py:88-96` at `e8d5d58`).

```mermaid
flowchart TD
    A["save_flow.save_click"] --> B["save_everything into profile_backups/duckyPad_..._backup_TIMESTAMP"]
    B --> P["file_sync.plan_sync (sync_scan.get_file_sync_ops)"]
    P --> Q["confirm profile deletes, stale key files"]
    Q --> R["device_backup: copy device tree to _device_before_save"]
    R --> S["file_sync.apply_sync"]
    S --> C{"connection_type"}
    C -- "usbmsc / local_dir" --> D["sync_exec.apply_ops_msc"]
    C -- "hidmsg" --> E["sync_exec.apply_ops_hid"]
    D --> F["usbmsc: eject_drive + duckypad_hid_sw_reset"]
    E --> G["sw reset, hid_dump = backup + protected paths (refresh_hid_mirror)"]
```

**Data-loss property:** the device is made equal to whatever the app loaded and re-serialized. Before the data-loss pass anything the loader dropped (unparsed config lines, key files without a config line, unlisted profile folders) was deleted from the device on the next Save (B4). Now the load records those files and folders (`load_report.LoadReport`; since the bug sweep also key files and a `user_header.txt` it could not read, B57, B16) and the sync never deletes them; Save warns once per load and lists them ([user-flows.md §6.4](user-flows.md)). Lost `config.txt` and `profile_info.txt` lines are still not written back (both files are rewritten from the model); the notice lists them. What the serializer skips (2020-unmappable slots of a loaded Pro tree saved for a 2020) is model-owned and still deleted, after the B69 question. The timestamped backup of the *new* state is kept; it holds only what was loaded. Since the data-loss pass the device's top-level entries that the sync filter accepts (`sync_plan.is_duckypad_file`) are also copied to `<backup>_device_before_save/` before each sync (`device_backup`).

2020: since step 5 (B15 fixed) `dump_sd` fetches `/user_header.txt` by name after `profile_info.txt` and skips it when the card has none (`dp20_dumpsd._dump_optional_file`). Before, it was never fetched (the firmware walk covers only `/profile_*` folders), so the header loaded empty.
