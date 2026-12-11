# Device test session

One sitting that runs every check still owed a real duckyPad or the owner's own machine, in an order that keeps reboots, replugs and mode switches few. The owner runs it; agents only read the results. Each step names the command or click, what should happen, an estimated time, a box to tick and a place for the result. The last section says what to report and which doc rows each result closes.

Sources gathered here: [tech-debt.md](tech-debt.md) §2, the F2 4.9 device checklist, the F2 slices 4.7 and 4.10, the F2 phase 1 todo tests T1 to T6, F2 phase 6.1, the F13 and F14 checks, the F17 device checklist, [logging.md](logging.md) §5, and the F12 model run. This page runs their steps in session order.

All times are estimates, not measured. Total on Windows: about 4 h 35 min for all 56 steps with a Pro and a 2020, about 3 h 25 min for the 40 steps that need only the Pro. Steps marked **2020** need a duckyPad 2020; steps marked **spare card** may lose data and run only on a spare SD card or after the backup in S4.

## Results so far

Run 2026-12-08 by an agent on the owner's Windows 11 PC with the Pro (fw 3.3.5, serial `BD761A2C`), no 2020. The rows these close are already updated.

| Steps | Result |
|---|---|
| S3, S4 | Pro on profile 1. The card (6 profiles, 228 files) is backed up in `C:\dp-test\pro-backup\`. |
| E1, Pro only | `info_probe.py`: 20 of 20, fw 3.3.5, with the Pro plugged into the PC. Behind the monitor's USB hub it enumerated and typed but answered 0 of 20, so plug the pad straight into the PC. |
| C2 | Push to a folder: exit 0, "Done!". |
| C3, C4, P5 (Windows eject, B19 and B76) | Three pushes with `--profile`: each ended "Ejecting...", "Opening <profile> on the duckyPad...", "Done!", and the pad showed the profile. 23.6 s and 21.4 s from normal mode, 9.1 s with the drive already mounted. |
| C5 | The delete question refused without `--yes`: exit code 1, the card unchanged. |
| P7, non-ASCII name | **Failed:** the Pro does not load a profile named `DPTEST ü` (bug B180, since fixed: Save now refuses such a name). The rename itself worked. |
| C6 | Restore push with `--yes`: the card equals the backup, apart from CRLF line ends written as LF (by design); the pad is back on profile 1. |

Run 2026-12-09 by an agent on the owner's Mac (macOS 26.7.2, Apple silicon) with the same Pro, through `push`; the card was backed up first and matched the backup (231 files, md5) at the end.

| Check | Result |
|---|---|
| B174, macOS | Push with `--profile DPTEST`: "Ejecting...", "Opening DPTEST on the duckyPad...", "Done!", exit 0, 15.3 s; the pad showed profile 7. `posix_volume.flush` returned True in 0.03 s; no eject warning. |
| B175, macOS half | Plain push: the drive was found again by its label, "Done!", exit 0, 11.2 s. |
| Restore push with `--yes` | **Failed:** "Could not delete .../profile_DPTEST" for the AppleDouble file `._key1.dsb` (bug B181, since fixed). The folder was gone and the card already equal to the backup; the pad was rebooted and put back on profile 1 by `dp_ctl`. |

Second Mac run 2026-12-09, on master with B180 and B181 fixed; card backed up first (326 files) and equal to the backup at the end.

| Check | Result |
|---|---|
| B181, macOS | Push with `--profile DPTEST`, "Done!" (14.5 s); restore push with `--yes` deleted `profile_DPTEST` and ended "Done!", exit 0, 11.5 s. |
| B180 on a device | Push of a folder with `DPTEST ü`: the refusal text, "Save cancelled", exit 1; nothing written to the card. |
| B171, macOS | Junk bytes in `profile_info.txt`: "Cannot load profiles: profile_info.txt is damaged or in an unknown text encoding", exit 1, 1.1 s, nothing written; the original file put back byte for byte. |
| MSC mount | An earlier try the same day left the pad on profile #0 (no profile loaded) and no volume after `reboot --msc`; the pad's screensaver was on. With `dp_ctl wake` first, every mount worked. `dp_ctl wake` itself answers status 4 while the pad is a USB drive or has no profile loaded. |

New app on the Mac, 2026-12-09: a dev build of master (`0109512`, `pnpm tauri dev`) with the same Pro, run by the owner. The owner reports every step passed: Connect (the storage wait, 6 profiles, "Selected: /Volumes/DP24_1A2C"), add `DPTEST` and Save ("Ejecting...", "Opening DPTEST on the duckyPad...", "Done!"), Connect again, "Connect without saving?", a key swap undone with Cmd+Z, the delete question on Save, and a window force-quit during a Save followed by a restart. Only the last session's log was kept (the restart overwrote `app-dev.log`); it confirms a key edit saved with "Done!", the unsaved-changes question on Connect, and a profile removed through "Delete profiles?" and Save ending "Done!" (the owner removed a profile they no longer needed). No traceback in either log. The waiting text after the force-quit ("Waiting for the last session to finish its Save...") is not in the kept log, so P15 counts on the owner's report alone. This covers P3, P5, P6, P8 to P10 and P15 on macOS; the Windows run of those steps is below.

Still to run: everything else on this page (`push` uses the same Connect and Save flows, but not the page or the core process).

Run 2026-12-09 by an agent on the owner's Windows 11 PC with the same Pro, in the new app from source.

| Steps | Result |
|---|---|
| P3, P6, P8, P9, P11 | Pass (4.9 P1, P2, P6, P7, P8, P9). The profile was named `T49`, not `DPTEST`. |
| P5 | Pass but for the key press: "Done!" with a green dot, no eject warning, the pad on the saved profile. No one pressed key 1. |
| P4 | Not run: no update is offered for firmware 3.3.5. |

Run 2026-12-10 by an agent on the owner's Windows 11 PC with the same Pro (fw 3.3.5, serial `BD761A2C`), owner away (F17 run authorized, no one at the pad). The card (5 profiles, 191 files) was backed up first to `C:\dp-test\pro-backup-2026-12-10\` with an MD5 list; at the end it equalled the backup file for file and the pad was back on profile 1.

| Steps | Result |
|---|---|
| F2, §6 step 5 | `flash --latest --dry-run` from normal mode: the pad runs 3.3.5, so "Same firmware" is refused without `--yes` (exit 1). With `--yes`: exit 0, "card not checked", "would copy", "would eject", "would restart", "would wait"; the pad did not reboot. The checklist's step 5 now says `--yes`. |
| F2, dry run with the card mounted | After `dp_ctl reboot --msc`: `flash --latest --dry-run --yes` found `D:\`, "no other firmware file, 15912337408 bytes free", exit 0, nothing written. The pad answered its HID info request while it was a USB drive. |
| F2, §6 step 8 (stray file) | Not run on the pad's card: the agent's shell may not delete files on the pad's drive, and a stray `DPP_FW_*.bin` left there stops every boot at a prompt. Run instead with `--to-card` on a scratch folder holding `DPP_FW_0.0.1_0.bin`: "the card already holds DPP_FW_0.0.1_0.bin ...", exit 1, nothing written. Same card check as the pad path. |
| F2, §6 steps 6, 9, 10 (a real flash) | **Not run: the install needs a key press on the pad, and the stock firmware cannot get one over USB.** In upstream's `main.c`, `fw_update_check()` runs before `mount_hid_only()`, so while the pad shows "Firmware Found" its USB is not up at all, and `block_until_anykey` reads only the key matrix's event queue. A copied file would leave the pad at that prompt (no HID, no keyboard) until someone presses a key, so the agent stopped before the copy. |
| F1 (spare card), §6 steps 1 to 4 | Not run: no one to swap the card. |
| F3, §6 step 12 | `flash --latest --model 2020 --dry-run` with no 2020 plugged in: the DFU steps printed, exit 0. Steps 13 to 15: not run (the owner's 2020 needs manual DFU; not touched). |
| C3, C4 (F14 timing) | Five `push` runs of a copy of the backup with `--model pro --profile Main`, each "Done!", exit 0, the pad on Main: 21.0 s and 20.7 s total (`Measure-Command`, a key changed each time); three more read from the log, from the restart command to "Done!" (process start not counted): 19.2 s (no change), 19.5 s, 20.8 s. With the drive already mounted: 8.2 s. |
| C7 (F16 step times) | Per run from `cli.log`: about 13 s from the restart into USB storage until the drive is found, then compile 0.12 s, write_tree 0.04 s, plan 0.41 to 0.43 s, device_backup 0.14 s, sync 0.00 to 0.03 s, eject 1.3 to 2.2 s, reboot 0.5 s, show_profile 3.1 to 4.2 s, prune 0.04 s; `save` 6.0 to 7.7 s. |
| C6 | Restore push of the backup with `--yes`: "Done!", exit 0, the card equal to the backup (MD5, 191 files). It logged `prune_backups: cannot check what is in use, nothing pruned: [WinError 87]` (bug B186). |

## Before the session: answer these

- [ ] Do you have a duckyPad 2020 at hand? ____ If not, skip every step marked **2020** and block E; their rows stay open.
- [ ] Do you have a spare SD card for the Pro? ____ If not, the backup in S4 is mandatory, and the **spare card** steps are optional.
- [ ] Do you have a spare USB stick (any size, nothing on it you need)? ____ Needed for P13 (B175).
- [ ] A second monitor, or a monitor at another display scale? ____ Needed for W4 (WN-6) and W5 (WN-4).

## Setup (about 35 min, most of it waiting for builds)

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| S1 | Start the builds first, they take the longest. On GitHub, [app workflow](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/app.yml), **Run workflow** on `master`. | One run that makes `windows-test-installer` and, through `app-package.yml`, `app-windows-latest`, `app-macos-latest`, `app-ubuntu-latest`. | 2 min, then about 20 min of waiting | [ ] | |
| S2 | In a terminal at the repo root: `git switch master`, `git pull`, `uv sync`. Then `cd app`, `pnpm install`. | No error. | 3 min | [ ] | |
| S3 | Plug in the Pro alone. From the repo root: `uv run python tools/hw/dp_ctl.py --model pro info`. Write down the profile number it shows. Same with the 2020 alone (`--model 2020`). **2020** | One line per pad: model, firmware, serial, profile. The Pro's firmware is in 3.0.0 to 3.10.0 (last seen 3.3.5). No answer ("no duckyPad found" while the pad types): plug it straight into the PC, not through a monitor or dock hub. | 2 min | [ ] | Pro fw ____ profile ____ / 2020 fw ____ profile ____ |
| S4 | Back up the Pro's card. Either take the card out and copy it whole with a card reader, or `uv run python tools/hw/dp_ctl.py --model pro reboot --msc`, copy the whole `DP24_xxxx` drive to `C:\dp-test\pro-backup\`, then press the Pro's +/- buttons (or `dp_ctl.py --model pro reboot`) to leave USB storage. | A full copy of every `profile_*` folder, `profile_info.txt`, `user_header.txt`, `dpp_config.txt`. Keep it until the whole page passes. | 5 min | [ ] | |
| S5 | **2020**: back up the 2020's card with a card reader (the 2020 has no USB storage mode) to `C:\dp-test\2020-backup\`. | Full copy. | 5 min | [ ] | |
| S6 | Make the push folders: copy `C:\dp-test\pro-backup\` to `C:\dp-test\pro-push\` (**2020**: `2020-backup` to `2020-push`). | Two working copies; the backups stay untouched. | 1 min | [ ] | |
| S7 | Close every copy of the new app (two can both write, DV-46). | Nothing else holds the pad. | 1 min | [ ] | |
| S8 | When S1 ends: download `windows-test-installer` and `app-windows-latest` from the run's **Artifacts**. Install `windows-test-installer` on this PC. Keep `app-windows-latest` for W2. | "duckyPad Configurator Test" in the Start menu. | 3 min | [ ] | Run number ____ |

## Block A: local, no device (start A1 first; it runs in the background)

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| A1 | F12 model run of the eight tasks no model has run yet. From the repo root, in a second terminal: `uv run python tools/mcp_evals/run_evals.py --task edit_intact_profile --task item_list --task stdlib_wait --task expansion_keys --task dp2020_expansion --task fizz_break --task oled_mute --task landscape_key`. Costs money (3 runs each on `claude-sonnet-5-5`, at most USD 1 a run; the earlier runs cost about USD 0.03 a run). | A results folder under `tools/mcp_evals/results/`; `summary.md` lists 24 runs. Failures are findings, not a broken session. | 2 min to start, about 20 min in the background | [ ] | Passed ____ / 24, cost USD ____ |

## Block W: Windows app checks, no device (about 35 min)

These are the phase 1 todo tests and the 4.10 window checks. The spike app is gone, so run T1, T4, T5 and T6 on the test build from S8 and say so in the result.

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| W1 | T1 cold start: restart the PC, then start "duckyPad Configurator Test" from the Start menu. (Do it now if A1 has finished, else after block B; A1 dies with the restart.) | The window opens with no console window. Note how long until it is usable. | 5 min | [ ] | ____ s |
| W2 | T2 clean PC, and the 6.1 install check for Windows: open Windows Sandbox (Windows features, "Windows Sandbox"), copy in the installer from `app-windows-latest`, install, start. | Installs and starts with no console window. Note any SmartScreen or Smart App Control block. Release build, so it installs as "duckyPad Configurator". | 10 min | [ ] | |
| W3 | T5 text size: Settings, Accessibility, Text size 200 %. Look at the app, then set it back. | Record whether the page follows the Windows text size, and whether key names stay inside the keys. | 3 min | [ ] | |
| W4 | T4 HiDPI: set the display scale to 100, 125, 150 and 200 % in turn; move the window between two monitors with different scales. Set it back. | The page fits again after each change; nothing blurred or cut off. | 7 min | [ ] | |
| W5 | 4.10 window memory (WN-4): move and resize the window on the second monitor, close the app, unplug that monitor (or change its scale), start the app. | The window opens on a monitor that exists, inside its work area, not off screen. | 5 min | [ ] | |
| W6 | T6 high contrast: Settings, Accessibility, Contrast themes, pick one. Look at the app, then turn it off. | Record what vanishes: key colours, swatches, the error line marker. | 3 min | [ ] | |

## Block B: duckyPad Pro in the new app (about 55 min)

The 4.9 checklist in session order, with the other Pro checks put where the pad already is in the right state. Run the test build from S8 (or `pnpm tauri dev` in `app/`). Unplug the 2020 for this block.

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| P1 | 4.9 N1: unplug every duckyPad. Press Connect. | "duckyPad not found!" with the tips. Cancel leaves the page as it was, focus on Connect. | 1 min | [ ] | |
| P2 | 4.9 N2: Connect again, then OK. | The folder picker opens; Cancel there loads nothing. | 1 min | [ ] | |
| P3 | 4.9 P1, P2: plug in the Pro, press Connect, wait. | "Connecting...", the page locked, "duckyPad detected! Waiting for storage... N"; the pad reboots into USB storage. Then the Pro drawing, every profile and key as on the card, profile 1 selected, "Selected: <drive>", the firmware label. | 2 min | [x] | Pass 2026-12-09 |
| P4 | 4.9 P3: if the label offers an update, click it. | The Pro's firmware update page opens. Nothing else changes. | 1 min | [ ] | |
| P5 | 4.9 P4, P5 (B19, B76, F2 4.9; Save's profile switch): add a profile `DPTEST`, give key 1 the script `STRING hello` and the name `Hi`, select `DPTEST`, press Save. | Status in order: "Compiling...", "Saving...", "Backing up current profiles...", the sync lines, "Ejecting...", "Opening DPTEST on the duckyPad...", "Done!" with a green dot. The pad reboots and shows `DPTEST`; key 1 types `hello`. If it ends "Saved, but not ejected" (amber dot, "Do not unplug yet"), copy the exact text: B19 and B76 failed. | 4 min | [ ] | All but the key press passed 2026-12-09 |
| P6 | 4.9 P6: press Connect again. | `DPTEST` and its key 1 are loaded. | 2 min | [x] | Pass 2026-12-09 |
| P7 | Renamed and non-ASCII name: rename `DPTEST` to `DPTEST ü`, select it, Save. | Save refuses: "A duckyPad does not load a profile whose name has letters or signs outside plain English", "Save cancelled", nothing written (B180). The app's own Rename drops the `ü`, so make the name in the folder by hand or skip this step. | 3 min | [ ] | |
| P8 | 4.9 P7: change a key, do not save, press Connect. | "Connect without saving?" with the focus on No. No keeps the edit and the target. | 1 min | [x] | Pass 2026-12-09 |
| P9 | 4.9 P8: remove `DPTEST ü`, press Save, answer No; press Save again, answer Yes. | "Delete profiles?" with the focus on No. No gives "Save cancelled" and the edit stays unsaved; Yes deletes it and ends "Done!". | 3 min | [x] | Pass 2026-12-09 |
| P10 | 4.10 undo on a device: Connect, swap two keys by drag in a test profile, press Ctrl+Z, Save. | The swap is undone before the Save; the pad's keys are as before. | 3 min | [ ] | |
| P11 | 4.9 P9: quit the app. In PowerShell: `$env:DUCKYPAD_MS_TIMEOUT = '1'`, then start the app from that shell (`cd app; pnpm tauri dev`), press Connect. Then `Remove-Item Env:DUCKYPAD_MS_TIMEOUT` and quit. | "duckyPad didn't show up in time!" (Oops). Nothing loads. Press the Pro's +/- buttons if it stays a USB drive. | 4 min | [x] | Pass 2026-12-09 |
| P12 | **spare card**, 4.9 P10 and B170: start the app normally, press Connect, unplug the Pro during the "Waiting for storage" count. Plug it back in. | "Connect failed" or the timeout message, then the previous state. Never a half-loaded pad. | 3 min | [ ] | |
| P13 | B175, needs the USB stick: Connect the Pro and note its drive letter. Press the Pro's +/- buttons so it leaves USB storage. Plug in the USB stick; check in Explorer that it took the Pro's old letter. Change a key in a test profile, Save. | The Save reboots the Pro into USB storage under another letter, syncs there and ends "Done!". The USB stick is unchanged (no `profile_*` folder on it). Unplug the stick. | 6 min | [ ] | |
| P14 | **spare card**, a pad that never comes back: change a key, Save, and unplug the Pro as soon as "Opening <profile> on the duckyPad..." shows. Wait 20 s. Plug it back in. | Save still ends "Done!". Connect again: the edit is on the card. | 3 min | [ ] | |
| P15 | **spare card**, 6.1 one core per device: Connect, change a key, Save; during "Saving..." end the app's window process in Task Manager (the "duckyPad Configurator Test" app, not `duckypad_core`). Start the app again at once. | The page shows "Another window of this app is running" and "Editing starts here when it closes or finishes its Save.", then opens when the old core is done. Connect: the edit is on the card, the pad works. | 5 min | [ ] | |
| P16 | **spare card**, B171, B172: quit the app (`dp_ctl` refuses while the app runs, B188), put the Pro in USB storage (`dp_ctl.py --model pro reboot --msc`) and start the app again. (a) save `profile_info.txt` with bytes that are not text (for example paste a few bytes of a `.dsb` file into it with a hex editor), press Connect; put the backup copy of the file back. (b) Make one profile's `config.txt` unreadable (Properties, Security, deny Read for your user), press Connect; then allow it again. | (a) "Cannot load profiles" naming `profile_info.txt`; nothing loads. (b) "Cannot load profiles" naming that folder; nothing loads. No Save is offered over the damaged profile. | 8 min | [ ] | |
| P17 | Restore the Pro: Connect, check the profiles match the S4 backup. Quit the app, then `uv run python tools/hw/dp_ctl.py --model pro goto <profile from S3>` (`dp_ctl` refuses while the app runs, B188). | The pad shows the profile it had at the start. | 3 min | [ ] | |

## Block C: `push` to the Pro (about 25 min)

F13's headless push and the round-trip time F14 asks for. Run from `src`. Leave the app closed: `push` takes no core lock, and the app would hold the pad. A push that stops with exit code 2 and a list of skipped keys, profiles or lines means the folder has files the app cannot load: note the list, then add `--allow-skipped` (the pad keeps those files untouched).

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| C1 | Prepare `C:\dp-test\pro-push\`: in the new app, **Open folder** on it (Pro), change key 1 of one test profile to `STRING pushed`, Save (local Save), quit. | The folder loads and saves with "Done!". | 4 min | [ ] | |
| C2 | Dry run to a folder: `uv run python -m dpconfig.entrypoints.cli push C:\dp-test\pro-push --to-folder C:\dp-test\pro-dry --model pro` (make `pro-dry` an empty folder first). | Exit code 0, "Done!"; `pro-dry` holds the tree. No pad is touched. | 2 min | [ ] | |
| C3 | Real push, timed: `Measure-Command { uv run python -m dpconfig.entrypoints.cli push C:\dp-test\pro-push --model pro --profile <that profile> \| Out-Default }`. | "Done!", exit code 0; the pad ends on the named profile and key 1 types `pushed`. Note the total seconds. | 3 min | [ ] | ____ s |
| C4 | F14 timing: change key 1 again in `pro-push` (a text editor on `keyN.txt` is enough), then repeat C3 twice. | Two more times. These three numbers decide whether F14 is worth a firmware fork. | 5 min | [ ] | ____ s, ____ s |
| C5 | Refused delete question: in the new app, Open folder `pro-push`, remove one test profile, local Save, quit. Run the C3 push again, without `--yes`. | The delete question is refused, exit code 1, the refused question is listed. Connect in the app: the pad still has that profile, nothing changed. | 5 min | [ ] | |
| C6 | Restore: `uv run python -m dpconfig.entrypoints.cli push C:\dp-test\pro-backup --model pro --yes` (`--yes` lets it delete what the session added), then `uv run python tools/hw/dp_ctl.py --model pro goto <profile from S3>`. | "Done!"; the card equals the backup; the pad shows its start profile. | 5 min | [ ] | |
| C7 | F16 step times: open `%APPDATA%\dekuNukem\duckypad_config\logs\cli.log` and find the lines of the C3 push. | One line per Save step (`step compile done in ... s`, then `write_tree`, `find_target`, `plan`, `check_target`, `device_backup`, `sync`, `eject`, `reboot`, `show_profile`, `prune`, and `save` for the whole), each with `[push]`. No script text in the file. Note each step's seconds. | 3 min | [ ] | |

## Block F: firmware flash (about 75 min)

F17's `flash` command, run from `src` as `uv run python -m dpconfig.entrypoints.cli flash ...`. Each step runs a part of F17's device checklist, in its order; stop at the first one that does not behave as written. Leave the app closed: `flash` takes the one-core lock.

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| F1 | **spare card**, Pro: §6 steps 1 to 4, on a spare FAT32 card in a card reader (`--to-card`), then in the Pro. | As §6 says: the file on the card, "Firmware Found", "Success!", the file gone; a misnamed file gives "FW File CRC ERROR". | 20 min | [ ] | |
| F2 | Pro on its own card through USB: §6 steps 5 to 10 (after the S4 backup). | As §6 says; note the seconds of step 6. The profiles equal the S4 backup at the end. | 30 min | [ ] | ____ s |
| F3 | **2020**, after its card is backed up (S5): §6 steps 12 to 15, the manual DFU update. Your call: it updates the 2020's firmware, which D2 to D9 and E3 need. Run D1 first (Connect in the app with the old firmware) if you want the firmware gate tested. | As §6 says: `dp_ctl.py --model 2020 info` shows 3.0.4; `flash --latest --model 2020` exits 1 with the DFU steps. | 25 min | [ ] | |

## Block D: duckyPad 2020 (about 35 min) **2020**

Unplug the Pro. Check S3 first: the app accepts 2020 firmware from 3.0.0 to 3.10.0 only. The owner's 2020 last read 0.19.8. With a firmware outside that window only D1 can run; the rest needs the firmware update of F3 first.

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| D1 | Firmware gate (D6; 4.9 lists it as not testable, but an old 2020 tests it): only if S3 showed a 2020 firmware below 3.0.0. Press Connect in the app. | "duckyPad firmware too old! ... See how to update it?"; OK opens the firmware guide; Connect stops and loads nothing. Then skip D2 to D9 unless F3 has updated the firmware. | 2 min | [ ] | |
| D2 | 4.9 T1, T2 and B158 (2): unplug the 2020, plug it in, press Connect at once. | "Looking for the duckyPad..." or a short wait, then "Connecting...", the dump's progress lines. Then the 2020 drawing (15 keys, no encoders or modules), its profiles and its firmware label. | 3 min | [ ] | |
| D3 | 4.9 T3 (B16, B154 on Windows): change key 1 of a test profile, Save. | The HID file progress lines, "Opening <profile> on the duckyPad...", "Done!"; the pad reboots on that profile; the key does what was saved. | 4 min | [ ] | |
| D4 | 4.9 T4: Connect again. | The edit from D3 is loaded (the mirror was rebuilt). | 3 min | [ ] | |
| D5 | B158 (1): change a key, replug the 2020 into the same port, press Save at once. | "Looking for the duckyPad...", then "Done!". | 3 min | [ ] | |
| D6 | B158 (3): wait a minute, change a key, Save. Then Connect and check every edit of D3 to D6. | No "Looking for the duckyPad..." this time; "Done!"; all edits loaded. | 4 min | [ ] | |
| D7 | **spare card**, 4.9 T5 (B144): change a key, Save, unplug the 2020 during the file lines. Plug in, Connect, Save again. | "Save FAILED!", then "Save did not finish". After the replug: "Done!". | 4 min | [ ] | |
| D8 | **spare card**, B173: take the card out, damage `profile_info.txt` on it as in P16 (a), put it back, Connect. Put the backup file back afterwards. | "Cannot load profiles"; the text says the path is a copy and the file must be fixed on the SD card with a card reader. | 6 min | [ ] | |
| D9 | F13 push to a 2020, timed: quit the app. In `C:\dp-test\2020-push\` change key 1 of a test profile, then from `src`: `Measure-Command { uv run python -m dpconfig.entrypoints.cli push C:\dp-test\2020-push --model 2020 --profile <that profile> \| Out-Default }`. Then restore with `push C:\dp-test\2020-backup --model 2020 --yes` and `dp_ctl.py --model 2020 goto <profile from S3>`. | "Done!", the pad on that profile. Note the seconds. | 6 min | [ ] | ____ s |

## Block E: both pads at once (about 10 min) **2020**

Needs the 2020 inside the firmware window for M3. Plug in both.

| # | Step | Expected | Time | Done | Result |
|---|---|---|---|---|---|
| E1 | T3 (S9 devices): `uv run python tools/hw/info_probe.py`. | One row per HID path, `PASS` at 20 of 20, with each pad's firmware. Paste the whole output. | 2 min | [ ] | |
| E2 | 4.9 M1, M2: press Connect, look, press Escape. | "Select a duckyPad", "Multiple duckyPads detected!", one row per pad (Model, Serial, Firmware), none selected; Select does nothing until one is. Escape stops Connect; nothing loads. | 2 min | [ ] | |
| E3 | 4.9 M3: Connect, pick the 2020 with the arrow keys and Enter. | The 2020 loads; the Pro is not touched. | 3 min | [ ] | |
| E4 | 4.9 M4: Connect, double-click the Pro. | The Pro loads and replaces the 2020; the firmware label is the Pro's. | 2 min | [ ] | |
| E5 | Put both pads back: `dp_ctl.py --model pro goto <S3>`, `dp_ctl.py --model 2020 goto <S3>`. Optional: compare each card with its backup; only the test profiles differ. | Both pads as at the start. | 3 min | [ ] | |

## Not doable on this Windows PC

These stay open after the session. They need a Mac or a Linux desktop (the Linux ones wait for D15).

| Check | Needs | Source |
|---|---|---|
| B174: Pro Save ends "Done!" after the flush and unmount | Linux (macOS passed 2026-12-09) | tech-debt §2 |
| B175: a plain Pro Save ends "Done!" | Linux (macOS passed 2026-12-09) | tech-debt §2 |
| B154: 2020 Save after a replug | macOS, and Linux; a 2020 in the firmware window | tech-debt §2 |
| 4.7: More menu (import, export, backups folder, Fetch Latest, links) | macOS, and Linux; the root notice in a real Linux root session | F2 slice 4.7 |
| 4.10: window state and zoom | macOS, and Linux | F2 slice 4.10 |
| 4.9 checklist on macOS and Linux, and the scan-failed texts (C4, DV-2) | Linux without the udev rule shows C4 | F2 slice 4.9, phase 5 |
| 5.2: udev rule, info query as a normal user on Wayland and X11, unmount of a USB stick | Linux (D15) | F2 phase 5.2 |
| 6.1: install the `.dmg` and the `.deb` or `.rpm` from S1 on a clean machine; the one-core lock with a killed shell during a device Save | macOS, and Linux | F2 phase 6.1 |
| D7 (firmware too new), C22 (unknown model) | A pad with firmware above 3.10.0 or a new model byte | F2 slice 4.9 |

## Report back

Paste into the thread: the Result column of every ticked step, the exact text of anything that differed from Expected, the A1 `summary.md`, the E1 output, the C3, C4, F2 and D9 times, and the C7 step times. An agent then updates the docs. Each result closes these rows:

| Steps | When they pass, close or update |
|---|---|
| P1 to P12, P14, D2 to D4, D7, E2 to E4 | The "F2 4.9" line in [tech-debt.md](tech-debt.md) §2: remove each passed step from it, and the line once no step is left |
| P5 (Windows) | tech-debt §2 "B19, B76" line |
| P13 | tech-debt §2 "B175" line: its Windows half (the macOS and Linux half stays) |
| D2 to D6 | tech-debt §2 "B158" line; the Windows part of the "B154" line |
| P12, P16, D8 | tech-debt §2 "B170, B172, B173" line (B170 also by D7 for the 2020; B171 passed on macOS) |
| C2 to C5, D9 | tech-debt §2 "F13" line |
| C7 | tech-debt §2 "F16" line |
| F1, F2 (and F3 for the 2020) | tech-debt §2 "F17" line; the F17 row of [roadmap.md](roadmap.md) ("tested with fakes only") |
| C3, C4 times | The F14 row of [roadmap.md](roadmap.md) |
| A1 | The F12 row of [roadmap.md](roadmap.md) ("The model run of these eight tasks is pending") |
