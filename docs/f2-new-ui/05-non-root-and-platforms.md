# Phase 5: no root, the unmount fix, and the macOS and Linux checks

**Goal:** the new app runs as a normal user on Linux and macOS, and the platform risks the Windows-only spike left open are settled.

The Tk app still tells Linux users to run with `sudo`, and its macOS build starts as `sudo ./app`; the new app's Connect shows `connect_prompts.open_failed_hint` instead (the udev rule on Linux, the Input Monitoring grant on macOS, 5.4). A packaged app with a web view must not run as root. This phase is the UI-related part of feature F6; code signing is out (owner decision D5).

The hardware tests (5.1, 5.2) need no new UI and can start at any time.

## 5.1 macOS hardware test (first)

One upstream report (duckyPad-Pro issue #35, unanswered) says Pro HID commands fail on macOS 26 even as root. Test before promising anything on macOS.

Info query only, on the owner's Mac, for the Pro and the 2020:

| Case | Pass |
|---|---|
| `sudo`, exclusive open (today's way) | A valid firmware reply 20 of 20 times |
| `sudo`, non-exclusive open | same |
| Normal user, non-exclusive open, Input Monitoring granted | same |
| The same from an ad-hoc signed `.app`, then again after a rebuild | same; record whether the grant survives the rebuild |

`hidapi` opens exclusively by default, and its Python package has no call for a non-exclusive open, so this test needs a small wrapper.

If the normal-user cases fail: macOS needs a firmware change or a path without HID (the user mounts the Pro's drive by hand). Stop and decide with the owner.

## 5.2 Linux hardware test

Deferred (owner decision D15, 2026-12-05): this test runs later, when the owner sets up the Linux desktop, and blocks no other phase.

| Check | Pass |
|---|---|
| udev rule installed; info query as a normal user, on Wayland and on X11 | 20 of 20 replies for each pad |
| Unmount of a spare USB stick as a normal user | Data is readable after replug |

The locked `hidapi` wheel's `hid` module uses the libusb backend, so the rule needs a `SUBSYSTEM=="usb"` line as well as the hidraw line. Upstream already publishes such a rule.

## How to run 5.1 and 5.2

The tooling is in `tools/hw/`, outside the app package: `info_probe.py` (the probe) and `41-duckypad.rules` (the Linux udev rule). The probe enumerates the pads, sends only the info query (opcode 0, the frame `hid_common.query_info` builds) to every HID path, and counts the valid firmware replies. It sends no reset, RTC, file, dump or mass-storage command. A reply is valid when its status is OK, its model byte is 20 or 24 and its firmware version parses. Each try opens, queries and closes the path. Plug in one pad at a time, or both.

```
uv sync
uv run python tools/hw/info_probe.py              # 20 tries per path, every mode of the platform
uv run python tools/hw/info_probe.py --tries 5    # fewer tries
```

It prints one row per case and HID path (`PASS` only at N of N, plus the firmware of the last valid reply), with the reason and count of each failure below the row. Exit code 0 is all rows pass, 1 a failed row, 2 no pad found. Copy the whole output into the test notes.

### macOS (5.1)

`--mode both` (the default) runs the exclusive open first and the non-exclusive open second. The non-exclusive open calls `hid_darwin_set_open_exclusive(0)` of hidapi 0.15.0 (`hidapi_darwin.h`) through `ctypes`, on the shared object of the `hid` module, which links hidapi statically. hidapi resets the mode to exclusive in `hid_init()`, so the probe enumerates first, then sets the mode before every open and reads it back.

| Case | Command |
|---|---|
| `sudo`, exclusive open | `sudo uv run python tools/hw/info_probe.py --mode exclusive` |
| `sudo`, non-exclusive open | `sudo uv run python tools/hw/info_probe.py --mode non-exclusive` |
| Normal user, non-exclusive open | grant Input Monitoring to the terminal app (System Settings, Privacy & Security), restart the terminal, then `uv run python tools/hw/info_probe.py --mode non-exclusive` |

The row label says `sudo` or `normal user` from the effective user, so the three outputs identify themselves. A normal user with the exclusive open is expected to fail (`OSError: open failed`); it is the control, not a pass criterion. Record: macOS version, the pad (the row names the model, and `interface_number` and `usage_page/usage` of the path), firmware version (the `fw` column), and each failure reason.

The fourth case of the table (ad-hoc signed `.app`, then again after a rebuild) freezes the same probe into a windowed `.app`. A `.app` has no console, so pass `--log FILE` (an absolute path): the probe appends its output to FILE as well, and a traceback if it crashes. Build outside the repo, with a fixed bundle id; PyInstaller signs the bundle ad hoc on arm64:

```
uv run pyinstaller --noconfirm --clean --windowed --name dp_info_probe \
  --osx-bundle-identifier io.github.msetsma.dpinfoprobe --paths src \
  --distpath <build>/dist --workpath <build>/work --specpath <build> tools/hw/info_probe.py
codesign -dvvv <build>/dist/dp_info_probe.app      # Signature=adhoc; note the CDHash
ditto <build>/dist/dp_info_probe.app ~/Applications/dp_info_probe.app
open -W -n ~/Applications/dp_info_probe.app --args --log <abs path>/probe.log
```

Copy the app to `~/Applications` (or `/Applications`) before the test. macOS does not handle a bundle under `/private/tmp` like an installed app: `tccutil reset ListenEvent <bundle id>` answers "No such bundle identifier" and the `+` button under Input Monitoring does not add it. `tccutil reset ListenEvent io.github.msetsma.dpinfoprobe` clears the decision of the copy in `~/Applications`. For the rebuild, build again, check that the CDHash changed, replace the copy in `~/Applications` (same path, same bundle id, as an update does) and run it without touching the setting.

### Linux (5.2)

```
sudo cp tools/hw/41-duckypad.rules /etc/udev/rules.d/41-duckypad.rules
sudo chmod 644 /etc/udev/rules.d/41-duckypad.rules
sudo chown root:root /etc/udev/rules.d/41-duckypad.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Unplug and replug the pad, then run `uv run python tools/hw/info_probe.py` as a normal user (no `sudo`), once in a Wayland session and once in an X11 session. Record the distribution, the session type (`echo $XDG_SESSION_TYPE`) and which rule line matched (`udevadm test $(udevadm info -q path -n /dev/hidraw0) 2>&1 | grep -i duckypad`, optional). An `OSError: open failed` row means the rule did not apply: check that the file is in place, the pad was replugged, and `ls -l /dev/bus/usb/*/*` shows the node with your user's ACL.

The new app's `.deb` and `.rpm` install the same file as `/usr/lib/udev/rules.d/41-duckypad.rules` and reload udev (5.4), so with the app installed the copy above is not needed. A copy in `/etc/udev/rules.d/` with the same name takes precedence over the package's; delete it after the test if the app is installed.

`41-duckypad.rules` is the rule that upstream publishes in [duckyPad-Pro `doc/linux_macos_notes.md`](https://github.com/duckyPad/duckyPad-Pro/blob/master/doc/linux_macos_notes.md) ("Use Without `sudo`"), copied line for line with a comment header: two `SUBSYSTEM=="usb"` lines (the libusb backend of the locked wheel opens the USB node) and two `KERNEL=="hidraw*"` lines, for PIDs `d11d` (Pro) and `d11c` (2020). The hidraw lines name `GROUP="plugdev"`, which some distributions lack; `TAG+="uaccess"` grants the logged-in user access without it.

The unmount check of 5.2 (spare USB stick) is not part of the probe.

## 5.1 results (macOS, 2026-12-04)

Setup: macOS 26.7.2 (25G332), Apple Silicon (arm64), hidapi 0.15.0 (the locked wheel), probe run with the repo `.venv` Python (`sudo .venv/bin/python tools/hw/info_probe.py ...`, the same interpreter as `uv run`; root's PATH has no `uv`). The probe ran from a shell inside the T3 Code app (`com.t3tools.t3code`), so macOS checked the Input Monitoring permission of that app, not of a terminal.

| Pad | Firmware | HID path the probe used |
|---|---|---|
| duckyPad Pro (PID `d11d`) | 3.3.5 | iface 0, usage page 1, usage 58 |
| duckyPad 2020 (PID `d11c`) | 0.19.8 | iface 0, usage page 1, usage 58 |

The 2020's firmware 0.19.8 is below the app's window (`fw_window.FW_WINDOWS`, 3.0.0 to 3.10.0), so the app's Connect would ask for a firmware update. The info query does not depend on the firmware version, so the 2020 rows count. Retest after a firmware update if the 2020 fails anywhere.

### Summary

| Case | Pro | 2020 |
|---|---|---|
| `sudo`, exclusive open | 20/20 PASS, twice | 20/20 PASS |
| `sudo`, non-exclusive open | 20/20 PASS, twice | 20/20 PASS |
| Normal user, exclusive open (control) | 0/20, `OSError: open failed` | 0/20, `OSError: open failed` |
| Normal user, non-exclusive open, no Input Monitoring decision yet (the app was never listed, and again after `tccutil reset ListenEvent com.t3tools.t3code`) | 20/20 PASS, twice | 20/20 PASS |
| Normal user, non-exclusive open, Input Monitoring on | 20/20 PASS | 20/20 PASS |
| Normal user, non-exclusive open, Input Monitoring off (switched off in System Settings) | 0/20, `OSError: open failed` | 0/20, `OSError: open failed` |
| Ad-hoc signed `.app`, no Input Monitoring decision (after `tccutil reset`) | 0/20, `OSError: open failed`; macOS shows a permission dialog | 0/20, same |
| Ad-hoc signed `.app`, Input Monitoring on | 20/20 PASS, twice | 20/20 PASS, twice |
| Ad-hoc signed `.app`, Input Monitoring off | 0/20, `OSError: open failed` | 0/20, same |
| Ad-hoc signed `.app` after a rebuild, the grant of the old build left on | 0/20, `OSError: open failed`; the entry still shows on (stale) | 0/20, same |
| Rebuilt `.app`, after the entry was removed with `-` and the app listed itself again and was switched on | 20/20 PASS | 20/20 PASS |

Findings:

- The upstream report (duckyPad-Pro issue #35) does not reproduce: the info query works on macOS 26 as root, with either open mode.
- A normal user can talk to both pads with the non-exclusive open. The exclusive open always fails without root.
- The Input Monitoring permission decides it. When the user has switched the app off, every open fails with the same `OSError: open failed` as the exclusive open, so the app cannot tell the two causes apart from the error alone. The new app needs the non-exclusive open plus a hint that names Input Monitoring when the open fails.
- With no decision recorded, the result depends on the app. The probe run from T3 Code opened both pads and macOS showed no dialog. The ad-hoc signed `.app` failed every open and macOS showed a permission dialog (the owner pressed "Open System Settings"), and the app then appeared in the Input Monitoring list, switched off. So a packaged app fails on its first Connect and works only after the user switches it on. The first Connect must show the Input Monitoring hint.
- The grant does not survive a rebuild. TCC ties an ad-hoc signed app to its code hash (CDHash), and every build has a new one. After the rebuild the entry still showed on in System Settings, no dialog appeared, and every open failed. Switching the entry off and on again did not help. Removing the entry with `-` did: the next start of the app showed the dialog, the app listed itself again, and after the owner switched it on both pads passed. So with the free ad-hoc signature every update loses the grant, and the user must remove the entry and allow the app again. Only a stable signing identity (a Developer ID, which D5 rules out) keeps the grant across updates.

### Full probe output

Case 1, `sudo`, exclusive open (Pro only plugged in):

```
platform darwin, hidapi 0.15.0, tries 20
sudo, exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
```

Case 2, `sudo`, non-exclusive open (Pro only plugged in):

```
platform darwin, hidapi 0.15.0, tries 20
sudo, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
```

Cases 1 and 2 again, both pads, run by the owner in their own terminal app:

```
platform darwin, hidapi 0.15.0, tries 20
sudo, exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
sudo, exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
platform darwin, hidapi 0.15.0, tries 20
sudo, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
sudo, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

Control, normal user, both modes, before any Input Monitoring decision (Pro only, 5 tries):

```
platform darwin, hidapi 0.15.0, tries 5
normal user, exclusive open      Pro (iface 0, usage 1/58)            0/5  FAIL  fw -
                                   5x OSError: open failed
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            5/5  PASS  fw 3.3.5
```

Case 3, normal user, non-exclusive open, before any Input Monitoring decision (Pro only):

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
```

Normal user, both modes, Input Monitoring on for T3 Code (both pads):

```
platform darwin, hidapi 0.15.0, tries 20
normal user, exclusive open      Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, exclusive open      2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
normal user, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

Normal user, non-exclusive open, Input Monitoring off for T3 Code (both pads):

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Normal user, non-exclusive open, after `tccutil reset ListenEvent com.t3tools.t3code` (no decision recorded, both pads):

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
normal user, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

#### Ad-hoc signed `.app` (2026-12-05)

The probe frozen with PyInstaller 6.22.3 (`--windowed`, bundle id `io.github.msetsma.dpinfoprobe`), started with `open -W -n <app> --args ... --log <file>`; the output below is the log file. Both pads plugged in, firmware as above. `codesign -dvvv` of build 1:

```
Identifier=io.github.msetsma.dpinfoprobe
Format=app bundle with Mach-O thin (arm64)
CodeDirectory v=20400 size=3318 flags=0x2(adhoc) hashes=97+3 location=embedded
Signature=adhoc
TeamIdentifier=not set
CDHash=8f80cccef9c6d7efe47e198b1936d65e9cd11dfa
```

Build 1, run from the build folder under `/private/tmp`, no decision recorded (`tccutil` could not reset it there: "No such bundle identifier"). macOS showed a permission dialog; the owner pressed "Open System Settings", but the app was not in the list and `+` did not add it:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, exclusive open      Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, exclusive open      2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Build 1 copied to `~/Applications`, after `tccutil reset ListenEvent io.github.msetsma.dpinfoprobe` (it worked there), no decision recorded. Afterwards the app was in the Input Monitoring list by itself:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Build 1, Input Monitoring switched on:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, exclusive open      Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, exclusive open      2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
normal user, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

Build 1, switched off:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Build 1, switched on again (the grant the rebuild then inherits):

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
normal user, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

Build 2 (`--clean`, same source, same bundle id), `CDHash=b0477a72123c1b744ac534e8a69da5a266fec81b`, copied over the app in `~/Applications`, the grant left as it was. No dialog; System Settings still showed the entry switched on:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, exclusive open      Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, exclusive open      2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Build 2, after the owner switched the entry off and on again:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/20  FAIL  fw -
                                   20x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/20  FAIL  fw -
                                   20x OSError: open failed
```

Build 2, after the owner removed the entry with `-` (`+` did not add it back). macOS showed the dialog again and the app listed itself:

```
platform darwin, hidapi 0.15.0, tries 5
normal user, non-exclusive open  Pro (iface 0, usage 1/58)            0/5  FAIL  fw -
                                   5x OSError: open failed
normal user, non-exclusive open  2020 (iface 0, usage 1/58)           0/5  FAIL  fw -
                                   5x OSError: open failed
```

Build 2, the new entry switched on:

```
platform darwin, hidapi 0.15.0, tries 20
normal user, non-exclusive open  Pro (iface 0, usage 1/58)           20/20  PASS  fw 3.3.5
normal user, non-exclusive open  2020 (iface 0, usage 1/58)          20/20  PASS  fw 0.19.8
```

## 5.3 Unmount fix (data safety)

Done in code as B174 ([device-protocol.md](../device-protocol.md) §6), not tested on a device: the drive is flushed first, and Save warns and does not reboot when neither the flush nor the unmount is confirmed. A failed unmount of a flushed drive does not stop the reboot, so a normal Linux user is not warned at every Save. `umount -l` was kept for a flushed drive; without a flush `hid_op.eject_drive` runs a plain `umount` (`hid_op._UNFLUSHED_EJECT_COMMANDS`). The text below is the plan from before the fix.

`hid_op.eject_drive` only logged a non-zero exit of the unmount command or a missing unmount tool, and `save_flow._reboot_device` then rebooted the Pro. Without root, `umount -l` is likely to fail, so this would become a common case.

- A failed or missing unmount on macOS and Linux must stop the reboot and tell the user, as `EjectTimeoutError` does today.
- Replace `umount -l` on Linux with an unmount a normal user may do. (Not done: the flush took its place.)
- This is a behaviour change: add it to `docs/tech-debt.md` as a numbered bug with tests, as the project rules require.
- It must be merged before any non-root build can save to a Pro.

## 5.4 Non-root launch

- Linux: ship and document the udev rule (the `.deb` and `.rpm` can install it; an AppImage cannot). Change the "run me in sudo" text in `connect_prompts`.
- macOS: non-exclusive open, guidance for the Input Monitoring grant, a normal `.app` without the `sudo` run note. The 5.1 results set what the guidance must cover: the first Connect fails until the user switches the app on, and after every update the user must remove the stale entry with `-` and allow the app again (switching it off and on is not enough).

### 5.4 macOS, step 1 (F6, done 2026-12-05)

- Every HID open of the shared core goes through `hid_open.open_path`, which sets the non-exclusive mode before each open on macOS and reads it back; a missing symbol is logged and the open falls back to hidapi's default ([device-protocol.md](../device-protocol.md) §2.2). The Tk app gets it too, which is fine: the non-exclusive open also works as root (5.1).
- `connect_prompts.open_failed_hint` holds the Input Monitoring text for the new UI's Connect error. The Tk dialog keeps its text: the Tk UI gets no changes (owner decision D16, 2026-12-05).
- The core process shows the hint: when the scan finds a duckyPad it cannot open on macOS, the core's Connect asks `askokcancel` with `connect_prompts.open_failed_text` (the hint, then "Click OK to select a folder manually.") instead of Tk's Yes/No sudo text and its instructions page (`operations.Operations._connect_ports` passes `ConnectDeps.open_failed_hint`; phase 3 PR 5). Not tested on a Mac without the grant.
- Still open on macOS: the `.app` without the `sudo` run note.

### 5.4 Linux (F6, done 2026-12-08, not tested on a Linux desktop)

The device check stays owed with 5.2 (deferred, D15): install the `.deb` or `.rpm` on the Linux desktop, plug in each pad, and Connect as a normal user, once with the pad plugged in before the install and once after.

Also check on that run (review of PR #162, not confirmed): whether udev logs "Invalid tag name" for the rule's `TAG+="DuckyPad Pro"` and `TAG+="DuckyPad"` (a tag name may hold no space), and whether Fedora, which has no `plugdev` group, drops the two `hidraw` lines. The rule is upstream's, copied line for line, so a fix there changes the copy on purpose.

- **The rule in the packages.** `app/src-tauri/release.conf.json` (`bundle.linux.deb` and `bundle.linux.rpm`, `files`) installs `tools/hw/41-duckypad.rules` itself, so there is one rule file and no copy to drift, as `/usr/lib/udev/rules.d/41-duckypad.rules`. `/usr/lib/udev/rules.d` is the directory for rules a package ships, on Debian, Ubuntu and Fedora alike (on the merged `/usr` of Debian 12 and Ubuntu 22.04, `/lib/udev/rules.d` is the same folder). `/etc/udev/rules.d` belongs to the administrator: a packaged file there would overwrite a copy the user made by hand (5.2) and delete it on removal, and a same-named file there still overrides the package's. The number 41 sorts before `73-seat-late.rules`, which turns `TAG+="uaccess"` into the user's access.
- **The reload hook.** Both packages run `app/src-tauri/linux/udev-reload.sh` after install and after removal (`postinst` and `postrm`, `%post` and `%postun`). When `udevadm control --ping` answers, it runs `udevadm control --reload-rules` and `udevadm trigger --subsystem-match=usb --subsystem-match=hidraw` (the two subsystems the rule matches), so a pad plugged in during the install gets the rule without a replug. It always exits 0: without udevadm or a running udev (a container, a chroot) it does nothing, and a failed reload or trigger prints a note to replug the pad. It ignores its arguments, so an upgrade, which runs the new package's hook and then the old one's, only reloads twice. `tests/release/test_linux_packages.py` runs it with a fake `udevadm` (on Linux and macOS) and checks the config against the rule, the hook and the path the hint names.
- **The check of the built packages.** `app-package.yml` checks that the `.deb` (`dpkg-deb -c`) and the `.rpm` (`rpm -qp` with `FILEMODES` and `FILENAMES`) list the rule as a `0644` file, that the unpacked rule equals `tools/hw/41-duckypad.rules` byte for byte, and that the `.deb`'s executable `postinst` and `postrm` and the `.rpm`'s `%{POSTIN}` and `%{POSTUN}` are the hook.
- **The Connect hint.** `connect_prompts.open_failed_hint` returns `UDEV_RULE_HINT` on Linux: the rule, where the package installs it (`UDEV_RULE_PATH`), to replug the pad and Connect again, and the manual steps for a run from source. The core's Connect asks it with `open_failed_text` (OK/Cancel, OK opens the folder picker) in place of Tk's "please run me in sudo!". The Tk dialog keeps its text (D16).
- The AppImage, which could not install the rule, is not built (Q4, [06-release-and-tk-retirement.md](06-release-and-tk-retirement.md) §6.1).

## 5.5 Platform checks of the new UI

Repeat the phase 1 checks S1 to S9 on the owner's Mac and Linux desktop with the real app. For Linux, also record the GPU, the session type (Wayland or X11) and the WebKitGTK version, because rendering faults there depend on them.

If the Linux window is blank or unstable and the documented workarounds do not help: build the Linux package with the Electron shell, or all packages, and decide with the owner.

## Done when

- The app connects to both pads as a normal user on Linux and macOS, or a documented decision says what is not supported.
- The unmount fix is merged with tests.
- Q4 and Q6 ([README.md](README.md) §5) are answered.
