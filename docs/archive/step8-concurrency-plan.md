# Step 8 (concurrency): plan

Current-code references name the module and symbol.

Written 2026-12-02 at `cd97cde` (step L done through L6), rebased on `1ccd853` (B103, B108). Each slice is one PR. It covers B11 (re-entrancy and all I/O on the Tk thread) and B20 (network calls on the Tk thread). See [tech-debt.md](../tech-debt.md).

**Status:** slice 8.1 is merged (PR #70). Slice 8.2 is merged (PR #71). Slice 8.3 is merged (PR #72): the SD dump, the load, the link check, the plan, the device backup, the sync and the mirror refresh run on a worker thread. Slice 8.4 is done (PR #74): the scan, the RTC, the reset, the eject, the drive wait's calls and Connect's firmware update check run there too. Slice 8.5 is merged (PR #75): the startup stdlib fetch and the app update check run on daemon threads, and Save and Export wait for a running fetch. Slice 8.6 is done on branch `feat/step8-6-concurrency`: status texts for the compile, for the wait on the startup fetch and for each step of the Pro copy, and a watch cursor. Every slice is done. After them, branch `fix/b11-remaining-freezes` moved more short file work to the worker (§4, "As built (after 8.6)"). §6 lists what still runs on the Tk thread.

## 1. The problem

Long operations (Connect, Save, Import, Export) repaint the window with `root.update()`. That call also runs user clicks, keys and timers. Before 8.1 nothing stopped them, so a click could change the model, or start a second operation, in the middle of the first one. A click made during a freeze was queued and ran at the next `root.update()`. An impatient click was enough.

The points that pump Tk:

| Pump | Operation |
|---|---|
| `save_flow.save_everything` ("Compiling..." before the compile, since 8.6; "Saving..." right after it) | Save, Export |
| `save_flow.save_everything` (after each compiled key, since 8.2) | Save, Export |
| `save_flow.make_save_hooks` (one per written file) | Save, Export |
| `save_flow.back_up_device` | Save |
| `tk_gui.show_device_progress` -> `status_print.ui_print` | 2020 dump; the sync on every connection type (Pro and local folder since 8.6) |
| `save_flow._reboot_device` ("Ejecting...") | Pro Save |
| `drive_wait._wait_for_drive` (every 0.5 s; in `ui_dialogs` until 8.4) | Connect, Save |
| `key_grid_flow.reset_ui`, `show_page` | Connect, startup, page change |

Since 8.3 `JobRunner.run` pumps too, every 50 ms while a job runs (Connect, Save; since 8.5 also Export, while it waits for the startup fetch).

Until 8.5 startup waited for the stdlib fetch and the app update check, without a pump. Since 8.5 it does not wait. The scan and the firmware check did not pump until 8.4. They froze the window and queued the clicks. `apply_ops_msc`, `plan_sync` and `linked_profiles` (B108) did the same until 8.3.

### Corruption scenarios (before 8.1)

**Measured** means it was run with the real flows on temp folders, with fake dialogs and a fake device. **Inferred** means it was read from the code. No real duckyPad was used.

| # | Scenario | Result | Evidence |
|---|---|---|---|
| 1 | Connect during Save's tree write | Save wrote the old model to the **newly connected** target, with no question | Measured |
| 2 | Connect during `back_up_device` | Local to local: the old target was written while the session pointed at the new one | Measured |
| 2b | The same, from a Pro to a 2020 | The Pro's plan, deletes included, goes over HID to the 2020 | Inferred |
| 3 | Connect inside Connect's drive wait | A mixed device record (2020 model, Pro drive). After one Yes to the B69 question, the next Save removed two keys from the fake Pro | Measured |
| 4 | Key drag during the tree write | One script was written twice and another was lost from the target and the new backup, under "Done!" | Measured |
| 5 | Remove a profile during the tree write | The next profile was skipped. Save then asked to delete **that** profile; Yes deleted it | Measured |
| 6 | Second Save or Connect during a 2020 sync | Stale mirror, mixed card, wrong later diffs | Inferred |
| 7 | Edit and second Save during `back_up_device` | The outer Save applied its older plan. The target went back to the old text, under "Done!" | Measured |
| 8 | Second Save or Connect on a Pro (drive wait, copy, eject) | Double reset, wrong drive ejected, or a write to a drive that is about to vanish | Inferred |
| 9 | Window closed during the tree write | The operation goes on with no window | Measured with Tk only |
| 10 | Script edit during the tree write | The edit was missing from the saved files | Measured |
| 11 | Remove, Connect, Save or Import during Export or Save | Wrong profile zipped, or an uncompiled key in the tree (B77) | Inferred |

## 2. Decision

**Make the operations exclusive first, with no threads. Then move only the blocking device, file and network calls to a worker.**

- The proven data loss comes from re-entrancy. A gate and an input lock remove it without threads.
- The flows stay linear and stay on the Tk thread. Dialogs and every `Session` and `AppState` write stay there too.
- Later, a worker runs only calls that never touch the live profiles or settings. This rule needs no snapshot of the model.
- The compile and the tree write change the live model, so they stay on Tk and pump under the lock. A thread would not make the compile faster: it is pure Python and shares the GIL.

### Rejected options

| Option | Why not |
|---|---|
| Run the whole flow on a worker | It moves `Session` writes and hidden Tk calls off the Tk thread, and needs a signal handler to avoid a hang |
| Flow on Tk, worker owns the live model during compile and write | The same model is shared by two threads, for no speed gain |
| Continue the flow with `root.after` callbacks | It splits every flow. Tests need a handler to be finished when it returns; a probe of this shape failed the Save steps of the handler runner |
| `tk busy` alone | It lets keys through (measured on Windows and Linux), and does nothing on macOS (Tk documentation) |
| `state=disabled` on every widget | It changes looks, blocks the app's own `Text` inserts, and breaks the pinned enable and disable rules of `TkSession` |
| Close the window automatically after the Save | A failed Save would throw away the edits |

## 3. Mechanism (slice 8.1)

Three layers. Each one covers what the others cannot.

1. **The gate.** `AppState.operation` holds the running operation's name, or None. `operation.run_exclusive` sets it, runs the action under the lock, and clears it in `finally`. If one is already running, it writes one console line and does nothing. `tk_gui.run_exclusive` wraps Connect, Save, Import and `tk_gui.export_profiles`. The export picker is outside it, because the picker needs its own grab.
2. **The callback guard.** `ui_app.guard_callbacks` wraps every callback of the six frame records with `operation.unless_busy`. While an operation runs, they do nothing. `tk_gui.app_callbacks` applies it once, so the raw records stay as they were. `functools.wraps` keeps the callback names, which the UI snapshots record. The resource links and `show_app_update` are not guarded.
3. **The input lock.** `ui_input_lock.input_locked` puts a 1x1 frame into the root. The frame holds the local grab and the focus, and has no class, toplevel or `all` bindings. Clicks elsewhere and typed keys end there. The window still repaints, and message boxes still work.

Two callbacks are **never** guarded: the `<<Modified>>` handlers `key_config.name_modified` and `script_editor.modified` (`ui_app.UNGUARDED`). Connect and the key grid write into these boxes while an operation runs, and the handlers clear Tk's modified flag. A skipped call would leave the flag set, and the user's next edit would be lost.

The lock's order:

1. Close the gate.
2. Place the frame, then `update_idletasks()`. This is required: Tk delays the focus of a frame that is not mapped yet, and a queued key would still reach the text box (measured on Windows and Linux).
3. Take the grab and the focus.
4. `root.update()`, under the lock. This delivers the pending `<<Modified>>` of text already in a box, and drops clicks and keys queued behind the operation's click. The order matters: with this update before the grab, a queued click moved a list row or a tab while its guarded callback did nothing, and the next edit went to the wrong profile or script (measured; `busy_queued_click` in the handler runner).
5. Run the operation. Then `root.update()` while still locked. This drops input queued while a step blocked.
6. Destroy the frame, give the focus back, open the gate.

A window with its own grab releases ours. The device picker is the only such window inside an operation, so `tk_gui.ask_user_to_select_a_duckypad` calls `ui_input_lock.hold` after it.

If the grab fails, `hold` logs the `TclError` and the operation goes on. The gate still refuses every command.

**Close.** `ui_input_lock.guard_close` handles `WM_DELETE_WINDOW`, and `::tk::mac::Quit` on macOS. While an operation runs, the window beeps, writes one console line and stays open. Since 8.3 it asks instead while a worker job runs (§4). Otherwise it closes as before; since B40 it asks first when there are unsaved changes. `tk_gui.start_gui` installs it right after `WINDOW.fill`.

### Rules for new code

- A new long operation goes through `tk_gui.run_exclusive`.
- A new callback record goes into `ui_app.guard_callbacks`.
- Never guard a `<<Modified>>` handler.
- A window with its own grab inside an operation is followed by `ui_input_lock.hold`.
- Do not use `root.bind` for the lock: it would change every UI golden.

## 4. Slices

Rules for every slice: no `tests/fixtures/` change; no compiler output change; never press Connect or Save with a device plugged in, unless that is the task.

| ID | Scope | Goldens | State |
|---|---|---|---|
| 8.1 | Gate, callback guard, input lock, close guard, regression tests. No threads. | None | **Done**, PR #70 |
| 8.2 | The compile pumps after each key: `compile_all_scripts(..., after_key=None)` and a new `SaveDeps.pump`. No new status text. | None | **Done**, PR #71 |
| 8.3 | A worker, `service_layer/worker.py` (`JobRunner`), and `entrypoints/tk/offload.py` (in `service_layer/` since F2 preparation slice 1), for `dump_sd`, `load_tree`, `plan_sync`, `linked_profiles`, `back_up_tree`, `apply_sync` and `refresh_hid_mirror`. A close question while a job runs. `repeat_func` skips `check_syntax` while busy, but always re-arms. | None | **Done**, PR #72 |
| 8.4 | The worker also runs `scan`, `sync_rtc`, `sw_reset`, `eject`, the drive wait's `get_drive`, `sw_reset` and `sleep`, and `fw_status`, on every platform. An eject timeout on macOS and Linux. No hardware checks (decision 4). | None | **Done**, PR #74 |
| 8.5 | B20: load the cached stdlib first, then fetch and check for updates on daemon threads. Apply the results on Tk when idle, then check the shown script again. Save and Export wait for a running fetch (decision 5). `ds_stdlib._replace_cache` writes before it deletes. Also fixes B111. "Fetch Latest" stayed on the Tk thread until 2026-12-02 (B20). | None: the UI runners wait for both calls | **Done**, PR #75 |
| 8.6 | Visible feedback: "Compiling...", a text while Save or Export waits for the startup fetch, progress for the Pro and local-folder copy, a watch cursor. | None; exact-status tests changed | **Done** on branch `feat/step8-6-concurrency` |

**The worker (8.3).** One non-daemon thread per job. The Tk caller blocks, pumps under the lock, and drains a queue of progress texts. It raises the same exception object that the job raised, so the flows' `except` clauses stay as they are. It never returns while the job still runs. The dependencies are wrapped at click time, so the port builders stay raw and the wiring tests stay green. HID calls must never run at the same time, so there is only one job at a time.

As built (8.3):

- `AppState.jobs` is the one `JobRunner`. `run(job, pump, show)` uses a one-thread `ThreadPoolExecutor` per job. `run` waits for the job also when `pump` or `show` raises, and through a repeated Ctrl-C. A second `run` inside the first raises `JobRunningError`.
- `offload.offload_connect` and `offload.offload_save` replaced only the seven fields named in the 8.3 row (8.4 added four). `tk_gui.connect_button_click` and `tk_gui.save_click` call them on every click.
- The cyclic garbage collector is paused while a job runs. It runs on whichever thread allocates, so on the worker it could finalize the Tk variables of a closed dialog (the device picker's, for example) off the Tk thread.
- `apply_sync` gets the live `Session.device`. Only Connect changes it, and Connect cannot run during a Save.
- **Close question (decision 1).** While a job runs, closing the window asks, default No. Yes calls `app_bootstrap.end_process` (`os._exit`), because a normal exit would wait for the job's thread. The flow waits under the question, so nothing new starts even when the job ends meanwhile. Between jobs, and while the question is open, the close is refused with a beep.

As built (8.4):

- `offload_connect` also wraps `scan` and `sync_rtc`. `offload_save` also wraps `eject` and `sw_reset`.
- The drive wait and the firmware gate are built inside the flow, so their records are wrapped there. `tk_gui.put_duckypad_in_msc_mode_and_get_drive_path` uses `offload_drive_wait` (`get_drive`, `sw_reset`, `sleep`). `tk_gui.dpp_is_fw_compatible` uses `offload_fw_gate` (`fw_status`). The builders `msc_wait` and `fw_gate_ports` stay raw. The wait's status text, `pump` and clock, and the gate's dialogs and label, stay on the Tk thread.
- `offload` is Tk-free, so it cannot import a Tk module. `MscWait`, `MSC_POLL_S`, `msc_disk_label` and `msc_drive_path` moved from `ui_dialogs` to the new Tk-free `service_layer/drive_wait.py`. The wait now reads the clock before each lookup: the lookup pumps Tk, and time lost there (a dialog, a title-bar drag) must still lead to one more lookup.
- **Eject timeout (decision 3).** `hid_op._run_eject` starts the unmount command with `Popen` and waits `EJECT_TIMEOUT_S` (30 s). After that `eject_drive` raises `EjectTimeoutError` and leaves the command running. `subprocess.run` is not used: on a timeout it kills the command, which could cut a flush short, and then waits without a limit for a command that may be stuck in the kernel. The error text goes to a temporary file, so the running command has no pipe that could break.
- `EjectTimeoutError` is a `DuckypadError` but not a `DeviceError`, because the files are already copied. `save_flow.save_click` sets the status "Saved, but not ejected" and shows a warning titled "Do not unplug yet". There is no reboot and no "Done!". A non-zero exit is still only logged, and the reboot follows.
- Windows has no eject command. Its 1 s wait (B76) now runs on the worker. (Since the B76 fix it has a real eject, `win_volume`, with the same 30 s limit.)

As built (8.5):

- `service_layer/background.py` has `BackgroundCalls`, held by `AppState.background`. `start(name, call, apply)` runs `call` on a daemon thread. `apply` gets the result later, on the Tk thread, or None when the call raised (`threading.excepthook` prints the error). Closing the app ends the threads. These calls may run next to a `JobRunner` job, because they touch no HID device.
- `apply_finished` applies the results of ended calls and returns at once. `tk_gui.repeat_func` calls it on every tick while no operation runs. `finish(name, jobs, pump)` waits for one call through `JobRunner.run`, so the window repaints under the lock, then applies its result.
- `entrypoints/tk/startup_checks.py` (Tk-free; in `service_layer/` since F2 preparation slice 1) has the two calls. `load_stdlib` puts the cached stdlib into the settings, then starts the fetch. `start_app_update_check` starts the update check. `finish_stdlib_fetch` is the wait. Since 2026-12-02 `fetch_latest_stdlib` ("Fetch Latest", B20) is a third one, under the startup fetch's name, so the wait covers both; a lock in `ds_stdlib.fetch_update` keeps the two fetches apart.
- **The wait (decision 5).** `tk_gui.save_click` and `tk_gui.save_and_zip` call `finish_stdlib_fetch` first, inside `run_exclusive`. Connect and Import do not wait: they compile nothing. Nothing waits for the app update check.
- **Re-check.** When the fetch has ended, `startup_checks.load_stdlib`'s `use_fetched` reads the cache again, whatever the result: another instance of the app may have replaced it. If the lines differ, it stores them and clears `editor.last_listing`. The next idle tick then checks the shown script again. This replaces the planned `check_syntax(force=True)` and keeps the 0.75 s pause after an edit.
- The cyclic garbage collector is off from the first `start` until the last result is applied, for the same reason as in `JobRunner`.
- **New text.** The app label shows "This app (x): Checking..." (`update_label.app_checking_label`) until the check's result is applied. The goldens do not change, because the UI runners call `handler_support.finish_startup_checks` first.
- `ds_stdlib._write_whole` writes a temporary file in the cache folder and moves it to the new name. It does not use `tempfile.mkstemp`: that makes a private file (mode 0600), which a normal run could not read after a run under sudo, and on Windows with an older Python 3.13 it hangs in a folder that denies new files. Only then does `_replace_cache` delete the old copies. So a failed write, or an app that ends during the fetch, leaves a whole cached copy.
- **B111.** `ds_stdlib.ensure_dpds_stdlib` writes the built-in stdlib as `dpds_stdlib_0.txt`. Stamp 0 counts as no cached copy, so the first start downloads. Offline, every start tries again.

As built (8.6). Only status texts and the pointer change, never what is written:

- `save_flow.save_everything` shows `COMPILE_STATUS` ("Compiling...") before the compile, for Save and Export. A `CompileError` now ends with the status "Save FAILED!", as a failed write did before. Without that, "Compiling..." would stay.
- `startup_checks.finish_stdlib_fetch(state, status)` takes the status line instead of a pump. While the fetch still runs (`BackgroundCalls.is_running`) it shows `STDLIB_WAIT_STATUS` ("Fetching standard library..."). Then it puts the old text back, because Save can end right after it without a text of its own (a No to the B69 question).
- `sync_exec.apply_ops_msc(op_list, progress)` reports "Saving: <path>" before each op, deletes and new folders included, with the same text as the HID sync. `file_sync.apply_sync` passes `progress` to it. `offload_save` already queued the texts of `apply_sync`, so it did not change.
- `ui_input_lock.input_locked` sets the root's cursor to `BUSY_CURSOR` ("watch") for the block and puts the old one back, also after an error. It covers Connect, Save, Import and Export. Only the root's own option changes: widgets without a cursor of their own show the root's.

As built (after 8.6, B11). No dialog, text or order of steps changed:

- `worker.FileJob` runs a function without arguments and gives its result or its own exception. `SaveDeps.file_job` is one. `save_ports` passes the plain `run_here`, and `offload_save` replaces it. It is there for file checks that `save_flow` calls itself, so each one needs no port field of its own.
- Through `file_job`: the `is_dir` check in `save_flow._ready_target`, `stale_key_files.find_stale` and `release`, the clearing of Export's temp folder, the zip of each exported profile, and the file reads in `SkippedOnLoad.written_over`, `sync_started` and `synced`. The job gets paths and frozen records, and returns a value. `SkippedOnLoad` changes its own fields on the Tk thread, in the order of before.
- `offload_save` also wraps `free_backup_path` and `import_zip`. `tk_gui.import_profile_click` and `save_and_zip` now use it too. The imported profile is new: it joins the live list on the Tk thread, after the job.
- `profile_transfer.zip_profiles` reads the live profiles on the Tk thread and gives `zip_folder` two paths, one job per profile.
- `offload_connect` also wraps `sleep` (the 0.1 s after the RTC sync).
- A job that ends within `POLL_S` does not pump, so a quick check changes nothing visible.

**Rules for a job:** no widget, no dialog, no live profile or setting. Report progress only through the callback that `run` passes in.

**Rules for a background call:** the same, and no HID device. It reports no progress. Only its `apply` changes settings or widgets.

**Save's first steps keep their order.** Since 8.5 `tk_gui.save_click` first waits for a running startup fetch. Then, inside the same lock, `save_flow.save_click` first runs `has_linked_profiles` (B108, B110), then `has_too_many_profiles` (B103), then `has_long_names` (B105), then `confirm_dropped_keys` (B69). Nothing is written before them, the new backup included. All four show their dialogs on the Tk thread, in every slice. Only `SaveDeps.linked_profiles` and `SaveDeps.linked_files` (B110) do file I/O: they list `state.root_path`. The worker runs both calls, and Save waits for their answers before the next step. An `OSError` they raise must reach `has_linked_profiles` unchanged, because that function turns it into a refusal.

**The compile pump (8.2).** `compile_service.compile_all_scripts` calls `after_key` after each compiled key that passed the size check. The call is outside the `try` that makes a `CompileError`, so an error in the pump propagates unchanged. `save_flow.save_everything` passes `SaveDeps.pump` (`root.update`), so Save and Export both pump, under the lock of 8.1. In 8.2 the 500 ms timer could run the live syntax check between two keys. That was safe: the compiler keeps no module state, the check builds its own import dict, and it only reads the model. Since 8.3 the timer skips the check while an operation runs. One key still compiles in one go.

**Room in `tk_gui`.** It had 792 of 800 lines after 8.6, and has about 710 since. 8.6 added none. 8.5 moved `load_stdlib` to `startup_checks`. 8.4 moved `RESOURCE_LINKS` to `web_links`, and 8.3 moved `open_backups_with` to `backup_folder.open_backup_folder`.

## 5. Owner decisions

8.1 and 8.2 needed none. Decisions 1 (8.3), 2 to 4 (8.4), 5 (8.5) and 6 (8.6) are made and built. None is open.

| # | Slice | Question | Recommendation | State |
|---|---|---|---|---|
| 1 | 8.3 | Window closed while a worker job runs | Ask "Closing now can leave the duckyPad half written. Close anyway?", default No. Yes ends the process. Keep refusing between jobs. Never close automatically after a Save. | **Accepted** 2026-12-02. Text changed 2026-12-03 (owner decision): "Closing now can leave the duckyPad or a file half written. Changes that are not saved are lost. Close anyway?" |
| 2 | 8.4 | macOS `scan` and `sw_reset` | Keep them on the Tk thread until someone tests a reboot and a rescan on a Mac. The cost is a possible freeze of up to 5 s per silent path. | **Declined** 2026-12-02: macOS uses the worker too, like the other platforms. Not tested on a Mac (risk in §6). |
| 3 | 8.4 | Eject timeout on macOS and Linux (none today) | 30 s, then a warning not to unplug yet. Do not show "Done!" in that case. | **Accepted** 2026-12-02: 30 s, the warning, no reboot, no "Done!". The command is left running. |
| 4 | 8.4 | Hardware checks | One Connect and one Save by the owner, each on a Pro and a 2020, before the merge. | **Declined** 2026-12-02: 8.4 merges without hardware checks. No real device was used. |
| 5 | 8.5 | A Save before the startup fetch ends uses the cached stdlib | Accept. An offline start already does this. | **Declined** 2026-12-02: Save and Export wait for a running startup fetch while the window repaints, then compile. Before 8.5 a Save never ran before the fetch had ended, and this keeps that. After a failed fetch the cached copy is used, as before. |
| 6 | 8.6 | Visible feedback | Yes, as its own PR, because exact-status tests change. | **Accepted** 2026-12-02: "Compiling...", the Pro copy progress and the watch cursor, plus a text for the wait on the startup fetch, which was not in the 8.6 row. |

## 6. Known limits

- **Some freezes remain.** These still run on the Tk thread:
  - Save and Export: the compile of one key and the write of one file (the 50 ms pause after each profile folder is gone, B99). They stay: both use the live model (§2).
  - Save: `profile_delete_confirm.profile_changes` lists the new backup folder, which is in the app data and not on the target.
  - Export: the file browser that opens after a Yes to "See the Files?" (`open_directory_in_file_browser`). On macOS and Linux the app waits for the `open` or `xdg-open` command.
- **A slow HID open or close can still freeze the window**, even on the worker, because hidapi holds the GIL there (§7).
- **macOS scan and reset on the worker are not tested on a Mac.** hidapi's `hid_init` uses the run loop of the importing thread, and `hid_enumerate` runs the caller's, now the worker's. Tk pumping on the main thread keeps running the main run loop. If a rescan on a Mac misses a device after a reboot, look here first.
- **A slow fetch can make Save and Export wait longer than 5 s** (30 s for "Fetch Latest")**.** `STARTUP_FETCH_TIMEOUT_S` limits the connect and each read, not the whole download, and it does not cover the DNS lookup. So a fetch that trickles in slowly, or hangs in DNS, can take much longer. The window repaints meanwhile, and since 8.6 the status text says what Save waits for. The close question offers the way out.
- **Yes to the close question during Export can leave half a zip** in the chosen folder. Before, the window could not be closed while it zipped.
- **The close question appears during every job**, also during the import and export zips, Save's file checks, the scan, the firmware check, the drive wait and the wait for the startup fetch, when nothing is being written. Its text speaks of half written data all the same. It does not check for unsaved changes (B40), so it always says that they are lost: the check would store pending edits in the live model in the middle of an operation.
- **The cyclic collector stays off while a startup call hangs**, also when only the app update check does.
- **Startup results wait for an operation to end.** During Connect, Save, Import or Export the app label keeps "Checking...". Only Save and Export take the fetched stdlib, at their start.
- An app that ends during the cache write can leave a `dpds_stdlib_<time>.txt.<pid>.<thread id>.tmp` file in `dpds_libs/`. No code reads it. `ds_stdlib.fetch_update` (each start, and "Fetch Latest") deletes such a file once it is at least `STALE_TEMP_HOURS` = 24 h old, because another running instance may be writing a younger one. A failed delete is only logged.
- A built-in stdlib copy that a version before 8.5 wrote keeps its time stamp. The download comes once that copy is 12 h old, as before (B111).
- **After an eject timeout** the unmount command runs on, and the app does not watch it. Nothing stops a later Save or Connect from rebooting the duckyPad while it still flushes; the warning asks the user not to press them yet.
  - On Windows (B76) no guard is needed. Connect does not reboot a duckyPad whose drive is still listed, and a later Save reboots it only after its own flush of the same volume ended. The left-behind thread starts no lock or dismount any more. When its hung call returns, it may allocate a few objects off the Tk thread while the cyclic collector is on.
  - On macOS and Linux a guard was left out. It would need the running command's state in the adapter, the session and both flows' ports, and a command that hangs forever would need a way around it, or the user is locked out.
- **The watch cursor does not cover every widget.** Text boxes, entries and links set their own cursor and keep it. Dialogs show their own.
- **The device backup shows no progress per file.** The status text stays at "Backing up current profiles..." until the sync starts.
- **Input made during a freeze is dropped**, typed text included, and so is input queued behind the operation's click. The user must repeat it. Text already in a box is kept.
- `root.update()` stays. It is contained, not removed.
- The 500 ms `repeat_func` timer still runs during an operation. It changes only `state.editor` and widgets.
- The header editor is not an exclusive operation. It is modal, and its button is guarded, so it cannot open during one.
- A hung job can be ended with the close question. A hung call on the Tk thread still needs the task manager.
- Ctrl-C in the console waits for the running job, however often it is pressed.
- 8.3 and 8.4 were not run on real devices. The owner chose to merge 8.4 without hardware checks (decision 4).
- macOS: the local grab is supported by the Tk source only. Real clicks, Cmd-Q and the red close button need a manual check. CI runs the lock tests there. If the queued-key test is flaky on that runner because the app is not active, find the cause. Do not skip it silently.

## 7. Measured and inferred

**Measured** (off-screen windows, fakes only):

- The scenarios marked so in §1, before 8.1.
- A probe attacked the real GUI from inside Save's tree write: Connect, Save, Import, Remove, move down, drag, a key press and window close. Before 8.1 the model changed and the probe crashed on a missing key. With 8.1 every attack was refused, Save ended in "Done!", the window and the focus were intact, and two later edits reached the model. Windows only.
- Grab plus focus on a child frame blocks clicks, typing, shortcuts and Tab on Windows (Tk 8.6 and 9.0) and Linux (Xvfb, Tk 8.6). Nested windows still work. On Windows the native dialogs left the grab intact. On Linux the message box and the file dialog gave it back.
- A custom window with its own grab does not give the grab back, so `hold` is needed.
- `compile_all_scripts` for 32 profiles of 20 keys, with press and release scripts: about 7 s. Four compiles on four threads, each with its own model, gave the same bytecode as one after the other.
- `StringVar.set` from a worker raises `RuntimeError` when only `root.update()` runs, without `mainloop`. So a worker must queue its status texts.

- 1920 small file copies on the worker, each with a status text in a real status label (8.6, Windows, local SSD): 0.5 s in all.

**Read in sources or documentation, not run:**

- hidapi 0.15.0: scan, open and close must not run at the same time. `open_path` and `close` hold the GIL, so a slow one still freezes Tk, even on a worker.
- hidapi 0.15.0 on macOS: `hid_init` uses the run loop of the importing thread, and `hid_enumerate` runs the caller's. This was the reason for the recommendation in decision 2, which the owner declined.
- Tk on macOS: the grab drops mouse events, and keys go to the focus widget.

**Tested with fakes or stand-in processes (8.4):** which thread each wrapped call runs on, the eject timeout with a real Python child process that goes on after it, and Save's warning through the worker.

**Not run:** the watch cursor by eye on any platform (the tests read the root's option), macOS by hand (the scan and the reset on the worker included), a real `diskutil` or `umount` that hangs, frozen builds, real devices, Wayland, and native dialogs in the real app under the lock.
