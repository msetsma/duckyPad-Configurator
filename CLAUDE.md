# duckyPad Configurator: agent orientation

Fork `msetsma/duckyPad-Configurator` (git remote `origin`) of `duckyPad/duckyPad-Configurator` (git remote `upstream`, author dekuNukem). Push work to `origin`, never to `upstream`. The owner uses a **duckyPad Pro** and wants to improve this codebase. Read `docs/README.md` first; it indexes the full audit.

## Project goals (owner's constraints)

1. Keep every existing feature working: duckyPad 2020 (HID path) and Pro (MSC path), local-folder mode, backups, import/export, user header, stdlib, encoders, expansion modules, update checks.
2. Keep every supported platform: Windows, macOS, Linux, including the PyInstaller builds.
3. Improve code quality and fix bugs first. Add new features only after the codebase is in good shape.

Behaviour changes are allowed only as deliberate bug fixes that are listed in `docs/tech-debt.md` and covered by tests. Do not remove or narrow a feature or platform to simplify a refactor.

## What this is

A single-process Python 3 / Tkinter app that edits macro profiles for duckyPad 2020 (15 keys, HID-only) and duckyPad Pro (20 keys, 2 encoders, expansion modules, USB mass storage). On Save it compiles every key's duckyScript to DSVM bytecode (`.dsb`), writes a timestamped backup tree to app data, MD5-diffs that tree against the device, and applies the differences (Pro: file copy to the mounted drive; 2020: HID file commands; local folder: file copy).

## Where things are

| Need | Go to |
|---|---|
| Module map, globals, import web | `docs/architecture.md` |
| SD layout, `config.txt` grammar, 68-slot key index, 2020 vs Pro mapping | `docs/data-model.md` |
| HID packets, opcodes, MSC reboot, SD dump | `docs/device-protocol.md` |
| duckyScript language, compiler pipeline, instruction set, `.dsb` format | `docs/duckyscript-compiler.md` |
| Launch / Connect / Save / backup / import-export flows | `docs/user-flows.md` |
| Run from source, deps, builds, versioning | `docs/build-and-release.md` |
| Known bugs (B1..B66) and safe refactor order | `docs/tech-debt.md` |
| Test suites, goldens, regeneration rules | `tests/README.md` |

## Critical facts and gotchas

- `src/duckypad_config.py` (~1870 lines) builds the whole UI at import time. There is no `main()` yet (since step 7.2 only the timer and `mainloop` sit under `if __name__ == '__main__':`) and no threading. All I/O runs on the Tk thread. Importing it launches the app, so tests never import it; `tests/profile/gui_glue_extract.py` lifts its save/import/export, Save and firmware-gate glue out with `ast` (since step 7.6 not Connect: Connect tests import `connect_flow` and use `tests/profile/connect_fakes.py`, whose `FakeGui` is every port and `make_connect_run(tmp_path, gui, state, **deps)` wires it). Inject glue stubs with its `set_globals` and read back with `glue_global` / `rebound_global` (they fail on a dead stub or a global the glue no longer uses). Since step 7.5a the model is one `APP_STATE` (`app_state.AppState`): glue tests inject one built by `make_app_state(...)` and read back with `app_state_of(glue)`. Step 7 (UI split) follows `docs/step7-ui-split-plan.md`; done through 7.6.
- Tk-free modules (refactor steps S2/S3, each with `__all__`): `compile_service` (save-path compile, import dict), `profile_store` (load tree, write tree, backup name, `SaveTarget`/`SaveHooks`), `profile_transfer` (zip import/export), `key_layout` (2020 <-> Pro slot tables), `profile_codec` (`config.txt` / `profile_info.txt` grammar: frozen records, pure reader and line formatters; step 4), `domain_errors` (`DuckypadError` hierarchy; `str()` is the dialog text), `sync_plan` (pure planner), `sync_exec` (MSC and HID executors), `hid_transport` (step 5: one HID frame builder, reads with a 5 s timeout, BUSY retry and reply-status checks that raise `DeviceError`, B9/B11), `file_sync` (`plan_sync` / `apply_sync`, dispatch by connection type), `progress_report` (progress callback type), `http_fetch` (`HttpGet` protocol, `fetch(url, timeout_s) -> str` or `NetworkError`; default `urllib_get` / `requests_get` looked up per call; `check_update` and `ds_stdlib.fetch_update` take a `fetch` parameter, step 6), `text_io` (UTF-8/LF profile text read/write with a legacy-codec fallback, B54), `script_text` (`is_blank_script`, the one "script is empty" rule, B48), `connect_prompts` (failed-scan dialog text per platform, B17), `connect_state` (`ConnectionState` that a cancelled/failed Connect restores, B6), `load_report` (`LoadReport` of what a load skipped; its `protected_paths` go to the sync, which never deletes them, B4), `load_notice` (the once-per-load Save notice text and `SkippedOnLoad`, B4), `profile_delete_confirm` (which profiles a planned sync deletes, and the Yes/No text Save asks with first), `device_backup` (copy of the device's current tree to `profile_backups/<name>_device_before_save/` before each sync; a failure stops Save), `stale_key_files` (protected key files of a key the user reassigned, e.g. an old `key<N>-release.dsb`, and the Yes/No text Save asks whether to delete them with, B4), and the step 7.3 UI helpers: `app_config` (frozen `AppConfig.from_env`: UI scale, MSC mount point and timeout; `scale_px`), `ui_theme` (frozen `Theme.detect(is_dark=, platform=)`: colours, default button colour, monospace font; `darkdetect.isDark()` is called once), `fw_window` (firmware window per model, `FwStatus`, pure `check`, model names, firmware update URLs) `ui_text` (key-name and key-button text, `adapt_color`, device-picker row, script text per tab, update-label text and colours), and the step 7.4 `ui_layout` (frozen `Placement`/`Caption` tables for the portrait and landscape grid, rotary-encoder rows, expansion channels and resource buttons; `SLOT_ORDER`, the order of `key_button_list`; B42 kept), and the step 7.5a `app_state` (`AppState`, the GUI's one mutable session object: `device`, `settings`, `profiles`, `root_path`, `skipped_on_load`; replaced the globals `THIS_DUCKYPAD`, `this_global_setting`, `profile_list`, `dp_root_folder_path`, `skipped_on_load`; since step 7.5b also the UI state `selected_key`, `last_rgb`, `drag`, `expansion_page`, `notices`, `editor`, the last three frozen records a handler replaces, so `duckypad_config.py` has no `global` statement left) `console_log` (`console`, a non-propagating INFO logger that writes the bare message to `sys.stdout` like `print`, without configuring the root logger; B46 GUI part), and the step 7.6 `ui_ports` (Protocols `Dialogs`, `StatusLine` (`set`, `get`), `GridView`; frozen `ConnectDeps` of device callables and paths, `ConnectPorts` with `grid_errors`) and `connect_flow` (the Connect functions plus `select_root_folder`, each over `(state, ports)`; B6, B9 and B17 unchanged; `duckypad_config.connect_ports()` builds the ports per click and `connect_button_click` stays the button command; the old `except Exception` is narrowed to `CONNECT_GRID_ERRORS`). The GUI (for Connect, `connect_flow` through `ui_ports`) keeps dialogs, status text and order of operations.
- App modules use explicit imports (step S1). Since S3 the sync is `sync_plan` (pure planner) + `sync_exec` (MSC and HID executors), dispatched by `file_sync.duckypad_file_sync`; `my_compare` is gone. The device layer is Tk-free: `dump_sd` and the sync take an optional `progress` callback (the GUI passes `show_device_progress`). Vendored `dsvm_*` files still use `from dsvm_common import *`.
- `dsvm_*.py` files are vendored from our fork `msetsma/DuckStack` (`ds_compiler`, fork of `duckyPad/DuckStack`) via `resources/_pull_dsvm.py`. Make compiler fixes in the fork first, then mirror them here; never open PRs on `duckyPad/DuckStack`. Their constants (opcodes, `DS_VM_VERSION`, `MAX_BIN_SIZE`, memory map) must match the device firmware. Do not change bytecode output without a firmware-compat check.
- Every text file the app writes is UTF-8 with LF on every OS; profile files are read as UTF-8 with a fallback to the old Windows locale codec (B54, `text_io`). Never use a bare `open()` in text mode for profile files.
- Save makes the device **equal** to the in-memory model, except the paths the load skipped: since the data-loss pass (B4) `profile_store.load_tree` reports them and `sync_plan.get_file_sync_ops(protected=...)` never deletes them. Lost `config.txt`/`profile_info.txt` lines are still not written back. Treat load/save changes as data-loss risk (B3, B4, B6 in `docs/tech-debt.md`).
- Firmware compatibility window: `3.0.0`..`3.10.0` (`fw_window.FW_WINDOWS`; `is_dp_fw_valid` in `duckypad_config.py` keeps the dialogs).
- A characterization suite (~1940 tests) locks current behaviour byte for byte, known bugs included; its goldens under `tests/fixtures/` are the single reference (there is no second implementation to compare against). A refactor must keep it green without touching `tests/fixtures/`. Known bugs are preserved on purpose and tagged `# B<N>` at their location; fix one only as a deliberate, documented change (see `tests/README.md`).
- `pywin32` is needed on Windows; `src/requirements.txt` lists it with a `sys_platform == "win32"` marker (B23), so the same file installs on every OS.
- Running `dsvm_make_bytecode.py` as a CLI writes `pgmlst*` debug files into the working directory. Do not commit them.

## Running

From `src/` on Windows: `pip install -r requirements.txt`, then `python duckypad_config.py`. Details in `docs/build-and-release.md`.

## Tests

- Use the repo venv: `.venv/Scripts/python` on Windows (`.venv/bin/python` elsewhere). Install with `pip install -r src/requirements-dev.txt` (it pulls `pywin32` on Windows).
- Run from the repo root: `python -m pytest` (config in `pyproject.toml`: `testpaths = tests`, `pythonpath = src, tests`, `--strict-markers`). Add `-p no:cacheprovider` to keep the tree clean.
- Goldens live under `tests/fixtures/`. `DUCKYPAD_REGEN_GOLDENS=1` rewrites them instead of asserting. Never use it for a refactor: a changed golden means behaviour changed. Use it only for a deliberate, documented behaviour change, and review every changed golden.
- `@pytest.mark.hardware` tests talk to a real plugged-in duckyPad and are skipped unless `DUCKYPAD_HW_TESTS=1`. They are read-only (enumeration and the info query); never add reset, file, dump or MSC commands to them.
- `DUCKYPAD_REAL_CORPUS=<profile tree>` enables a local-only check that recompiling real saved profiles reproduces their `.dsb` files (optional `DUCKYPAD_REAL_STDLIB=<dpds_stdlib_*.txt>`). The corpus is private user data: read it in place, never copy or commit it. CI never sets it.
- CI (`.github/workflows/tests.yml`) runs the suite on Windows, macOS and Linux with Python 3.12 and 3.13; Linux runs under `xvfb-run` for the `gui` tests.
- `@pytest.mark.gui` UI snapshots (`tests/ui/`) build the real GUI in a subprocess and compare its widget tree with `tests/ui/golden/<platform>/`. A step-7 refactor keeps them byte for byte; regenerate (`DUCKYPAD_REGEN_UI_SNAPSHOTS=1`) only for a documented UI change, reviewing every diff. Mismatches land in `tests/ui/_actual/` (CI artifact `ui-actual-*`).
- After changing `src/duckypad_config.py`: `python -m py_compile src/duckypad_config.py`, then launch it briefly and check for a traceback. Never press Connect or Save with a real device plugged in unless that is the task.

## Keeping docs true

Most docs cite `file:line` against commit `e8d5d58`; `docs/architecture.md`, `docs/user-flows.md` and the moved-code rows of `docs/tech-debt.md` cite the refactored modules on `refactor/extract-core` (each doc says which). When you change code, update the matching doc section and any tech-debt entry you fix.
