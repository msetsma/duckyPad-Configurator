# Device protocol

The app reaches a duckyPad over USB HID (both models) and USB mass storage (Pro only). Opcodes and firmware quirks are in [[docs/device-protocol.md]].

## HID frames

Every exchange is one 64-byte report each way, report ID 5, opcode in byte 2.

[[src/dpconfig/adapters/hid_transport.py#make_frame]] builds every request. [[src/dpconfig/adapters/hid_transport.py#exchange]] writes one frame and reads one with a 5 second timeout ([[src/dpconfig/adapters/hid_transport.py#READ_TIMEOUT_MS]]), so a silent device raises instead of hanging. Paths go one byte per character and are capped at 55. A BUSY reply means a macro is running; the transport resends.

[[src/dpconfig/adapters/hid_common.py#get_duckypad_path]] finds pads by vendor and product ID. Opcode 0 returns the info block: model, serial and firmware version.

## File commands

A 2020 is written through HID file commands: open for writing, write chunk, close, delete file, create folder, delete folder.

[[src/dpconfig/adapters/hid_op.py#do_hid_fileop]] runs one planned op. Opening a file for writing truncates it, so the sync copies a changed file over the old one without deleting it first. The firmware answers OK to every delete, so a delete reply proves nothing.

## SD dump

A 2020 has no mass storage, so Connect copies its card over HID into the local `hid_dump/` mirror.

[[src/dpconfig/adapters/dp20_dumpsd.py#dump_sd]] walks the `profile_*` folders the firmware loaded and skips files whose MD5 already matches the mirror. The firmware walk never covers root files, so `profile_info.txt` and `user_header.txt` are fetched by name.

## Pro mass storage

A Pro reboots into USB mass storage on request, and the app then reads and writes the drive as plain files.

[[src/dpconfig/service_layer/drive_wait.py#msc_drive_path]] looks for a mounted drive whose label matches [[src/dpconfig/service_layer/drive_wait.py#msc_disk_label]], `DP24_` plus the low 16 bits of the serial. If none is mounted it sends the reset with the mass-storage flag and polls every 0.5 s, 20 s by default. A lookup can take seconds while Windows mounts the drive, so the countdown shows the time left when it is written and [[src/dpconfig/service_layer/offload.py#offload_drive_wait]] pumps it while a lookup runs on the worker, and a lookup that started before the timeout is followed by one more. `DUCKYPAD_MS_MOUNTPOINT` and `DUCKYPAD_MS_TIMEOUT` override the label and timeout. Eject and the normal reboot are in [[save-and-sync#Eject and reboot]].

## Profile switch

Opcode 23 makes the pad show a profile by name. Save in the core process and the `push` command use it to return the pad to a profile after the reboot (F13).

The firmware answers `NO_PROFILE` while still booting, so the call retries every 0.5 s for up to 20 s. [[tools/hw/dp_ctl.py]] exposes this and the other safe commands for manual testing on a real pad; see [[docs/hid-dev-loop.md]].
