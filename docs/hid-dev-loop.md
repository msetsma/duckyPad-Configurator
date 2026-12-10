# F13 and F14: a faster edit-to-device loop over HID

Owner request 2026-12-05: control the duckyPad over HID from the app and from the command line, so that a profile change reaches the pad, and can be tried on it, with less waiting and clicking. This page holds the findings of the spike (branch `feat/hid-profile-switch-spike`) and the plan. The roadmap rows are F13 and F14 in [roadmap.md](roadmap.md).

- **F13** (app only, today's firmware): the `dp_ctl` tool (done), Save's profile switch (in the service layer; the core process's Save passes the selected profile, so it reaches users through the new app's Save), and a headless `push` command (done; owes a run on a real pad).
- **F14** (needs a firmware fork): write profile files over HID and reload them without a reboot.

## 1. What the firmware can and cannot do

Read from the Pro firmware source (dekuNukem/duckyPad-Pro `firmware/dpp_fw/main/`: `hid_task.c`, `main.c`, `profiles.c`, `dsb_cache.c`) and the opcode tables in [device-protocol.md](device-protocol.md) §4 and §4.1.

- **Runtime opcodes both pads have:** 0 info, 1 go to profile by number, 2 and 3 previous and next, 21 and 22 sleep and wake, 23 go to profile by name, 24 and 25 dump and write GVs, 26 set the clock. The Pro also has 4 (set one LED until the next redraw). The 2020 answers 4 with `UNKNOWN_CMD`.
- **No opcode loads or reloads profiles.** The Pro reads its profiles once at boot: `main.c` calls `scan_profiles()` (fills `all_profile_info` from `profile_info.txt` and each `config.txt`), then `profile_init()`, then sets `is_profile_load_complete`. Until then, and all the time in MSC mode, every opcode except 0 and 20 gets `NO_PROFILE` (4).
- **The Pro has no file opcodes.** Its only write path is MSC mode: the PC writes a flag file through opcode 20 with `[3]=1`, the Pro reboots, mounts the SD card as a USB drive (`mount_usb_msc`), and leaves MSC mode only by rebooting (`esp_restart`). The firmware and the PC cannot share the FAT card, so every write costs two reboots. Save does exactly this today.
- **The 2020 has file opcodes** (11, 14 to 19, 32, 33, used by the 2020 Save), but after a file command it stays in File Access Mode, where it runs no keys, until it is reset. So a 2020 Save also ends with a reboot.
- **Opcode 23 matches names with `strcmp`** against the loaded profiles (`parse_hid_goto_profile`), so the name is exact and case-sensitive, and a name with no loaded profile gets `INVALID_ARG` (5).
- **Opcode 1 on the Pro takes the index into `all_profile_info`**, checked against `MAX_PROFILES`. On the owner's Pro, `goto 1` showed profile 1 in the info reply. Not checked: how this index relates to the numbers in `profile_info.txt` when the numbers have gaps.
- **Switching profile writes the SD card.** `goto_profile` calls `save_settings`, which stores the profile as `last_profile`, so the pad comes back on it after a reboot.
- **The Pro installs firmware from its SD card at boot** (`fw_update_check()`, called from `main.c`). A forked firmware file copied to the card (in MSC mode) installs on the next reboot after a key press on the pad, and the stock file puts it back. The file must be named `DPP_FW_<version>_<crc32>.bin` with its own CRC32. F17's `flash` command does this: [firmware-update.md](firmware-update.md).

The [Profile Autoswitcher](https://github.com/duckyPad/duckyPad-Profile-Autoswitcher) repo documents the same runtime opcodes in its `HID_details.md` and uses only 23 and 26. It has no reload command either.

## 2. The `dp_ctl` tool (for people and for agents)

`tools/hw/dp_ctl.py` drives a plugged-in pad from the command line through the app's own frame builder and BUSY retry (`hid_transport.make_frame`, `hid_transport.request`). It sends no file, dump or SD command. It opens the device through `hid_open.open_path`, the app's one HID open, which is non-exclusive on macOS ([device-protocol.md](device-protocol.md) §2.2), so it runs as a normal user there (with Input Monitoring granted to the terminal).

```
uv run python tools/hw/dp_ctl.py [--model pro|2020] info
uv run python tools/hw/dp_ctl.py [--model pro|2020] goto <name|number>
uv run python tools/hw/dp_ctl.py [--model pro|2020] next | prev | sleep | wake
uv run python tools/hw/dp_ctl.py [--model pro|2020] led <0-19> <r> <g> <b>     # Pro only
uv run python tools/hw/dp_ctl.py [--model pro|2020] reboot [--msc]
```

`info` prints the model, firmware, serial, current profile number and the sleep flag. Every other command except `reboot` prints the same line after it runs. A firmware error status ends the script with a `DeviceReplyError` that names the status.

**Agents may use it to test on a real pad,** within these limits:

- Free to run: `info`, `goto`, `next`, `prev`, `sleep`, `wake`, `led`. They change only what the pad shows. `goto`, `next` and `prev` also store the profile as `last_profile` on the card (§1), which is harmless. Put the pad back on the profile it was on when you finish.
- Run only when the task needs it: `reboot`. `reboot --msc` mounts the SD card as a drive, and the pad stays in MSC mode until you press its +/- buttons or send another reboot. Never write to that drive unless the task is a Save.
- `flash` ([firmware-update.md](firmware-update.md)) writes the pad's firmware: never run it against the owner's pad unless the task is to flash it. `flash --dry-run` (no reboot, no write) and `flash --to-card` on a spare card are free to run.
- `push` (§3.2) writes the pad: run it only when the task is to deploy, never on the owner's pad without being asked, and never with `--yes` unless the task says the device may lose profiles. Try it with `--to-folder` on a copy first.
- Use `--model` when both pads are plugged in. The owner's desk usually has a Pro (fw 3.3.5) and a 2020 (fw 0.19.8, outside the app's firmware window).

Results on the owner's Pro, fw 3.3.5, macOS, normal user (2026-12-05): `info`, `next`, `prev` and `goto 1` worked, and the profile number in the info reply followed each change. `goto` with an unknown name gives status 5. `led` answered OK; nobody looked at the LED. Not tried: `goto` with a real name, `sleep`, `wake`, `reboot`.

## 3. F13: app-only work

### 3.1 Save can switch the pad to a profile (service layer and core process done; reaches users with the new app)

After the reboot, Save can send opcode 23 with a profile name, so the pad shows the profile you were editing. The Tk app does not pass a name (owner decision 2026-12-05: nothing new is wired into Tk, which is removed after the new app reaches parity), so the Tk Save behaves as before. The switch is in the service layer (`save_flow.show_profile`, `SaveDeps.show_profile`). The core process's Save passes the selected profile's name (`core_process.operations.Operations.save`), so it reaches users through the new app's Save. Until the new app ships, `dp_ctl goto <name>` does the same switch by hand.

- `save_flow.show_profile` runs after `_reboot_device` and `mark_saved`, before "Done!", with the status "Opening <name> on the duckyPad...". It runs only when the caller passes `save_click(..., profile_name=...)` (default None, which sends nothing), and only for a Pro drive or a 2020, never for a local folder.
- The adapter is `hid_op.show_profile(dp_dict, name)`, `SaveDeps.show_profile`, run as a worker job (`offload_save`). It matches the pad by serial, like `duckypad_hid_sw_reset`, since the HID path can change after a reboot. While the pad is gone, BUSY, or still loading (`NO_PROFILE`) it asks again every 0.5 s for up to `SHOW_PROFILE_TIMEOUT_S` (20 s), then raises `DeviceTimeoutError`. Any other status but OK raises `DeviceReplyError`.
- The edits are saved by then, so a failure only logs a warning (`console.warning`) and Save still ends in "Done!". There's no dialog.
- Tests: `tests/device/test_show_profile.py` (the adapter against `FakeFirmware`, which now answers opcode 23 and can play a pad that is still loading) and `tests/profile/test_save_show_profile.py` (the order in Save, the cases that send nothing, failures that keep "Done!").
- On a device: the adapter answered status 5 for an unknown name on the owner's Pro through the non-exclusive open. On 2026-12-08 four `push` Saves on the owner's Pro (fw 3.3.5, Windows) ended on the named profile, a renamed one included. A non-ASCII name (`DPTEST ü`) answered status 5 because the Pro had not loaded that profile at all; Save now refuses such a name before it writes (B180). Still owed, through the new app's Save: a real 2020, and a pad that never comes back.
- The adapter opens the pad through `hid_open.open_path` like every other HID open, so on macOS it works as a normal user with the Input Monitoring permission.

### 3.2 A headless `push` command (done; owes a run on a real 2020)

`push` runs today's Connect and Save without the window, with a local profile folder as the model: load the folder, scan, pick the pad, check its firmware, reboot a Pro into MSC (or dump a 2020's card), compile, write the backup, sync, eject, reboot, switch to the profile. It speeds up nothing on the device, but it removes the clicking, and it closes the agent loop: an agent writes a local profile folder with the MCP server (which never writes a device, by owner decision), and `push` deploys it.

```
cd src
uv run python -m dpconfig.entrypoints.cli push <folder> [--profile <name>] [--serial <serial>] [--model pro|2020]
                                              [--folder-model pro|2020] [--to-folder <dir>] [--yes]
                                              [--allow-skipped]
```

- **The code:** `dpconfig.entrypoints.cli` (`push`, `headless`, `__main__`; [architecture.md](architecture.md) §1.4.4), under the `ENTRYPOINTS` contract plus its own check `CLI` (no UI library, no MCP server, no core process). `push.push(PushRequest, PushAdapters)` is the operation; F8's Deploy can call it. It calls `connect_flow.connect_button_click` and `save_flow.save_click` with headless ports and `device_wiring`'s adapters, so every Save rule is the app's own: the refusals, B4's protected paths, the delete and stale key file questions, the dropped keys (B69), the firmware gate, the copy of the device's tree, the eject and the reboot. Step by step: [user-flows.md](user-flows.md) §11.
- **What it writes:** the device becomes equal to the folder, as after a Save in the app. Profiles the pad has and the folder lacks are deleted, after the delete question. Two exceptions: the paths the load of the pad skipped stay (B4), and a folder without `user_header.txt` keeps the pad's header (an empty one clears it; an unreadable one keeps it).
- **A folder the app cannot fully load is refused:** a key file with no key in `config.txt`, an unreadable key file, a profile folder missing from `profile_info.txt`, or a line of `config.txt` or `profile_info.txt` it cannot read. Save would delete the pad's copy of such a key or folder, or drop such a line, without a question, so `push` stops before any device step (exit code 2) and lists them. Fix the folder, or pass `--allow-skipped`: the push then goes on without them, the pad keeps every file of a left-out key (`keyN.txt`, `keyN.dsb` and the release files) and a left-out folder untouched, and the lines are not written. Files the app never reads (`keymaps/`, notes) are only logged as "not pushed".
- **Questions:** every question that guards data is refused unless `--yes`: the delete question and the dropped keys question answer No (Save stops before any write), and the stale key file question stops Save (its No would keep writing, D17). Connect's model questions are never answered and its "not found" and failed-scan fallbacks answer Cancel, so a push never falls back to a folder. A firmware outside the window is refused, also with `--yes`.
- **Picking the pad:** `--model` and `--serial` narrow the scan; when more than one pad is left, `push` refuses rather than picks. `--folder-model` is the layout the folder was saved in (default: the pad's model; a Pro folder pushed to a 2020 asks the dropped keys question).
- **`--to-folder <dir> --model pro|2020`:** pushes to a local folder (an SD card in a card reader, a copy of one) instead of a pad, as the app's local-folder Save. Nothing reaches the HID layer.
- **One session at a time (B185):** after the folder load and the request checks, and before the scan, `push` takes the one-core lock that a core of the new app holds for its whole life (`flash.one_core_lock`, the same code `flash` uses), and releases it when it ends. While another session holds it, `push` refuses ("another Configurator session (the new app) is running and may use the duckyPad; close it"), exit code 2, and touches no device and no file. `--to-folder` takes it too. The Tk app takes no lock (D16).
- **Offline:** it uses the cached stdlib (the embedded one on a first run) and checks no newer firmware, so it makes no network call.
- **Exit codes:** 0 after "Done!"; 1 when the push stopped (a refused question, an error, no pad loaded, the eject warning), with the refused questions listed; 2 for a bad command line or a request that cannot start (the folder does not load or has no profile, `--profile` names no profile in it, `--to-folder` without `--model` or not a folder, a folder load that left keys, profiles or lines out without `--allow-skipped`, another session holding the one-core lock). A stop after a Pro's Connect leaves the pad a USB drive, as a Connect in the app does: press its +/- buttons or run `dp_ctl reboot`.
- **Speed:** a push to the Pro took about 22 s in the device session of 2026-12-08, mostly the two reboots (into USB storage and back). Making it faster is left for later (owner, 2026-12-08). A push logs each Save step's duration to `<app data>/logs/cli.log` ([logging.md](logging.md) §5); no push to a real pad has been split into steps that way yet.
- **Builds:** not in the frozen apps yet; it runs from source ([build-and-release.md](build-and-release.md)).
- **Tests:** `tests/cli/` with the record fakes (a folder plays the Pro's drive; no device, no network). On the owner's Pro (fw 3.3.5, Windows, 2026-12-08): a push with `--profile` ended "Done!" on that profile, a push that needed the delete question without `--yes` stopped with exit code 1 and changed nothing on the card, and a restore push with `--yes` left the card equal to its backup except for CRLF line ends turned to LF. Owed on a device ([tech-debt.md](tech-debt.md) §2): a push to a real 2020.

## 4. F14: write and reload profiles over HID (firmware fork)

Goal: a single-profile change reaches a Pro in a second or two, with no reboot and no MSC mount.

Firmware work (a fork of dekuNukem/duckyPad-Pro, ESP-IDF; most of it in `hid_task.c` and `profiles.c`):

1. **The 2020's file opcodes with the same numbers and meaning:** 14 open for writing (create or truncate), 15 write (length in `[1]`, up to 60 bytes), 16 close, 17 delete file, 18 make folder, 19 delete folder (recursive), 33 open for reading and 11 read. The app drives exactly these for the 2020 (`sync_exec.apply_ops_hid`, `hid_op.do_hid_fileop`), so a Pro that has them can reuse the 2020's HID Save path.
2. **A new opcode `RELOAD_PROFILES`:** run `scan_profiles()` again, clear the bytecode cache (`dsb_cache` keeps `.dsb` bytes in RAM per profile and key, so old code would run otherwise), reload the keymap and the persistent state, then `goto_profile` and `redraw_bg`. Answer `NO_PROFILE` when the new tree has no valid profile.
3. **Refuse both while a macro runs** (`is_busy`, answer BUSY). The app already resends on BUSY.
4. **A capability bit** in the info reply (bytes 19 and up are zero today), so the app uses the HID path only on the fork and keeps the MSC path for stock firmware.
5. **Optional, a listing opcode** that returns each file's size and MD5. Without it the app must read every file back to diff the card, or trust a manifest of the last push. A manifest is unsafe under the B4 rules: Save never deletes what the load skipped, and a manifest does not know about files changed outside the app.

App work:

- Route a Pro whose info reply has the capability bit to the HID sync, and send `RELOAD_PROFILES` instead of the reset at the end. Connect then needs a way to read the card over HID (the 2020's dump, opcode 32, or the listing opcode), because there is no drive to read.
- `fw_window`: the window is 3.0.0 to 3.10.0. The fork needs a version inside it, or a deliberate change to the window.
- Tests: `FakeFirmware` with the Pro opcodes, goldens for the new frames, and the B4, B9 and B113 cases the 2020 HID path already covers.
- Docs: [device-protocol.md](device-protocol.md) §4, [data-model.md](data-model.md) if the layout changes.

Throughput: a report carries about 60 bytes per round trip. Profiles are a few KB, so one profile is well under a second of transfer. Whole-card syncs get slower than MSC, so keep MSC for large changes or let the user pick.

**The 2020:** it already has file opcodes but needs a reset after them. A reload opcode there means a second fork, of the STM32 firmware (dekuNukem/duckyPad). The owner's 2020 runs 0.19.8, outside the firmware window, so the 2020 is not a priority.

Open (owner):

- Who maintains the firmware fork, and whether to offer the opcodes upstream to dekuNukem first. Upstream support would make F14 work for every Pro user.
- Whether F14 is worth it now that F13's `push` exists. Measured 2026-12-08 on the owner's Pro (fw 3.3.5, Windows, one-key change, wall clock of the whole command): 23.6 s and 21.4 s from normal mode (scan, reboot into MSC, sync, eject, reboot, profile switch), 9.1 s when the drive was already mounted. So most of a push is the two reboots, not the transfer that F14 would replace.

F3 (host-to-pad control: lights, flashing, running a macro) needs firmware changes too. Do both in one fork if F14 goes ahead.
