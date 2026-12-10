# Phase 1: spike on Windows

**Goal:** prove on Windows that the chosen shape works, and confirm Tauri or switch to Electron. The code is throwaway and lives on its own branch; none of it merges.

Owner decision D6: the spike runs on Windows only. Its macOS and Linux parts are in [phase 5](05-non-root-and-platforms.md).

## What to build

A minimal Tauri v2 app with a React page and the Python core as a frozen sidecar (PyInstaller, one-folder build shipped as a resource), talking JSON over stdio.

## Checks (each ends in pass or fail)

| # | Check | Pass |
|---|---|---|
| S1 | **Build.** A GitHub Actions job builds a Windows installer with the sidecar inside. | The installer installs and the app starts on a Windows PC without Python, Node or Rust. Record the installer size and the time from start to a usable window. |
| S2 | **Key grid.** 68 slots, drag by pointer events. | 50 of 50 swaps work, including onboard key to encoder and to expansion channel. |
| S3 | **Editor.** CodeMirror 6, plain text, no language support (D9). | Copy, paste and undo work. One compiler error from the real compiler marks the right line. |
| S4 | **Theme.** | A change of the Windows theme reaches the page and the title bar without a restart. |
| S5 | **Folder dialog.** Opened from a core request. | A path comes back 50 of 50 times with no hang. |
| S6 | **Close guard.** During a fake 10 s job, and with unsaved edits. | The close button and Alt+F4 are refused during the job, and ask when edits are unsaved. |
| S7 | **Save bridge.** The real `save_flow` saves into a local folder through the bridge. | The order of questions equals the order of the record fakes in `tests/profile`. 100 edit commands sent during the Save are all refused. The page stays responsive during the compile. |
| S8 | **Window dies during Save.** Kill or reload the window at each question, and once during the file writes. | A pending question is answered No or cancel. Afterwards the target folder is unchanged or complete, never partial. No core process is left running. |
| S9 | **Devices, read-only.** Enumeration and the info query, for the Pro and the 2020, from the installed app. | A valid firmware reply 20 of 20 times for each pad. No reset, file, dump or mass-storage command is sent. |
| S10 | **Logging.** | Core log output does not corrupt the message stream (`console_log` writes to `sys.stdout` today). |

## Decision at the end

- All pass: Tauri is confirmed. Write the measured numbers and the lessons here, then start phase 3.
- S1, S5, S6 or S8 fail because of the shell and have no clean fix: repeat those checks with Electron and the same page. Record the result and update [README.md](README.md) D2.
- S7 or S8 fail because of the core: the bridge design in phase 3 changes before any UI work starts.

## Limits

- Never press Connect or Save against a real device in this phase. S7 and S8 use local folders only.
- No hardware command besides enumeration and the info query (S9).
- Nothing from the spike branch is copied into `src/` without a review.

## Results

The spike is on branch `spike/f2-windows` (draft PR, never merged). The code is in `spike/` on that branch ([spike/README.md](https://github.com/msetsma/duckyPad-Configurator/blob/spike/f2-windows/spike/README.md)); the Windows build is `.github/workflows/spike-windows.yml` there. Only this section may be split out and merged.

### What was built

- **Core** (`spike/core/spike_core.py`). The Python core as a process. One JSON object per line on stdin and stdout. The main thread reads stdin; one flow thread runs every command that touches the `Session`, in order. Open folder runs the real `connect_flow.select_root_folder`; Save runs the real `save_flow.save_click` with `device_wiring.save_deps`, its backups moved to a spike folder. Dialogs are questions to the page, and the flow thread blocks until the answer. An edit or a second operation during an operation is refused, not queued. A page load (`ui_gone`) or end of file on stdin answers every pending question No, cancel or no path. On end of file the running command finishes (a Save in its writes completes) and the process exits. At start the core duplicates fd 1 for the protocol and points fd 1 at stderr, so `print`, `console_log` and C code write to stderr (S10).
- **Shell** (`spike/app/src-tauri/src/lib.rs`, about 180 lines of Rust). Starts the core with `CREATE_NO_WINDOW`, forwards stdout lines as events, counts lines that are not JSON, writes stderr to `core.log`. Every page load start sends `ui_gone`. The close button and Alt+F4 are held back and sent to the core as `close_request`; the core answers `ok` (the shell exits), `refused` (an operation runs) or `ask` (unsaved edits, the page asks). The shell never kills the core.
- **Page** (`spike/app/src/`). React 19, Vite 8, CodeMirror 6 (line numbers, history, default keymap, one line decoration for the error), the 68 slots with pointer-event drag. `transport.ts` is the only module that imports Tauri (rule 5). Tailwind and shadcn/ui were not tried; plain CSS was enough for the spike.
- **Core tests** (`spike/core/test_spike_core.py`, 9 tests, about 40 s, pass on macOS). They drive the core as a subprocess: the Save question order equals the record fake's (`tests/profile/save_fakes.make_save_run`, same tree, same answers), 100 edits during a slow Save are all refused, end of file or `ui_gone` at the delete question answers No and leaves the folder unchanged, end of file during the writes still completes the Save (the folder equals the new backup), also when stdout breaks at the same time (a crashed shell), close verdicts `ok` / `ask` / `refused`, the compiler error line, and 300 log lines of every kind next to 300 protocol lines with no stray line on stdout.

### Lessons so far

- `workflow_dispatch` only works when the workflow file is on the default branch. The spike never merges, so the workflow also runs on a push to `spike/f2-windows`.
- A PyInstaller one-folder build is one process on Windows. A one-file build is two (bootloader and child), which would make "no core left running" harder to check and the shutdown harder to get right. Keep one-folder.
- Platform config files work for the sidecar: `tauri.windows.conf.json` adds the frozen core to `bundle.resources`, so a macOS or Linux dev build needs no frozen core.
- Not killing the core on shell exit is what rule 4 needs, and end of file on stdin is enough to end it. A Windows job object with kill-on-close would break rule 4, so phase 3 should not add one for the core.
- The core must claim stdout before anything else writes to it. Swapping `sys.stdout` alone is not enough: C code and `os.write(1, ...)` bypass it. Duplicating fd 1 covers both.
- Tauri's `Builder::on_page_load` with `PageLoadEvent::Started` is a reliable "the page is gone" signal for reloads. A dead shell process is covered by end of file.
- The operation gate refuses an edit or a second operation sent before the running operation's reply. A client that pipelines commands (Open folder, then an edit at once) gets refusals; the page must wait for each operation's reply, as the spike's page does. Phase 3's contract should say so.
- The page is about 520 kB of JavaScript (166 kB gzipped); CodeMirror and React are most of it.

### S1 numbers (CI)

From run [47396874257](https://github.com/msetsma/duckyPad-Configurator/actions/runs/47396874257) (`windows-latest`, 2026-12-04, Tauri 2.13.0, PyInstaller 6.22.3). The runner has Python, Node and Rust installed, so it does not prove the "without Python, Node or Rust" part; the manual sheet does.

| Item | Value |
|---|---|
| Whole job (freeze the core, build Rust and the page, NSIS, install, launch) | 4 min 8 s, no caches |
| Frozen core folder (one-folder, unpacked) | 25.1 MB |
| Installer `duckyPad F2 spike_0.0.1_x64-setup.exe` (NSIS, current user) | 12.8 MB |
| Frozen core over stdio, before packaging | Answers hello; the compiler error is on line 2; `raw fd1` lines reach stderr, stdout has only JSON |
| Silent install (`/S`), then launch the installed app | Installs to `%LOCALAPPDATA%\duckyPad F2 spike`; `spike_core.exe` is running 3.1 s after the launch (no display check on a runner) |
| Kill the shell process (`Stop-Process -Force`) | `spike_core.exe` exits by itself within 20 s (end of file on stdin) |

The time to a usable window on a real PC is in the manual sheet (header "usable after N ms").

### Manual check sheet (Windows PC, from the installed app)

Before you start:

1. Use a Windows PC with no Python, Node or Rust installed (check with `where python node cargo` in a terminal: nothing found).
2. Download the `spike-windows-installer` artifact of the latest green `spike-windows` run, unzip it, run the installer. SmartScreen: "More info", then "Run anyway". Record the installer size and whether SmartScreen or Smart App Control blocked it.
3. Keep Task Manager open on the Details tab, sorted by name, to watch `duckypad-f2-spike.exe` and `spike_core.exe`.
4. Paths: core log `%LOCALAPPDATA%\io.github.msetsma.duckypad-f2-spike\logs\core.log`; the spike's backups `%APPDATA%\msetsma\duckypad_f2_spike\profile_backups`.
5. Never press Save or Open folder on a duckyPad drive. S7 and S8 use the demo folder only.

Set up a test folder once: press **Make demo folder**, pick a folder such as `Documents\spike`. The core writes `spike_demo_<time>` there: three profiles (Spike1 to Spike3), keys on slots 0, 1, 2, 7, 19, the encoder slots 20 and 21, and expansion slots 36 and 37. Then **Open folder**, pick the new `spike_demo_<time>` folder, answer Yes (made from a Pro) and Yes (used on a Pro). Make a fresh demo folder whenever a check needs the original three profiles.

| # | Steps | Record | Pass |
|---|---|---|---|
| S1 | Start the app from the Start menu, cold (after a reboot) and warm (second start). Read "usable after N ms" in the header (shell start to the first core state on screen). | Installer size, install time, both start times, whether a console window flashed. | Installs and starts with no Python, Node or Rust; no console window. |
| S2 | With the demo folder open, drag keys 50 times. Include onboard to encoder (0 to RE1 CW), onboard to expansion (1 to #36), encoder to expansion, a key to an empty slot, and a drop on a grey spare pad (must do nothing). Click a key without moving: it is selected, not swapped. | The counter "swaps ok N, wrong M, refused R" and its pairs, e.g. `{"encoder↔onboard":5}`. | ok 50, wrong 0, with onboard↔encoder and expansion↔onboard in the pairs; no swap on a spare pad. |
| S3 | Select key #0. Type, select text, Ctrl+C, Ctrl+V, Ctrl+X, Ctrl+Z, Ctrl+Y, and the right-click menu. Type `NOT_A_COMMAND` on line 3. | Which of copy, paste, cut, undo, redo and the context menu work; the line marked; the message under the editor. | All work; line 3 turns red; the message is the compiler's. |
| S4 | With the app open, switch Settings, Personalization, Colors, "Choose your mode" from Light to Dark and back. | The header "theme: page X, window Y" after each switch; whether the title bar changed colour. | Page, header text and title bar follow both ways without a restart. |
| S5 | Press **Folder dialog ×50**; in each dialog pick a folder (Enter accepts the shown one). Then run it again and press Cancel in one dialog. | "Last result": `asked`, `paths`, and the slowest value in `seconds`; any hang or a dialog that did not open. | asked 50, paths 50, no hang; Cancel gives one fewer path and the loop goes on. |
| S6 | (a) Press **Fake 10 s job**, then the close button, then Alt+F4. (b) After it ends, drag one key (the header says "unsaved edits"), then the close button: Cancel, then again: Close. (c) With no unsaved edits, the close button. After each close, look at Task Manager. | What each close did; the red "Close refused" notice; the "Unsaved edits" dialog; whether `spike_core.exe` was gone after the app closed. | (a) both refused while the job runs; (b) asks, Cancel keeps the window, Close closes; (c) closes at once; no `spike_core.exe` left. |
| S7 | (a) Open a fresh demo folder, press **Remove profile** (removes the selected Spike1), edit key #0's script, press **Save**, answer Yes to "Delete profiles?". (b) Open a fresh demo folder, drag one key, press **Save + 100 edits**. Watch "frame gap" in the header during both. | (a) The `questions` list in "Last result" (op_done) and the status "Done!"; the folder in Explorer. (b) "edits during Save: sent, refused, accepted"; the worst frame gap. | (a) questions are `[["askyesno_warning","Delete profiles?"]]`, the order the record-fake test expects; `profile_Spike1` is gone and key 0's script changed. (b) sent 100, refused 100, accepted 0; worst frame gap under 100 ms; the grid stays clickable. |
| S8 | For each row below, start from a fresh demo folder, press **Remove profile**, then act. After each, check Task Manager and compare the folder (command below). | Whether `spike_core.exe` was gone (and after how long); folder unchanged or complete. | Pending questions answered No; folder unchanged or complete, never partial; no core left. |
|  | (a) **Save**; at "Delete profiles?" press **Reload page** (also try F5). | The page comes back idle; log shows "answered 1 pending question(s) No". | Folder unchanged (`profile_Spike1` still there). |
|  | (b) **Save**; at "Delete profiles?" press **Crash shell**. | Core gone within a few seconds. | Folder unchanged. |
|  | (c) **Save**; at "Delete profiles?" end `duckypad-f2-spike.exe` in Task Manager. | Core gone within a few seconds. | Folder unchanged. |
|  | (d) **Open folder**; at "Which duckyPad model was this backup made from?" press **Reload page**. | Open folder result. | The open ends; no crash. |
|  | (e) **Save slowly** (300 ms per key and per file), Yes to the question, and once "progress: Saving:" lines appear press **Crash shell**. | How long `spike_core.exe` kept running, then that it exited. | Folder complete: equal to the newest backup (command below). |
|  | (f) As (e), but **Reload page** during the writes. | The page shows "running: save", then idle. | Folder complete. |
| S9 | Plug in the duckyPad Pro alone, press **Device query ×20**. Then the duckyPad 2020 alone, then both. | Per device in "Last result": `ok`, `bad`, `replies` (fw, model, serial), `errors`. | ok 20, bad 0 for each pad; a valid firmware version. The spike sends only the enumeration and the info query (opcode 0). |
| S10 | Press **Log flood ×500**. Open `core.log`. | "log ticks" and "non-JSON stdout lines" in the counter row; whether `core.log` holds `console_log line 499`, `sys.stdout line 499`, `raw fd1 line 499`, `stderr line 499`. | ticks 500, non-JSON 0, all four kinds in `core.log`. |

Compare a demo folder with the newest backup (S8 e and f), in PowerShell:

```powershell
$t = 'C:\path\to\spike_demo_<time>'
$b = Get-ChildItem "$env:APPDATA\msetsma\duckypad_f2_spike\profile_backups" -Directory | Where-Object Name -notlike '*_device_before_save' | Sort-Object LastWriteTime | Select-Object -Last 1
function H($root) { Get-ChildItem $root -Recurse -File | ForEach-Object { "$($_.FullName.Substring($root.Length)) $((Get-FileHash $_.FullName).Hash)" } | Sort-Object }
Compare-Object (H $t) (H $b.FullName)   # no output means equal
```

### Results on Windows

| # | Result | Numbers and notes |
|---|---|---|
| S1 | partial (todo T1, T2) | Owner's Windows 11 Pro 26200 PC, which has Python, Node and Rust, so "without" is not proven. Artifact of run 47399183512: installer 12.8 MB, silent install 1.3 s, `spike_core.exe` running 0.6 s after launch as a child of the shell, no visible console window (a windowless `conhost` is attached). Warm start "usable after" 467 to 545 ms. Shell killed with `Stop-Process -Force`: core gone 0.2 s later. Core tests from source: 9 of 9 pass in 12 s. Owed: a cold start after a reboot, and a PC without Python, Node and Rust. |
| S2 | pass | 50 drags: ok 50, wrong 0, refused 0; pairs encoder↔onboard 19, expansion↔onboard 13, encoder↔expansion 6, onboard↔onboard 6 (includes a key to an empty slot), expansion↔expansion 6. A drop on spare pad #26 did nothing; a click without moving selected the key. |
| S3 | pass | Real key presses (SendInput): type, Shift+Home, Ctrl+C, Ctrl+V, Ctrl+Z, Ctrl+Y, Ctrl+A, Ctrl+X, Ctrl+V all gave the expected text. Shift+F10 opened the WebView2 context menu (Undo, Cut, Copy, Paste, Paste as plain text, Select all). `NOT_A_COMMAND` on line 3: line 3 marked, message `Unknown symbol "NOT_A_COMMAND" (line 3)`. |
| S4 | pass | Normal launch (no debug flag). Windows app and system mode switched through the registry and the `ImmersiveColorSet` broadcast: header "page light, window light", then "page dark, window dark"; the title bar followed both ways once "Show accent colour on title bars" was off (with it on, the title bar keeps the accent colour in both modes, as Windows intends). |
| S5 | pass | asked 50, paths 50, slowest 0.40 s, every dialog open within 0.26 s. With Cancel in dialog 18: asked 50, paths 49, the loop went on. |
| S6 | pass | (a) During the fake job: close button refused with the "Close refused" notice, Alt+F4 refused, window kept. (b) Unsaved edits: "Unsaved edits" asked; Cancel kept the window; Close closed it, shell and core gone within 0.05 s. (c) No edits: closed at once, core gone. |
| S7 | pass | (a) Questions `[["askyesno_warning","Delete profiles?"]]`, status "Done!", `profile_Spike1` gone, key 0's edit saved. (b) Edits during Save: sent 100, refused 100, accepted 0; worst frame gap 7 ms; grid stayed enabled. |
| S8 | pass (after B177) | (a) reload, (b) crash shell, (c) kill shell at "Delete profiles?": folder unchanged, no core left (gone at once). (d) reload at the model question: the open ended, page idle, core alive. (f) reload during the writes: the reloaded page shows the Save running, the folder is complete 1 s later. (e) crash shell during the writes: first run folder **partial**, the core exited 0.25 s after the shell (cause below). With B177 merged (CI run 47452447392): folder complete 5 of 5 times, the core finished the Save and exited 0.55 to 0.6 s after the shell; a, b, c, d and f gave the same results as before. |
| S9 | not run (todo T3) | No duckyPad was plugged into this PC; the scan found none. |
| S10 | pass | From the page: log ticks 500, non-JSON stdout lines 0; `core.log` holds all four kinds of line 499. Also driven over stdio against the installed `spike_core.exe`: the same. |

### How the Windows run was driven

S2, S3, S5 to S8 and S10 ran from a script, not by hand: the installed app was started with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333`, Playwright drove the page over CDP (`connect_over_cdp`; mouse events reach the page as real pointer events), and pywinauto answered the native folder dialogs (Win32 backend; UI Automation did not list them), pressed the close button (`WM_SYSCOMMAND SC_CLOSE`) and Alt+F4, and sent the S3 key presses. S4 ran on a normal launch with screenshots. The debug flag changes the page: with it, the page reported `light` while Windows was dark, so the flag replaces the shell's own WebView2 arguments; never judge S4 under it. A driver that checks the folder after a page reload must first wait for the reloaded page to show the running operation: the new page starts idle until the core's next state message.

### S8 (e) cause

When the shell dies, the core's stdin, stdout and stderr all break. The core test `test_shell_crash_during_the_writes_completes_the_save` sends stderr to a file, so it never sees a dead stderr pipe. In the real shell: a progress message fails on the dead stdout, `send` logs "send failed" through `console`, and `console_log._PrintHandler.emit` writes to the dead stderr without `handleError`, so `OSError: [Errno 22] Invalid argument` leaves `send`, ends `save_flow` in the middle of `sync_exec.apply_ops_msc`, kills the flow thread, and the main thread's last `console.info` exits the process with code 1. Reproduced without the shell (frozen core and source core, all three pipes broken during a slow Save). With `emit` guarded (`try` / `except OSError: self.handleError(record)`) the same run completes and the folder equals the new backup. This was a bug in `src`, not in the shell, and a macOS or Linux pipe would fail the same way. Fixed as B177 on `master` (#130); the spike core test `test_shell_crash_during_the_writes_completes_the_save[dead_pipe]` breaks the stderr pipe at the crash, fails before the fix and passes after it. Phase 3's core tests need the same case.

### Other findings

- The page's editor reloads its text only when `docKey` (`selected/slot`, indexes) changes. After Open folder or Remove profile the same indexes point at another key, the editor keeps the old text, and the next keystroke writes that old text over the new key. Phase 4: key the editor on the key's identity and the model version, not on indexes.
- A reloaded page shows idle until the core sends its next state, for up to about 1 s during a Save. Phase 3: on load the page asks the core for its current state (operation included) before it enables any control.

### Outcome

Phase 1 is done (owner decision D13, 2026-12-04). S2 to S8 and S10 pass; S8 passes after B177 (#130, with B178 in #131), which fixed the one failure, in the core. **Tauri is confirmed**; Electron is not needed. The checks below were not run and stay as todo tests: three spike checks (T1 to T3) and three Windows checks that [edge-cases.md](edge-cases.md) gave to phase 1 (T4 to T6). None blocks phase 3.

### Todo tests (owed from phase 1)

The spike installer is gone: run T1, T2 and T4 to T6 on the Windows test build ([device-test-session.md](../device-test-session.md) Block W) and T3 with `tools/hw/info_probe.py` (Block E), and record the result in the table above. A failure reopens the matching check: S1 against the shell or the frozen core, S9 against the core's device path.

| # | Check | What to do | Who | Pass |
|---|---|---|---|---|
| T1 | S1 cold start | Reboot, then start the app from the Start menu. | Owner | Header "usable after N ms" recorded; no console window. |
| T2 | S1 on a clean PC | A PC without Python, Node and Rust. Windows Sandbox (Windows 11 Pro) is enough: copy the installer in, install, start. | Owner | Installs and starts; no console window; record whether SmartScreen or Smart App Control blocked it. |
| T3 | S9 devices | The Pro alone, then the 2020 alone, then both: **Device query ×20**. | Owner plugs the pads in; an agent can read the result | ok 20, bad 0 per pad; a valid firmware version. Pro done 2026-12-08 with `tools/hw/info_probe.py`: 20 of 20, fw 3.3.5, plugged into the PC; behind a monitor's USB hub (VIA Labs `2109:2813`, two levels) it enumerated and typed but answered 0 of 20. The 2020 and both are still owed. |
| T4 | Edge case WN-6 (HiDPI) | Windows display scale 100, 125, 150 and 200 %, and move the window between two monitors with different scales. | Owner (needs the monitors) | The page re-fits on each change; nothing is blurred or cut off. |
| T5 | Edge case WN-9 (text size) | Settings, Accessibility, Text size at 200 %. | Owner or agent | Record whether WebView2 follows the Windows text size; key names stay inside the keys. |
| T6 | Edge case WN-12 (high contrast) | Turn on a contrast theme (forced colours). | Owner or agent | Record what vanishes (key colours, swatches, the error line marker) for phase 4. |
