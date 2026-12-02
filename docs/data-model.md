# Data model and on-disk format

Paths are under `src/`. The same tree layout is used on the SD card, the Pro's mounted drive, the 2020 `hid_dump/` mirror, every backup folder, and the export temp folder (`temp_dir/`). App-data paths are defined in `shared.py:22-28`. Since step L1b the paths are at `shared.py:36-42`, and the constants this file cites in `shared.py` (slot ranges, limits, `KEY_NAME_MAX_CHAR_PER_LINE`, the file names and the `USE_UH` / `USE_STDLIB` tags, now `USER_HEADER_SOURCE_TAG_NO_SPACE` / `STDLIB_SOURCE_TAG_NO_SPACE`) live in `dp_constants.py`, `dp_file_op` is `file_op.DpFileOp` and `make_final_script` is in `compile_service`; the other `shared.py:N` citations are history. Since step L1c `duck_objs.py` holds only the model classes; the file readers it cites (`read_config`, `load_from_path`, `get_script`, `build_profile*`, `read_profile_order_*`, `_legacy_profile_number`, `import_profile_single`) are module functions in `profile_reader.py`, and their `duck_objs.py:N` citations are history unless a `profile_reader.py:N` line is given.

## 1. In-memory objects

Field defaults are in the tables below; the diagram shows only names and types.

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
      +add_key_if_doesnt_exist(index)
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
    class dp_type {
      +int device_type
      +int connection_type
      +dict info_dict
    }
    class dp_file_op {
      +str action
      +str local_dir
      +str source_parent
      +str source_path
      +str destination_parent
      +str destination_path
    }
    dp_profile "1" o-- "0..68" dp_key : keylist slots, None means empty
```

Notes on the diagram: `keylist` has 68 slots in Pro layout; `dp_key.index` is always `slot + 1` (B26 fixed in step 4); `dp_type.device_type` is 20 / 24 / 255; `dp_type.connection_type` is 2 local_dir / 3 usbmsc / 4 hidmsg / 255 unknown; `dp_file_op.action` is `mkdir` / `rmdir` / `cpf` / `rmf`.

### 1.1 `dp_key` (`duck_objs.py:4-32`; since step L1c `duck_objs.py:5-33`)

| Field | Default | Meaning |
|---|---|---|
| `path`, `path_on_release` | None | Paths of `key<N>.txt` / `key<N>-release.txt`. Not set on load (`add_key_if_doesnt_exist` calls `dp_key()` with no args, `duck_objs.py:47-50`); set by `save_everything` (`duckypad_config.py:977-978`). |
| `name`, `name_line2` | None | Two-line label from `z<N>` / `x<N>` in `config.txt`. Each line is cut to `KEY_NAME_MAX_CHAR_PER_LINE = 7` (`shared.py:106`) on edit (`ui_text.clean_key_name_2lines`, `ui_text.py:44`; was `get_clean_key_name_2lines`, `duckypad_config.py:1677-1689` at `e8d5d58`). A key created only by an `x`/`ab`/`dr`/`SWCOLOR_` line, or by a bare `z<N>`, keeps `name = None`. Save (`profile_codec.format_key_lines`, B68 fixed) writes no `z<N>` line for it when it writes any other line, else `z<N> ` (empty name, which reads back as `''`); it used to write the literal line `z<N> None`, which the next load named `'None'`. The GUI shows such a key with a blank name: an empty encoder label and the colour title `'Key color for '` (`ui_text.key_name_text`, B68 fixed). On the firmware (Pro `profiles.c` at `b7b861a`, 2020 `firmware/evo/Src/profiles.c` at `f259342`) a missing `z<N>` line, or `z<N> ` with no text, gives an empty name, and an empty first name line dims the key when Dim Unused Keys is on. |
| `index` | None | 1-based number of the key's slot (`slot + 1`) after load (`duck_objs.load_from_path`, now `profile_reader.load_profile`), after the 2020 -> Pro conversion (`key_layout.dp20_keylist_to_dp24`), after `update_keylist_index` (`duckypad_config.py:1482-1488`) and after `validate_data_objs`. Before step 4 it was 0-based after load and kept the 2020 slot after the conversion (B26, fixed). |
| `color` | None | Per-key RGB; None means use the profile `bg_color`. |
| `script`, `script_on_release` | `''` | duckyScript source. |
| `binary_array`, `binary_array_on_release` | None | Compiled `.dsb` bytes, set during Save (`compile_all_scripts`, `duckypad_config.py:886-915`). Since step 2 (B5, B48) `compile_service.compile_key` sets `binary_array_on_release = None` when the release script is blank (`script_text.is_blank_script`), so clearing a release script removes `key<N>-release.txt` and `.dsb` on the next save. Before step 2 the release array was only assigned when the release script was non-empty (900-906 at `e8d5d58`) and never reset. |
| `allow_abort`, `dont_repeat` | False | At compile time `make_final_script` prepends `$_ALLOW_ABORT = 1` / `$_DONT_REPEAT = 1` (`shared.py:72-79`). The UI stores these as Tk `IntVar` 0/1 (`allow_abort_click` / `dont_repeat_click`, `duckypad_config.py:1757-1773`). |

### 1.2 `dp_profile` (`duck_objs.py:46-139`; since step L1c `duck_objs.py:35-63`, its readers are in `profile_reader`)

| Field | Default | `config.txt` keyword |
|---|---|---|
| `path` | None | Folder; rewritten on every save/export to `<target>/profile_<name>` (`validate_data_objs`, `duckypad_config.py:876`) |
| `name` | None | Folder name after the first `_` (`load_from_path`, `duck_objs.py:105`; now `profile_reader.load_profile`) |
| `keylist` | `[None] * MAX_KEY_COUNT` (68) | Indexed by **Pro slot layout**, always, even for a 2020 |
| `bg_color` | `(84,22,180)` | `BG_COLOR r g b` |
| `kd_color` | None | `KEYDOWN_COLOR r g b` (absent = firmware default, UNCERTAIN what that is) |
| `dim_unused` | True | `DIM_UNUSED_KEYS 0` sets False |
| `is_landscape` | False | `IS_LANDSCAPE 1` |
| `is_upper_re_halfstep` / `is_lower_re_halfstep` | False | `UPPER_HS 1` / `LOWER_HS 1` |

### 1.3 Other objects

- `dp_global_settings(user_header_line_list=[], stdlib_line_list=[])` (`duck_objs.py:204-207`) had mutable defaults shared by every instance (B35; fixed in the bug sweep: the defaults are `None` and each instance gets its own empty lists); one instance, `this_global_setting` (`duckypad_config.py:217`; since step 7.5a: `APP_STATE.settings`). `load_user_header` replaces the list rather than mutating it (`duckypad_config.py:393-400`). Since the bug sweep (B16) a folder without a `user_header.txt`, or with one that cannot be read, loads an empty header instead of keeping the previous folder's; an unreadable one is listed in the load report (`SkipReason.UNREADABLE`), so the sync keeps it on the device.
- `dp_type` (`hid_common.py:113-132`; since step L1a `device_model.DuckyPadDevice`, `device_model.py:22`, with the same fields, and its `str()` still starts `dp_type(`): `dp20=20` (`DP_MODEL_OG_DUCKYPAD`), `dp24=24` (`DP_MODEL_DUCKYPAD_PRO`), `unknown=255`; `local_dir=2`, `usbmsc=3`, `hidmsg=4`, `unknown=255`; `info_dict` is the HID scan dict built by `make_dp_info_dict` (`hid_common.py:35-43`: `fw_version`, `dp_model`, `serial`, `hid_path`, `hid_msg`). On connect, `device_type` is set to the raw `dp_model` byte (`duckypad_config.py:576` at `e8d5d58`; since step 7.6 `connect_flow._connect_and_load`, `connect_flow.py:237`).
- `dp_file_op` (`shared.py:139-182`): one sync step; action strings are instance attributes `mkdir="mkdir"`, `rmdir="rmdir"`, `copy_file="cpf"`, `delete_file="rmf"`. `__eq__`/`__hash__` over all six fields so ops can be de-duplicated in a set (used by `get_remove_sps_ops`, `my_compare.py:168-180`).

## 2. Key-slot index space (`shared.py:84-114`)

`MAX_KEY_COUNT = 20 + 6 + 10 + 32 = 68` (`shared.py:114`; `MAX_EXPANSION_CHANNEL = 4 * 8` at `shared.py:15-17`). Slots are 0-based in memory, 1-based in file names (`key<N>.txt`, `z<N>`, `SWCOLOR_<N>`).

| 0-based slots | 1-based N | Use | Constants |
|---|---|---|---|
| 0-19 | 1-20 | Mechanical switches, 4 columns x 5 rows, row-major | `SW_MATRIX_NUM_COLS=4`, `SW_MATRIX_NUM_ROWS=5`, `MECH_OBSW_COUNT=20` |
| 20-25 | 21-26 | Rotary encoders: RE1 CW, CCW, push; RE2 CW, CCW, push | `BUTTON_RE1_CW=20` .. `BUTTON_RE2_PUSH=25`, `ROTARY_ENCODER_SW_COUNT=6` |
| 26-35 | 27-36 | Spare GPIO, unused (UI creates padding labels, never shown) | `ONBOARD_SPARE_GPIO_COUNT=10` |
| 36-67 | 37-68 | Expansion modules 1-4 x channels 1-8 | `EXP_BUTTON_START=36`, `MAX_EXPANSION_MODULE_COUNT=4`, `CHANNELS_PER_EXPANSION_MODULE=8` |

The docstring at `shared.py:84-89` says "36 to 65"; that is stale. `is_expansion_button` (`shared.py:103-104`) tests `<= 36 + 32` (68), one past the end; harmless.

The UI's `key_button_list` is built in the same order, so its list position equals the slot (`duckypad_config.py:1548-1554`, 1598-1655, 2112-2119).

## 3. On-disk layout

```
<root>/                        SD root | Pro MSC drive | hid_dump/ | profile_backups/<backup>/ | temp_dir/
├── profile_info.txt           profile order, one "<n> <name>" per line (n written 1-based)
├── user_header.txt            optional user header duckyScript (deleted on save if empty)
├── keymaps/                   keyboard layouts (dpkm_<Layout>.txt, UNCERTAIN: inferred from the sync whitelist); owned by the device, never synced
├── profile_<name>/            one per profile, name <= 16 chars
│   ├── config.txt             labels, flags, colours (section 4)
│   ├── key<N>.txt             on-press source, N = 1-based slot in the TARGET device's numbering
│   ├── key<N>.dsb             compiled on-press bytecode (always written, even for an empty script)
│   ├── key<N>-release.txt     on-release source (written only if not blank; whitespace/newlines only counts as empty, B48)
│   ├── key<N>-release.dsb     compiled on-release bytecode (written if binary_array_on_release is not None)
│   └── state.sps              written by firmware (UNCERTAIN, no code here writes it); the sync adds delete ops for it (see 7)
└── profile<k>_<name>/         legacy naming, read only when profile_info.txt is absent
```

- Release suffix is `-release` with a hyphen (`duck_objs.py:110`, now `profile_reader._key_file_names`; `duckypad_config.py:978`, 999).
- `.dsb` names come from `os.path.splitext` of the `.txt` path (`duckypad_config.py:996-999`).
- Encoding (since B54, `9b6ca72`; all through `text_io.py`):

  | File | Written as | Read as |
  |---|---|---|
  | `profile_info.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `user_header.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `profile_<name>/config.txt` | UTF-8, LF | UTF-8, legacy fallback, universal newlines |
  | `key<N>.txt`, `key<N>-release.txt` | UTF-8, LF (the script text as-is) | UTF-8, legacy fallback, universal newlines |
  | `.dsb` | binary | binary (sync MD5 only) |
  | stdlib cache `dpds_stdlib_<time>.txt` (app data, not on the card) | UTF-8, as received / LF | strict UTF-8 |

  The output bytes are the same on every OS. "Legacy fallback": a file that is not valid UTF-8 is decoded with `locale.getpreferredencoding(False)`, or cp1252 when that is UTF-8, which is what older builds wrote on Windows. Before B54, `profile_info.txt` and `user_header.txt` were written with the locale encoding and platform newline (cp1252 + CRLF on Windows), and `config.txt` / `profile_info.txt` / `user_header.txt` were read with the locale encoding (`duck_objs.py:54`, `:143`, `duckypad_config.py:395` at `e8d5d58`).
- The configurator never parses or writes keymap files. Only the sync filter mentions them (`my_compare.py:9-20`). The 2020 `DUMP_SD` may copy them into `hid_dump/` as raw bytes (UNCERTAIN: depends on what the firmware walk sends, `dp20_dumpsd.py:69-135`).

### 3.1 Profile discovery (`duck_objs.py:141-197`; now `profile_reader.py:150-217`)

`build_profile(root)` (`duck_objs.py:193-197`; now `profile_reader.build_profile`, `profile_reader.py:204-217`):

- **With `profile_info.txt`** (`read_profile_order_file`, 141-159, then `build_profile_with_pfinfo_txt`, 161-178; since step L1c the private `_build_profile_with_pfinfo_txt`):
  - Each line `"<int> <name>"`; unparsable lines skipped.
  - Lines with `n > MAX_PROFILE_COUNT (64)` skipped (155). Save writes `index+1` (1..64) (`profile_store._write_profile_info`), so all 64 profiles reload (B3, fixed in step 2; it used to skip `n >= 64` and drop the 64th).
  - Stored in a dict keyed by name (duplicates collapse, last number wins), sorted by number.
  - Folder `profile_<name>` must exist; folders not listed are ignored (B4: the load report lists them and the sync keeps them). Unparsable and above-64 lines are listed as lost lines (`read_profile_order_skips`).
- **If `profile_info.txt` is a folder** (B65, fixed in the bug sweep): `build_profile` raises `domain_errors.ProfileLoadError`; the load fails with an error dialog and loads nothing, and Connect puts the previous target back (B6). It used to fall back to legacy discovery, and the next Save tried to write a `profile_info.txt` file where the folder is.
- **Without it** (legacy, 180-191): directories `profile<digit>..._<name>`, sorted by the number, first 64. Folders the loader cannot number (`profile`, `profile1x_A`) are skipped (`profile_reader._legacy_profile_number`, `duck_objs` before step L1c; before step 4 a folder named exactly `profile` raised `IndexError`, B34).
- `dp_profile.load_from_path` (99-112; since step L1c the module function `profile_reader.load_profile(path)`, which returns a new profile): rejects folders not starting with `profile`; name = text after the first `_`; `read_config` (`profile_reader._read_config` since step L1c); then loads `key<N>.txt` / `key<N>-release.txt` **only for keys that `config.txt` created** (via a `z<N>`, `x<N>`, `ab`, `dr` or `SWCOLOR_<N>` line). A `key<N>.txt` with none of those is ignored; before the data-loss pass the next save deleted it from the device (B4), now the load report lists it and the sync keeps it. A missing script file loads as `''`. A script file that exists but cannot be read (permissions, I/O error, a folder of that name) used to load as `''` too, so the next Save wrote an empty script over it (B57). Since the bug sweep `get_script` raises for it, and `load_from_path` leaves that key out of the model: the file goes to `dp_profile.unreadable_key_files`, the key's `config.txt` lines (`ParsedConfig.key_lines`) become lost lines, and the load report lists the file as `SkipReason.UNREADABLE` and the key's other files as `KEY_NOT_LOADED`, so the sync protects them and Save writes nothing over them.
- For a 2020 source, `connect_flow.select_root_folder(..., is_dir_for_dp24=False)` then remaps slots with `key_layout.dp20_keylist_to_dp24`, called from `profile_store.load_tree` (`profile_store.py:141-144`). For a local folder the user is asked which model the backup came from (`duckypad_config.py:411-412` at `e8d5d58`; since step 7.6 `connect_flow.py:77-78`).

### 3.2 App-local storage

See [architecture.md §4.3](architecture.md). Backup folder names: `duckyPad_backup_YYYY-MM-DDTHH-MM-SS` (2020 or unknown) and `duckyPad_Pro_backup_YYYY-MM-DDTHH-MM-SS` (Pro) (`duckypad_config.py:1024-1027`). Export zip name: `duckyPad_Profile_<name>.zip` (`duckypad_config.py:1955`), containing `profile_<name>/` at top level (`zip_directory`, `shared.py:202-210`). Export first re-saves **all** profiles into `temp_dir/` (`save_profile_to_temp_dir`, `duckypad_config.py:1940-1946`).

## 4. `config.txt` grammar

Reader: `profile_codec.parse_config` (step 4; `dp_profile.read_config`, `profile_reader._read_config` since step L1c, only reads the file and applies the result). It strips CR/LF, collapses runs of spaces, matches case-sensitively, first match wins (`if/elif` chain in this order: `BG_COLOR `, `KEYDOWN_COLOR `, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1`, `LOWER_HS 1`, `z`, `x`, `ab`, `dr`, `SWCOLOR_`). The first exception (bad int, index out of range) abandons the rest of the file. A key line creates its key before the rest of the line is read, so `z5` with no name still loads key 5 with no name. Key number `N` lands in slot `N - 1`. A key line with `N` of 0 or below (`z0`, `ab 0`, `SWCOLOR_-3 ...`) names no key: it is skipped and reported as a lost line, and the read goes on (B55, fixed in step 4; it used to wrap to slot `(N - 1) mod 68`, so `z-67` took over key 1 and Save overwrote `key1.txt`). Both firmwares ignore such lines too (`atoi` into a `uint8_t`, then a 0 check and a range check, in `profiles.c` of duckyPad-Pro and duckyPad 2020). Numbers above 68 are a bad line that ends the read. The parser returns frozen records (`ProfileSettings`, `KeyConfig` per slot, `ParsedConfig`); the lines not loaded (unknown words and the bad line plus everything after it) are `ParsedConfig.unparsed_lines`, kept in `dp_profile.unparsed_config_lines` for the load report (B4).

Writer: `profile_store.write_profile_tree` with the line formatters of `profile_codec` (`format_key_lines`, `format_profile_lines`, `format_color_line`); was `save_everything` (`duckypad_config.py:917-1022`). Order written: per-key `z`/`x`/`ab`/`dr` lines, then profile lines, then `SWCOLOR_N` lines (interleaved with key-file writes).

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

Any line whose first token starts with `z` or `x` is treated as a label line. Space collapsing changes labels containing double spaces. `z0 ...` (or `ab 0`) is skipped as a lost line (B55 fixed); `z69` raises `IndexError` and abandons the rest of the file.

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
| USB PID (VID `0x0483`) | `0xd11c` | `0xd11d` (`hid_common.py:5-6`, 16) |
| Load path | HID `DUMP_SD` into `hid_dump/` (`duckypad_config.py:593-596`) | Reboot into USB MSC, read the drive (585-589) |
| Save path | HID file ops, then refresh `hid_dump/` from the backup (`duckypad_config.py:1043-1046`) | `shutil` copy to the drive, eject, reboot (1038-1042) |
| In-memory layout | Converted to Pro layout on load | Native |
| Key label hint | "7 Letters/1 Line" | "5 Letters/2 Lines" portrait, "4 Letters/2 Lines" landscape (`duckypad_config.py:1661-1663`; enforced limit is 7 for both). The editor accepts a second line for both models, and the serializer writes `x<N>` for a 2020 too (953-954); 2020 firmware handling of `x` lines is UNCERTAIN (tech-debt B50) |
| "Rotate" / `IS_LANDSCAPE` | Checkbox shown and saved for both models (effect on 2020 firmware UNCERTAIN) | In this app `IS_LANDSCAPE` only changes the on-screen grid; slot numbers and file names are identical in both orientations (`place_obsw_buttons_landscape`, `duckypad_config.py:1567-1596`) |
| Encoder frame | Hidden, replaced by a "Check out duckyPad Pro" teaser (`hide_relf`, `duckypad_config.py:1401-1411`) | Shown |
| Expansion frame | Was **still shown and editable** but not saved (B13, `duckypad_config.py:2066-2067` at `e8d5d58`). Since step 7.11 hidden and replaced by the same teaser (`ui_key_grid.hide_expansion`) | Shown |
| Pro column 4 | Was shown and editable but not saved (B13). Since step 7.11 taken out of the grid in portrait and landscape and no drag target (`key_grid_flow._place_keys`, `find_slot`; the slots come from `ui_layout.visible_slots`) | Shown |

### 5.1 Key mapping (`duckypad_config.py:865-871`, 381-391)

In memory everything uses the Pro layout. A 2020's 3 columns map onto Pro columns 1-3:

| 2020 file N | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pro file N | 1 | 2 | 3 | 5 | 6 | 7 | 9 | 10 | 11 | 13 | 14 | 15 | 17 | 18 | 19 |

- **Load** (`key_layout.dp20_keylist_to_dp24`): `DP20_TO_DP24_LOOKUP_0IDX = {0:0, 1:1, 2:2, 3:4, 4:5, 5:6, 6:8, ..., 14:18}`, keyed on the 2020 key-list slot. It runs when `is_dir_for_dp24 is False`, i.e. a 2020 HID dump or a local folder the user said came from a 2020 (`duckypad_config.py:428-429`). Since step 4 it sets each moved key's `index` to its new Pro slot + 1 (B26 fixed); before, the key kept its 0-based 2020 index.
- **Save** (`key_layout.get_appropriate_key_index`, `key_layout.py:29-36`): if `device_type == dp24`, identity; otherwise `DP24_TO_DP20_LOOKUP_1IDX = {1:1, 2:2, 3:3, 5:4, ..., 19:15}` (`key_layout.py:20`). Pro column 4 (N = 4, 8, 12, 16, 20), encoders (21-26) and expansion (37-68) get None and are **silently skipped** (`duckypad_config.py:950-951, 975-976` at `e8d5d58`). Since step 7.11 (B13) the grid neither shows these slots on a 2020 nor lets a drag drop a key on them, so the UI matches what Save writes; keys that are already there (a Pro tree opened as a 2020 folder) are still dropped, but since the B69 fix Save first asks Yes/No listing them (`dropped_keys`, `save_flow.confirm_dropped_keys`); No cancels Save before anything is written.
- Any `device_type` other than `dp24`, including `unknown` (255), saves in **2020 layout**. In practice `connect_flow.select_root_folder` forces the user to pick dp24 or dp20 when the type is still unknown (`duckypad_config.py:414-420` at `e8d5d58`; since step 7.6 `connect_flow._ask_target_model`, `connect_flow.py:49-56`).
- Export always uses Pro layout (it builds a temporary `dp_type` (`DuckyPadDevice` since step L1a) with `device_type = dp24`, 1982-1983). Import (`duck_objs.import_profile_single`, `duck_objs.py:199-202`; now `profile_reader.import_profile_single`, `profile_reader.py:220-222`) assumes Pro layout; a profile exported from 2020 data is already in Pro layout, but a hand-made zip of a raw 2020 SD folder would be misread (UNCERTAIN whether anyone does this).

## 6. Name rules and limits

| Limit | Value | Where |
|---|---|---|
| `MAX_PROFILE_COUNT` | 64 (all 64 survive a round trip since the B3 fix, see §3.1). Enforced only by New (`duckypad_config.py:792`); Duplicate and Import do not check | `shared.py:113` |
| Profile name length | 16 (`clean_input(answer, MAX_PROFILE_NAME_LEN)`) | `shared.py:14`; `duckypad_config.py:805`, 840, 859 |
| Profile name chars | printable ASCII 32-126, minus `< > : " / \ | ? *`; space runs collapsed; result stripped | `clean_input`, `duckypad_config.py:778-788` |
| Key label | 2 lines x 7 chars, printable ASCII; line 1 must be non-empty | `shared.py:106`, `get_clean_key_name_2lines` 1677-1689, `key_rename_click` 1691-1708 |
| `.dsb` size | `MAX_BIN_SIZE = 0xEFFF - 512 - 16 = 60911` bytes | `dsvm_common.py:572-575`; GUI rejects `>=` (`duckypad_config.py:907`), compiler rejects `>` (`dsvm_make_bytecode.py:568`) |
| Import zip | at most 256 entries, 1 MB per file, 10 MB total (comment wrongly says 50 MB) | `shared.py:225-258` |

Duplicate profile names: names differing only by case, or by trailing dots or spaces, name one folder on FAT/NTFS. Since the B12 fix, Rename rejects such a clash (`profile_names.is_name_taken`) and Save (`profile_store.write_profile_tree`) refuses a model that holds one before it writes anything. Since step 7.12 New, Duplicate (`profile_list_flow`) and Import (`save_flow.import_profile`) refuse a clash too (807, 841, 1937 at `e8d5d58`), and Duplicate and Import respect `MAX_PROFILE_COUNT` like New.

## 7. Diff and sync model

Save never edits the device directly. It writes a complete new tree into a fresh backup folder (`save_click`, `duckypad_config.py:1029-1051`; since step 7.7 `save_flow.save_click`), then makes the device tree match it (`file_sync.duckypad_file_sync`, `file_sync.py`). Detail and op ordering: [device-protocol.md §7](device-protocol.md) and [user-flows.md §6](user-flows.md).

Sync filter `is_duckypad_file(name)` (`my_compare.py:9-29`):

- Blacklist first: any name containing `keymaps` (case-insensitive) is never touched.
- Whitelist: name must start (case-insensitive) with `profile_`, `dpkm_`, `config.txt`, `key`, `profile_info.txt` or `user_header.txt`.
- Consequence: `state.sps` and legacy `profile<k>_x` folders are invisible to the diff; any `profile_*` folder present on the device but not in the backup is deleted, as are `key*` / `config.txt` files inside a kept profile folder that the backup lacks, except paths the load skipped (`LoadReport.protected_paths`, passed as `get_file_sync_ops(..., protected=...)`, in `sync_scan` since step L1d): those are never deleted, and a folder holding one is emptied around it instead of removed (B4).
- Only the top level and one level of subfolders are compared (`get_file_sync_ops`, `my_compare.py:113-144`; since step L1d `sync_scan.scan_trees` reads those two levels and `sync_plan.plan_sync_ops` plans from them).

`state.sps` deletion (`sync_plan.get_remove_sps_ops`, `sync_plan.py:355-372`; since step L1d `sync_plan.py:311-327`): for every op whose device-side folder (`_device_parent`: a copy's `destination_parent`, otherwise `source_parent`) starts with `profile`, one `rmf state.sps` op on that folder is added, one per distinct (local_dir, device folder), sorted. `get_file_sync_ops` drops any of these that would delete a protected path (`sync_plan.py:285-286`; since step L1d `plan_sync_ops`, `sync_plan.py:232-234`, B4). Since step 5 (B14 fixed) a copy's folder is taken from its `destination_parent` (the device), so on MSC and local-folder saves a profile that only gains files also loses the device's `state.sps` (`sync_plan._device_parent`, `sync_plan.py:348-352`; since step L1d 304-308). Before step 5 the delete for an added file targeted the backup folder (`my_compare.py:88-96` at `e8d5d58`).

```mermaid
flowchart TD
    A["save_flow.save_click"] --> B["save_everything into profile_backups/duckyPad_..._backup_TIMESTAMP"]
    B --> C{"connection_type"}
    C -- "usbmsc / local_dir" --> D["sync_scan.get_file_sync_ops then sync_exec.apply_ops_msc"]
    C -- "hidmsg" --> E["file_sync.duckypad_file_sync_hid"]
    D --> F["usbmsc: eject_drive + duckypad_hid_sw_reset"]
    E --> G["sw reset, hid_dump = backup + protected paths (refresh_hid_mirror)"]
```

**Data-loss property:** the device is made equal to whatever the app loaded and re-serialized. Before the data-loss pass anything the loader dropped (unparsed config lines, key files without a config line, unlisted profile folders) was deleted from the device on the next Save (B4). Now the load records those files and folders (`load_report.LoadReport`; since the bug sweep also key files and a `user_header.txt` it could not read, B57, B16) and the sync never deletes them; Save warns once per load and lists them ([user-flows.md §6.4](user-flows.md)). Lost `config.txt` and `profile_info.txt` lines are still not written back (both files are rewritten from the model); the notice lists them. What the serializer skips (2020-unmappable slots of a loaded Pro tree saved for a 2020) is model-owned and still deleted. The timestamped backup of the *new* state is kept; it holds only what was loaded, and the device's previous state is backed up only to the extent it was loaded.

2020: since step 5 (B15 fixed) `dump_sd` fetches `/user_header.txt` by name after `profile_info.txt` and skips it when the card has none (`dp20_dumpsd._dump_optional_file`). Before, it was never fetched (the firmware walk covers only `/profile_*` folders), so the header loaded empty.
