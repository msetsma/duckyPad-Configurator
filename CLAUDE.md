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
| Module map (every module and what it holds), globals, import web | `docs/architecture.md` |
| SD layout, `config.txt` grammar, 68-slot key index, 2020 vs Pro mapping | `docs/data-model.md` |
| HID packets, opcodes, MSC reboot, SD dump | `docs/device-protocol.md` |
| duckyScript language, compiler pipeline, instruction set, `.dsb` format | `docs/duckyscript-compiler.md` |
| Launch / Connect / Save / backup / import-export flows | `docs/user-flows.md` |
| Run from source, deps, builds, versioning | `docs/build-and-release.md` |
| Known bugs (B1..B110) and safe refactor order | `docs/tech-debt.md` |
| Step 7 UI split (done through 7.11; 7.12 in part) | `docs/step7-ui-split-plan.md` |
| Step L: layered package layout into `src/dpconfig/` (done, L0 to L6) | `docs/step-l-layered-layout-plan.md` |
| Test suites, port fakes, UI runners, goldens, regeneration rules | `tests/README.md` |
| Step 8: concurrency, B11 and B20 (8.1 to 8.4 done; 8.5 and 8.6 planned, owner decisions 5 and 6 open) | `docs/step8-concurrency-plan.md` |

## Critical facts and gotchas

- `src/duckypad_config.py` is the entry shim (step L5b): the changelog, `THIS_VERSION_NUMBER` (the build scripts read it as text) and `main()`, which calls `tk_gui.main(THIS_VERSION_NUMBER)`. The handlers, port builders and startup are in `dpconfig.entrypoints.tk.tk_gui`. Importing it builds nothing (no window, no network call, no app-data write); only `app_bootstrap.configure_process()` runs at import (of `tk_gui`). `tk_gui.main(version)` calls `start_gui(version)`, arms the 500 ms `repeat_func` timer and runs `mainloop`; `if __name__ == '__main__': main()` is the entry of the source run and both PyInstaller builds. One worker job at a time runs Connect's and Save's blocking file, sync, device and firmware-check calls (steps 8.3 and 8.4); everything else, dialogs and state writes included, runs on the Tk thread. `WINDOW` (a fill-once `ui_app.AppSlot`) holds the built window, a frozen `ui_app.App`; read widgets through `WINDOW.app`.
- The GUI's behaviour lives in Tk-free modules over `ui_ports` protocols: `connect_flow`, `save_flow`, `fw_gate`, `profile_list_flow`, `script_editor_flow`, `key_config_flow`, `key_grid_flow`. `tk_gui` keeps thin wrappers that build the ports per call. Tests drive the flows with the record fakes in `tests/profile/*_fakes.py`; `tests/ui/test_port_wiring.py` checks what the real GUI wires into the ports. See `tests/README.md`.
- Connect, Save, Import and Export run one at a time (step 8.1, B11): `tk_gui.run_exclusive` sets `AppState.operation` and locks the input (`operation`, `ui_input_lock`); the window refuses to close meanwhile, or asks while a worker job runs. Some freezes remain (startup network calls and "Fetch Latest", the compile of one key, the write of one file, small file checks in Save, the import and export zips), and input made during a freeze is dropped. Rules: a new long operation goes through `run_exclusive`; a new callback record goes into `ui_app.guard_callbacks`; never guard a `<<Modified>>` handler (a skipped call leaves Tk's modified flag set and loses the next edit); after a window with its own grab inside an operation, call `ui_input_lock.hold`. `offload` hands the blocking calls to `APP_STATE.jobs` (`worker.JobRunner`): a job touches no widget, dialog, live profile or setting, and only one runs at a time. The port builders stay raw; `tk_gui` wraps their records at the call (`offload_connect`, `offload_save`, `offload_drive_wait`, `offload_fw_gate`). The scan and the reset use the worker on macOS too (owner decision, not tested on a Mac). An eject that takes over 30 s (macOS, Linux) raises `EjectTimeoutError`: Save warns, sends no reboot and shows no "Done!".
- Tk modules (`ui_app`, `ui_dashboard`, `ui_profiles`, `ui_key_config`, `ui_script_editor`, `ui_key_grid`, `ui_widgets`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock`) build no widget at import time. Only `tk_gui`, the entry shim and other Tk modules import them, never a Tk-free module. `ui_ports`, `ui_text`, `ui_layout` and `ui_theme` are Tk-free.
- App modules live in `src/dpconfig/`, one folder per layer. Import them as `from dpconfig.<layer> import X` or `from dpconfig.<layer>.X import Y`, never by bare name. Only the entry shim `duckypad_config`, the vendored `dsvm_*` files and the build scripts are flat in `src/`.
  - `dpconfig.domain` (pure model and rules, no I/O): `device_model`, `domain_errors`, `dp_constants`, `duck_objs`, `file_op`, `fw_window`, `key_layout`, `profile_codec`, `profile_limit`, `profile_names`, `script_text`, `sync_plan`, `version_order`.
  - `dpconfig.adapters` (files, device, network, console): `check_update`, `console_log`, `device_backup`, `dp20_dumpsd`, `ds_stdlib`, `hid_common`, `hid_op`, `hid_transport`, `http_fetch`, `link_check`, `load_report`, `profile_reader`, `profile_store`, `profile_transfer`, `progress_report`, `scan_md5`, `shared`, `sync_exec`, `sync_scan`, `text_io`.
  - `dpconfig.service_layer` (use cases and ports): `compile_service`, `connect_flow`, `connect_prompts`, `connect_state`, `drive_wait`, `dropped_keys`, `file_sync`, `fw_gate`, `load_notice`, `profile_delete_confirm`, `save_flow`, `session`, `stale_key_files`, `syntax_check`, `ui_ports`, `update_label`, `worker`.
  - `dpconfig.entrypoints.tk` (the GUI): `app_bootstrap`, `app_config`, `app_state`, `backup_folder`, `key_config_flow`, `key_grid_flow`, `offload`, `operation`, `profile_list_flow`, `script_editor_flow`, `status_print`, `tk_gui`, `ui_app`, `ui_dashboard`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock`, `ui_key_config`, `ui_key_grid`, `ui_layout`, `ui_profiles`, `ui_script_editor`, `ui_text`, `ui_theme`, `ui_widgets`, `web_links`.
- `tests/test_layer_contract.py` enforces the layers (table in `docs/architecture.md` §1.1): imports point only downwards (entrypoints, service layer, adapters, domain), third-party modules are listed per layer, the service layer never imports `dpconfig.adapters.shared`, nothing in the package imports `duckypad_config`, and Tk-free GUI modules import neither `tkinter` nor a Tk module. Every app module must be under exactly one contract, so a new folder or flat module needs one. `connect_flow` and `save_flow` call the adapters `profile_store`, `device_backup` and `profile_transfer` only through `ConnectDeps` / `SaveDeps`; the same file pins the adapter names they may import. To allow a new import, change the contract deliberately, never work around it.
- `app_state.AppState` is the GUI's one mutable state object: the UI fields (with `operation`, the running operation's name or None) plus one `session.Session` (`APP_STATE.session`: `device`, `settings`, `profiles`, `root_path`, `skipped_on_load`), never rebound. Connect and Save take the `Session`; the four UI flows take the `AppState`. Do not add module globals for state.
- `dsvm_*.py` files are vendored from our fork `msetsma/DuckStack` (`ds_compiler`, fork of `duckyPad/DuckStack`) via `resources/_pull_dsvm.py`. Make compiler fixes in the fork first, then mirror them here; never open PRs on `duckyPad/DuckStack`. Their constants (opcodes, `DS_VM_VERSION`, `MAX_BIN_SIZE`, memory map) must match the device firmware. Do not change bytecode output without a firmware-compat check. Vendored files keep their `# B<N> fix` comments and still use `from dsvm_common import *`.
- Fork `master` has every compiler fix vendored here (B59, B60 and B64 landed in msetsma/DuckStack#2). The vendored files match it except two upstream additions not vendored yet: the `_DT_*` reserved variables in `dsvm_common` and the `compile_duckyscript*` helpers in `dsvm_make_bytecode`. Running `resources/_pull_dsvm.py` pulls those in; the `_DT_*` names are new reserved memory-map slots, so pull only as a deliberate change with a firmware-compat check and the compiler goldens.
- Every text file the app writes is UTF-8 with LF on every OS; profile files are read as UTF-8 with a fallback to the old Windows locale codec (B54, `text_io`). Never use a bare `open()` in text mode for profile files.
- Save makes the device **equal** to the in-memory model, except the paths the load skipped: `profile_store.load_tree` reports them and `sync_scan.get_file_sync_ops(protected=...)` never deletes them (B4). Lost `config.txt`/`profile_info.txt` lines are still not written back. Treat load/save changes as data-loss risk (B3, B4, B6 in `docs/tech-debt.md`).
- Firmware compatibility window: `3.0.0`..`3.10.0` (`fw_window.FW_WINDOWS`; `fw_gate.is_dp_fw_valid` shows the dialogs).
- A characterization suite (about 2,700 tests) locks current behaviour byte for byte, known bugs included; its goldens under `tests/fixtures/` are the single reference (there is no second implementation to compare against). A refactor must keep it green without touching `tests/fixtures/`. Known bugs are preserved on purpose and tagged `# B<N>` at their location; fix one only as a deliberate, documented change (see `tests/README.md`).
- Gate-forced renames keep their old text: `device_model.DuckyPadDevice` `str()` still starts `dp_type(`, `file_op.DpFileOp` `str()` still starts `dp_file_op(`. Import the latter as `from dpconfig.domain.file_op import DpFileOp`, since `hid_op` has parameters named `file_op`.
- `pywin32` is needed on Windows; `pyproject.toml` (`[project].dependencies`) and `src/requirements.txt` list it with a `sys_platform == "win32"` marker (B23), so the same lists install on every OS.
- Running `dsvm_make_bytecode.py` as a CLI writes `pgmlst*` debug files into the working directory. Do not commit them.

## Running

From the repo root: `uv sync`, then `cd src` and `uv run python duckypad_config.py`. Python: `requires-python = ">=3.13"` in `pyproject.toml`; `.python-version` pins 3.13, the only version CI tests. Dependencies live in `pyproject.toml` (`[project].dependencies`, dev group `pytest`, `pytest-xdist`, `packaging`) and are locked in `uv.lock`; after changing them run `uv lock` and keep `src/requirements.txt` (the pip list shipped in the source zip) equal, which `tests/test_requirements.py` checks. Details in `docs/build-and-release.md`.

## Tests

- Use uv: `uv sync` makes the repo `.venv` from `uv.lock` (dev group included, `pywin32` on Windows only); run commands with `uv run` (e.g. `uv run python -m pytest`).
- Run from the repo root: `uv run python -m pytest` (config in `pyproject.toml`: `testpaths = tests`, `pythonpath = src, tests`, `--strict-markers`). Add `-p no:cacheprovider` to keep the tree clean. Faster: `uv run python -m pytest -n auto -m "not gui"`, then `uv run python -m pytest -m gui` (never run the `gui` tests with `-n`: their key-event tests lose the focus to other workers and fail now and then). `DUCKYPAD_TEST_WINDOW_POS` (a Tk position such as `+-1400+-300`) opens every test window there, root and dialogs, in pytest and in the runner subprocesses (`tests/ui/window_position.py`, applied by `tests/ui/conftest.py` and both runners).
- Goldens live under `tests/fixtures/`. `DUCKYPAD_REGEN_GOLDENS=1` rewrites them instead of asserting. Never use it for a refactor: a changed golden means behaviour changed. Use it only for a deliberate, documented behaviour change, and review every changed golden.
- `@pytest.mark.hardware` tests talk to a real plugged-in duckyPad and are skipped unless `DUCKYPAD_HW_TESTS=1`. They are read-only (enumeration and the info query); never add reset, file, dump or MSC commands to them.
- `DUCKYPAD_REAL_CORPUS=<profile tree>` enables a local-only check that recompiling real saved profiles reproduces their `.dsb` files (optional `DUCKYPAD_REAL_STDLIB=<dpds_stdlib_*.txt>`). The corpus is private user data: read it in place, never copy or commit it. CI never sets it.
- CI (`.github/workflows/tests.yml`) runs the suite on Windows, macOS and Linux with Python 3.13 only (`astral-sh/setup-uv`, `uv sync --locked`); Linux runs under `xvfb-run` for the `gui` tests.
- `@pytest.mark.gui` UI snapshots (`tests/ui/`) build the real GUI in a subprocess and compare its widget tree with `tests/ui/golden/<platform>/`. A refactor keeps them byte for byte; regenerate (`DUCKYPAD_REGEN_UI_SNAPSHOTS=1`) only for a documented UI change, reviewing every diff. Mismatches land in `tests/ui/_actual/` (CI artifact `ui-actual-*`).
- After changing `tk_gui` or `src/duckypad_config.py`: `uv run python -m py_compile src/duckypad_config.py src/dpconfig/entrypoints/tk/tk_gui.py`, then launch it briefly and check for a traceback. `.github/workflows/frozen-build.yml` (manual, `workflow_dispatch`) builds and launches the macOS and Windows PyInstaller apps. Never press Connect or Save with a real device plugged in unless that is the task.

## Keeping docs true

Current-code references name the module and symbol (for example `save_flow._ready_target`), without line numbers. Line numbers appear only in history notes about old code and are at commit `e8d5d58`. When you change code, update the matching doc section and any `docs/tech-debt.md` entry you fix.
