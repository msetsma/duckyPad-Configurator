# What this fork changed, in plain language

This page is for the duckyPad community and for dekuNukem, who made duckyPad and the original Configurator. It explains what this fork changed apart from the new look, what it found along the way, and what it left alone. You do not need to be a programmer to read it.

> [!NOTE]
> This fork is an experiment, not a replacement. The official app is [duckyPad/duckyPad-Configurator](https://github.com/duckyPad/duckyPad-Configurator), and its releases are the ones to use. Everything here builds on dekuNukem's work: the file format on the SD card, duckyScript, the DSVM bytecode, the compiler and the firmware.

## At a glance

| | |
|---|---|
| Time | 12 days, 2026-11-30 to 2026-12-11 |
| Changes | 223 reviewed changes (pull requests), each one small and tested |
| Automated tests | about 5,500 for the app's logic, plus about 290 for the new window |
| Logged findings | about 180 items, most of them small edge cases; about 120 came from the original code |
| Serious findings | 6 cases where data could be lost or a macro could break, each in a specific situation |
| Pad and firmware | The app works with the official firmware, and the pad reads the same files as before. A separate firmware fork is in progress (see below). |

## How it went

```mermaid
timeline
    title Twelve days, 2026-11-30 to 2026-12-11
    Nov 30 : Record how the original app behaves, bugs included, before changing anything
           : Fix the first data-loss cases
    Dec 1 : Split the app into parts that tests can reach
          : Plant 4,700 fake bugs to see which ones the tests miss, then add tests
    Dec 2 : Read both firmwares' source to check what the pad really accepts
          : Move device work off the window, so it never freezes
    Dec 3 : Make eject, reconnect and boot waits reliable
    Dec 4 : New tools - backups that clean themselves up, a command-line push, an AI helper
    Dec 5-8 : No more "run as root" on macOS and Linux
            : Test on a real duckyPad Pro, on Windows and macOS
    Dec 9-11 : Firmware update from the app, logging, the new window, code signing and auto-update
```

## First rule: record before changing

Before any code moved, the fork recorded exactly what the original app produces for nearly 200 sample scripts, profile folders and USB conversations. These recordings are called "golden files". After that, every change had to produce the same bytes, unless it fixed a named bug, and each of those differences was reviewed one by one.

This is why the pad still gets what it expects. The table below lists everything the pad might notice.

| Area | Changed? |
|---|---|
| Firmware | The app needs no custom firmware: everything here works with the official firmware. |
| USB commands the app sends | No. A test checks them against both firmwares' source. |
| Folders and files on the SD card | Same files, same layout, same duckyScript grammar |
| Text encoding | Every file is now UTF-8. Older cards still load. |
| Compiled macros (`.dsb`) | Byte for byte the same, except for scripts that hit one of the compiler bugs below |
| Limits | The app now uses the firmware's own limits: 31 profiles on a 2020, 63 on a Pro, names of up to 15 plain characters |

## The most important findings

Each of these happened only in a specific situation. All of them are fixed in this fork.

| What could happen | When | What happens now |
|---|---|---|
| Part of the SD card was deleted on Save | The app found a line or file it did not understand, so it left it out and Save removed it | Anything the app does not understand is kept, and Save asks before deleting a profile |
| The 64th profile was deleted | Load, then Save, with 64 profiles | All profiles load, and Save keeps them |
| Pro-only keys were wiped | Connect was cancelled, then Save went to a Pro | A cancelled Connect changes nothing |
| A deleted "on release" macro kept running | The release script was cleared, but its compiled file stayed | Clearing it removes the compiled file too |
| A loop jumped to the wrong place, once forever | `LBREAK` or `CONTINUE` in the outer of two nested `WHILE` loops | The compiler jumps to the right loop |
| A key could not be saved, but the check said "OK" | Both press and release scripts used a header or stdlib function | Both compile |
| Save said "Done!" after a write failed | A duckyPad 2020 reported an error during Save | Save checks every reply and stops on an error |
| Profiles above 31 vanished on a 2020 | The app allowed 64, the 2020 firmware loads 31 | The app allows what each model loads |

Most of these were found by tests and by reading the open firmware source, not by users losing data. Being able to read the firmware source made several of them possible to find.

## Where the logged items came from

```mermaid
pie showData
    title About 180 logged items (approximate)
    "Original code, mostly small edge cases" : 120
    "Cleanup of the fork's own temporary code" : 27
    "Bugs in the fork's own new code" : 32
```

By severity, there are 6 critical, 14 high, 40 medium and about 120 low. Every item has a number, a test and a written fix in [the archive](archive/tech-debt-fixed.md).

## What else is new

- **Safer Save.** Save backs up the pad first, writes everything before it deletes anything, and finds the Pro's drive again right before it writes.
- **No freezing.** USB and file work runs in the background, so the window keeps responding.
- **No root.** macOS asks for Input Monitoring once. Linux packages install a device rule, so `sudo` is not needed.
- **Firmware update from the app.** On a Pro the app copies the firmware file and checks the version afterwards. On a 2020 it guides you through the steps.
- **Command line.** `push` makes a pad match a folder without opening a window. `flash` updates the firmware.
- **Backups clean themselves up.** The newest 20 are kept.
- **Logs.** Logs help with bug reports, and they never contain your macro text.
- **A new window.** It replaces the Tk interface with a design built for many profiles, with dark mode throughout.

## The compiler

The compiler fixes are in a fork of DuckStack: [msetsma/DuckStack](https://github.com/msetsma/DuckStack), release `compiler-v2.0.6`. It is 23 commits ahead of the official DuckStack and none behind. Each fix is a small commit with its own test. They are available to the official project if it wants any of them.

## The firmware forks

The firmware has its own forks, separate from this app: [msetsma/duckyPad-Pro](https://github.com/msetsma/duckyPad-Pro) and [msetsma/duckyPad](https://github.com/msetsma/duckyPad) for the 2020. They are early, and nothing in this app's first release depends on them.

- **Pro, one small change so far:** when an empty file named `DPP_FW_AUTO` is on the card, the pad installs a new firmware file without waiting for a key press. That lets the app update the firmware on its own. Without the file, the pad works exactly as before. It is built, but it has not yet run on a pad.
- **2020:** a plan only, with no firmware code changed yet.
- **Later ideas:** saving profiles without a reboot, and letting the computer control the pad's lights. See the [fork plan](https://github.com/msetsma/duckyPad-Pro/blob/master/doc/fork_plan.md).
- The app recognizes a fork build and tells it apart from the official firmware.

## Still to do before the first release

These are fixed in code and proven by tests, but some have not yet been run on real hardware:

- Save tests on Windows, on Linux and on a duckyPad 2020
- A real firmware update (it needs a person to press a key on the pad)
- A run on a Linux desktop without root
- Signed installers (the certificates are not bought yet)

The first release will be marked as a test release. Keep your own copy of your SD card.

## How this was built

> [!NOTE]
> **[Owner: add your introduction here. For example: "I'm a Senior AI Engineer, and I used this project to try my software factory ideas outside of work."]**

The work was done by AI coding agents under the owner's direction. Every change went through review and tests. A few rules kept it safe:

- **Never touch a real pad unless the task is a device test.** The agents built and tested everything against simulated devices.
- **Recordings decide.** A refactor may never change a golden file. A bug fix may change one only on purpose, and each change is reviewed.
- **Write it down.** Every bug gets a number, every decision made without the owner gets a logged reason, and the history is kept in [docs/archive/](archive/README.md).
- **Small steps.** Each change is small enough to review on its own, and the tests run before it is merged.
