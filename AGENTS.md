# duckyPad Configurator: agent orientation

Fork `msetsma/duckyPad-Configurator` (git remote `origin`) of `duckyPad/duckyPad-Configurator` (git remote `upstream`, author dekuNukem). Push work to `origin`, never to `upstream`. The owner uses a **duckyPad Pro** and wants to improve this codebase. Read `docs/README.md` first; it indexes the full audit.

## Project goals (owner's constraints)

1. Keep every existing feature working: duckyPad 2020 (HID path) and Pro (MSC path), local-folder mode, backups, import/export, user header, stdlib, encoders, expansion modules, update checks.
2. Keep every supported platform: Windows, macOS, Linux, including the PyInstaller builds.
3. The refactor and audit bug fixes are done. Work now goes to features, in the order of `docs/roadmap.md` (F2, the new UI, first). Bugs found along the way are still fixed first when they risk data loss.

Behaviour changes are allowed as deliberate bug fixes listed in `docs/tech-debt.md`, or as features listed in `docs/roadmap.md` with an owner decision, and either way covered by tests. Do not remove or narrow a feature or platform to simplify a change. Exception, owner decision D16 (2026-12-05, stricter than D12): the Tk UI gets no changes from now on, no features, fixes or patches; it stays available until the new app reaches feature parity, then phase 6 removes it.

## What this is

A single-process Python 3 / Tkinter app that edits macro profiles for duckyPad 2020 (15 keys, HID-only) and duckyPad Pro (20 keys, 2 encoders, expansion modules, USB mass storage). On Save it compiles every key's duckyScript to DSVM bytecode (`.dsb`), writes a timestamped backup tree to app data, MD5-diffs that tree against the device, and applies the differences (Pro: file copy to the mounted drive; 2020: HID file commands; local folder: file copy). After a finished Save it deletes old backups (F10, `backup_retention`).

## Where things are

| Need | Go to |
|---|---|
| Short concept graph (layers, domain, Save and sync, protocol, compiler, new UI, decisions) linked to code symbols; run `lat check` after editing | `lat.md/` |
| Module map (every module and what it holds), globals, import web | `docs/architecture.md` |
| SD layout, `config.txt` grammar, 68-slot key index, 2020 vs Pro mapping | `docs/data-model.md` |
| HID packets, opcodes, MSC reboot, SD dump | `docs/device-protocol.md` |
| duckyScript language, compiler pipeline, instruction set, `.dsb` format | `docs/duckyscript-compiler.md` |
| Launch / Connect / Save / backup / import-export flows | `docs/user-flows.md` |
| Run from source, deps, builds, versioning | `docs/build-and-release.md` |
| Features in priority order, what can run in parallel, next free feature ID | `docs/roadmap.md` |
| Open bugs, bugs owed a device test; next free bug ID | `docs/tech-debt.md` |
| Every check owed a real pad or the owner's machine, as one ordered session | `docs/device-test-session.md` |
| Test suites, port fakes, UI runners, goldens, regeneration rules | `tests/README.md` |
| History of finished work: fixed bugs, the done step 7, L and 8 plans. Read only when a task needs that history | `docs/archive/` |
| F4: the MCP server (tools, write rules, registering it with Claude Code) | `docs/mcp-server.md` |
| F12: agent evals of the MCP server (harness in `tools/mcp_evals/`, results, gap ranking) | `docs/mcp-evals.md` |
| F13, F14: HID dev loop; `tools/hw/dp_ctl.py` to drive a real pad (info, go to profile, next and previous, sleep, wake, LED, reboot) and its rules for agents; Save's profile switch; the headless `push` command; firmware-fork plan | `docs/hid-dev-loop.md` |
| F16: logging of the core, `push` and the MCP server (log format, files, levels, Save step times, what never goes into a log) | `docs/logging.md` |
| F17: the `flash` command (firmware update of a Pro from its card, the 2020's manual DFU steps), research, recovery, device checklist | `docs/firmware-update.md` |
| F2: new UI plan (Tauri v2 + React, Python core as a bundled process; agreed 2026-12-03) | `docs/f2-new-ui/README.md` |
| F2: the core process's message protocol and client rules | `docs/f2-new-ui/core-protocol.md` |
| F18: UI redesign epic: audit, user flows, mockup directions, work packages; `pnpm shots` (app screenshots, mockup renders, tour contact sheet, video) | `docs/ui-redesign/` |

## Critical facts and gotchas

- `src/duckypad_config.py` is the entry shim: the changelog, `THIS_VERSION_NUMBER` (the build scripts read it as text) and `main()`, which calls `tk_gui.main(THIS_VERSION_NUMBER)`. The handlers, port builders and startup are in `dpconfig.entrypoints.tk.tk_gui`. Importing it builds nothing (no window, no network call, no app-data write); only `app_bootstrap.configure_process()` runs at import (of `tk_gui`). `tk_gui.main(version)` calls `start_gui(version)`, arms the 500 ms `repeat_func` timer and runs `mainloop`; `if __name__ == '__main__': main()` is the entry of the source run and both PyInstaller builds. One worker job at a time runs the blocking file, sync, device and firmware-check calls of Connect and Save and the file work of Import and Export (B11), and the startup stdlib fetch and app update check run on daemon threads; everything else, dialogs and state writes included, runs on the Tk thread. `WINDOW` (a fill-once `ui_app.AppSlot`) holds the built window, a frozen `ui_app.App`; read widgets through `WINDOW.app`.
- The GUI's behaviour lives in Tk-free modules over `ui_ports` protocols: `connect_flow`, `save_flow`, `fw_gate`, `profile_list_flow`, `script_editor_flow`, `key_config_flow`, `key_grid_flow`. `tk_gui` keeps thin wrappers that build the ports per call; the adapter side of `ConnectDeps`, `SaveDeps`, `ExportDeps` and `MscWait` comes from `device_wiring`. Tests drive the flows with the record fakes in `tests/profile/*_fakes.py`; no test builds the Tk window. See `tests/README.md`.
- Connect, Save, Import and Export run one at a time (B11): `tk_gui.run_exclusive` sets `AppState.operation` and locks the input (`operation`, `ui_input_lock`); the window refuses to close meanwhile, or asks while a worker job runs. Some freezes remain (the compile of one key, the write of one file, the listing of the new backup folder, the file browser start after an export, a slow HID open or close), and input made during a freeze is dropped. Rules: a new long operation goes through `run_exclusive`; a new callback record goes into `ui_app.guard_callbacks`; never guard a `<<Modified>>` handler (a skipped call leaves Tk's modified flag set and loses the next edit); after a window with its own grab inside an operation, call `ui_input_lock.hold`. `offload` hands the blocking calls to `APP_STATE.jobs` (`worker.JobRunner`): a job touches no widget, dialog, live profile or setting, and only one runs at a time. The port builders stay raw; `tk_gui` wraps their records at the call (`offload_connect`, `offload_save`, `offload_drive_wait`, `offload_fw_gate`). `APP_STATE.background` (`background.BackgroundCalls`, used by `startup_checks`) runs the startup network calls and "Fetch Latest", also next to a job: such a call touches no widget, model, setting or HID device, and only its `apply` changes state, on the Tk thread, while no operation runs or where Save and Export wait for the fetch (`startup_checks.finish_stdlib_fetch`, before the compile). A new operation that compiles for a save must wait the same way. The scan and the reset use the worker on macOS too (owner decision, not tested on a Mac). An eject that takes over 30 s (macOS, Linux) raises `EjectTimeoutError`: Save warns, sends no reboot and shows no "Done!". On Windows `win_volume.eject` flushes, locks and dismounts the drive (B76, not tested on a device); a timeout or a failed flush raises the subclass `EjectUnconfirmedError`, which also leaves the edits unsaved. On macOS and Linux `posix_volume.flush` runs before the unmount (B174, not tested on a device): a flushed drive counts as ejected even when the unmount fails; a failed flush, or a refused one with no successful unmount, raises `EjectUnconfirmedError`.
- Tk modules (`ui_app`, `ui_dashboard`, `ui_profiles`, `ui_key_config`, `ui_script_editor`, `ui_key_grid`, `ui_widgets`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock`, `ui_pending_edits`) build no widget at import time. Only `tk_gui`, the entry shim and other Tk modules import them, never a Tk-free module. `ui_ports`, `ui_text` (service layer), `ui_layout` and `ui_theme` are Tk-free.
- App modules live in `src/dpconfig/`, one folder per layer. Import them as `from dpconfig.<layer> import X` or `from dpconfig.<layer>.X import Y`, never by bare name. Only the entry shims `duckypad_config` and `duckypad_core` and the build scripts are flat in `src/`.
  - `dpconfig.domain` (pure model and rules, no I/O): `device_model`, `domain_errors`, `dp_constants`, `duck_objs`, `file_op`, `fw_image`, `fw_window`, `key_layout`, `key_slots`, `profile_codec`, `profile_limit`, `profile_names`, `save_scope`, `script_text`, `sync_plan`, `version_order`.
  - `dpconfig.adapters` (files, device, network, console): `backup_retention`, `check_update`, `console_log`, `device_backup`, `dp20_dumpsd`, `ds_stdlib`, `firmware_fetch`, `hid_common`, `hid_find`, `hid_open`, `hid_op`, `hid_transport`, `http_fetch`, `link_check`, `load_report`, `posix_volume`, `profile_reader`, `profile_store`, `profile_transfer`, `progress_report`, `scan_md5`, `session_lock`, `shared`, `stopped_save`, `sync_exec`, `sync_scan`, `text_io`, `volume_label`, `win_volume`.
  - `dpconfig.service_layer` (use cases, ports, the GUI state and the toolkit-neutral UI flows): `app_config`, `app_state`, `background`, `close_flow`, `compile_service`, `connect_flow`, `connect_prompts`, `connect_state`, `drive_wait`, `dropped_keys`, `export_flow`, `file_sync`, `flash` (F17: the firmware flash the CLI and the core run, behind the `CardWriter` port and the `FlashUi` port), `fw_gate`, `header_check`, `key_config_flow`, `key_grid_flow`, `load_notice`, `model_snapshot`, `offload`, `operation`, `profile_delete_confirm`, `profile_list_flow`, `save_errors`, `save_flow`, `script_editor_flow`, `session`, `stale_key_files`, `startup_checks`, `step_timer`, `syntax_check`, `ui_ports`, `ui_text`, `update_label`, `worker`.
  - `dpconfig.entrypoints.common` (entrypoint code without Tk, which a second UI could use): `app_bootstrap`, `backup_folder`, `device_wiring` (the device, sync and file adapters behind Connect, Save, Export and the drive wait), `flash_device` (F17: `flash`'s real adapters and the write port `PadWriter`), `log_setup` (F16: one log format to stderr and a rotated file in `<app data>/logs`, started by the core, `push` and the MCP server, never by Tk), `web_links`.
  - `dpconfig.entrypoints.mcp_server` (F4, the stdio MCP server; local folders only, never a device): `tree_tools`, `tree_change` (a tool call's file changes applied as one and undone on failure), `paths`, `keywords`, `mcp_app`, `__main__`. Run: `uv --directory src run python -m dpconfig.entrypoints.mcp_server --root <folder>` (`docs/mcp-server.md`).
  - `dpconfig.entrypoints.core_process` (F2 phase 3, the core as a process for the new UI; JSON lines over stdio): `protocol` (with `records`, the base record and the editor's commands it re-exports), `transport`, `bridge` (the dialog bridge), `operations` (Open folder, Connect, Save, Import, Export, the close request, Fetch Latest), `editor` (the editor commands over the four flows and the header check), `key_undo` (undo of the last key swap or Remove key), `firmware` (F17: `flash_firmware`, the Update firmware button over `flash.flash`), `fw_label` (the firmware label of the loaded duckyPad and the picker's rows), `core` (holds the one-core lock `adapters.session_lock` for its whole life; a core that finds it taken waits behind the `other_session` gate until it gets it, phase 6.1), `ts_types` (generates `app/src/generated/core-protocol.ts`; regenerate after a `protocol` change), `__main__`; entry file of its frozen build `src/duckypad_core.py`. Client rules: `docs/f2-new-ui/core-protocol.md`.
  - `dpconfig.entrypoints.cli` (F13, the `push` command: Connect and Save without a window, a local folder as the model; F17, the `flash` command: a firmware file onto a pad, over `service_layer.flash` and `common.flash_device`): `flash_command` (the `flash` options), `headless` (dialogs that refuse every data-guarding question unless `--yes`, the console status line), `push` (`push.push`, the operation F8's Deploy can call; like `flash` it runs its device steps inside `flash.one_core_lock` and refuses while a core of the new app holds the lock, B185), `__main__`. Run from `src`: `uv run python -m dpconfig.entrypoints.cli push <folder>` (`docs/hid-dev-loop.md` §3.2). Never run it against the owner's pad unless that is the task. And `uv run python -m dpconfig.entrypoints.cli flash (--latest | --file <path>) [--model] [--serial] [--to-card <dir>] [--yes] [--dry-run]` (`docs/firmware-update.md`). Never run it against the owner's pad unless that is the task; `--dry-run` is free to run.
  - `dpconfig.entrypoints.tk` (the GUI): `status_print`, `tk_gui`, `ui_app`, `ui_dashboard`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock`, `ui_key_config`, `ui_key_grid`, `ui_layout`, `ui_pending_edits`, `ui_profiles`, `ui_script_editor`, `ui_theme`, `ui_widgets`.
- `tests/test_layer_contract.py` enforces the layers (table in `docs/architecture.md` §1.1): imports point only downwards (entrypoints, service layer, adapters, domain), third-party modules are listed per layer, the service layer never imports `dpconfig.adapters.shared`, nothing in the package imports `duckypad_config`, Tk-free GUI modules import neither `tkinter` nor a Tk module, `dpconfig.entrypoints.common` imports neither `tkinter` nor anything of `dpconfig.entrypoints.tk`, and `dpconfig.entrypoints.mcp_server` imports no Tk and no module that reaches a device (only its `mcp_app` imports the MCP SDK), and `dpconfig.entrypoints.core_process` imports no UI library and not the MCP server (only it and `mcp_app` import `pydantic`), and `dpconfig.entrypoints.cli` imports no UI library, the MCP server, the core process or the MCP SDK. Toolkit-neutral UI code goes to the service layer when it meets that contract unchanged, else to `dpconfig.entrypoints.common`. Every app module must be under exactly one contract, so a new folder or flat module needs one. `connect_flow` and `save_flow` call the adapters `profile_store`, `device_backup` and `profile_transfer` only through `ConnectDeps` / `SaveDeps`; the same file pins the adapter names they may import. To allow a new import, change the contract deliberately, never work around it. `tests/test_import_contracts.py` runs import-linter on the transitive contracts in `[tool.importlinter]` of `pyproject.toml`; `app.yml` runs dependency-cruiser (`app/.dependency-cruiser.cjs`) in both CI tiers and clippy in the full tier (`docs/build-and-release.md` §9).
- `app_state.AppState` is the GUI's one mutable state object: the UI fields (with `operation`, the running operation's name or None) plus one `session.Session` (`APP_STATE.session`: `device`, `settings`, `profiles`, `root_path`, `skipped_on_load`, `saved`), never rebound. Connect and Save take the `Session`; the four UI flows take the `AppState`. Do not add module globals for state.
- The compiler (`dsvm_*` modules) is the package `duckstack-compiler` from our fork `msetsma/DuckStack` (`ds_compiler`, fork of `duckyPad/DuckStack`), pinned to a full commit in `pyproject.toml` and `src/requirements.txt`. Make compiler fixes in the fork, then move the pin (`docs/build-and-release.md` §7); never open PRs on `duckyPad/DuckStack`. Their constants (opcodes, `DS_VM_VERSION`, `MAX_BIN_SIZE`, memory map) must match the device firmware. Do not change bytecode output without a firmware-compat check. The compiler files keep their `# B<N> fix` comments and still use `from dsvm_common import *`.
- The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens.
- Every text file the app writes is UTF-8 with LF on every OS; profile files are read as UTF-8 with a fallback to the old Windows locale codec (B54, `text_io`). Never use a bare `open()` in text mode for profile files.
- Save makes the device **equal** to the in-memory model, except the paths the load skipped: `profile_store.load_tree` reports them and `sync_scan.get_file_sync_ops(protected=...)` never deletes them (B4). Lost `config.txt`/`profile_info.txt` lines are still not written back. Treat load/save changes as data-loss risk (B3, B4, B6 in `docs/tech-debt.md`).
- Firmware compatibility window: `3.0.0`..`3.10.0` (`fw_window.FW_WINDOWS`; `fw_gate.is_dp_fw_valid` shows the dialogs).
- A characterization suite (about 4,300 tests) locks current behaviour byte for byte, known bugs included; its goldens under `tests/fixtures/` are the single reference (there is no second implementation to compare against). A refactor must keep it green without touching `tests/fixtures/`. Known bugs are preserved on purpose and tagged `# B<N>` at their location; fix one only as a deliberate, documented change (see `tests/README.md`).
- Gate-forced renames keep their old text: `device_model.DuckyPadDevice` `str()` still starts `dp_type(`, `file_op.DpFileOp` `str()` still starts `dp_file_op(`. Import the latter as `from dpconfig.domain.file_op import DpFileOp`, since `hid_op` has parameters named `file_op`.
- `pywin32` is needed on Windows; `pyproject.toml` (`[project].dependencies`) and `src/requirements.txt` list it with a `sys_platform == "win32"` marker (B23), so the same lists install on every OS.
- Running `python -m dsvm_make_bytecode` as a CLI writes `pgmlst*` debug files into the working directory. Do not commit them.

## Running

From the repo root: `uv sync`, then `cd src` and `uv run python duckypad_config.py`. Python: `requires-python = ">=3.13"` in `pyproject.toml`; `.python-version` pins 3.13, the only version CI tests. Dependencies live in `pyproject.toml` (`[project].dependencies`, dev group `pytest`, `pytest-xdist`, `packaging`) and are locked in `uv.lock`; after changing them run `uv lock` and keep `src/requirements.txt` (the pip list shipped in the source zip) equal, which `tests/test_requirements.py` checks. Details in `docs/build-and-release.md`.

## Tests

- Use uv: `uv sync` makes the repo `.venv` from `uv.lock` (dev group included, `pywin32` on Windows only); run commands with `uv run` (e.g. `uv run python -m pytest`).
- Run from the repo root: `uv run python -m pytest` (config in `pyproject.toml`: `testpaths = tests`, `pythonpath = src, tests`, `--strict-markers`). Add `-p no:cacheprovider` to keep the tree clean. Faster: `uv run python -m pytest -n auto`. There are no Tk UI tests (owner decision 2026-12-09, F2 D19). The `slow` marker is on the exhaustive stop-at-every-file-op sweeps (`tests/sync/test_msc_abort.py`, `tests/device/test_save_abort.py`, `tests/device/test_mirror_follows.py`), about half the suite's CPU time; `-m "not slow"` leaves them out.
- Goldens live under `tests/fixtures/`. `DUCKYPAD_REGEN_GOLDENS=1` rewrites them instead of asserting. Never use it for a refactor: a changed golden means behaviour changed. Use it only for a deliberate, documented behaviour change, and review every changed golden.
- `@pytest.mark.hardware` tests talk to a real plugged-in duckyPad and are skipped unless `DUCKYPAD_HW_TESTS=1`. They are read-only (enumeration and the info query); never add reset, file, dump or MSC commands to them.
- `DUCKYPAD_REAL_CORPUS=<profile tree>` enables a local-only check that recompiling real saved profiles reproduces their `.dsb` files (optional `DUCKYPAD_REAL_STDLIB=<dpds_stdlib_*.txt>`). The corpus is private user data: read it in place, never copy or commit it. CI never sets it.
- Before you push, run every test locally: `uv run python -m pytest -n auto` (about 2.5 min). When `app/` changed, also run `pnpm typecheck && pnpm depcruise && pnpm test` in `app/`; Playwright (`pnpm e2e`), clippy and `cargo test --lib` are optional.
- CI has two tiers (`docs/build-and-release.md` §9). A pull request or a push to `master` runs the quick tier on Linux only: `tests.yml` runs pytest with `-m "not slow"`, and `app.yml` (when `app/` changed) runs the type check, the import rules, Vitest and `cargo fmt --check`. A manual run, or `release.yml` on a `v*` tag, runs the full tier: every test on Windows, macOS and Linux with Python 3.13 only, and for the new app also Playwright, the shell build and `cargo test`.
- To test on a real pad, use `uv run python tools/hw/dp_ctl.py [--model pro|2020] <command>` (`docs/hid-dev-loop.md` §2): `info`, `goto <name|number>`, `next`, `prev`, `sleep`, `wake` and `led` are free to run (put the pad back on its profile afterwards); run `reboot` (`--msc` mounts the SD card) only when the task needs it. It sends no file, dump or SD command and works on macOS without root.
- After changing `tk_gui` or `src/duckypad_config.py`: `uv run python -m py_compile src/duckypad_config.py src/dpconfig/entrypoints/tk/tk_gui.py`, then launch it briefly and check for a traceback. `.github/workflows/frozen-build.yml` (manual, and called by `release.yml` on a `v*` tag) builds and launches the Windows, macOS and Linux PyInstaller apps. Never press Connect or Save with a real device plugged in unless that is the task.

## Keeping docs true

Current-code references name the module and symbol (for example `save_flow._ready_target`), without line numbers. Live docs describe the code as it is now: no old line numbers, no "since step N" or "was X" notes, no history of fixed bugs. History goes to `docs/archive/` (line numbers there are at commit `e8d5d58` unless noted). When you change code, update the matching doc section. When a feature ships, remove its row from `docs/roadmap.md`, update the graph there, and record it in `docs/archive/`. When you fix a bug, move its row from `docs/tech-debt.md` to `docs/archive/tech-debt-fixed.md`; if it still needs a run on a real device, add a line to the checklist in `docs/tech-debt.md` §2. When a change alters what a `lat.md/` section says (a layer rule, a flow step, a protocol rule, a decision), or renames or moves a symbol it links, update that section in the same commit and run `lat check`; CI (`.github/workflows/lat.yml`) fails on a broken link. Run `lat check` (or `lat-core check`) from the repo root with no directory argument: an argument becomes the docs folder, so `-- .` parses the whole repo and writes its cache to the root.

%% lat:begin %%
# Before starting work

Use Lat's knowledge graph to ground each task before changing code.

- Run `lat search` to find sections relevant to your task. Read them to understand the design intent before writing code.

# Post-task checklist (REQUIRED — do not skip)

After EVERY task, before responding to the user:

- [ ] Update `lat.md/` if you added or changed meaningful implemented functionality, architecture, tests, or behavior. Keep it a focused snapshot of the current implemented state, not a journal/changelog. Plans may be drafted in `lat.md/` alongside implementation, with the intent that by commit time they describe what was implemented. Otherwise, keep proposals, hypothetical designs, and future work outside `lat.md/` unless the user explicitly requests them there.
- [ ] Run `lat check` — all validations must pass
- [ ] Do not skip these steps. Do not consider your task done until both are complete.

---

# What is lat.md?

Lat.md is the project's structured knowledge graph for architecture, design decisions, behavior, and tests.

The graph lives in `lat.md/` as cross-linked Markdown describing **what** the project does and **why**. Use it to ground work in actual architecture, and keep it a focused snapshot of the current implemented state rather than a journal or changelog.

Project-specific lat documentation belongs in `lat.md/`. Do not modify this generated instruction file or a generated `lat-md` `SKILL.md` to record project guidance: both are owned by lat tooling and may be replaced by a later `lat init`.

# Commands

Use these commands to navigate and validate the project knowledge graph.

```bash
lat locate "Section Name"      # find a section by name (exact, fuzzy)
lat refs "file#Section"        # find what references a section
lat search "natural language"  # semantic search across all sections
lat external show <handle>      # inspect a pinned external source before cloning it
lat check                      # run full graph and documentation validation
```

Run `lat --help` when in doubt about available commands or options.

If `lat search` fails because no API key is configured, explain to the user that semantic search requires a key provided via `LAT_LLM_KEY` (direct value), `LAT_LLM_KEY_FILE` (path to key file), or `LAT_LLM_KEY_HELPER` (command that prints the key). Supported key prefixes: `sk-...` (OpenAI) or `vck_...` (Vercel). If the user doesn't want to set it up, use `lat locate` for direct lookups instead.

# Syntax primer

Lat uses stable section ids, wiki links, source links, and code references to connect documentation with implementation.

- **Section ids**: `lat.md/path/to/file#Heading#SubHeading` — full form uses project-root-relative path (e.g. `lat.md/tests/search#RAG Replay Tests`). Short form uses bare file name when unique (e.g. `search#RAG Replay Tests`, `cli#search#Indexing`).
- **Wiki links**: `[[target]]` or `[[target|alias]]` — cross-references between sections. Can also reference repository paths or source code: `[[schema.sql]]`, `[[src/components]]`, `[[src/foo.ts#myFunction]]`.
- **Link specificity**: When documenting implemented behavior, prefer the narrowest relevant source-symbol link over a whole-file link. Use whole-file or directory links when discussing the module or resource as a whole, or when no supported symbol represents the target. If prose names a symbol, link that symbol directly.
- **Repository path links**: Wiki links without a `#` fragment may target any existing file or directory inside the project. Unsupported formats validate but cannot be opened by Lat; fragments require a `lat.md/` section or supported source file.
- **Source code links**: Wiki links in `lat.md/` files can reference functions, classes, constants, and methods in supported source files. Use the full path: `[[src/config.ts#getConfigDir]]`, `[[src/server.ts#App#listen]]` (class method), `[[lib/utils.py#parse_args]]`, `[[src/lib.rs#Greeter#greet]]` (Rust impl method), `[[src/app.go#Greeter#Greet]]` (Go method), `[[src/app.h#Greeter]]` (C struct). When prose names an implementation symbol or a behavior governed by one, link the symbol instead of using a bare code span or copying its literal value. Prefer `[[src/config.ts#DEFAULT_TIMEOUT]]` (or an aliased form) over a bare identifier or copied value. `lat check` validates these exist.
- **Code refs**: `// @lat: [[section-id]]` (JS/TS/Rust/Go/C/PHP) or `# @lat: [[section-id]]` (Python/PHP) — ties source code to concepts

# Diagrams

Default to prose. Reserve Mermaid diagrams for concepts involving more than seven interacting subjects (such as components, states, or stages) with complex sequencing, branching, or dependencies that prose alone makes hard to follow.

The subject count alone does not justify a diagram; omit diagrams for simple sequences or relationships that a short paragraph or list explains clearly. A diagram should give users and later agents an overview of the interactions.

Keep each diagram focused on one process, use readable labels, and explain the important decisions in surrounding prose with precise source-symbol links. Prefer a small overview or several focused diagrams over one dense diagram. Use fenced `mermaid` blocks and run `lat check` to validate syntax and readability.

# Test specs

Key tests can be described as sections in `lat.md/` files (e.g. `tests.md`). Add frontmatter to require that every leaf section is referenced by a `// @lat:` or `# @lat:` comment in test code:

```markdown
---
lat:
  require-code-mention: true
---
# Tests

Authentication and authorization test specifications.

## User login

Verify credential validation and error handling for the login endpoint.

### Rejects expired tokens
Tokens past their expiry timestamp are rejected with 401, even if otherwise valid.

### Handles missing password
Login request without a password field returns 400 with a descriptive error.
```

Every section MUST have a description — at least one sentence explaining what the test verifies and why. Empty sections with just a heading are not acceptable. (This is a specific case of the general leading paragraph rule below.)

Each test in code should reference its spec with exactly one comment placed next to the relevant test — not at the top of the file:

```python
# @lat: [[tests#User login#Rejects expired tokens]]
def test_rejects_expired_tokens():
    ...

# @lat: [[tests#User login#Handles missing password]]
def test_handles_missing_password():
    ...
```

Do not duplicate refs. One `@lat:` comment per spec section, placed at the test that covers it. `lat check` will flag any spec section not covered by a code reference, and any code reference pointing to a nonexistent section.

# Section structure

Concise opening paragraphs give every section a stable overview for validation and discovery.

Every section in `lat.md/` **must** have a leading paragraph — at least one sentence immediately after the heading, before any child headings or other block content. The first paragraph must be ≤250 characters (excluding `[[wiki link]]` content). This paragraph serves as the section's overview and is used in search results, command output, and RAG context — keeping it concise guarantees the section's essence is always captured.

```markdown
# Good Section

Brief overview of what this section documents and why it matters.

More detail can go in subsequent paragraphs, code blocks, or lists.

## Child heading

Details about this child topic.
```

```markdown
# Bad Section

## Child heading

Details about this child topic.
```

The second example is invalid because `Bad Section` has no leading paragraph. `lat check` validates this rule and reports errors for missing or overly long leading paragraphs.
%% lat:end %%
