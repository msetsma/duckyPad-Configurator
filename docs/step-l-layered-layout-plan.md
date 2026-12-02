# Step L (layered package layout): plan

Written 2026-12-01 at `30f1b91` (step 7 done through 7.7). Line numbers cite that commit. Nothing in this plan is implemented yet. Each slice is one PR.

**Owner decision (2026-12-01):** the app moves to the layered ("hexagonal", ports and adapters) layout of *Architecture Patterns with Python* (Percival and Gregory, "Cosmic Python"). This **reverses** [step7-ui-split-plan.md](step7-ui-split-plan.md) §1 ("Every module sits flat in `src/`") and §4 item 7 (flat `ui_*.py`, no subpackage). That decision was technical: its two reasons were `_zip_source.py`'s `_*` exclusion and the non-recursive glob in `test_text_open_guard.py`. Slice L0 removes both.

**Status:** L0 done (branch `refactor/next-refactor-step`). L1a done (branch `refactor/step-l1a-device-model`): `DP_MODEL_OG_DUCKYPAD`, `DP_MODEL_DUCKYPAD_PRO` and the device record moved to the new hid-free module `src/device_model.py`, and the record is now the class `DuckyPadDevice` (see the L1a row in §4). L1b done (branch `refactor/step-l1b-split-shared`): `shared` split into `dp_constants`, `file_op`, `web_links` and `app_bootstrap`, with four helpers moved into existing modules; `shared` keeps the app-data paths and the file, zip and folder helpers (see the `shared.py` row in §3 and the L1a-d row in §4). L1c done (branch `refactor/step-l1c-split-duck-objs`): `duck_objs` keeps only the model classes; the file readers moved to the new module `src/profile_reader.py` (see the `duck_objs.py` row in §3 and the L1a-d row in §4). Step L started 2026-12-01; the owner decided §6 questions 1, 2, 6 and 8 then, and the L0 gate probe answered 7 (see §6). The others are still open.

## 1. Target layout

The Cosmic Python template uses one package with four folders. Low-level details (files, HID, network, Tk) depend on the domain and the service layer, never the reverse, so the domain can be unit-tested without I/O.

```
src/
  duckypad_config.py        PyInstaller entry shim: changelog, THIS_VERSION_NUMBER, main() call
  dsvm_*.py                 vendored compiler, stays flat (see §3)
  _build_*.py, _zip_source.py, requirements*.txt, _icon.*
  <pkg>/
    __init__.py             empty: no eager imports
    domain/                 business rules and records; no I/O
    adapters/               files, profile trees, HID, MSC, network, logging
    service_layer/          use cases (Connect, Save, import, export, compile) and their ports
    entrypoints/
      tk/                   the Tk GUI, its presentation tables and the bootstrap that wires ports
```

| Cosmic Python folder | Role here |
|---|---|
| `domain/` | Profile and key model, `config.txt` grammar, slot tables, firmware window, sync-op planning rules, error hierarchy. |
| `adapters/` | Profile tree repository (load and write), zip import/export, HID transport and device ops, MSC drive lookup, sync executors, HTTP fetch, stdlib cache, text I/O. |
| `service_layer/` | `connect_flow`, `save_flow`, `fw_gate`, `compile_service`, `file_sync`, and the Protocol ports in today's `ui_ports`. |
| `entrypoints/` | The Tk GUI today. Later: F4 MCP server (`entrypoints/mcp`), F2 new UI. |

### What to adopt and what not to

- **Adopt:** the four layers; the dependency rule, enforced by a test; Protocol ports at the service-layer boundary (`ui_ports` already is one); fakes over mocks (`connect_fakes`, `save_fakes` and the fake HID transport already are); one bootstrap that wires real adapters (`connect_ports()`, `save_ports()` and `fw_gate_ports()` already do this by hand).
- **The repository** is the profile tree: the local folder, the backup tree, the Pro's MSC drive and the 2020's `hid_dump/` mirror are all the same file layout ([data-model.md](data-model.md)). The device itself is not a repository: the 2020 is read by dumping it to `hid_dump/` first.
- **Save is not a unit of work.** MSC copies and HID file ops cannot be rolled back (and B56 swallows some MSC delete errors). The device backup (`device_backup`, B4) is the safety net. Do not model Save as a transaction.
- **Do not adopt:** an ORM (there is no database; the firmware fixes the file format), a message bus, domain events, commands and handlers, CQRS, or aggregate version numbers. The app is one user, one process and one Tk thread. Step 8 needs one worker polled through `root.after`, not a bus.

## 2. Where it goes in the roadmap

Step L is its own step **after 7.11 and before step 8**. It is not renumbered as step 8, because many docs cite "step 8" (B11, B56, the step 5 and 6 rows).

- Every remaining 7.x slice (7.8, 7.9a-e, 7.10) creates `ui_*` modules and rewrites `duckypad_config.py` imports. Moving files during those slices touches the same import blocks twice.
- Before 7.10, `duckypad_config.py` builds the GUI at import time, and tests exec it by path (`tests/ui/snapshot_runner.py:36-38`, `tests/ui/handler_runner.py:51-53`, `tests/profile/test_connect_flow.py:20-21`, `tests/profile/test_save_flow.py:29`). After 7.10 it can shrink to the entry shim in §1.
- 7.11 is the only planned slice that regenerates UI goldens (dp20 steps, B13). Keeping it out of step L gives step L a simple rule: **no step-L PR changes a golden.** The UI goldens record widget paths and `callback:<__name__>`, not module paths, so a pure move leaves all of them unchanged.
- Step 8 (worker), F2 (new UI) and F4 (MCP server) each add an entrypoint or a service-layer job. With the layers in place they land in their final home.
- If the owner picks a non-Tk UI for F2 before 7.8, drop 7.8 and 7.9a-e and run step L right after 7.10.
- 7.12 (optional bug fixes) does not depend on step L and can run on either side of it.

## 3. What blocks a pure move today

A move alone would only relabel files: the dependency rule does not hold yet. Slice L1 fixes this in the flat layout first.

**Mixed hub modules.** Most wrong-way edges come from four modules:

| Module | Problem | Split |
|---|---|---|
| `shared.py` | Import-time side effects: `os.environ["SSL_CERT_FILE"]` (line 5), a `print` (line 10), `app_save_path` from platformdirs (line 22). Mixes constants, `dp_file_op`, script helpers, filesystem helpers and URL opening (`open_url_safe` imports `tkinter.messagebox` lazily, line 32). | **Done in L1b.** Constants and the slot predicates to `dp_constants` (tags renamed `STDLIB_SOURCE_TAG_NO_SPACE` / `USER_HEADER_SOURCE_TAG_NO_SPACE`), `dp_file_op` to `file_op.DpFileOp` (its `str()` still starts `dp_file_op(`), URL opening and `open_stdlib_doc_url` (from `ds_stdlib`) to `web_links`, the certifi line and the NOTE print to `app_bootstrap.configure_process()`, which `duckypad_config` calls at import, still before any fetch. HID opcodes to `hid_transport`, `make_final_script` to `compile_service`, `rgb_to_hex` and `edit_header_button_name` to `ui_text`, `ui_print` to `progress_report`. `shared` keeps its name and the app-data paths and file, zip and folder helpers, byte for byte: they are on the Save and import path (B4, B39, data-loss risk), the gate would force rewrites of `delete_path` and B39 code if they were edited, and a rename in the same commit would fall under git's 50% similarity. They move to adapters with a pure `git mv` in L3. B70 lists the two gate-forced narrowings. |
| `hid_common.py` | Runs `import hid` at line 1, but also holds `DP_MODEL_*` and `dp_type`, which `key_layout`, `fw_window`, `profile_delete_confirm`, `connect_state`, `app_state`, `connect_flow`, `save_flow`, `ui_ports`, `check_update`, `file_sync` and `profile_store` import. | **Done in L1a.** `DP_MODEL_*` and `dp_type` moved to the domain device module `device_model.py` (the class is now `DuckyPadDevice`); scan, info query and RTC sync stay in `hid_common` for the adapters. |
| `duck_objs.py` | The model classes (`dp_key`, `dp_profile`, `dp_global_settings`) sit beside file readers (`load_from_path`, `get_script`, `build_profile*`, `read_profile_order_*`, through `text_io`). Six modules import it (`key_layout`, `compile_service`, `load_report`, `ui_text`, `connect_flow`, `app_state`) and so inherited `shared`'s side effects (until L1b: `duck_objs` now imports `dp_constants`, and `shared` no longer sets `SSL_CERT_FILE` or prints at import). | **Done in L1c.** `duck_objs` keeps only `dp_key`, `dp_profile` (`add_key_if_doesnt_exist`, `__str__`, `__init__`) and `dp_global_settings` and imports only `profile_codec` and `dp_constants`. The readers moved to `profile_reader.py` for the adapters profile repository, beside `profile_store.load_tree`: `get_script`, `read_profile_order_file`, `read_profile_order_skips`, `build_profile`, `import_profile_single`; the `dp_profile` methods `read_config`, `_apply_settings`, `load_from_path`, `_read_key_scripts`, `_leave_key_out` became module functions, and `load_from_path` became `load_profile(path)`, which returns a new profile. |
| `sync_plan.py` | The pure planner (op order, B4 protected paths, `op_rel_path`) sits beside filesystem diffing and MD5 hashing (`compare_dir`, `is_file_different`). | Planner and `SyncPlan` record to domain; the tree scan and hashing to adapters. |

**Other wrong-way edges.**
- `fw_window` imports `check_update` for `versiontuple`, which pulls in `http_fetch` and `requests`. Move the pure version logic to domain.
- `fw_gate` (service layer) imports `ui_text` (presentation) for the update-label text and colours.
- `connect_flow` and `save_flow` import concrete adapters (`profile_store`, `device_backup`, `profile_transfer`) instead of taking them through `ConnectDeps` / `SaveDeps`. `ui_ports` imports `SyncPlan` from the concrete `file_sync`.
- `profile_delete_confirm` (line 95) and `stale_key_files` scan directories; they need listings passed in. `load_notice.SkippedOnLoad` (lines 64-87) is mutable session state, not a domain record. `load_report` mixes frozen records with `scan_load`.
- `ui_text` imports `profile_store` only for `clean_input`, a pure rule.

**Layout dependencies (tooling and tests).**

| Location | Problem | Fix |
|---|---|---|
| `src/_zip_source.py:7, 24-30` | Excludes `_*` with `7z -x!_*` (Windows) and `zip -x '_*'` (macOS, Linux). Checked in L0: neither drops a nested `__init__.py` or `_*.py`, but both zip nested `__pycache__` folders. Scrapes the version from cwd `duckypad_config.py`. | **Done in L0:** `EXCLUDED_TOP_LEVEL` names the top-level build files, `__pycache__` is excluded at any depth, `tests/test_zip_source.py` pins the argv. A real 7-Zip archive of `src/` has the same 65 entries as before. |
| `tests/test_text_open_guard.py:17-18` | Non-recursive `SRC.glob('*.py')`: after a move the B54 guard scans nothing and stays green. | `rglob`, same exclusions, plus a minimum module count. |
| `tests/ui/test_app_state.py:281` | Checks that INFO records of logger `'check_update'` stay hidden. Under a package the logger is `<pkg>....check_update`, so the test passes without checking anything. The same applies to every `getLogger(__name__)`: `check_update:38`, `dp20_dumpsd:34`, `ds_stdlib:39`, `duck_objs:12` (`profile_reader` since L1c), `hid_op:30`, `profile_store:53`, `sync_exec:30`. `console_log`'s fixed `'duckypad.console'` does not change. | Take the name from the module's logger object, not a literal. |
| All of `src/` and `tests/` | Every app module and about 84 test files import modules by bare name. | Rewrite to absolute package imports in the PR that moves each module. No compatibility alias modules: the gate forbids code that only tests use. |
| `tests/test_smoke.py` | `MODULES` lists flat names. | Qualified names, or discover them with `pkgutil`. |
| `tests/ui/port_wiring_runner.py:40,46,58,59,87`, `tests/ui/handler_runner.py:315,348` | `sys.modules['hid_op']` and similar lookups by bare name. | Qualified names (fails loudly if missed). |
| `tests/ui/handler_runner.py:749,775`, `tests/ui/test_app_state_handlers.py:22,297` | Handler coverage counts calls whose `co_filename` is `src/duckypad_config.py`. | Accept the set of entrypoint files. |
| `tests/services/test_ds_stdlib_inject.py:22,71`, `tests/ui/test_ui_layout.py:23,191`, `tests/ui/test_app_state_ui_fields.py:23-26`, `tests/ui/test_app_state.py:27` | AST guards over hard-coded flat file paths. | One shared `tests/src_paths.py` helper. These fail loudly (`FileNotFoundError`), not silently. |
| `tests/profile/test_connect_flow.py:122-124`, `test_save_flow.py:232-234`, `tests/ui/test_app_state.py:261-263` | Subprocesses with `cwd=src` that import by bare name. | Qualified imports. |
| `tests/test_release_version.py:16-18, 79` | Reads `THIS_VERSION_NUMBER` and the changelog from `src/duckypad_config.py`. | Keep both in the entry shim, so nothing changes. |
| `src/_build_windows.py:29, 47-59`, `src/_build_mac_pyinstaller.py:28, 45-53` | Entry script and version scrape are cwd-relative `duckypad_config.py`. No `--add-data`, no `.spec`; only `--collect-all=certifi`. | Keep the shim as the entry. UNCERTAIN until checked: PyInstaller finds `src/<pkg>/` without `--paths` (the script directory is on `pathex`). Run the Windows build. |
| `src/dp20_dumpsd.py:62-63` | Joins `os.path.dirname(__file__)` with the dump path. Harmless while the path is absolute (`connect_flow.py:213` passes one). | Drop the join when the module moves. |
| `pyproject.toml:7` | `pythonpath = ["src", "tests"]`. | Keep `src` (src layout). Never add package subfolders to the path. |

**Vendored compiler.** The `dsvm_*` files use `from dsvm_common import *` and `import dsvm_preprocessor`, and `resources/_pull_dsvm.py:35` writes them into the cwd. They must stay byte-identical to the `msetsma/DuckStack` fork, so step L does not rewrite their imports. They stay flat in `src/`; the domain may import them. Compiler tests import them by bare name (`tests/compiler/compiler_harness.py:30`, `test_compiler_purity.py:15`, `test_nested_while.py:23`, `test_compiler_limits.py:14`) and keep working.

**The gate on moved files.** Probed in L0 (2026-12-01) with `git mv src/shared.py src/dpconfig/domain/shared.py`: the gate follows the rename, so a staged move reports nothing, and an edited moved file reports only the changed lines (both for `clean-python <path>` and `--staged`). A plain copy is reported wholesale. So legacy modules (`duck_objs`, `shared`, `hid_common`, `hid_op`) can move with `git mv` without a cleanup first; only the import lines a move rewrites must be clean. Always move with `git mv`, never delete and recreate.

## 4. Slices

Rules for every slice: no `tests/fixtures/` change; no UI golden change; no compatibility alias modules; every importer in `src/` and `tests/` updated in the same PR; the full suite and the `gui` snapshots green on Windows, macOS and Linux; never press Connect or Save with a device plugged in.

| ID | Scope | Tests | Risk |
|---|---|---|---|
| L0 | **Done.** Preparation, no moves. `_zip_source.py` excludes only the named top-level build files. `test_text_open_guard` scans recursively with a minimum count. `tests/src_paths.py` holds `SRC`, the GUI source paths and module discovery. `test_app_state.py:281` takes the logger name from the module. Probe the gate on one `git mv`. Add the layer-guard test (hand-written AST import scan, like the existing guards) with an empty contract. | Full suite and snapshots. A pure test of the zip exclude list. Each glob asserts a minimum count. | Low. The zip change affects the released source zip: compare one archive by hand. |
| L1a-d | Re-home in the flat layout, one PR each: (a) **done:** `DP_MODEL_*` and `dp_type` out of `hid_common` into `device_model.py`. The class is renamed `DuckyPadDevice` because the clean-python gate rejects a lowercase class name (N801) in a new file and ignores `# noqa`; its fields are unchanged and its `str()` still starts `dp_type(`, so console output is the same. No alias module; every importer in `src/` and `tests/` was updated, and `tests/test_device_model_imports.py` checks that the modules which only need the model numbers no longer import `hid` or `hid_common`; (b) **done:** split `shared` into `dp_constants` (domain constants and slot predicates), `file_op` (`DpFileOp`), `web_links` (URL opening) and `app_bootstrap` (`SSL_CERT_FILE` and the NOTE line), plus HID opcodes into `hid_transport`, `make_final_script` into `compile_service`, `rgb_to_hex` and `edit_header_button_name` into `ui_text` and `ui_print` into `progress_report`; `shared` keeps the paths and file helpers unchanged, and `tests/test_shared_split_imports.py` checks who imports `shared`, `app_bootstrap` and `web_links` and that importing a library module sets no `SSL_CERT_FILE` and prints nothing; (c) **done:** split `duck_objs` into the model (`dp_key`, `dp_profile`, `dp_global_settings`; imports only `profile_codec` and `dp_constants`) and the new module `profile_reader` (the file readers; `dp_profile.load_from_path` and its helpers became module functions, `load_profile(path)` returns a new profile). The gate forced `pathlib` in place of `os.path.join` / `listdir` / `basename`, and the `invalid profile folder:` `print` became a `console_log.console` line with the same stdout text. The reader warnings now log under `profile_reader`, not `duck_objs`. `load_report`, `profile_store` and `profile_transfer` import `profile_reader`, and `tests/test_duck_objs_split_imports.py` checks that `duck_objs` defines only the model and that only those three import `profile_reader`; (d) split `sync_plan` into planner and tree scan, and move the pure version logic out of `check_update`. Behaviour-preserving, but not a pure move. | Characterization suite, compiler and UI goldens unchanged; `test_port_wiring` and `test_smoke` updated. Grep every `monkeypatch.setattr(module, ...)` target per split: a patch can hit the old module while the code reads the new one. | Medium-low per PR. |
| L2 | Create `src/<pkg>/` and `domain/`. `git mv` the domain modules from §1. First layer contract, written with an `allowed` list (`tests/test_layer_contract.py`) so a still-flat adapter imported by bare name fails: the domain imports only the stdlib, its own layer and the flat `dsvm_*` modules; never `tkinter`, `hid`, `requests`, `platformdirs`, `webbrowser`, `subprocess` or `shared`. | Full suite and snapshots. Run the Windows PyInstaller build and launch it. | Low-medium. These are the most-imported modules. |
| L3 | `adapters/`: `text_io`, `profile_store`, `profile_transfer`, the readers from L1c, `hid_transport`, `hid_common`, `hid_op`, `dp20_dumpsd`, `scan_md5`, `sync_exec`, `device_backup`, `http_fetch`, `check_update`, `ds_stdlib`, `console_log`, the path and file helpers from L1b. Optional subfolders `device/`, `fs/`, `net/`. Contract: adapters import domain only, never `service_layer`, `entrypoints` or `tkinter`. | Full suite and snapshots. Read-only hardware tests by hand (`DUCKYPAD_HW_TESTS=1`). Logger-name assertions updated. | Medium. `hid_op` has per-OS branches and `win32api` (`tests/device/test_drive.py:83`): test on all three OSes. |
| L4 | `service_layer/`: `compile_service`, `file_sync`, `connect_flow`, `save_flow`, `fw_gate`, `ui_ports` (as the ports module), `progress_report`, `connect_state`, the prompt-text modules (see §6). Concrete adapters reach the flows only through `ConnectDeps` / `SaveDeps`. `file_sync` still imports `shared.delete_path` (since L1b the only service-to-`shared` edge): inject it. | `tests/profile` unchanged apart from imports; `test_port_wiring`; snapshots. | Medium. `save_flow` carries the B4 order: review its import changes line by line. |
| L5 | `entrypoints/tk/`: the `ui_*` modules from 7.8-7.10, `ui_layout`, `ui_text`, `ui_theme`, `app_config`, URL opening, AppState's UI half (if split), and the port builders as a bootstrap module. `src/duckypad_config.py` becomes the entry shim. | Snapshots byte-identical; `test_release_version` unchanged; both PyInstaller builds launched (macOS per step 7 plan §4 item 8); `py_compile` and a short launch with no device plugged in. | Medium: startup order and the frozen entry. |
| L6 | Make the layer contracts complete and strict, with one negative test (a domain module that imports `tkinter` fails). Rewrite [architecture.md](architecture.md), the module list in `CLAUDE.md`, [tests/README.md](../tests/README.md), and mark step 7 plan §1 as superseded. | The guard and its negative test. | Low. Doc drift: `CLAUDE.md` names about 50 flat modules. |

## 5. Module map (target)

Mixed modules are listed where their larger part goes; L1 splits them first.

| Layer | Modules |
|---|---|
| domain | `domain_errors`, `script_text`, `profile_names` (B12 name-clash rule, added after `30f1b91`), `profile_codec`, `key_layout`, `fw_window`, the `duck_objs` model (split out in L1c), the `sync_plan` planner, `device_model` (`DuckyPadDevice`, was `dp_type`, and `DP_MODEL_*`; split out in L1a), `dp_constants` and `file_op` (`DpFileOp`; both split out of `shared` in L1b), the pure parts of `profile_delete_confirm`, `stale_key_files`, `load_report` (records) and `device_backup` (name rules) |
| service_layer | `compile_service`, `syntax_check` (B32 live-check compile and report, added after `30f1b91`), `file_sync`, `connect_flow`, `save_flow`, `fw_gate`, `ui_ports`, `progress_report` (with `ui_print` since L1b), `connect_state`, `load_notice` (`SkippedOnLoad` is session state), AppState's model half |
| adapters | `text_io`, `profile_store`, `profile_transfer`, `profile_reader` (the `duck_objs` readers until L1c), `load_report.scan_load`, `hid_transport` (with the HID opcodes since L1b), `hid_common`, `hid_op`, `dp20_dumpsd`, `scan_md5`, `sync_exec`, `device_backup`, `http_fetch`, `check_update`, `ds_stdlib`, `console_log`, `shared` (since L1b only the app-data paths and the file, zip and folder helpers) |
| entrypoints/tk | `duckypad_config` (shim), the 7.8-7.10 `ui_*` modules, `ui_layout`, `ui_text`, `ui_theme`, `app_config`, `web_links` and `app_bootstrap` (split out of `shared` in L1b), AppState's UI half, the port builders |
| flat in `src/` | `dsvm_*` (vendored), `_build_*`, `_zip_source` |

## 6. Open questions (decide when step L starts)

1. **Decided 2026-12-01: `dpconfig`** (`src/dpconfig/`). ~~Package name: `duckypad`, `dpconfig` or another?~~
2. **Decided 2026-12-01: the `dsvm_*` files stay flat in `src/`**, byte-identical to the fork.
3. Does the `sync_plan` planner go to domain (it owns the op records and the diff rule), with hashing split out in L1d?
4. Is AppState split into a session model (service layer, usable by F4) and Tk UI state (entrypoint), or does it move whole into `entrypoints/tk` for now?
5. Where does dialog text go (`load_notice`, `profile_delete_confirm`, `stale_key_files`, `connect_prompts`): the service layer beside the use cases that ask, or an entrypoint messages module?
6. **Decided 2026-12-01: a hand-written AST test**, `tests/test_layer_contract.py` (added in L0 with an empty `CONTRACTS`).
7. **Answered by the L0 probe: no extra slice.** The gate does not flag a `git mv` wholesale (§3).
8. **Decided 2026-12-01: dotted names are fine**; modules keep `getLogger(__name__)` and tests read the name from the module's logger (`test_app_state.py`, L0).
9. For F4: may the MCP entrypoint write to a device, or only to local folders? This decides whether `save_flow` later needs a non-interactive plan/commit split. Step L should leave room for it but not build it.
10. macOS build per slice: the owner's Mac or a one-off CI job (step 7 plan §4 item 8)?
11. **Decided 2026-12-02: B70 accepted** (`docs/tech-debt.md`). The step L1b split narrowed two UI-only error paths because the gate rejects the old code: `web_links.open_url_safe`'s root dialog catches only `ImportError`, `TclError`, `RuntimeError`, and `ui_text.rgb_to_hex` raises `ValueError` on a malformed tuple. Both are pinned by tests.
12. **Decided 2026-12-02: B71 accepted, kept open** (`docs/tech-debt.md`). The step L1c split builds the load paths with `pathlib` because the gate rejects `os.path.join`, so on Windows the B65 dialog and the loader's log lines show native separators instead of a mixed path. B71 stays in the bug list so it can be fixed later.
