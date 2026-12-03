# Phase 5: no root, the unmount fix, and the macOS and Linux checks

**Goal:** the new app runs as a normal user on Linux and macOS, and the platform risks the Windows-only spike left open are settled.

Today Linux users are told to run with `sudo`, and the macOS build starts as `sudo ./app`. A packaged app with a web view must not run as root. This phase is the UI-related part of feature F6; code signing is out (owner decision D5).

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

| Check | Pass |
|---|---|
| udev rule installed; info query as a normal user, on Wayland and on X11 | 20 of 20 replies for each pad |
| Unmount of a spare USB stick as a normal user | Data is readable after replug |

The locked `hidapi` wheel's `hid` module uses the libusb backend, so the rule needs a `SUBSYSTEM=="usb"` line as well as the hidraw line. Upstream already publishes such a rule.

## 5.3 Unmount fix (data safety)

Done in code as B174 ([device-protocol.md](../device-protocol.md) §6), not tested on a device: the drive is flushed first, and Save warns and does not reboot when neither the flush nor the unmount is confirmed. A failed unmount of a flushed drive does not stop the reboot, so a normal Linux user is not warned at every Save. The text below is the plan from before the fix.

`hid_op.eject_drive` only logged a non-zero exit of the unmount command or a missing unmount tool, and `save_flow._reboot_device` then rebooted the Pro. Without root, `umount -l` is likely to fail, so this would become a common case.

- A failed or missing unmount on macOS and Linux must stop the reboot and tell the user, as `EjectTimeoutError` does today.
- Replace `umount -l` on Linux with an unmount a normal user may do.
- This is a behaviour change: add it to `docs/tech-debt.md` as a numbered bug with tests, as the project rules require.
- It must be merged before any non-root build can save to a Pro.

## 5.4 Non-root launch

- Linux: ship and document the udev rule (the `.deb` and `.rpm` can install it; an AppImage cannot). Change the "run me in sudo" text in `connect_prompts`.
- macOS: non-exclusive open, guidance for the Input Monitoring grant, a normal `.app` without the `sudo` run note.

## 5.5 Platform checks of the new UI

Repeat the phase 1 checks S1 to S9 on the owner's Mac and Linux desktop with the real app. For Linux, also record the GPU, the session type (Wayland or X11) and the WebKitGTK version, because rendering faults there depend on them.

If the Linux window is blank or unstable and the documented workarounds do not help: build the Linux package with the Electron shell, or all packages, and decide with the owner.

## Done when

- The app connects to both pads as a normal user on Linux and macOS, or a documented decision says what is not supported.
- The unmount fix is merged with tests.
- Q4 and Q6 ([README.md](README.md) §5) are answered.
