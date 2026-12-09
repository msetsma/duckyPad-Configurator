# Slice 4.9: deferred device tests

Slice 4.9 is closed (owner decision 2026-12-09). An agent ran the Pro steps of [device-checklist-4.9.md](device-checklist-4.9.md) on Windows; they passed. The checks below could not be run without a person at the pad or without a duckyPad 2020. None of them blocks slice 4.9 or the first new-UI release. Run them when someone is at the pads; [device-test-session.md](../device-test-session.md) holds them in session order with the other owed checks.

Tick a row when it passes and remove it from this file. Delete the file when it is empty.

## Pro: needs a person at the pad

| Checklist step | What to do | Expected | Why an agent could not run it |
|---|---|---|---|
| P4, key press | After a Save of a changed key, press that key on the pad. | The key does what was saved. | No tool presses a key on the pad. The run did check that the card holds the saved script and its `.dsb`, and that the pad shows the saved profile. |
| N1 | Unplug every duckyPad. Press Connect. | "duckyPad not found!" with the tips. Cancel leaves the page as it was, focus back on Connect. | The pad must be unplugged by hand; turning the USB device off in Windows needs administrator rights. |
| N2 | Press Connect again, then OK. | The folder picker opens; Cancel there loads nothing. | Needs N1's state, and the folder picker is a native window the test driver cannot reach. |
| P10, spare card | Unplug the Pro during the "Waiting for storage" count. Plug it back in. | "Connect failed" or the timeout message, then the previous state. Never a half-loaded pad. | Unplugging by hand (also bug B170's device test). |
| P3 | When the firmware label offers an update, click it. | The Pro's firmware update page opens in the browser. Nothing else changes. | The Pro runs 3.3.5, the newest firmware, so the label read "Up to date" and is no link. Testable once a newer firmware is out. |

## duckyPad 2020: all deferred

Owner decision 2026-12-09: every test on the 2020 is deferred and blocks nothing. The owner's 2020 runs firmware 0.19.8, below the app's window (3.0.0 to 3.10.0), so it needs the manual firmware update ([firmware-update.md](../firmware-update.md)) before T1 to T5 and M3; until then Connect shows the "firmware too old" message (D6), which is a test of its own.

| Checklist step | What to do | Expected |
|---|---|---|
| D6, before the firmware update | Plug in only the 2020 (firmware below 3.0.0). Press Connect. | "duckyPad firmware too old! ... See how to update it?"; OK opens the firmware guide; Connect stops and loads nothing. |
| T1 | Plug in only the 2020. Press Connect. | "Connecting...", progress lines of the SD dump in the status line. If the 2020 was still starting, Connect waits up to 5 s first. |
| T2 | Wait for the load. | The 2020 drawing (15 keys, no encoder or expansion parts), its profiles and keys, and its firmware label. Clicking an offered update opens the 2020's update page. |
| T3 | Change a key in a test profile. Save. | Progress lines of the HID file commands, "Opening <profile> on the duckyPad...", "Done!". The pad reboots and shows that profile; the key does what was saved. |
| T4 | Press Connect again. | The edit from T3 is loaded (the mirror was rebuilt). |
| T5, spare card | Unplug the 2020 during a Save. | "Save FAILED!", then the status "Save did not finish". Plug in, Connect, Save again: "Done!". |
| M1 | Plug in the Pro and the 2020. Press Connect. | "Select a duckyPad" with "Multiple duckyPads detected!" and one row per pad: Model, Serial, Firmware. No row is selected; Select does nothing until one is. |
| M2 | Press Escape. | Connect stops; nothing loads; the page is as before. |
| M3 | Connect again, pick the 2020 with the arrows and Enter. | The 2020 loads. The Pro is not touched. |
| M4 | Connect again, double-click the Pro. | The Pro loads and replaces the 2020; the firmware label is the Pro's. |

## Other platforms and pads

| Check | Needs |
|---|---|
| The Pro steps P1 to P9 on Linux, and P9 on macOS | A Linux desktop ([phase 5](05-non-root-and-platforms.md); deferred, D15) and the owner's Mac. On macOS the owner ran Connect, Save, Connect again, the unsaved question and the delete question on 2026-12-09, all passed ([device-test-session.md](../device-test-session.md) results) |
| The scan-failed texts (C4, DV-2) | A pad the OS will not open, for example on Linux without the udev rule |
| Firmware too new (D7), unknown model (C22, DV-9) | A pad with firmware above 3.10.0 or a new model byte; fakes cover them |
