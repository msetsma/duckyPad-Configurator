The new duckyPad Configurator, release @TAG@. It replaces the Tk app (4.1.x), which gets no more releases. This is a test release: Save copies the duckyPad's files to a backup folder before every write, but keep your own copy of the SD card's profiles too.

### What changed from the original app

Apart from the new window, this fork focused on keeping your profiles safe. In short:

- **Save is safer.** It backs up the pad first, writes before it deletes, keeps anything it does not understand, and asks before it removes a profile. Six rare cases where the original could lose data or break a macro are fixed.
- **Same pad, same files.** It works with the official firmware, and the SD card layout and duckyScript are unchanged. Compiled macros are byte for byte the same, except where a compiler bug is fixed.
- **No root** on macOS and Linux, **firmware update from the app**, and backups that clean themselves up.
- **About 5,500 automated tests**, recorded against the original app before anything changed.

The full story, in plain language: [What this fork changed](https://github.com/msetsma/duckyPad-Configurator/blob/@TAG@/docs/fork-overview.md).

Download the file for your system below. To check a download, compare its SHA-256 with `SHA256SUMS.txt`.

The app installs later releases itself: when one is out, **More** shows **Update available**, and the app asks before it installs and restarts. `latest.json`, the `.sig` files and the macOS `.app.tar.gz` are for that updater; you do not need to download them. On Linux the update asks for your password, as a package install does.

### Windows

Run `duckypad-configurator_…_windows_x64-setup.exe`. It installs for your user only; no administrator rights are needed. It sets up Microsoft Edge WebView2 if Windows lacks it.

The installer is not code-signed, so SmartScreen warns on the first run: click **More info**, then **Run anyway**. Where Smart App Control is on, Windows blocks unsigned apps and has no way to allow one app.

### macOS (Apple Silicon)

Open `duckypad-configurator_…_macos_arm64.dmg` and drag the app to Applications. There is no build for Intel Macs.

The app is signed ad hoc, not by a registered Apple developer, so macOS blocks its first start. Open **System Settings**, **Privacy & Security**, and click **Open Anyway** next to the message about the app.

To Connect to a duckyPad, the app needs **Input Monitoring**: macOS asks on the first Connect, or switch the app on under **Privacy & Security**, **Input Monitoring**. After every update the old entry stays switched on but no longer applies: select it, remove it with **-**, and allow the app again.

### Linux (untested)

The Linux packages are built automatically but have not yet been tested on a Linux desktop. Please report what works and what does not.

- Debian and Ubuntu (22.04 and later): `sudo apt install ./duckypad-configurator_…_linux_amd64.deb`
- Fedora and other RPM systems: `sudo dnf install ./duckypad-configurator_…_linux_x86_64.rpm`

The app needs WebKitGTK 4.1, which the package manager installs. The package also installs the udev rule [41-duckypad.rules](https://github.com/msetsma/duckyPad-Configurator/blob/@TAG@/tools/hw/41-duckypad.rules) as `/usr/lib/udev/rules.d/41-duckypad.rules`, so the app talks to a duckyPad without `sudo`. If Connect cannot open a duckyPad that was plugged in during the install, unplug it and plug it back in. Removing the package removes the rule.

If you copied the rule to `/etc/udev/rules.d/` by hand before, delete that copy: it takes precedence over the package's rule, so later changes to the rule would not apply.

```sh
sudo rm /etc/udev/rules.d/41-duckypad.rules
```
