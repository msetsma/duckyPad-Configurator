# Technical debt: open bugs

This file lists only live work: open bugs, a checklist of device tests owed, and open structural remainders. Features and their order are in [roadmap.md](roadmap.md). Every fixed, closed or accepted bug (B1..B178 not listed below), the finished refactor order (steps 1 to 8 and L) and the old test-gap map are in [archive/tech-debt-fixed.md](archive/tech-debt-fixed.md). Read the archive only when a task touches one of those IDs; `git log -S "B<N>"` also finds a bug's fix.

## Rules

- IDs (B1...) are stable labels. **Next free ID: B184.** Numbers reserved and never used: 116, 117, 122 to 129, 131 to 135, 138 to 141, 145 to 147, 150, 153, 155 to 157, 159 and 160.
- Current-code references name the module and symbol; line numbers appear only in history notes and are at `e8d5d58` unless the row names another commit or step. "Confirmed" means reproduced by running the code or unambiguous from it; "Plausible" means traced in code but not run. Firmware-dependent effects are UNCERTAIN.
- Tag rule. A bug that is still open (fully or in part, or unconfirmed) is tagged with a bare `# B<N>` comment at its location (`grep -rn "# B<N>" src`) when it has one location in app code. A fixed bug's tag is removed with the fix. Exception: the `dsvm_*` compiler files (package `duckstack-compiler`, in the fork `msetsma/DuckStack`) keep their `# B<N> fix` comments. Two open bugs have no `# B<N>` tag in `src/`: B71, whose pin is the `_b71` test in `tests/`, and B154, which has more than one location.
- Fixing a bug: make it a deliberate, documented change with a test (see [tests/README.md](../tests/README.md)), then move its row from this file to the archive with its status.

## 1. Open bugs

| ID | Severity | Finding | Where | Status |
|---|---|---|---|---|
| B11 | Low | **Short work still runs on the Tk thread.** Connect, Save, Import and Export run one at a time with the input locked (step 8.1), and the blocking device, file, sync and firmware-check calls run on the worker (steps 8.3, 8.4). Still on the Tk thread, so the window freezes briefly and input made meanwhile is dropped: the compile of one key and the write of one file (they use the live model; kept there by decision), the listing of the new backup folder before the delete question, the wait for the file browser's command after an export (macOS, Linux), and a slow HID open or close (hidapi holds the GIL). | `save_flow`, `compile_service.compile_key`, `export_flow`, `hid_transport` | Open in part; full history in the archive |
| B71 | Low | **Load paths use native separators since the step L1c split of `duck_objs` (gate-forced, accepted by the owner 2026-12-02, still open).** The clean-python gate rejects `os.path.join`, `os.listdir` and `os.path.basename` in new code, so `profile_reader` builds the profile folder paths and the `profile_info.txt` path with `pathlib`. On Windows a root given with `/` (an `askdirectory` result, an MSC drive `E:/`) used to give a mixed path (`C:/Users/x/sd\profile_A`, `E:/profile_info.txt`); now it gives native separators (`C:\Users\x\sd\profile_A`, `E:\profile_info.txt`). Visible only in the B65 "is a folder" dialog text and in the loader's log lines. `profile.path` changes the same way, but its readers use only the folder name (`load_report.scan_load`) or replace it before use (`profile_store` sets it on save, before an export zips it). macOS and Linux are unchanged. The unreadable-key warning prefix also changed from `load_from_path:` to `load_profile:`, and the loader logs under `profile_reader` instead of `duck_objs`. Test: `tests/profile/test_profile_load_edges.py::test_profile_info_folder_dialog_uses_native_separators_b71`. | `profile_reader.build_profile`, `profile_reader.load_profile` (were `duck_objs.build_profile`, `dp_profile.load_from_path`) | Accepted 2026-12-02, open: keep listed until fixed (a later fix may restore the old text or keep native separators by decision); changed in step L1c, pinned by a test |
| B182 | Low | **On macOS the new app finds no bundled core when its own path holds a symlink.** Found 2026-12-08 by the packaged-app smoke test: run in place from a `.dmg` mounted under `mktemp -d` (`/var`, a symlink to `/private/var`), the shell's resource lookup fails with "unknown path" and the core never starts. Copied to `/Applications`, the way users install it, the app works. | `app/src-tauri/src/lib.rs` `core_command` (`BaseDirectory::Resource`, which goes through Tauri's `current_exe` check) | Open, confirmed on a GitHub macOS runner; the smoke test copies the app to `/Applications` first. A fix could fall back to the canonical exe path. |
| B183 | Low | **A tiling window manager can push Connect and Save off the screen.** The window's minimum size is 900 x 600 (logical px). Found 2026-12-08 on the owner's Mac with AeroSpace: the tile was narrower than 900, the window kept its minimum width, and the bottom bar's buttons were cut off; the smoke test failed three times until AeroSpace was off. | `app/src-tauri/tauri.conf.json` (`minWidth`, `minHeight`), the page layout | Open, seen on the owner's Mac. Options: a lower minimum with a layout that wraps, or a bar that scrolls. |

## 2. Device tests owed

These bugs are fixed in code and covered by tests with fakes, but no one has run the fix on a real device. Their full rows are in [archive/tech-debt-fixed.md](archive/tech-debt-fixed.md#fixed-in-code-device-test-owed-moved-2026-12-03). Remove a line once the test passes. [device-test-session.md](device-test-session.md) runs all of them, and the other owed device and local checks, in one sitting.

| ID | Fix | Device test owed |
|---|---|---|
| B174 | macOS and Linux eject: `posix_volume.flush` before the unmount | Save on a real Pro on Linux. macOS passed 2026-12-09 ([device-test-session.md](device-test-session.md) results) |
| B181 | A delete on a Pro's drive takes a file the OS already removed as done (`sync_exec._unlink_listed`) | Save on a real Pro on macOS that removes a profile the Mac wrote: ends "Done!", the folder is gone |
| B175 | A Pro Save looks its drive up again by label (`save_flow._ready_target`) | Save on a real Pro on Windows after another USB drive took the Pro's old letter: the Save goes to the Pro, the other drive is unchanged. A plain Pro Save on Linux still ends with "Done!". macOS passed 2026-12-09 |
| B154 | A 2020 Save no longer reuses the USB path Connect found | Save on a real 2020 on Windows, macOS and Linux |
| B158 | A 2020 Save or Connect waits while the duckyPad still starts | Real 2020; steps in its archived row |
| B170 to B173 | Connect errors: unplug during Connect, undecodable `profile_info.txt`, unreadable `config.txt`, the 2020 "replace the file" text | Real device; fakes only so far |
| F13 | `push` runs Connect and Save without a window (`dpconfig.entrypoints.cli`) | `push` to a real 2020: ends in "Done!" on the named profile. The Pro part passed 2026-12-08 on Windows ([device-test-session.md](device-test-session.md) results) |
| F2 4.9 | The new app's Connect and Save with a device (the page, the core process and its dialog bridge over the same flows) | The steps in [f2-new-ui/device-checklist-4.9.md](f2-new-ui/device-checklist-4.9.md) on the owner's Pro and 2020, the first run on a spare or backed-up SD card |

## 3. Open structural remainders

The structural debt of the original audit (god module, globals, UI in lower layers, star imports, duplication, tooling) is resolved; history in the archive. What is left:

- **Compiler fork star imports.** The `dsvm_*` compiler files (in the fork) keep `from dsvm_common import *`.
- **Compiler fork dead code.** `if_skip_table`/`if_take_table` in `dsvm_preprocessor` (filled, never read); in `dsvm_common` the class `fun_info`, the duplicate `kw_SWCOLOR` and the unused `DSVM_VERSION`; commented-out debug prints and one commented-out call.
- **Reserved `_DT_*` variables.** The pinned fork branch `release/2.0` leaves out upstream commit `e3054d2` ("added more reserved variables": `_DT_BASELINE_MM`, `_DT_LATEST_READING_MM`, `_DT_SW_POS`, `_DT_VBAT_STATE`, `_DT_RANGE_STATUS`, internal variable slots 29 to 33). They may need firmware newer than 3.10.0, so adopt them only as a deliberate change with a firmware-compat check and the compiler goldens.
- **Tooling decisions (2026-12-03).** No lint config in the repo for now, because the clean-python gate checks every Python edit; no history rewrite for the release zips, because it changes every commit hash.
