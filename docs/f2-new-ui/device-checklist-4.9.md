# Slice 4.9: manual device checklist

Slice 4.9 (Connect and Save with a device in the new app) is implemented and tested with fakes only: the Vitest and Playwright tests run against the fake backend (`app/src/transport/fake-connect.ts`, `fake-save.ts`), and the Python tests (`tests/core_process/test_connect_device.py`, `test_operations.py`) use fake devices. This list is the run on a real duckyPad, on the owner's duckyPad Pro and duckyPad 2020. The Pro steps P1, P2 and P4 to P9 passed on Windows ([Results](#results)); the steps still open are in [deferred-tests-4.9.md](deferred-tests-4.9.md). Tick each step, note anything that differs, and file a bug (`docs/tech-debt.md`) for a real fault.

The Python core under the new app is the same code the Tk app uses for Connect and Save, so this run checks the page, the core process and the dialog bridge around it, not new sync logic.

## Before you start

1. **Use a spare SD card, or back up the card first.** Save makes the card equal to the app's model, and this is the first time the new app writes to a device. Back up with a card reader: copy the whole card to a folder on the PC. Keep that copy until the whole list passes.
2. Close the Tk app and any other copy of the new app (two instances can both write, DV-46).
3. Start the new app from source: `cd app`, then `pnpm tauri dev`. Or install the [Windows test build](../../app/README.md#try-a-windows-test-build).
4. Note which profile each pad shows, to put it back at the end.
5. Run the Windows list first. macOS and Linux follow in [phase 5](05-non-root-and-platforms.md).

## No device

| # | Step | Expected | Rows |
|---|---|---|---|
| N1 | Unplug every duckyPad. Press Connect. | "duckyPad not found!" with the tips. Cancel leaves the page as it was, focus back on Connect. | C3, DV-1 |
| N2 | Press Connect again, then OK. | The folder picker opens; Cancel there loads nothing. | C3, C16 |

## duckyPad Pro

| # | Step | Expected | Rows |
|---|---|---|---|
| P1 | Plug in the Pro. Press Connect. | The button reads "Connecting...", the page is locked, the status line counts "duckyPad detected! Waiting for storage... N". The pad reboots into USB storage. | C1, C7, C9, DV-12 |
| P2 | Wait for the load. | The Pro drawing, every profile and key as on the card, profile 1 selected. The status line reads "duckyPad Pro drive" with the drive under it. The firmware label reads "Firmware (<version>): Up to date" or "...: Update available! Click me!". | C1, C9, C20, D8 |
| P3 | If the label offers an update, click it. | The Pro's firmware update page opens in the browser. Nothing else changes. | D8 |
| P4 | In a test profile, change one key's script and name. Press Save (or Ctrl+S). | Status in order: "Compiling...", "Saving...", "Backing up current profiles...", the sync lines, "Ejecting...", "Opening <profile> on the duckyPad...", then "Done!" with a green dot. The pad reboots and shows that profile. The key does what was saved. | B15, DV-35 |
| P5 | Check the eject on Windows. | P4 ends with "Done!". If it ends with "Saved, but not ejected" and the "Do not unplug yet" warning (amber dot), note the exact text: that is the B19 and B76 device test failing. | B19, DV-32, DV-33 |
| P6 | Press Connect again. | The edit from P4 is loaded. | C1, C21 |
| P7 | Change a key, do not save, press Connect. | "Connect without saving?" with the focus on No. No keeps the edit and the target. | D1, DV-17 |
| P8 | Remove a test profile, press Save. | "Delete profiles?" with the focus on No. No gives "Save cancelled" and the edit stays unsaved; Yes deletes it and ends "Done!". | D12, DV-23 |
| P9 | Quit the app. Start it with `DUCKYPAD_MS_TIMEOUT=1` set, press Connect. | "duckyPad didn't show up in time!" (Oops). Nothing loads; the page is as before Connect. Unset the variable afterwards. | C10, C15 |
| P10 | Optional, spare card only: unplug the Pro during the "Waiting for storage" count. | "Connect failed" or the timeout message, then the previous state. Never a half-loaded pad. | C13, DV-14 |

## duckyPad 2020

| # | Step | Expected | Rows |
|---|---|---|---|
| T1 | Plug in only the 2020. Press Connect. | "Connecting...", progress lines of the SD dump in the status line. If the 2020 was still starting, Connect waits up to 5 s first. | C8, C11, DV-13 |
| T2 | Wait for the load. | The 2020 drawing (15 keys, no encoder or expansion parts), its profiles and keys, and its firmware label. Clicking an offered update opens the 2020's update page. | C11, D8, G13 |
| T3 | Change a key in a test profile. Save. | Progress lines of the HID file commands, "Opening <profile> on the duckyPad...", "Done!". The pad reboots and shows that profile; the key does what was saved. | B16, B154 |
| T4 | Press Connect again. | The edit from T3 is loaded (the mirror was rebuilt). | B16, C11 |
| T5 | Optional, spare card only: unplug the 2020 during a Save. | "Save FAILED!", then the status "Save did not finish" while the target state is unknown. Plug in, Connect, Save again: "Done!". | B144, DV-29 |

## Both at once

| # | Step | Expected | Rows |
|---|---|---|---|
| M1 | Plug in the Pro and the 2020. Press Connect. | "Select a duckyPad" with "Multiple duckyPads detected!" and one row per pad: Model, Serial, Firmware. No row is selected; Select does nothing until one is. | C5, DV-4, DV-5 |
| M2 | Press Escape. | Connect stops; nothing loads; the page is as before. | C5, C15, DV-4 |
| M3 | Connect again, pick the 2020 with the arrows and Enter. | The 2020 loads. The Pro is not touched. | C5, C21 |
| M4 | Connect again, double-click the Pro. | The Pro loads and replaces the 2020; the firmware label is the Pro's. | C5, C21, D8 |

## Not testable on these pads

- Firmware too old or too new (D6, D7) and an unknown model (C22, DV-9) need a pad with firmware outside 3.0.0 to 3.10.0 or a new model byte. The fakes and `tests/core_process/test_connect_device.py` cover them.
- The scan-failed texts (C4, DV-2) need a pad the OS will not open, for example on Linux without the udev rule.

## Results

Run 2026-12-09 by an agent on the owner's Windows 11 PC, with the Pro (fw 3.3.5, serial `BD761A2C`) and no 2020. The app ran from source (`pnpm tauri dev`); a script drove the real window through the webview's debugging port, so every click and key went through the page, the shell, the core process and the pad. The card was copied first.

| Step | Result |
|---|---|
| P1, P2 | Pass. "Connecting...", the page locked, the count from 19; the load after 16 s. Five profiles and their keys as on the card, profile 1 selected, "duckyPad Pro drive" with `D:\`, "Firmware (3.3.5): Up to date". The count stood at 16 for 10 s while Windows mounted the drive (bug B184). |
| P3 | Not run: no update is offered for 3.3.5. |
| P4, P5 | Pass, but for the key press. A new profile `T49`, key 1 named and scripted, Ctrl+S: "Compiling...", the write lines, "Ejecting...", "Opening T49 on the duckyPad...", "Done!" with a green dot, 7.7 s. `dp_ctl info` showed the pad on profile 2 (`T49`). No eject warning (B19, B76). No one pressed the key. |
| P6 | Pass. Connect loaded `T49` with the saved key name and script; the card held `key1.txt`, `key1.dsb` and the `config.txt` line. |
| P7 | Pass. "Connect without saving?" with the focus on No; No kept the edit, the Unsaved badge and the target. |
| P8 | Pass. "Delete profiles?" naming `T49`, focus on No. No: "Save cancelled", still unsaved. Yes: "Done!", the pad on the selected profile. |
| P9 | Pass. With `DUCKYPAD_MS_TIMEOUT=1`: "duckyPad didn't show up in time!", then "Not connected" and nothing loaded. |
| P10, N1, N2 | Not run: they need a hand on the cable or a native window. |
| T1 to T5, M1 to M4 | Not run: no 2020 (deferred by the owner). |
| Extra | Connect by Ctrl+K with the drive already mounted: 1.2 s. A Save with no edits put the pad back on profile 1. At the end the card equalled the copy from the start in every file (only `last_profile` in `dpp_config.txt`, which the pad writes, differed before that last Save). Closing the window ended the core cleanly each time. |

## Afterwards

1. Put each pad back on the profile noted at the start.
2. Optional: compare the card with the backup copy; only the profiles you changed differ.
3. Record the result in [tech-debt.md](../tech-debt.md) §2 and remove each step that passed from [deferred-tests-4.9.md](deferred-tests-4.9.md); remove the F2 4.9 line in tech-debt §2 once that file is empty.
