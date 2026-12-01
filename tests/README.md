# Tests

Characterization tests: they lock the app's **current** behaviour byte for byte, known bugs included, so the code can be refactored safely. A failing test means behaviour changed. They do not say the behaviour is right; the bugs they record are listed in [`docs/tech-debt.md`](../docs/tech-debt.md) and tagged with their IDs (B1..B55) in the tests and at their location in `src/`. Bugs fixed in step 2 (B1, B2, B3, B5, B7, B17, B20 in part, B23, B25, B48, B53) and step 4 (B26, B34, B55) are locked in their fixed form: their tests and goldens record the corrected behaviour.

## Running

From the repo root, with the repo venv (`.venv/Scripts/python` on Windows, `.venv/bin/python` elsewhere):

```sh
pip install -r src/requirements-dev.txt   # pulls pywin32 on Windows only
python -m pytest -q -p no:cacheprovider
```

`pyproject.toml` holds the pytest config: `testpaths = tests`, `pythonpath = src, tests` (so tests import app modules by their plain names), and `--strict-markers`. `tests/conftest.py` points `HOME`, `APPDATA`, `XDG_DATA_HOME` and the other home variables at a throwaway folder before any app module is imported, so no test reads or writes your real backups, `hid_dump` or stdlib cache. No test needs a display or a device by default. CI (`.github/workflows/tests.yml`) runs the suite on Windows, macOS and Linux with Python 3.12 and 3.13.

## Suites

| Folder | What it locks | How |
|---|---|---|
| `compiler/` | duckyScript -> `.dsb` bytes for 160 scripts, error messages and lines, compiler ABI tables (opcodes, key names, memory map, reserved vars), the Save compile path (`compile_service`), the live-check and header-editor call sequences, size limits | `compiler_harness.py` drives the compiler the way the GUI does; `compiler_goldens.py` compares with JSON goldens |
| `profile/` | Profile load from fixture SD trees, `config.txt` / `profile_info.txt` save output, load -> save round trips, zip import/export, hand-built edge cases that reach the bug and error paths (B2, B3, B5, B6, B12, B26, B34, B38, B48, B50, B55; B2, B3, B5 and B48 fixed in step 2, B26, B34 and B55 in step 4), the `profile_codec` grammar as pure functions (`test_profile_codec.py`) with their dialog texts, name cleaning and key-slot tables, the GUI's save/import/export glue, `compile_all_scripts` preprocessing the user header and stdlib once per Save while every compile still gets its own copy (B2, step 6, `test_compile_imports_once.py`), Connect restoring the previous target on every exit without a loaded tree (B6, `test_connect_restore.py`), the load report of skipped items per fixture tree and its notice text (B4, `test_load_report.py`), the sync keeping protected paths in the planner and end to end on MSC/local trees (B4, `test_sync_protected.py`), Save passing them on and warning once per load (B4, `test_save_click_protected.py`), Save asking whether to delete old key files the user's reassigned key would pick up, Yes deleting them after the device backup and No keeping them without asking again until the next load (B4, `test_save_click_stale.py`), Save asking before the sync deletes profiles and No cancelling before any device write, and Save copying the device's tree before the sync, a failed copy stopping it before any device write (guardrails, `test_save_click_confirm.py`) | Real `profile_store` / `compile_service` / `profile_transfer` / `key_layout`, driven the way the GUI does by `profile_services.py`, checked against goldens; `gui_glue_extract.py` lifts the GUI glue out of `src/duckypad_config.py` with `ast`, runs it with Tk stubs and checks it against the same goldens (`test_profile_scenarios.py`); `load_connect_module` lifts Connect and `select_root_folder` the same way, with dialogs and the HID layer stubbed; `load_save_click_module` lifts `save_click` with the backup write, sync and device calls stubbed |
| `sync/` | Sync op plans for pairs of trees, the trees after an MSC/local sync, HID sync transcripts, `file_sync.plan_sync`/`apply_sync` and which profiles a plan deletes plus the confirm text (guardrail, `test_profile_delete_confirm.py`), the device backup copy on Pro-drive, `hid_dump` and local-folder trees (guardrail, `test_device_backup.py`), which protected key files a reassigned key would revive, releasing them and the question text (B4, `test_stale_key_files.py`) | `sync_plan`, `sync_exec`, `file_sync` on temp-dir trees; `sync_helpers.py` serializes ops and trees |
| `device/` | HID enumeration, info query, RTC sync, reset/MSC reboot, file ops packet by packet, 2020 SD dump, MD5 cache, drive find/eject per OS, a 2020 sync sending no delete for protected paths (B4, `test_sync_hid_protected.py`) | `fake_hid.py` replaces `hid.enumerate` / `hid.device` with an in-memory bus and a scripted firmware (firmware replies are modelled; UNCERTAIN choices are noted in the code) |
| `services/` | Update checks, stdlib ensure/fetch/load, `shared` helpers and URL openers, `dp_global_settings`; the `http_fetch` defaults (`test_http_fetch.py`), the checks and the stdlib fetch with an injected fetch and clock, `UpdateStatus`, and the 5 s startup stdlib timeout (B20, step 6: `test_check_update_inject.py`, `test_ds_stdlib_inject.py`) | `fakes.py` records calls to `urlopen` / `requests.get`, and `FakeFetch` stands in for an `http_fetch.HttpGet`; `conftest.py` blocks both library functions, so nothing touches the network |
| `test_smoke.py` | Every non-GUI app module (legacy, S2 services, S3 device/sync) imports cleanly in the sandbox, and app data is sandboxed | `importlib.import_module` per module |
| `test_requirements.py` | `src/requirements.txt` lists `pywin32` with a Windows-only marker (B23) and no other platform markers | `packaging.requirements` parses the file and evaluates the markers per platform |
| `test_release_version.py` | `THIS_VERSION_NUMBER` equals the last changelog entry, `src/duckypad_config.py` has no merge-conflict markers, and the build scripts' version scrape returns the constant (B25) | `ast` on the source text (the GUI module is never imported); the scrape rule is checked to match the one in `_build_windows.py`, `_build_mac_pyinstaller.py`, `_zip_source.py` |

## Goldens

Expected output lives under `tests/fixtures/<suite>/` as JSON (sorted keys, LF line endings, so it is byte-identical on every platform), plus input fixtures such as SD trees (`fixtures/profile/trees/`) and scripts (`fixtures/compiler/scripts/`).

`DUCKYPAD_REGEN_GOLDENS=1` makes the golden helpers rewrite the files instead of asserting. Rules:

- **Never regenerate for a refactor.** If a refactor changes a golden, the refactor changed behaviour: fix the code, not the golden.
- Regenerate only for a **deliberate, documented behaviour change**: a bug fix listed in `docs/tech-debt.md` (mark it fixed there), or a new test. Run the regeneration on the changed code, then review every changed golden in the diff; each change must be explained by that fix. Commit the goldens with the fix.
- A missing golden fails the test with a hint to regenerate; that is how new tests record their first expected output.

### Goldens are the single reference

The goldens are the only record of expected behaviour; no test compares the code with a second implementation. (Until the S2/S3 refactor was settled, a frozen copy of the GUI's pre-refactor load/save code, `legacy_oracle.py`, was also run side by side with the services. Before it was removed, every edge case it covered was pinned in a golden of its own, generated from the real services and checked to equal the oracle's output: `profile/goldens/scenarios/`, `import/`, `export_selection/` and `helpers/`.)

Every text file the app writes is UTF-8 with LF on every OS (B54), so saved trees are compared byte for byte, with no newline folding. Error texts go through `profile_support.portable_message`, which replaces the save path with `<ROOT>/` and folds the OS's own error number and wording (`[WinError 183] ...:` / `[Errno 17] File exists:`) to `<os error>:`, so each golden is the same on every OS.

There is one load golden per tree (`load/<tree>.json`) and one save golden per tree and target (`save/<tree>__<target>.json`). Since B54 the locale only picks the fallback codec for files that are not UTF-8, so each case runs under three locales (`profile_support.LOCALES`: `utf8`, `cp1252` emulated by patching `locale.getpreferredencoding`, and this machine's `native` one) and all three must match the same golden; it is recorded under `utf8`. `profile/test_text_encoding.py` builds legacy trees in `tmp_path` (CRLF files, cp1252 non-ASCII names and header) and checks that they load, that saving them writes UTF-8 with LF, that a non-ASCII model round-trips losslessly, and the exact UTF-8/LF output bytes. Patching `locale.getpreferredencoding` does not change the default encoding of a bare `open()`, so `test_text_open_guard.py` statically checks that no app module (vendored `dsvm_*` and `_*` build scripts excluded) opens a file in text mode without an explicit `encoding=`.

## Hardware and local-only tests

- **Hardware** (`@pytest.mark.hardware`, `device/test_hardware_readonly.py`): needs a real duckyPad plugged in and runs only with `DUCKYPAD_HW_TESTS=1`. It sends only enumeration and the info query (opcode 0) and reads with a 3 s timeout, so a silent device fails instead of hanging (B11). It must stay read-only: no reset, RTC, file, dump or mass-storage command.
- **Real corpus** (`compiler/test_compiler_real_corpus.py`): set `DUCKYPAD_REAL_CORPUS` to a profile tree written by the app (a device drive, a local folder or one backup folder) to check that recompiling every `key<N>.txt` reproduces its `.dsb`. Set `DUCKYPAD_REAL_STDLIB` to a cached `dpds_stdlib_<time>.txt` if the scripts use `USE_STDLIB`. The corpus is private user data: it is read in place, never copied, and never committed. CI never sets it.

## GUI

`src/duckypad_config.py` builds the UI and enters `mainloop` at import time, so no test imports it. Its logic lives in Tk-free modules that the suites import directly; only its thin glue is tested, via `profile/gui_glue_extract.py`. After changing the GUI, check by hand: `python -m py_compile src/duckypad_config.py`, then launch it and look for a traceback. Do not press Connect or Save with a real device plugged in unless that is what you are testing.
