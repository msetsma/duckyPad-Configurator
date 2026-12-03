# Archive: history from tests/README.md

Moved out of [tests/README.md](../../tests/README.md) on 2026-12-03. History of finished work, not current guidance.

## Suites: `test_smoke.py` row (original row)

| File | What it checks | How |
|---|---|---|
| `test_smoke.py` | The non-GUI app modules in its `MODULES` list (legacy, the step L1a `device_model`, the step L1b `dp_constants`, `file_op`, `web_links`, `app_bootstrap`, the step L1c `profile_reader`, the step L1d `sync_scan` and `version_order`, S2 services, S3 device/sync, the later Tk-free services, the step 7.3/7.4 UI helpers and the step 7.6 `ui_ports` and `connect_flow`, the step 7.7 `save_flow` and `fw_gate`, the step 7.9b `profile_list_flow`, the step 7.9c `script_editor_flow`, the step 7.9d `key_config_flow`, the step 7.9e `key_grid_flow`, the step 7.10 `ui_app`; since step L2 the domain modules by their `dpconfig.domain.` names, since step L3 the adapter modules by their `dpconfig.adapters.` names, and since step L4a the service modules by their `dpconfig.service_layer.` names, `dropped_keys`, `syntax_check`, `session` (L4b), `update_label` (L5a), `drive_wait` (8.4) and `background` (8.5) included, and since step L5a the GUI modules by their `dpconfig.entrypoints.tk.` names (`status_print` included), since F2 preparation slice 1 `key_slots` as a domain module and the moved flows and helpers by their `dpconfig.service_layer.` names, and since slice 2 `web_links`, `app_bootstrap` and `backup_folder` by their `dpconfig.entrypoints.common.` names, and the slice 3 modules `device_wiring`, `close_flow`, `export_flow` and `header_check`; not listed: `hid_transport`, `script_text`, `app_state`, `console_log`, `profile_names`, and the Tk modules `ui_widgets`, `ui_dialogs`, `ui_header_editor`, `ui_dashboard`, `ui_profiles`, `ui_script_editor`, `ui_key_config`, `ui_key_grid`, `tk_gui` and `duckypad_config`) import cleanly in the sandbox, and app data is sandboxed | `importlib.import_module` per module |

## Goldens are the single reference

(Until the S2/S3 refactor was settled, a frozen copy of the GUI's pre-refactor load/save code, `legacy_oracle.py`, was also run side by side with the services. Before it was removed, every edge case it covered was pinned in a golden of its own, generated from the real services and checked to equal the oracle's output: `profile/goldens/scenarios/`, `import/`, `export_selection/` and `helpers/`.)

## Mutation-found edge cases

A mutation-testing audit (2026-12-01) planted 4703 single-site bugs in `src/` and recorded which tests fail. Line coverage was near 100%, but 22% of the bugs went unnoticed. The tests below exist to catch the ones that were real gaps, and each was checked to fail with its planted bug in place and pass on the real code. The audit also removed tests that caught no bug other tests did not already catch (constants compared with their own literal, harness-only checks, duplicated golden inputs, redundant parameters). After it, the suite catches 89% of the planted bugs.

## Mutation-found edge cases (fixed bugs)

The others are fixed, and their tests now lock the fixed form: a printf specifier with a non-ASCII digit is text (B62), an identity `DEFINE` no longer stops the other defines on its line (B58, `087`), an unreadable key file is left out of the model and protected from the sync (B57), `DEFINE X a//b//c` defines `X` as `a` (B59, `E072` now compiles), `CTRL !` presses Ctrl+`!` (B60, `E067` now compiles; the file name is kept), Save names the line of an unknown symbol (B63; `E084` still records the raw compiler exception), errors only Python's parser catches say `Unknown command or invalid syntax` without a trailing newline (B64, `E086`, `E065`, `E066`, `E053` and the three `B31_*` goldens changed in error text only; the `B31_*` scripts compile since B31 was fixed), a folder named `profile_info.txt` fails the load with an error dialog (B65), and a Connect that falls back to a folder drops the old device's `info_dict` (B66).

## GUI: Linux golden regeneration (2026-12-02)

The `linux` goldens were regenerated on 2026-12-02 from the CI artifact, with no change to the app code. The move to uv (PR #50) changed the Linux Python from the `actions/setup-python` build to uv's managed build, which bundles Tk 9.0.4 and finds only the core X fonts. Two values changed in each of the nine files, both on the script box: the `tabs` width, which the app measures from the font (16 to 12), and the right-click menu's `tearoff=0`, which is no longer listed because 0 is the Tk 9 default. They match uv's Python only; under a Python with Tk 8.6 the Linux snapshots fail on these two values.

## Inline history notes (sentence-level pass, 2026-12-03)

### Tests

- line numbers appear only for history and are at `e8d5d58`
- (of B57..B66, found by the mutation audit, B61 is closed as intended behaviour). Bugs fixed since the suite was written (step 2: B1, B2, B3, B5, B7, B17, B20 in part, B23, B25, B48, B53; step 3: B8, B28, B29, B46 in part; step 4: B26, B34, B55; step 5: B9, B10, B11 in part, B14, B15, B19 in part, B36, B47, B49; step 6: B20 in part, B46 in part; step 7.5a: B46 in part (GUI, `console_log`); B54 (`text_io`, `9b6ca72`); the data-loss pass: B4, B6; B12 for Save and Rename; B18; B32, B51; the bug sweep: B16, B21, B33, B35, B39, B44, B56, B57, B59, B60, B63, B64, B65, B66; B68; step 7.11: B13; step 7.12: the B12 rest (New, Duplicate, Import) and B69; step 8.5: B20, B111; compiler 2.0.2: B24, B27, B30, B31, B62, B130; see docs/tech-debt.md for the full status) are locked in their fixed form ... B70 (two error paths the step L1b split narrowed)

### Suites

- (`profile_reader` since step L1c, `duck_objs` before)
- ; B2, B3, B5 and B48 fixed in step 2, B26, B34 and B55 in step 4, B6 in the data-loss pass
- (B2, step 6, `test_compile_imports_once.py`)
- (step 7.6, `test_connect_flow.py`)
- (B77, B78, fixed, `test_tree_write_errors.py`)
- (B68, fixed, `test_nameless_key_save.py`;
- and the step 7.9b profile-list edits
- the `# B12` tests of the step 7.12 fix (New
- and the step 7.9c script editor
- (B67, fixed)
- and the step 7.9d key config
- and the step 7.9e key grid
- the real `save_flow` (step 7.7) over
- the real `connect_flow` (step 7.6) over
- covers the step 7.7 seams
- its console traceback and `TypeError` propagating since the B18 fix,
- ; F2 preparation slice 3 over the same kind of fakes:
- (the step 7.1 AST extractor `gui_glue_extract.py` and its stub-liveness checks were deleted in 7.7) ... `skipped_on_load`; step L4b)
- (step L1d, `test_sync_plan_pure.py`)
- `sync_scan` (since step L1d the tree reads
- a real child process (step 8.4),
- (`test_shared_*.py`; since step L1b `test_shared_helpers.py` also
- `test_web_link_wrappers.py`; renamed from `test_shared_urls.py` / `test_shared_url_wrappers.py` in step L1b)
- (B20, step 6: `test_check_update_inject.py`
- (`test_drive_wait.py`, in `ui/test_ui_dialogs.py` until step 8.4)
- (`gui` marker, step 7.2; see GUI below)
- the step 7.3 pure helpers (`app_config`, `ui_theme`, `fw_window`, `ui_text`, since step L5a also `update_label`)
- the step 7.4 `ui_layout` tables
- the step 7.11 `key_slots.visible_slots` table
- `AppState` (step 7.5a): `test_app_state.py` (AST guard that no retired global name appears in any code of `duckypad_config`, `tk_gui` or, since step 7.6, `connect_flow` (since 7.7 also `save_flow` and `fw_gate`):
- `session.Session` (step L4b) and `console_log.console`
- `port_wiring_runner.py` (step 7.7: builds the real GUI
- reads the model and, since step 7.5b, the UI fields back
- `test_app_state_ui_fields.py` (step 7.5b: AST guard that no `global` statement, retired UI global or module-level loop is left in `duckypad_config`, `tk_gui`, `connect_flow`, `save_flow`, `fw_gate` or, since step 7.8, the three `ui_*` Tk modules (since step 7.9a also `ui_dashboard`, since step 7.9b `ui_profiles` and `profile_list_flow`, since step 7.9c `ui_script_editor` and `script_editor_flow`, since step 7.9d `ui_key_config` and `key_config_flow`, since step 7.9e `ui_key_grid` and `key_grid_flow`, which `test_app_state.py` scans too);
- the step 7.8 Tk modules on the `tk_root` fixture
- and, since step 7.9a, `test_ui_dashboard.py`
- and, since step 7.9b, `test_ui_profiles.py`
- and, since step 7.9c, `test_ui_script_editor.py`
- and, since step 7.9d, `test_ui_key_config.py`
- and, since step 7.9e, `test_ui_key_grid.py`
- and, since step 7.10, `test_ui_app.py`
- `header_editor_deps()`, and since step 7.9a the status port's
- `DASHBOARD_CALLBACKS`, and since step 7.9b every field of
- `TRANSFER_CALLBACKS`, and since step 7.9c every field of
- `SCRIPT_EDITOR_CALLBACKS`, and since step 7.9d every field of
- `KEY_CONFIG_CALLBACKS`, and since step 7.9e every field of
- (`profile_list_flow.` and, since 7.9c, `script_editor_flow.`, since 7.9d `key_config_flow.`, since 7.9e `key_grid_flow.`)
- `script_box_events` step (7.9c)
- `key_name_events` step (7.9d)
- `key_slot_events` step (7.9e)
- ; since step 7.9e the runner's steps live in `handler_steps_profiles.py` and `handler_steps_keys.py` (and, since 7.8, `header_editor_steps.py`), with
- Step-7 UI split moves
- Step L1a guard
- Step L1b guard
- (`dpconfig.entrypoints.tk`, since step L5a, and `dpconfig.entrypoints.common`)
- imports `tk_gui` (step L5b);
- `profile_reader` (since step L1c),
- Step L1c guard
- Step L1d guard
- `check_update` no longer defines
- Step 7.10:
- imports only `tk_gui` (step L5b),
- (`src_paths.app_modules()`, step L0)
- (helper, step L0)
- keep working when step L moves modules into `dpconfig/`
- (helper, step L2)
- likewise for `dpconfig.adapters` since step L3 `dpconfig.service_layer` since step L4a and `dpconfig.entrypoints.tk` since step L5a;
- Shared by the step L1 split guards
- Step L layer guard
- `test_flows_import_no_adapter_function` (L4b) pins
- (step L0)

### Port fakes and runners

- (the step 7.1 AST extractor `gui_glue_extract.py` was deleted in 7.7)
- the given fields replaced (step L4b), and
- (`connect_flow`, step 7.6)
- (`save_flow`, step 7.7)
- (`profile_list_flow`, step 7.9b)
- (`script_editor_flow`, step 7.9c)
- (`key_config_flow`, step 7.9d)
- (`key_grid_flow`, step 7.9e)
- `dpp_is_fw_compatible`, since 7.8 `export_profile_click` and `edit_header_button_click`, and since 7.9b-e the profile-list, script-editor, key-config and key-grid callbacks (since B75 most are flow functions
- Since 7.9e the runner's steps live in `handler_steps_profiles.py` and `handler_steps_keys.py` (the header steps, since 7.8, in `header_editor_steps.py`)
- ; since 7.10 they reach them through
- Step 8.1 (one operation at a time, B11; [step8-concurrency-plan.md](step8-concurrency-plan.md)) has these suites
- the busy cursor (step 8.6)
- are in `test_close_guard.py` since step 8.3)
- Since F2 preparation slice 3 the device, sync and file adapters
- Step 8.2 (the compile pumps after each key) adds `tests/profile/test_compile_pump.py`
- Step 8.3 (the worker) adds:
- a replaced `dump_sd` or device backup now runs on the worker
- Step 8.4 (the rest of the device calls on the worker) adds:
- Later also Connect's pause,
- the drive wait, moved from `tests/ui/test_ui_dialogs.py`.
- The runner no longer replaces `dpp_is_fw_compatible`;
- Step 8.5 (the startup network calls on daemon threads, B20; B111) adds:
- the status text during the wait (step 8.6),

### Goldens

- Since B54 the locale only picks

### Mutation-found edge cases

- (B57, fixed; `profile_reader.get_script` and `load_profile` since step L1c)
- (B65, fixed)
- Step L1d:
- (`shared.delete_path` is no longer used by the sync since B56)

### GUI

- builds nothing at import since step 7.10. Since step L5b it is the entry shim:
- Connect (step 7.6) through
- the export's temp save (step 7.7) through
- the profile-list edits (step 7.9b) through
- the script editor (step 7.9c) through
- the key config (step 7.9d) through
- span the frames (step 7.9e) through
- `status_line`; since step 7.8 also `export_profile_click`
- the step 7.8 Tk modules (`ui_widgets`, `ui_dialogs`, `ui_header_editor`) the step 7.9a `ui_dashboard`, the step 7.9b `ui_profiles`, the step 7.9c `ui_script_editor`, the step 7.9d `ui_key_config`, the step 7.9e `ui_key_grid` and the step 7.10 `ui_app` build
- (`ui/`, marker `gui`, step 7.2)
