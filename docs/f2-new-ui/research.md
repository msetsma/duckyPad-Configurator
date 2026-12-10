# F2 research summary (2026-12-03)

A record of the research behind [README.md](README.md). Agents read the code and public sources; nothing was built or run except where stated. Facts about other projects were true on 2026-12-03 and will age. Check them again before relying on one.

## 1. Options compared

| Option | Result |
|---|---|
| pywebview + web UI | Best score for feature speed. Rejected: the window layer is Python (owner decision D2). One main maintainer; 6.2.1 has threading faults around dialogs and close; 7.0 unreleased. |
| PySide6 (Qt Widgets) | Best score for risk and migration cost. Rejected: a Python UI, and a conventional look. Needs macOS 14 and glibc 2.34 or later. |
| **Tauri v2 + Python sidecar** | **Chosen.** Installers for all three OSes, an updater that works from GitHub Releases, small downloads. Costs: a little Rust, a process boundary, three web engines. |
| Electron + Python sidecar | Fallback. One engine everywhere. Costs: a download of 121 to 159 MB for the runtime alone, a new major every 8 weeks with about 6 months of support each, and it will not run as root on Linux. |
| NiceGUI, Flet | Rejected: the key grid and the editor leave the pure-Python path; young APIs. |
| Local server + system browser | Rejected as a product: no owned window, weak close guard. Useful as a development and test mode. |
| PyTauri (Python embedded in Tauri) | Rejected: one maintainer, no release since 2025-09. |

## 2. Facts about the chosen stack

- Tauri 2.13.0 (2026-11-28), MIT or Apache-2.0, active. v3 is in alpha with breaking changes.
- Build needs per OS: Rust, plus MSVC build tools (Windows), Xcode command line tools (macOS), WebKitGTK 4.1 development packages (Linux).
- Sidecar handling: `tauri-plugin-shell` 2.5.0 and 2.6.0 added `processGroup` and `kill_on_drop`, off by default. PyInstaller one-file builds run two processes, so a plain kill can leave Python running.
- A PyInstaller one-folder build is not a single file, so it ships as a resource, not through `externalBin`.
- Open reports to watch: the Windows installer may leave an old sidecar on upgrade (tauri #15134, one report); macOS notarization with sidecars (not relevant while unsigned).
- Linux: Tauri's own docs list blank windows and flicker in WebKitGTK, mostly on NVIDIA; a separate report covers new AMD GPUs. HTML5 drag and drop is broken in WebKitGTK (WebKit bug 265857), so the UI uses pointer events. Dropped files arrive empty there, so imports use a native file dialog.
- Size estimates, not measured: 15 to 25 MB on Windows and macOS, 80 to 100 MB or more as an AppImage.
- UI libraries: React 19 with Vite, Tailwind and shadcn/ui, CodeMirror 6 (accepts pushed diagnostics; far smaller than Monaco). Svelte 5 was a close second.
- Upstream publishes an MIT duckyScript grammar (TextMate and Sublime forms, `duckyPad/duckyScript-Syntax-Highlighter`). Its rules can be ported for highlighting; check them against the pinned compiler with the test corpus.

## 3. Facts about this codebase

- With `tkinter` blocked, all 20 service-layer modules and 16 of 28 modules in `entrypoints/tk` still imported (before phase 2). Twelve modules need Tk, about 2,940 lines.
- Connect, Save and the firmware gate are synchronous functions over injected ports. They branch on dialog answers deep in the call chain, so they cannot become callbacks without a split. A blocking bridge keeps their order.
- A probe ran `connect_flow` unchanged on a non-UI thread with answers from another thread. A second run executed 1,319 tests of `tests/profile` and `tests/services` with every test body on a non-main thread: 1,303 passed, and the 16 failures assert "this ran on the main thread". Both used fakes and local folders, not a device.
- Ports that read values back from widgets, and the profile selection that exists only as the list selection, need commands with arguments and state in the core ([03-core-process.md](03-core-process.md)).
- `operation.run_exclusive` checks and sets the operation without a lock, which is safe on one thread only.
- `console_log` writes to `sys.stdout`, which a stdio transport also uses.
- The compile is pure Python: 32 profiles of 20 keys took about 7 s in the step 8 measurement.
- Today's UI: one fixed-size window, three app-built modal windows (device picker, export picker, header editor), native message boxes and file dialogs for the rest. No menu, settings screen, undo, search or tooltips. Key slots are mouse-only.
- Biggest parity risks: the order of Save's refusals and questions; the one-operation lock with its close rules; the flush of pending edits before Connect, Save and close; the on press / on release storage rules; the hiding of Pro-only slots for a 2020.

## 4. Root and devices

- Windows needs no admin rights today.
- Linux needs root for the USB device and for `umount -l`. A udev rule removes the first need; upstream documents one.
- macOS: both pads expose keyboard, mouse and the command channel in one HID interface with the keyboard first. `hidapi` opens it exclusively by default, and seizing a keyboard needs root. A non-exclusive open needs Input Monitoring instead.
- Unconfirmed upstream report: duckyPad-Pro issue #35 (2026-08-02, no replies) says command writes fail on macOS 26.0 with firmware 3.3.5, also as root. Its proposed fix is a firmware change (PR #36, open).
- `hid_op.eject_drive` raises `EjectTimeoutError` or `EjectUnconfirmedError` when the eject is not confirmed, and Save then sends no reboot (B19, B174; [05](05-non-root-and-platforms.md) §5.3).

## 5. Not covered by the research

Accessibility, input methods and non-US keyboard layouts in the editor, multi-monitor scaling, crash recovery of unsaved edits, and real sizes, start times and rendering of any shell. Phases 0, 1 and 5 cover them.
