# Domain

The configurator edits macro profiles for two keypads. A profile is a folder of key scripts plus a `config.txt`; the app compiles each script to bytecode the firmware runs.

The full on-disk reference is [[docs/data-model.md]].

## Devices

Two models share one code path. In memory everything uses the Pro layout, and the 2020 is translated at load and save time.

The **duckyPad 2020** (model `dp20`, USB PID `0xd11c`) has 15 keys in 3 columns and talks HID only. The **duckyPad Pro** (model `dp24`, PID `0xd11d`) has 20 keys in 4 columns, two rotary encoders and up to four expansion modules, and can reboot into USB mass storage. [[src/dpconfig/domain/device_model.py#DuckyPadDevice]] records the model, the connection type (HID, mass storage, or a local folder) and the info the device reported.

## Key slots

Every profile has 68 key slots, 0-based in memory and 1-based in file names such as `key5.txt` and `z5`.

[[src/dpconfig/domain/dp_constants.py#MAX_KEY_COUNT]] is 20 + 6 + 10 + 32:

- 0 to 19 are the mechanical switches, 4 columns by 5 rows, row-major.
- 20 to 25 are the encoder actions: clockwise, counter-clockwise and push for each knob.
- 26 to 35 are spare GPIO, never used.
- 36 to 67 are expansion modules 1 to 4, channels 1 to 8 ([[src/dpconfig/domain/dp_constants.py#is_expansion_button]]).

The UI's slot list follows [[src/dpconfig/domain/key_slots.py#SLOT_ORDER]], so a list position equals the slot number.

### 2020 key mapping

The 2020's three columns map onto Pro columns 1 to 3. Pro column 4, the encoders and the expansion slots have no 2020 equivalent.

[[src/dpconfig/domain/key_layout.py#dp20_keylist_to_dp24]] remaps on load. [[src/dpconfig/domain/key_layout.py#get_appropriate_key_index]] maps back on save and returns None for slots a 2020 lacks; Save skips those keys after asking (B69). The grid hides those slots on a 2020 and refuses drops onto them, so the screen matches what Save writes. Export always writes the Pro layout.

## Profiles and the tree

A profile tree has the same layout everywhere: the SD card, the Pro's drive, the 2020 dump mirror, each backup folder and the export temp folder.

At the root, `profile_info.txt` lists the profile order as `<n> <name>` lines and `user_header.txt` holds optional shared duckyScript. Each profile is a folder `profile_<name>/` with `config.txt`, `key<N>.txt` (on press), `key<N>-release.txt` (on release) and the compiled `.dsb` of each. `keymaps/` belongs to the device and the app never touches it.

[[src/dpconfig/adapters/profile_reader.py#build_profile]] discovers profiles, from `profile_info.txt` when present, else from legacy `profile<k>_<name>` folders. [[src/dpconfig/adapters/profile_reader.py#load_profile]] loads keys only for slots that `config.txt` mentions. [[src/dpconfig/adapters/profile_store.py#write_profile_tree]] writes a whole tree from the model.

The model classes are [[src/dpconfig/domain/duck_objs.py#dp_profile]], [[src/dpconfig/domain/duck_objs.py#dp_key]] and [[src/dpconfig/domain/duck_objs.py#dp_global_settings]] (user header and stdlib lines).

## config.txt grammar

Each profile's `config.txt` holds key labels, per-key flags and colours, one directive per line. [[src/dpconfig/domain/profile_codec.py#parse_config]] reads it into frozen records.

Key lines are `z<N>` (label line 1), `x<N>` (line 2), `ab <N>` (allow abort), `dr <N>` (don't repeat) and `SWCOLOR_<N> r g b`. Profile lines are `BG_COLOR`, `KEYDOWN_COLOR`, `DIM_UNUSED_KEYS 0`, `IS_LANDSCAPE 1`, `UPPER_HS 1` and `LOWER_HS 1`.

Matching is by prefix, case-sensitive, first match wins. The first bad line ends the read: that line and every later one become lost lines, kept in [[src/dpconfig/domain/profile_codec.py#ParsedConfig]] for the load report. Save rewrites `config.txt` from the model, so lost lines are not written back; the load report warns about them instead (see [[save-and-sync#Load report and protected paths]]).

## Names and limits

Firmware limits decide most of the caps. The app checks them before it writes, never after.

- A profile name is at most 15 UTF-8 bytes ([[src/dpconfig/domain/dp_constants.py#MAX_PROFILE_NAME_LEN]]) of printable ASCII minus the characters Windows forbids; [[src/dpconfig/adapters/profile_store.py#clean_input]] cleans input, and [[src/dpconfig/service_layer/save_flow.py#has_non_ascii_names]] stops a Save of a loaded name with other characters, which the Pro skips.
- A Pro holds up to 63 profiles and a 2020 up to 31 ([[src/dpconfig/domain/profile_limit.py#max_profile_count]]). The loader still reads 64 so older saves reload.
- Names that differ only by case or by trailing dots and spaces name one folder on FAT. [[src/dpconfig/domain/profile_names.py#folder_key]] treats them as the same profile, and Rename, New, Duplicate, Import and Save refuse such a clash.
- A key label is two lines of 7 characters; line 1 must not be empty.
- A `.dsb` must be under 60911 bytes on a Pro and at most 57343 on a 2020 ([[src/dpconfig/service_layer/compile_service.py#MAX_DSB_SIZE_DP20]]).

## Text encoding

Every text file the app writes is UTF-8 with LF line endings on every OS, so output bytes match across platforms.

Profile files are read as UTF-8 with a fallback to the old Windows locale codec, because older Windows builds wrote cp1252 (B54). All profile text goes through [[src/dpconfig/adapters/text_io.py#read_text]] and [[src/dpconfig/adapters/text_io.py#write_text]]; no module opens a profile file with a bare `open()` in text mode.

## Firmware window

The app supports firmware 3.0.0 to 3.10.0 on both models, listed in [[src/dpconfig/domain/fw_window.py#FW_WINDOWS]].

[[src/dpconfig/service_layer/fw_gate.py#is_dp_fw_valid]] checks the version at Connect and shows a dialog when the firmware is too old or newer than the app knows. The app never checks the device's VM version; the firmware window stands in for it.
