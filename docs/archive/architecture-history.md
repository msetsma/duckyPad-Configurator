# Archive: history from docs/architecture.md

Moved out of [docs/architecture.md](../architecture.md) on 2026-12-03. History of finished work, not current guidance.

## History of `tk_gui` (section 1.2)

History: until step L5b all of this was in `duckypad_config.py`. At `e8d5d58` that file was 2142 lines and built the whole window at import, in the order `start_gui` now keeps. Compile, serialize, key-slot mapping and zip import/export moved out in step S2, the sync and device I/O in S3, Connect in 7.6, Save and the firmware gate in 7.7, the dialogs and the header window in 7.8, the frames in 7.9a to 7.9e and the window build in 7.10. The module globals `root`, `on_press_release_rb_var`, `THEME`, `default_button_color`, the frame records and the rebound widget names went in 7.10.

## History of the import web (section 2)

History of the import web: refactor step S1 (commit `7082544`) removed every star import from the app modules. It also broke the `hid_op` <-> `my_compare` cycle by moving the dispatcher `duckypad_file_sync` to `file_sync`. S3 replaced `my_compare` with `sync_plan` and `sync_exec`, and step L1d split the tree reads out of `sync_plan` into `sync_scan`, so the sync imports now run `file_sync -> sync_exec -> hid_op` and `file_sync -> sync_scan -> sync_plan`. Step L1b split `shared` into `dp_constants`, `file_op`, `web_links`, `app_bootstrap` and what is left in `shared`, and moved the HID opcodes to `hid_transport`, `make_final_script` to `compile_service`, `rgb_to_hex` and `edit_header_button_name` to `ui_text` and `ui_print` to `progress_report`. Step L1c split the readers out of `duck_objs` into `profile_reader`. Step L2 moved twelve modules into `dpconfig.domain` with `git mv`, rewrote every importer to the qualified name, and moved `SyncPlan` from `file_sync` to `sync_plan`, so `save_flow` and `ui_ports` no longer import `file_sync`. Step L3 moved nineteen modules into `dpconfig.adapters` the same way (a pure `git mv`; `shared` is byte-identical) and rewrote every importer; no import edge changed, so the graphs above (in architecture.md section 2) only gained the `src/dpconfig/adapters/*.py` glob. Step L4a moved thirteen modules into `dpconfig.service_layer` with `git mv` and rewrote every importer; the one edge that changed is `file_sync -> shared`, which is gone because `delete_path` is injected. Step L4b split the model fields out of `AppState` into `session.Session` and injected the profile-file, backup and import calls into `connect_flow` and `save_flow`, so their edges to `device_backup`, `profile_transfer` and `app_state` are gone and `duckypad_config` gained edges to `profile_store` and `device_backup`. Step L5a moved twenty modules into `dpconfig.entrypoints.tk` with `git mv` and rewrote every importer; `fw_gate -> ui_text` became `fw_gate -> update_label`, and the GUI gets `ui_print` from `status_print` instead of `progress_report`. Step L5b moved every edge of `duckypad_config` to `tk_gui`; the shim imports only `tk_gui`.

## 4.2 Compiler state (per compile since step 3)

The compiler kept three module globals until refactor step 3. They are gone; each compile now keeps its state in its own objects:

| Was a global | Now | Effect |
|---|---|---|
| `global_context_dict` (`dsvm_make_bytecode`) | the compile's `rdict`, handed to `make_dsb_no_exception` through a per-call holder (`_make_dsb`) | The error line of an exception comes from this compile; before preprocessing finished it is 0 (B28 fixed). |
| `print_asm` (`dsvm_make_bytecode`) | `rdict['print_asm']` (from `should_print`) | Debug listings print only when asked; other diagnostics go to `logging` (B46, compiler part). |
| `already_imported_header_set` (`dsvm_preprocessor`) | a local set in `dsvm_preprocessor.run_all`, passed to `get_import_lineobjs` | Each `USE_*` import is spliced once per compile. |

`make_dsb_with_exception` also deep-copies the import dict it is given, so callers may pass the same dict to several compiles (B2 holds inside the compiler too). Labels are numbered per compile (`ctx_dict['label_count']`).

## Inline history notes (sentence-level pass, 2026-12-03)

### Architecture (introduction)

- ; line numbers appear only for history and are at `e8d5d58`
- : step 7 (UI split) is done through 7.11, 7.12 is done in part (the rest of B12, and B69), and step L (layered layout) is done

### 1.1 Rules that hold across the modules

- (step 8.1) *(at: after `ui_input_lock`)*
- (step L) *(at: in the heading **Package layout (step L).**)*
- How the modules got here is in [step-l-layered-layout-plan.md](step-l-layered-layout-plan.md).
- (step L6)
- (F2 preparation) *(at: in the heading **Where toolkit-neutral UI code goes (F2 preparation).**)*
- (refactor step S1)
- Tests pin the splits of the layered-layout steps:
- (the model-only modules no longer import `hid` or `hid_common`)

### 1.2 Entry point: `duckypad_config` and `tk_gui`

- (step L5b)
- (its leftover `<<<<<<< HEAD` merge marker was removed in step 2, B25)
- it was `'4.0.2'` before B25;
- , step 8.5 *(at: after the stdlib fetch on a daemon thread)*
- , step 8.1 *(at: after `ui_input_lock.guard_close`)*
- , step 8.5 *(at: after `APP_STATE.background.apply_finished`)*
- (step 8.3) *(at: after the 0.75 s syntax-check delay)*
- , since F2 preparation slice 3
- since step 8.4 *(at: before "it wraps `msc_wait()`")*
- since step 8.4 *(at: before "it wraps `fw_gate_ports()`")*
- step 8.1, *(at: in **Exclusive operations (step 8.1, B11).**)*
- Since step 8.3
- Since step 8.5
- since step 8.4 *(at: after "`RESOURCE_LINKS` is in `web_links`")*
- (step 8.1) *(at: after "they do nothing while an operation runs")*
- `start_gui` builds the window in the same order as the old `duckypad_config.py` at `e8d5d58`.

### 1.3 `dpconfig.entrypoints.tk`: Tk modules

- in the old order *(at: now "in this order")*
- Since step 8.1 *(at: before `guard_callbacks`)*
- , where the old code built them
- the three old `root.update()` points *(at: `ui_key_config`)*
- the four old `root.update()` points *(at: `ui_script_editor`)*
- where the old code built it
- (the old `key_button_list`)
- the old asymmetry between reset and load, plan §5 item 9 *(at: plan: [step7-ui-split-plan.md](step7-ui-split-plan.md))*
- since step 8.4 *(at: after "The wait for the Pro's drive is `drive_wait`")*
- (F2 preparation slice 2, from `web_links`)
- step 8.1, *(at: `ui_input_lock`)*
- , step 8.6 *(at: after `BUSY_CURSOR` `watch`)*

### 1.4 `dpconfig.entrypoints.tk`: Tk-free support

- were here until F2 preparation slice 1 and
- (step L5a; in `progress_report` before) *(at: `status_print`)*

### 1.4.1 `dpconfig.entrypoints.common`: entrypoint code without Tk

- (F2 preparation slice 2; from `dpconfig.entrypoints.tk`.)
- (F2 preparation slice 3, from `tk_gui`) *(at: `device_wiring`)*
- ; in `tk_gui` until step 8.4
- (step 8.3) *(at: after `end_process()`)*
- (step 8.3, moved out of `tk_gui`)

### 1.5 `dpconfig.service_layer`: use cases

- moved here from `entrypoints/tk` in F2 preparation slice 1,
- (step L4b) *(at: after "take the `session.Session`")*
- They were moved from `duckypad_config.py` like the four UI flows.
- , step 8.2 *(at: after "with `SaveDeps.pump` after each")*
- B18 fixed
- B12 fixed *(at: `import_profile`)*
- ; in `device_backup` until step L4b
- (step L4b) *(at: after "only through `SaveDeps`")*
- (step 8.4) *(at: `save_click` catches `EjectTimeoutError`)*
- (step 8.4; in `ui_dialogs` before) *(at: `drive_wait`)*
- ; toolkit-neutral since F2 preparation slice 4, `config`, `bind` and `unbind` before
- step 8.2: *(at: `SaveDeps.pump`)*
- and since step L4b *(at: before `SaveDeps.write_tree`)*
- (step L4b) *(at: `session`)*
- (step L5a; in `ui_text` before) *(at: `update_label`)*
- step 8.5: *(at: `app_checking_label`)*
- , step L4b *(at: `AppState.session`)*
- since step 8.1: *(at: `AppState.operation`)*
- since step 8.3: *(at: `AppState.jobs`)*
- since step 8.5: *(at: `AppState.background`)*
- step 8.1, *(at: `operation`)*
- steps 8.3 and 8.4, *(at: `offload`)*
- step 8.5, *(at: `startup_checks`)*
- (step 8.6) *(at: `finish_stdlib_fetch`)*
- B12 fixed *(at: `profile_list_flow`)*
- , as before *(at: `key_config_flow`)*
- B13 fixed *(at: `key_grid_flow`)*
- (F2 preparation slice 3, from `ui_input_lock.guard_close`)
- (step 8.3) *(at: `close_flow`, "While a worker job runs")*
- (F2 preparation slice 3, from `tk_gui.save_and_zip`)
- (step 8.5) *(at: `export_flow`, "the running stdlib fetch first")*
- (F2 preparation slice 3, from `ui_header_editor.HeaderEditor.check` and `ui_pending_edits`)
- step 8.5, *(at: `background`)*
- (step 8.6) *(at: `BackgroundCalls.is_running`)*
- step 8.3, *(at: `worker`)*
- B2 fixed *(at: `compile_save_listing`)*
- B5 and B48 fixed
- , step 8.2 *(at: `after_key`)*
- B38 fixed
- B121 fixed
- B21 fixed
- (step L4a) *(at: `refresh_hid_mirror`)*

### 1.6 `dpconfig.adapters`: files, device, network, console

- , as `print` did (B46, fixed)
- B26 fixed *(at: `profile_reader.load_profile`)*
- B34 fixed
- (`profile_reader` before step L3)
- B77 fixed
- B78 fixed
- B97 fixed
- since step 8.6 *(at: `apply_ops_msc` progress line)*
- History: at `e8d5d58` it also held `DP_MODEL_*` and the `dp_type` class (`hid_common.py:110-132`), now in `device_model`.
- , step 8.4 *(at: `eject_drive`)*
- (its `ABS` no longer reads the undefined `_UNSIGNED_MATH`, B33 fixed)
- B111 fixed

### 1.7 `dpconfig.domain`: model and rules

- ; B100 fixed: the test-only `add_key_if_doesnt_exist` is deleted
- B35 fixed *(at: `duck_objs`)*
- B26 and B87 fixed
- , which moved here from `file_sync` in step L2
- (step 8.4) *(at: `EjectTimeoutError` in the hierarchy)*
- The class was `hid_common.dp_type`; it was renamed for the gate's N801 rule, and
- , so console output is unchanged

### 1.9 Packaging and other files

- (B91, fixed)

### 3. Runtime model

- (step 8.1) *(at: "The close guard goes in right after `WINDOW.fill`")*
- History: until step 7.10 all of this ran at import, in the same order; at `e8d5d58` `THIS_DUCKYPAD = dp_type()` came before the environment reads and `this_global_setting` after them, and `profile_list`, `skipped_on_load` and `dp_root_folder_path` came after `Tk()`.
- Since step 8.5 (B20) the startup stdlib fetch
- Since step 8.3 ([step8-concurrency-plan.md](step8-concurrency-plan.md))
- Since step 8.4 it also runs
- Since then also Connect's
- , step 8.2 *(at: after `SaveDeps.pump`)*
- (step 8.6) *(at: after "Compiling...")*
- Until step 8.1 a click could therefore start Save, Connect or Remove in the middle of an operation (B11). Now three layers contain it:
- (step 8.3) *(at: close guard asks while a worker job runs)*
- (step 8.3) *(at: "While no operation runs", `repeat_func`)*
- (step 8.5) *(at: "the startup results that have arrived")*
- The step 7.1 AST extractor `gui_glue_extract.py` was deleted in step 7.7.

### 3.1 Save

- , step 8.5 *(at: after `startup_checks.finish_stdlib_fetch`)*
- (step 8.4) *(at: "An `EjectTimeoutError` sets")*

### 4.1 `tk_gui` module globals

- , step L4b *(at: `APP_STATE.session`)*
- It replaced the globals `THIS_DUCKYPAD`, `this_global_setting`, `profile_list`, `dp_root_folder_path`, `skipped_on_load` (step 7.5a) and the UI globals listed below (step 7.5b).
- ; was `THIS_DUCKYPAD`
- ; was `this_global_setting`
- B35 fixed *(at: `APP_STATE.session.settings`)*
- (was `profile_list`)
- (was `dp_root_folder_path`)
- (was `selected_key`)
- , as `key_button_list[None]` did
- (was `last_rgb`)
- ; was `drag_source_button_index`, `drag_destination_button_index`
- ; was `last_textbox_edit`, `last_check_syntax_listing`
- (was `current_selected_expansion_module`)
- ; was `is_halfstep_warning_shown`, `is_onrelease_warning_shown`
- (step 8.3) *(at: `APP_STATE.jobs`)*
- (step 8.5) *(at: `APP_STATE.jobs` notes)*
- (step 8.5) *(at: `APP_STATE.background`)*
- (step 8.1) *(at: `APP_STATE.operation`)*
