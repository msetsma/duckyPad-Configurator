#!/bin/sh
# duckyPad Configurator, Linux packages (F2 5.4): the .deb runs this as postinst and postrm, the .rpm as
# %post and %postun (app/src-tauri/release.conf.json), so the udev rule the package installs,
# /usr/lib/udev/rules.d/41-duckypad.rules, applies to a duckyPad that is plugged in now, without a replug.
# After a removal the reload stops the rule for the next plug-in, but access already granted to a plugged-in
# duckyPad stays until it is unplugged: the change events of the trigger do not revoke it.
# It ignores its arguments: reloading after an install, an upgrade or a removal is the same step.
#
# It never fails the package operation. Where udev does not answer (a container, a chroot, no udevadm) it
# does nothing; udev reads the rule when it next starts, and a replug of the duckyPad applies it. A failed
# reload or trigger prints a note and goes on. The trigger is limited to the usb and hidraw devices, the
# two subsystems the rule matches.

if command -v udevadm >/dev/null 2>&1 && udevadm control --ping >/dev/null 2>&1; then
    udevadm control --reload-rules ||
        echo 'duckypad-configurator: udev did not reload its rules; unplug and replug the duckyPad' >&2
    udevadm trigger --subsystem-match=usb --subsystem-match=hidraw ||
        echo 'duckypad-configurator: udev did not apply the rule to plugged-in devices; replug the duckyPad' >&2
fi
exit 0
