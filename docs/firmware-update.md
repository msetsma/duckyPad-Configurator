# F17: updating the firmware from the app (CLI first)

Owner request 2026-12-09: flash a firmware build (an official release or a fork build) and test it in one loop, before the firmware work of F14 and F3. The roadmap row is F17 in [roadmap.md](roadmap.md). This page holds the research (section 2), the `flash` command and the new app's button (section 3), recovery (section 4), what the writes this command does not make would need (section 5), and the device checklist the owner runs before the command is trusted (section 6).

Status: the `flash` command and the new app's button (section 3.6) are built and tested with fakes only. Both run the same code (`dpconfig.service_layer.flash`). They write a duckyPad Pro (a file copy to its SD card, over Save's own USB storage path). For a duckyPad 2020 they check the file and show the manual DFU steps, and write nothing. No real pad has been flashed by either yet: the 2026-12-10 agent run (section 6.1) ran every dry run on the owner's Pro but stopped before a real copy, since the install needs a key press on the pad. The Tk app gets no button (D16).

## 1. In short

- **Pro (ESP32-S3):** the firmware installs `DPP_FW_<version>_<crc32>.bin` from the root of its SD card at boot, after a key press on the pad. The file's CRC32 must be in its name. This is a plain file copy over the USB storage mode Save already uses, so it needs no new dependency and no driver, on every OS where Save works.
- **2020 (STM32F072):** USB DFU only, through the STM32 ROM bootloader, entered by holding the DFU button while plugging in. Writing it from Python needs a new dependency (pyusb and libusb, or the `dfu-util` program) and on Windows a WinUSB driver. Not built: `flash` prints the manual steps.
- **Neither pad has an HID command that enters its bootloader.**
- **Success:** the Pro shows "Success!" and restarts, and its HID info reply then carries the new version. The 2020 needs a press of RESET; then its HID info reply carries the new version.
- **Licence:** both upstream repos are MIT. `flash` downloads an official file only when asked (`--latest`) and stores or redistributes nothing.

## 2. Research

Each fact is labelled: **[source]** read in upstream's code or files, **[docs]** read in upstream's guides, **[guess]** not read anywhere, from general knowledge, to be checked on a device.

Read on 2026-12-09:

- Pro: https://github.com/dekuNukem/duckyPad-Pro (redirected from `duckyPad/duckyPad-Pro`) at commit `a2d6c4eaca394b16ab600e5f3935439be290890b` (master, 2026-08-21). Files: `firmware/dpp_fw/main/main.c`, `shared.c`, `ui_task.c`, `hid_task.c`, `firmware/dpp_fw/partitions.csv`, `firmware/dpp_fw/sdkconfig`, `firmware/make_fw.py`, `firmware/flash_fw.py`, `doc/fw_update.md`, `doc/tinkering_guide.md`, and the file `firmware/DPP_FW_3.3.5_7e717835.bin` (inspected byte by byte, not kept).
- 2020: https://github.com/dekuNukem/duckyPad (redirected from `duckyPad/duckyPad`) at commit `46dffb33a872035d59ab6c6367c4ac7e158a77e3` (master, 2026-05-14). Files: `firmware_updates_and_version_history.md`, `firmware/evo/lul.ioc`, `firmware/evo/Src/main.c`, `firmware/evo/Src/hid_task.c`, and the file `firmware/duckypad_v3.0.4.dfu` (inspected byte by byte, not kept).

### 2.1 duckyPad Pro

- **[source]** At boot, `app_main` (`main.c`) mounts the card, then: if the USB storage flag file is there, mounts the card as a USB drive and stays there until a long press of +/-, then restarts. Otherwise it calls `fw_update_check()` before it scans the profiles. So a firmware file is looked for on every normal boot, also on a card with no profiles.
- **[source]** `fw_update_check` (`shared.c`) takes the first regular file at the card root whose name starts with `DPP_FW_` and ends with `.bin` (`is_fw_filename`, case-sensitive, `readdir` order). Other firmware files on the card can therefore win; `flash` refuses a card that holds one.
- **[source]** It computes the CRC32 of the whole file (the zlib CRC32: reflected polynomial 0xEDB88320, initial and final inversion) and looks for it, printed with `%lx` (lowercase hex, no leading zeros), anywhere in the file name. `make_fw.py` names a build `DPP_FW_<major>.<minor>.<patch>_<crc:x>.bin`, the version read from `main.c`. The firmware never reads the version from the name except to show it; any file with the right CRC installs, older ones included.
- **[source]** CRC mismatch: red LEDs, the screen "FW File CRC ERROR", a key press continues a normal boot. The file stays on the card, so this repeats on every boot until it is deleted.
- **[source]** CRC match: the screen "Firmware Found", current and new version, "Press Any Key to Update". The pad waits for a key press (no timeout). Then "Updating...", `update_firmware` writes the file to the next OTA partition (`esp_ota_begin`, `esp_ota_write`, `esp_ota_end`, `esp_ota_set_boot_partition`), deletes the file, shows "Success!" for 2 s and restarts. On an error it shows "Failed: N" (1: file not found, 2: `esp_ota_end` failed, 3: the boot partition could not be set), keeps the file and restarts.
- **[source]** `partitions.csv`: two app partitions `ota_0` (0x10000) and `ota_1` (0x200000), each 0x1F0000 bytes; `otadata` at 0xd000. `sdkconfig`: 4 MB flash, `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE` not set, secure boot off.
- **[source]** The published file is an ESP-IDF app image: first byte 0xE9, chip id 9 (ESP32-S3) at offset 12, the app description (magic 0xABCD5432) at offset 32 with project name `tusb_hid`. Its version field holds a git description (`3.1.0-235-g79d93959-dirty` in 3.3.5), not the firmware version. So the firmware version of a file is known only from its name, and `flash` checks it after the update through the pad's HID info reply.
- **[source]** `hid_task.c` has no command that enters the ROM bootloader; `HID_COMMAND_SW_RESET` calls `esp_restart()` (with the USB storage flag when asked).
- **[docs]** `doc/fw_update.md`: long-press +/-, choose Mount USB, drag the file as is to the drive, eject, long-press +/- again, press any key at the prompt, check the version in the settings menu.
- **[docs]** `doc/tinkering_guide.md`: the ESP32-S3 ROM download mode ("DFU mode"): hold RESET, hold the DFU button (the upper encoder knob), release RESET, release DFU. The screen stays blank and the pad shows up as a USB serial port ("Microsoft" on Windows). Upstream flashes from VS Code with ESP-IDF; `flash_fw.py` runs `esptool.py --chip esp32s3 write_flash` with the bootloader at 0x0, the app at 0x10000, the partition table at 0x8000 and `ota_data_initial.bin` at 0xd000, all from a local build folder. Only the app image is published.

### 2.2 duckyPad 2020

- **[source]** `lul.ioc`: the MCU is an STM32F072C8T6. **[guess]** 64 KB of flash at 0x08000000 (the C8 part); `flash` checks that every DfuSe element fits there.
- **[source]** `hid_task.c`: `HID_COMMAND_SW_RESET` calls `NVIC_SystemReset()`; no command jumps to the system bootloader.
- **[docs]** `firmware_updates_and_version_history.md`: unplug, hold the DFU button while plugging in, release; backlight and screen stay off. Windows: STM32 DfuSe Demo (zip in the repo), "if nothing shows up you might need to install a driver" (link to a WinUSB/Zadig guide). macOS and Linux: `dfu-util --device ,0483:df11 -a 0 -D <file>.dfu` (`brew install dfu-util` on macOS). Then press RESET or power-cycle.
- **[source]** `duckypad_v3.0.4.dfu` (62,797 bytes): a DfuSe v1 file, one target (alt 0) with one element of 62,488 bytes at 0x08000000, the suffix names 0483:df11 with bcdDFU 0x011A, and the DFU CRC matches. The firmware version (3.0.4) is in the name and in `main.c`.
- **[guess]** The DFU bootloader is in the STM32's system memory (ROM), so a bad application write cannot remove it: the DFU button always reaches it.

### 2.3 Platforms, tools and drivers

| Path | Windows | macOS | Linux | Python |
|---|---|---|---|---|
| Pro: file on the card over USB storage | as Save today, no driver, no admin **[source: this repo]** | as Save today **[source: this repo]** | as Save today: the drive must be mounted (automount or `DUCKYPAD_MS_MOUNTPOINT`) **[source: this repo]** | none new |
| Pro: ESP32-S3 ROM download (recovery) | built-in USB serial driver **[docs]** | **[guess]** no driver | **[guess]** needs access to the serial port (the `dialout` or `uucp` group), no root | `esptool` (GPL-2.0) and `pyserial`, new **[guess on how it would be bundled]** |
| 2020: USB DFU | WinUSB driver needed for libusb tools (Zadig), DfuSe uses ST's driver **[docs]** | `dfu-util` from Homebrew, no driver **[docs]** | **[guess]** a udev rule for 0483:df11, or root | `pyusb` (BSD-3-Clause) with the `libusb` library (LGPL-2.1), or the `dfu-util` program (GPL-2.0), new |

Licences of the tools: read from the GitHub API on 2026-12-09 (`espressif/esptool` GPL-2.0, `pyusb/pyusb` BSD-3-Clause, `libusb/libusb` LGPL-2.1). **[guess]** dfu-util is GPL-2.0 (sourceforge, not read).

### 2.4 Licence of the firmware files

- **[source]** Both repos carry an MIT licence (`LICENSE`, "Copyright (c) 2023 dekuNukem" for the Pro, "(c) 2017 dekuNukem" for the 2020; GitHub reports MIT for both). MIT allows redistribution with the copyright and permission notice.
- **[guess]** The binaries also hold ESP-IDF (Apache-2.0) and STM32 HAL (BSD-3-Clause) code, which bring their own notices if the files were ever shipped.
- Decision (orchestrator, 2026-12-09): `flash` redistributes nothing. `--latest` downloads upstream's file from `raw.githubusercontent.com` when asked, keeps it in memory, and writes it only to the pad's card.

## 3. The `flash` command

```
cd src
uv run python -m dpconfig.entrypoints.cli flash (--latest | --file <path>) [--model pro|2020] [--serial <serial>]
                                                [--to-card <dir>] [--yes] [--dry-run]
```

- `--latest`: upstream's newest official file for the pad's model, found in the same GitHub listing the update check reads (`check_update.firmware_url_dpp`, `firmware_url_dp20`; `firmware_fetch.newest_release`) and downloaded (`firmware_fetch.download`): at most the listed size plus one byte is read, a size other than the listed one is refused, and so is a download that a redirect took off `https://raw.githubusercontent.com/`.
- `--file <path>`: a local file, such as a fork build named by upstream's `make_fw.py`. It always asks first (refused unless `--yes`).
- `--to-card <dir>`: copy the file to a Pro SD card in a card reader instead of a plugged-in pad; no scan, no HID, no lock. Then put the card in the pad and power it.
- `--dry-run`: every check, the plan printed, nothing written (below).
- Exit codes, as `push`: 0 done (or a dry run that passed), 1 stopped (a refused question, a drive that did not show up, a card refusal, an OS or device error during the write, the eject, a pad that did not restart, did not come back or came back on another version, the 2020's manual write), 2 a command line or a check that refused before the pad's drive was opened.

### 3.1 What it checks, before any write

In order; each refuses with a message and exit code 2 unless noted.

1. One source (`--file` or `--latest`), known `--model`, `--to-card` a folder and not with `--model 2020` (a 2020 does not install from its card).
2. The one-core lock (`session_lock`, the file in app data that the new app's core holds): another Configurator session refuses the flash. Not for `--to-card`.
3. The pad: the scan, narrowed by `--model` and `--serial` as in `push`; none, several, or a model this app does not know refuse. A `--model 2020` that finds no 2020 goes on with the file checks only (a 2020 in its bootloader does not answer over HID).
4. The file (`fw_image.check_image`): the name of the model's form (`DPP_FW_<version>_<crc32>.bin` or `duckypad_v<version>.dfu`); for a Pro the size (at most one app partition), the ESP32-S3 image header, the app description, and the CRC32 in the name (a mismatch names the right file name); for a 2020 the DfuSe prefix, image size, suffix, DFU CRC, 0483:df11, at least one target and one element in each, every element inside the image and the flash, and the targets ending exactly where the image ends.
5. The firmware window (`fw_window.FW_WINDOWS`): an official release outside it is refused, also with `--yes`.
6. The questions, refused unless `--yes` (exit code 1): "Local firmware file" for `--file`; "Firmware outside the window" for a local file outside it; "Older firmware" or "Same firmware" when the pad already runs a newer or the same version.
7. A 2020 stops here: the manual DFU steps are printed (exit code 1; a dry run exits 0).
8. The card (Pro), after the reboot into USB storage: the drive must show up, with no other `DPP_FW_*.bin` at its root (the pad would install the first it finds), and enough free space. Each refusal here, and an error reading the card, exits with code 1 and writes nothing. It leaves the pad a USB drive, as a stopped `push` does: long-press +/- or run `dp_ctl reboot`.

### 3.2 What it writes (Pro)

1. Reboot into USB storage unless the drive is mounted already (`drive_wait.msc_drive_path`, Save's own wait).
2. Copy the file as is to the root of the card, through `<name>.part` (`flash.PART_SUFFIX`) that is synced and renamed, so the pad never sees half a file under the firmware name. A copy that fails stops with exit code 1 and names the `.part` file to delete (section 4).
3. Eject (`hid_op.eject_drive`, Save's). An eject that is not confirmed stops here; the pad is not restarted.
4. Restart the pad (`hid_op.duckypad_hid_sw_reset`).
5. Wait up to 300 s (`flash.FLASH_WAIT_S`): the pad shows "Firmware Found" and waits for **a key press on the pad**. The wait first lets the pad drop off USB (a Pro in USB storage still answers with its old version), then waits for it to answer again (`flash.PadBack`). A pad still answering 15 s after the restart command (`flash_device.GONE_TIMEOUT_S`) did not restart (`flash.PadStayed`): the command stops with exit code 1, says the file is still on the card and names the recovery (section 4). It never takes the old firmware still answering as the pad coming back.
6. Check the version in its info reply: it must equal the file's version and lie inside the window. Otherwise the command stops with exit code 1 and names section 4. When the pad ran that version before, the final line says so: a same version cannot prove the install.

An OS or device error after the copy (the restart, the wait) stops with exit code 1: the file is on the card, and the message names the recovery. The one-core lock is released however the command ends.

The profiles on the card are not touched; the firmware deletes the file after a successful update. No backup of the card is made, since nothing but the firmware file is written (decision below).

### 3.3 The dry run

One code path: `flash.flash` runs the same steps with `flash.DryRunWriter` in place of the write port (`flash.CardWriter`). The dry run writer looks for a drive that is mounted already (no reboot), writes nothing, restarts nothing, and the run logs each write it skips as "dry run: would ...". Every check runs; the card checks run only when the pad's drive is mounted already, or with `--to-card`. The scan (an HID info request) and, with `--latest`, the listing and the download still run.

### 3.4 Code and tests

- `dpconfig.domain.fw_image`: the file checks (pure).
- `dpconfig.adapters.firmware_fetch`: the listing, the download, a local file; `http_fetch.urllib_get_bytes` is the byte download.
- `dpconfig.service_layer.flash`: the operation, its ports (`FlashAdapters`, `CardWriter`, `HeldLock`, `FlashUi`) and `DryRunWriter`; shared by the CLI and the core process, which may not import each other. `dpconfig.entrypoints.common.flash_device`: the real adapters and the write port `PadWriter`. `dpconfig.entrypoints.cli.flash_command`: the options; the CLI's `__main__` dispatches `flash`.
- Tests, all over fakes (no device, no network): `tests/cli/test_fw_image.py`, `test_firmware_fetch.py`, `test_flash.py` (over `flash_fakes.FakeFlashPad`), `test_flash_ui.py` (the `FlashUi` the app uses, `pad_changed`, the CLI's console lines for a question), `test_flash_device.py`, `test_flash_cli.py`. Synthetic firmware files come from `tests/cli/firmware_files.py`; no upstream bytes are in the repo.
- Checked by hand on 2026-12-09 (Windows, no pad written): both upstream files pass `fw_image.check_image`; `flash --latest --to-card <scratch folder>` with and without `--dry-run` downloaded 3.3.5 and wrote it with the CRC its name says; `flash --latest --model 2020 --dry-run` printed the DFU steps.

### 3.5 Decisions

Made by the orchestrator while the owner was away (2026-12-09), or by the worker where marked:

- Sources: `--latest` (official, through the update check's listing) or `--file` (with a question). Nothing is downloaded unless asked; nothing is stored or redistributed.
- Checks before any write, each with a clear refusal; data-guarding questions are refused unless `--yes`, as `push` does (`headless.HeadlessDialogs`).
- `--dry-run` with the write behind a port, one code path.
- The Pro's write is built (a file copy over the existing USB storage and file ports). The 2020's DFU write and the Pro's ROM download are not built: they need a new dependency, which the owner declined on 2026-12-09 (section 5).
- After a flash the command checks the version against the window, behind a port.
- Worker: `--to-card` for a card in a card reader, so the first real test can run on a spare card with no HID step (section 6).
- Worker: a file with the wrong CRC in its name is refused and the right name printed, not renamed: the version in the name is the only place it is written, so a rename would have to guess it.
- Worker: another `DPP_FW_*.bin` on the card is refused, not deleted.
- Worker: no card backup before a flash, since the flash writes one file next to the profiles and touches nothing else.
- Worker: an official release outside the window is refused outright; a local file outside it asks (the fork loop may need a version the app does not support yet).
- Worker: the flash takes the one-core lock for its whole run, so the new app's core cannot reach the pad meanwhile. `push` does not take it today.

The app's button (owner decisions 2026-12-09: build it now, before the device checklist; new UI only, D16; no new dependency). Choices made by the worker:

- One code path: `flash` moved to the service layer so the core can run it (the CLI and the core process may not import each other); its questions and steps go through a `FlashUi` port.
- A last "Update firmware" question before the first write to a pad, asked only in the app: a button press is not a decision the way a typed command line is.
- The buttons work without a Connect, so a pad outside the window can be updated; the connected pad, when there is one, is the target.
- Both sources (newest official, local file) are offered; a local file still asks "Local firmware file" first.
- After a write to the connected Pro, Save is off until the next Connect (the grid reset of a failed Connect), since Save checks no firmware and would write bytecode for the old one. The flush runs first, and with unsaved changes "Unsaved changes" comes before the first write; the profiles stay loaded.
- Once the copy to a pad started, ended well or not, the firmware label reads "Firmware: Unknown" until the next Connect, since the label was made for the old version.

### 3.6 The new app's button

The new app shows two buttons under the firmware label in its status bar: **Update firmware** (upstream's newest official file) and **Flash a file...** (a local file, picked in the shell's file dialog). The page sends `flash_firmware` ([core-protocol.md](f2-new-ui/core-protocol.md)); the core runs `flash.flash` (`core_process.firmware.flash_firmware`) as one operation, so every other command is refused until it ends. The Tk app gets no button (D16).

- **Target:** the connected duckyPad (its model and serial) while one is connected, else the one duckyPad the scan finds. The buttons are on before any Connect, so a pad whose firmware the app refuses (too old or too new) can be updated.
- **Checks:** every check of section 3.1 in its order. A check that refuses shows one error ending "Nothing was written." The scan, the listing and the download refuse the same way. With a pad connected, the scan looks only for it: when it is gone (also with another pad plugged in) the error names its model and serial ("The connected duckyPad Pro AB12 was not found. Plug it in, or press Connect to pick another duckyPad."); with none connected, no pad or several say to plug in only the one to update or Connect it first (`firmware.NO_PAD_TEXT`, `firmware.MANY_HINT`). A 2020 connected never lets the flash write to a Pro plugged in beside it.
- **Questions:** section 3.1's questions go to the user (`askyesno_warning`; No is the default, and no answer, such as a page reload, is No, which writes nothing). Then, for a Pro, before its first write: "Unsaved changes" when the target is the connected Pro and the model has unsaved changes (`firmware.UNSAVED_TEXT`: Save stays off after the update until Connect, which replaces them), and last "Update firmware", which names the file's version, the pad's serial and version, and says to press a key on the pad at "Firmware Found". There is no `--yes` and no dry run in the app.
- **Progress:** each step of section 3.2 shows in the status line ("Updating the firmware..." and the step), the drive wait included. The wait for the key press is the same 300 s.
- **Result:** one message "Firmware update": done (the new version answered), or the error with the way back of section 4. A question answered No ends with no message. Once the copy to a pad's card started (`FlashOutcome.pad_changed`), whether the flash then ended well or not, the firmware label reads "Firmware: Unknown" until the next Connect.
- **2020:** the file is checked and the manual DFU steps of section 3.1 step 7 are shown; nothing is written.
- **Lock:** the core holds the one-core lock for its whole life, so the flash takes none of its own (`flash.HeldByCaller`; a second open of the lock file would fail, also in the same process). While the app runs, the CLI's `flash` is refused (it takes the lock).
- **Loaded profiles:** the flash flushes the page's pending text first, as every operation. When the copy to the connected Pro's card started, the app turns Save off until the next Connect: the grid resets as after a failed Connect (`State.editable` False), the profiles stay loaded but every edit, Save, Import and Export is refused, and a Save says "Save is off until the next Connect ..." (`operations.NOT_SAVABLE_TEXT`) and writes nothing. So the app never writes bytecode compiled for the old firmware to the pad (Save looks a Pro's drive up by its label only and checks no firmware). Unsaved edits are not lost silently: the "Unsaved changes" question comes before the first write. A flash that wrote nothing (a refusal, a No, a 2020, a failure before the copy) or one with no pad connected leaves the loaded profiles, the connection and Save as they were.

## 4. Recovery

- **The pad shows "Firmware Found" and waits:** press any key on it. If `flash` already gave up, run `uv run python tools/hw/dp_ctl.py info` afterwards to see the version. **[source]**
- **"FW File CRC ERROR":** the file is damaged or misnamed. Press a key: the pad boots the old firmware. The file stays on the card and the prompt repeats on every boot until it is deleted: long-press +/-, Mount USB, delete the `DPP_FW_*.bin` file. **[source]**
- **"Failed: N":** the OTA write failed; the pad restarts on the old firmware (the boot partition is switched only after a successful write), and the file stays and is tried again at the next boot. Delete it as above if it keeps failing. **[source]**
- **The pad stays a USB drive** (a refusal after the reboot into USB storage): long-press +/-, or `dp_ctl reboot`. **[source: this repo]**
- **The copy failed** (the card filled up or went away): a `DPP_FW_<version>_<crc32>.bin.part` file may be left at the card's root. The pad ignores it (its name does not end in `.bin`), but delete it before the next try: it takes the card's space. **[source: this repo]**
- **"the duckyPad did not restart"**, or an error after the copy: the file is on the card and nothing was installed yet. Unplug the pad and plug it in; it shows "Firmware Found": press any key, then run `dp_ctl info` to see the version. To give up instead, delete the file as below. **[source: this repo; the boot check from upstream's source]**
- **A Pro whose new firmware does not start** (blank screen, boot loop): app rollback is off, so it does not fall back by itself **[source]**. Enter the ROM download mode (hold RESET, hold the upper encoder knob, release RESET, release the knob) **[docs]**, then write the last good app image: `esptool.py --chip esp32s3 -p <port> write_flash 0x10000 DPP_FW_<good>.bin` and `esptool.py --chip esp32s3 -p <port> erase_region 0xd000 0x2000` so the bootloader starts `ota_0` **[guess: not tried; upstream's own script writes all four images from a build folder]**. The ROM loader is in the chip's mask ROM and cannot be overwritten by an app flash **[guess]**.
- **A 2020 left in its bootloader** (dark after a DFU write): unplug, hold DFU, plug in, flash a good `.dfu` with `dfu-util` or DfuSe, press RESET. **[docs]**

## 5. What the writes not built would need

- **2020 USB DFU from `flash`:** either `pyusb` plus the `libusb` library in every build (and a DfuSe parser and the DfuSe download protocol: erase pages, set address, download blocks, manifest), or the `dfu-util` program found on the PATH or bundled. On Windows a WinUSB driver for 0483:df11 (Zadig), which needs admin once; on Linux a udev rule for non-root use. The pad must be put into DFU by hand (button at plug-in). The file checks and the dry run already exist; the write would replace the manual steps in `flash._manual_2020`.
- **Pro ROM download (recovery only):** `esptool` (GPL-2.0, so bundling it in the app needs a licence decision) and `pyserial`; the pad put into download mode by hand; on Linux serial-port access. Not needed for a normal update, which the card path covers.
- Both are new dependencies. Owner decision 2026-12-09: add none; both writes stay manual.

## 6. Device checklist (owner)

Run in this order; stop at the first step that does not behave as written. Have the pad's last backup (app data `profile_backups`) at hand. Run from `src` with `uv run python -m dpconfig.entrypoints.cli ...` (written `cli` below).

**Pro, spare SD card first** (take the pad's own card out, put a spare FAT32 card in a card reader):

1. `cli flash --latest --to-card <card drive> --dry-run`: exit 0, the plan names `DPP_FW_3.3.5_7e717835.bin` (or newer), nothing on the card.
2. `cli flash --latest --to-card <card drive>`: exit 0; the card holds that one file. Eject the card in the OS.
3. Put the spare card in the Pro, plug it in: "Firmware Found", current and new version shown. Press a key: "Updating...", "Success!", restart. Then the pad boots into USB storage (the card has no profiles). Check: the firmware file is gone from the card. Long-press +/-.
4. CRC error: copy the file to the spare card by hand under a wrong name such as `DPP_FW_3.3.5_00000000.bin`. Boot the pad: red LEDs, "FW File CRC ERROR"; a key press boots on. Delete the file.

**Pro, its own card, through USB:**

5. Put the pad's own card back. `cli flash --latest --dry-run` (add `--yes` when the pad already runs that version: "Same firmware" is a question, refused without it): exit 0, "card not checked" (not mounted), "would copy", "would eject", "would restart", "would wait". The pad does not reboot.
6. `cli flash --latest --yes` (the same version answers "Same firmware"; `--yes` accepts): the pad reboots into USB storage, the file is copied, ejected, the pad restarts and shows "Firmware Found". Press a key. Exit 0 with "done: the duckyPad runs 3.3.5; it ran 3.3.5 before, a same version cannot prove the install". Time it.
7. Open the app (or `push --to-folder` a copy) and check the profiles are unchanged against the backup.
8. Refusal on the card: put any `DPP_FW_0.0.1_0.bin` on the card by hand (Mount USB), long-press +/-, then `cli flash --latest --yes`: exit 1 naming that file; the pad stays a USB drive. Delete the file, long-press +/-.
9. No key press: `cli flash --latest --yes` and do not press a key for 300 s: exit 1 with the "did not answer" message. Press a key; `dp_ctl info` shows the version.
10. A fork build (when one exists): `cli flash --file <path>/DPP_FW_<v>_<crc>.bin --yes`, then back with `cli flash --latest --yes`.
11. Repeat 5 and 6 on macOS (eject through `diskutil`) and, when Linux checks resume (D15), on Linux.

**2020** (its firmware 0.19.8 is outside the window; take a copy of its SD card in a card reader first):

12. `cli flash --latest --model 2020 --dry-run`: exit 0, the DFU steps printed.
13. Follow them: macOS `brew install dfu-util`, hold DFU, plug in, `dfu-util --device ,0483:df11 -a 0 -D duckypad_v3.0.4.dfu`; or Windows DfuSe (note whether a driver install was needed). Press RESET.
14. `uv run python tools/hw/dp_ctl.py --model 2020 info`: firmware 3.0.4. Then Connect in the app and check the profiles; upstream's 2.0.0 notes ask to load and save once with the current app.
15. `cli flash --latest --model 2020`: exit 1 with the DFU steps, nothing written.

**The new app's button** (after step 7 passed; the app open on the Pro, CLI closed):

16. Connect the Pro, press **Update firmware**: "Same firmware" (No ends it, nothing written, Save still on); again with Yes, then "Update firmware" names the pad's serial and versions. Yes: the status line shows each step, the drive wait included, the pad shows "Firmware Found"; press a key. The app shows "Done: the duckyPad runs ..." with "Save is off until you press Connect again." and the label "Firmware: Unknown"; the Save button and the edits are off. Connect again: the label names the version; Save works.
17. **Flash a file...** with the same file, then press No at "Update firmware": nothing on the card, Save still on. With nothing connected and no pad plugged in, **Update firmware** says "No duckyPad found ... Nothing was written."
18. Connect the Pro, change a key name without saving, press **Update firmware**: "Unsaved changes" comes before "Update firmware"; No writes nothing and keeps Save on with the edit. Then Connect, unplug the Pro, press **Update firmware**: "The connected duckyPad Pro ... was not found", nothing written.
19. On the 2020 (after step 14), **Update firmware**: the manual DFU steps, nothing written; Save still works.

Record the results in [device-test-session.md](device-test-session.md).

### 6.1 Unattended run, 2026-12-10

An agent ran the checklist on the owner's Pro with no one at the pad; results in [device-test-session.md](device-test-session.md). Every dry run passed (steps 5 and 12, and the card checks on the mounted drive). The real flash (steps 6, 9, 10) and the spare-card steps (1 to 4) were not run:

- **The key press cannot be sent.** **[source]** `app_main` calls `fw_update_check()` before `mount_hid_only()`, so USB is down while the pad shows "Firmware Found" (or "FW File CRC ERROR"); `block_until_anykey` reads only the switch event queue that the key scan fills. No HID command, and no USB traffic at all, reaches the pad at that prompt. A file on the card therefore always needs a person at the pad, and a pad left at the prompt has no keyboard and no HID until then.
- **So the first install of a fork build needs one key press**, whatever the fork changes. A fork can make later installs unattended (change 1 of the [fork plan](https://github.com/msetsma/duckyPad-Pro/blob/master/doc/fork_plan.md)), but only once a person has installed it.
- The agent's shell may not delete files on the pad's drive, so a stray firmware file (step 8) was not put on the pad's card; the same check ran on a folder with `--to-card`.
