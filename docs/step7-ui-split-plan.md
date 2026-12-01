# Step 7 (UI split): sliced plan

Written at `cd92169` (before slice 7.1). Line numbers cite `src/duckypad_config.py` at that commit. Each slice is one PR. Section 5 lists corrections from a completeness review; they override the text above them where they conflict.

The base is the risk-first plan, which both judges ranked highest. It takes these ideas from the others:

- From the testability-first plan: check every injected stub, including the four fixed ones, and add a `gui` marker with a withdrawn-root fixture.
- From the structure-first plan: the formulas for the layout tables, the `ui_*` naming rule, and splitting the Connect and Save flows into separate slices.

Every flaw the judges raised is fixed below. I checked these claims against the source at HEAD `cd92169`:

- **Glue stubs.** I ran an AST free-name scan of the three extracted glue sets. Every stub the tests inject today is a name the glue reads, so a strict liveness guard rejects nothing on day one. That includes `messagebox`, `filedialog`, `root` and `dp_root_folder_display` in the GLUE set, and `time` and `update_profile_display`.
- **Startup lines.** `root.after(500, repeat_func)` is at line 2140 and `root.mainloop()` at 2149. Line 2138 is the re-arm inside `repeat_func`.
- **`fetch_update` calls.** There are exactly two, at 316 and 1215.
- **Blind excepts.** `except Exception` is at 358, 365, 479, 891 and 1070. Bare `except:` is at 516, 1707 and 1711.
- **Console.** Both PyInstaller builds keep a console. `# --noconsole` is commented out in `_build_windows.py:42` and `_build_mac_pyinstaller.py:43`, and the app prints "This window prints debug information." at line 301. So `print()` output is visible to users, and swapping it for unconfigured `logging` would be a behaviour change.
- **Version scrape.** It is already guarded: `test_b25_build_scripts_scrape_the_version` requires exactly one scraped match, so one judge's "no guard exists" is wrong.
- **Anchor values.** Portrait slot 19 at scale 1 is (228, 250, 60, 50), not the (264, 256) the structure-first plan gave.
- **Venv.** A fresh checkout may have no `.venv`; the commands below create it.

---

## 1. End state

**Superseded after step 7 (owner decision 2026-12-01):** step L moves the modules into a layered package after 7.11; see [step-l-layered-layout-plan.md](step-l-layered-layout-plan.md). Step 7 itself still keeps the flat layout below.

Every module sits flat in `src/`. There is no subpackage, because `_zip_source.py` drops `_*` files (so a `gui/__init__.py` would be lost) and `test_text_open_guard.py:18` uses a non-recursive glob. No module name starts with `_`. All imports are static, which PyInstaller needs. Every module has `__all__`, typed signatures, fewer than 800 lines and functions under 50 lines.

**Tk-free modules** (listed in `tests/test_smoke.py` and unit-tested):

| Module | Responsibility |
|---|---|
| `app_config.py` | Frozen `AppConfig.from_env(Mapping)`: `ui_scale`, `msc_mountpoint`, `msc_timeout_s`. A bad value raises the same `ValueError` as today. Also `scale_px(size, scale) -> int` (truncates like today's `int()`). |
| `ui_theme.py` | Frozen `Theme.detect(is_dark: bool, platform: str)`: link, ok and text colours, `default_button_color` (grey on Linux), monospace font per platform. The caller passes in one `darkdetect.isDark()` result; this module never imports darkdetect. |
| `fw_window.py` | Per-model `(min, max)` table (`'3.0.0'..'3.10.0'`, exact). `FwStatus(IntEnum)` with values 0 to 3, unchanged. Pure `check(model, version)`. Model to display name and firmware URL table. |
| `ui_text.py` | Pure helpers: `clean_key_name_2lines`, `key_button_text`, `adapt_color` (threshold 145), `dp_info_str` (`dict.get` replaces the bare except, same strings), `script_text_for(key, on_release: bool)`, update-label text and colours (the `'black'`/`'orange'` literals stay; B41 stays open). |
| `ui_layout.py` | Frozen `Placement`/`Caption` records. Tables for portrait, landscape (53 px size unscaled, B42 kept), RE rows and captions, expansion channels (85×25 unscaled, the y offset of −2 kept), resource and dashboard buttons. `SLOT_ORDER` (0–19 grid, 20–25 RE, 26–35 spare, 36–67 expansion) is the only source of slot order. Later also holds `visible_slots(model)` for B13. |
| `app_state.py` | `AppState`: the one mutable session object, a plain slotted class. Fields: `device`, `settings`, `profiles`, `root_path`, `skipped_on_load`, `selected_key`, `last_rgb`, `drag` (frozen `DragState`, replaced on change), `expansion_page`, `notices` (frozen flags), `editor` (frozen `last_edit` and `last_listing`). Accessors `current_key(profile_index)` and similar. `duck_objs` profiles stay mutable; frozen records are an owner decision, see §4. |
| `ui_ports.py` | (7.6 added the Connect part, 7.7 `StatusLine.update`, `SaveDialogs`, `SaveDeps`/`SavePorts` and `FwGatePorts`; see the 7.6 and 7.7 notes) Protocols `Dialogs`, `StatusLine` (`set`, `get`, `update`) and `GridView` (`ui_reset`, `update_profile_display`, `enable_buttons`, `show_relf`, `hide_relf`, `select_first_profile`). Frozen `ConnectDeps`/`SaveDeps` records of device callables (scan, dump_sd, msc_drive, eject, sw_reset, sync_rtc, sleep, fw_compatible, pick). |
| `connect_flow.py` | The 9 Connect functions over `(state, ports)`. The B6 `finally`, B9 and B17 behaviour is unchanged. |
| `save_flow.py` | (done in 7.7, see its note) `save_click` and its 4 guardrails, plus `save_everything`, `make_backup_dir_name`, the status helper, `make_save_hooks(status, sleep)`, import, and `save_profile_to_temp_dir`. The B4 order is unchanged. `save_everything` and `make_backup_dir_name` stay injectable. |

**Tk modules** (`ui_*`). None builds widgets at import time, and each is imported only by `duckypad_config.py`/`ui_app.py` or by another `ui_*` module (never by a Tk-free module):

| Module | Responsibility |
|---|---|
| `ui_widgets.py` | (done in 7.8, see its note) Table-driven right-click menu (`except tkinter.TclError`). `make_slot_label(parent, handlers)` and `place_at`. No `render_status_label`: both update labels already share the Tk-free `fw_gate.show_update_label`. |
| `ui_dialogs.py` | (done in 7.8; the firmware prompts, model question and one-time notices stay plain `messagebox` calls) Device picker, export picker (B43 kept and tagged), firmware prompts, model question, MSC wait loop (pump and sleep injected), one-time info dialogs. Each takes a `parent`. Modality through `wait_window` is kept. |
| `ui_header_editor.py` | (done in 7.8 as `open_header_editor(parent, settings, deps)` and a `HeaderEditor` object) `HeaderEditor(parent, state, deps)`, including `stdlib_fetch_click`. That moves the `force_fetch=True` call here, so `GUI_SOURCES` gains this file. |
| `ui_dashboard.py` | (done in 7.9a, see its note) Connect, Save, Backups and Header buttons, the status line (implements `StatusLine`), the Resources and Updates frames. |
| `ui_profiles.py` | Listbox, up/down/remove/new/dupe/rename/import/export, colours, half-step, dim and kd checkboxes. Rename checks names with `profile_names.is_name_taken` (B12, case-insensitive); New, Duplicate and Import do not check yet: wiring them is the open rest of B12 (row 7.12), done in its own PR after 7.9b moves them here, since 7.9b itself changes no behaviour. |
| `ui_key_grid.py` | Onboard, RE, spare and expansion slots built from `ui_layout`; `slot_widgets` in `SLOT_ORDER`; drag and drop; rotate; expansion paging; `show_relf`/`hide_relf` (implements `GridView`). |
| `ui_key_config.py` | Name box, remove, colour, 3 option checkboxes. Each caller keeps its own clear variant (they differ today). |
| `ui_script_editor.py` | Script box, press/release tabs, debounce state, and `check_syntax` calling a Tk-free `syntax_check(listing, settings)` that `tests/compiler/compiler_harness.py` also uses. |
| `ui_session.py` | Enable/disable tables that keep today's asymmetry: `backup_button` and `edit_header_button` are only ever enabled, `key_name_textbox` only ever disabled. Also the `profile_lstbox` `place_forget`/re-`place` coupling. |
| `ui_app.py` | `build_app(root, state, config, theme, ports) -> App`. Builds the frames in today's order with the same `root.update()` points. Starts the repeat timer and keeps its after-id. |

**`duckypad_config.py`** (~250 lines) stays the PyInstaller entry. It holds:

- the imports;
- the changelog, still the first bare string, with no module docstring (`test_release_version._changelog`);
- `THIS_VERSION_NUMBER = '4.0.3'`, a single-quoted top-level `Assign` on one line;
- `main()`, which keeps today's order: env → theme → `ensure_dir` → banner → stdlib ensure, `ds_stdlib.fetch_update(..., timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)`, load → `Tk()` → `build_app` → update check → `mainloop`;
- `if __name__ == '__main__': main()`.

Network calls stay on the Tk thread. Threading belongs to step 8.

**Tests at the end:** `tests/profile/*` import `connect_flow` and `save_flow` directly, and `gui_glue_extract.py` is deleted. `tests/ui/` holds the table and unit tests, the `gui`-marked widget-tree snapshot and the frame tests.

---

## 2. Ordered slices

Each slice is one PR. "Snapshot" means the 7.2 widget-tree goldens. They live outside `tests/fixtures/`, which never changes.

| ID | Title | Scope | Tests | Behaviour change | Risk |
|---|---|---|---|---|---|
| 7.1 | Harden the glue harness | Tests only. Stub-liveness check on every injection (the fixed four included). Read-back guards: a name the test reads back must still be read or rebound by the glue. A `source` parameter on the extractor and loaders. `GUI_SOURCES` tuple in `test_ds_stdlib_inject`. | New `test_gui_glue_extract.py`. Every `vars(glue).update` becomes `set_globals`. Read-backs go through `glue_global`/`rebound_global`. | None | Very low |
| 7.2 | `__main__` guard plus widget-tree snapshot | Wrap lines 2140 and 2149 in `if __name__ == '__main__':`. Add a `gui` marker auto-skip and a `tk_root` fixture in conftest. New `tests/ui/snapshot_runner.py` runs in a subprocess (details below). | `tests/ui/test_ui_snapshot.py` (`gui`), goldens in `tests/ui/golden/` at scale 1.0 and 1.5, with scripted steps. | None. Running `python duckypad_config.py` and the frozen builds still reach `__main__`. | Low for production. The test risk is OS variance, handled per platform below. |
| 7.3 | Pure helpers | `app_config`, `ui_theme`, `fw_window`, `ui_text`. `duckypad_config` keeps its old module-level names as one-line aliases (`color_green_both_light_and_dark_mode = THEME.ok`), so late-bound readers do not change. `isDark()` is called once. `is_dp_fw_valid` keeps its dialogs and `fw_update_click`, but takes the verdict from `fw_window`. | Table tests pinned to today's literals, quirks included. Smoke list. | None | Low |
| 7.4 | Layout tables | `ui_layout` plus `make_slot_label`. These are generated from tables: portrait `key_button_xy_list`, the 20 landscape `.place` calls, the 6 RE blocks, the CH1–8 captions (ends the `EXPCH5_label` reuse), the 8 expansion `.place` calls, the 5 resource buttons. Spare pads and append order are unchanged. Slot counts are checked with an explicit `raise`, not `assert`. | Table tests compare with literal copies of the legacy expressions at 5 scales, plus anchors: portrait slot 0 = (12, 26, 60, 50), slot 19 = (228, 250, 60, 50). Snapshot byte-identical. | None (B42 kept and tagged at its new location) | Medium-low (slot order is covered by the snapshot's `key_button_list` paths) |
| 7.5a | AppState: model fields | `APP_STATE = AppState(...)` is created at today's line 278, before the stdlib load, with `settings` set there. Fields: `device`, `settings`, `profiles`, `root_path`, `skipped_on_load`. Every `global` and bare use is rewritten to `APP_STATE.x`. No alias and no "read-through property" (a module cannot have one). The extracted glue reads `APP_STATE`. | Tests inject `APP_STATE` and read back from it (closes the B6 stale-read trap). AST guard: no function in `duckypad_config` names a retired global. Snapshot scripted steps exercise each touched handler. | None | Medium |
| 7.5b | AppState: UI fields | `selected_key`, `last_rgb` (hidden coupling kept: same writers and readers), drag indices, expansion page, warning flags, `last_textbox_edit`, `last_check_syntax_listing`. Remove the leaked loop globals after grepping for readers. | AppState unit tests. Snapshot steps: drag key 0→5, colour pick with `askcolor` stubbed, on-release tab, expansion paging. AST guard: no `global` left in any handler. | None | Medium-low |
| 7.6 | `connect_flow` | Move the 9 Connect functions, taking `(state, ports)`. A thin top-level wrapper in `duckypad_config` builds the ports. `print` stays verbatim unless the owner decides otherwise (§4, item 4). Remove `CONNECT_FUNCTIONS` from the extractor. | `test_connect_restore` imports `connect_flow`. `FakeGui` becomes the port fake. Every assertion stays byte for byte. | None | Medium |
| 7.7 | `save_flow`; delete the extractor (done, see the 7.7 note) | Move the GLUE and SAVE_CLICK sets and `SAVE_HOOKS` (as a factory). The catch-all at 1070 is handled per §4, item 5. Delete `gui_glue_extract.py` and its test. | Save, scenario, import and export tests import `save_flow`. Status-event sequences, call lists and goldens are unchanged. | None | Medium-high (B4 order; the confirm, stale and protected tests pin it) |
| 7.8 | Widgets, dialogs, header editor (done, see the 7.8 note) | `ui_widgets`, `ui_dialogs`, `ui_header_editor`. Remove the dead `save_btn` lambda. The order of the `wait_window` nested loop and `repeat_func` is kept. | `GUI_SOURCES += ui_header_editor.py` (still exactly two calls). `gui` tests: menu entries in order, picker returns its index or −1 (driven by `after()` plus `invoke`), header editor writes `user_header_line_list`. Snapshot of the header Toplevel. | None | Low-medium |
| 7.9a–e | Frames, one PR each (7.9a Dashboard done, see the 7.9a note) | Dashboard → Profiles → ScriptEditor → KeyConfig → KeyGrid (split KeyGrid into onboard+RE and expansion+drag if review needs it). Each frame takes `(parent, state, theme, callbacks)` through a frozen callbacks record. Build order and `root.update()` points are unchanged (`profiles_lf` is measured before `keys_lf` and `name_editor_lf`). `ui_session` tables keep the asymmetry. | Snapshot identical after each PR. Per-frame `gui` tests on `tk_root`. `compiler_harness` uses the shared `syntax_check` (done with B32: `check_syntax_compile` calls `syntax_check.check_listing`), and its stale line cite is fixed. | None | Medium per PR, bounded by the snapshot |
| 7.10 | `ui_app.build_app` plus real `main()` | Move the import-time side effects into `main()` in the same order. `duckypad_config` becomes importable: importing it opens no window and makes no network call. | Smoke test: `import duckypad_config` with network monkeypatched to fail. The snapshot runner calls `build_app` directly (it is real wiring, not a test-only seam). `test_release_version` and `test_ds_stdlib_inject` unchanged. | None | Medium (startup order, frozen entry): run both PyInstaller builds |
| 7.11 | B13: hide 2020-unsupported slots | `ui_layout.visible_slots(model)` derived from `key_layout.DP24_TO_DP20_LOOKUP_1IDX`. KeyGrid skips hidden slots in place, hit-test and drag. Expansion frame hidden or teased like `re_tease_lf`. Visibility is restored by the B6 path. | Pure table tests. dp20 snapshot steps regenerated in this PR only, with every diff reviewed. `b6_unknown_device` golden unchanged. Tech-debt and data-model §5.1 updated. | Yes: B13, a documented bug fix. The UX needs the owner (§4, item 1). **Pure part done:** `ui_layout.visible_slots(model)` with table tests (`tests/ui/test_visible_slots.py`); the grid does not read it until 7.9e (KeyGrid). | Medium |
| 7.12 | Optional listed fixes, one PR each | B12 rest, **must not be skipped**: New, Duplicate and Import call `profile_names.is_name_taken` (Save already refuses clashes, so today the user only learns at Save), and Duplicate and Import respect `MAX_PROFILE_COUNT` like New. B18 (done), B41, B42+B52, B43, B32/B51 (done: fork commit `3425cae`, `syntax_check`), and B46 if not done earlier. | Per bug. Snapshot diffs reviewed at scale 1.5. | Each is a listed bug fix | Low each |

**7.5a note (as done):** instead of new snapshot steps, `tests/ui/handler_runner.py` and `tests/ui/test_app_state_handlers.py` drive every handler that uses `APP_STATE` in the real GUI and check the outcome through `APP_STATE`; `test_every_app_state_handler_ran` scans the source so a new handler cannot be missed. The goldens stay as they were. 7.5b can extend the same runner for its UI fields.

**7.5b note (as done):** `AppState` gained `selected_key`, `last_rgb`, `drag` (`DragState`), `expansion_page`, `notices` (`Notices`) and `editor` (`EditorState`), set by its constructor to the old globals' start values, so the `AppState(...)` call is unchanged. `editor.last_listing` is a tuple and `check_syntax` compares `tuple(listing)`, the same result as the old list compare. The two leaked loop variables (`resource`, `caption`, no readers) are gone: their loops run inside `build_resource_buttons` and `build_expansion_captions`, called where the loops were. One accessor was added, `selected_key_button()`: it narrows `selected_key` for the type checker and raises the same `TypeError` the old `key_button_list[None]` did. The handler runner also pins the two paths a mutation review found unchecked: an unforced `check_syntax` of the same listing does nothing, and clicking a key with its own colour makes it the last colour. Coverage: the handler runner reads the UI fields back (drag 0 to 5, colour picks with `askcolor` stubbed, the on-release tab, expansion paging and the timer's debounce); `tests/ui/test_app_state_ui_fields.py` is the AST guard (no `global`, no retired name, no module-level loop). Goldens unchanged.

**7.6 note (as done):** the 9 Connect functions live in the Tk-free `connect_flow`, each over `(state: AppState, ports: ConnectPorts)`; `_ask_target_model` and `_show_first_profile` were split out of `select_root_folder` to keep it short. `ui_ports` is partly done: `Dialogs`, `StatusLine` (only `set` and `get`; `update`, i.e. `root.update`, comes with 7.7, where Save needs it) and `GridView` as in §1, plus frozen `ConnectDeps` (`platform`, `scan`, `pick`, `fw_compatible`, `sync_rtc`, `sleep`, `msc_drive`, `dump_sd`, `progress`, `hid_dump_path`, `backup_path`, `open_mac_linux_instruction`) and `ConnectPorts` (`dialogs`, `status`, `grid`, `deps`, `grid_errors`); `SaveDeps` and the `eject` / `sw_reset` callables come with 7.7. This overrides §5 item 5: `msc_timeout_s`, `msc_mountpoint` and `print_fw_update_label` are not fields, because they are read inside `put_duckypad_in_msc_mode_and_get_drive_path` (Tk `root.update`, the status line, its `print`, which §5 item 4 leaves to 7.8) and `dpp_is_fw_compatible` (the label widget and dialogs); both stay in `duckypad_config` and reach the flow as `msc_drive` and `fw_compatible`. The ports are built on every click by `duckypad_config.connect_ports()` (adapters `TkDialogs`, `TkGridView`; the status line is the `StringVar` itself), not once at import: the widgets are created further down, and the handler runner replaces `messagebox`, `filedialog`, `hid_op`, `dp20_dumpsd`, `duckypad_sync_rtc` and the firmware gate after the build. The wrapper `connect_button_click` stays as the button command (the snapshots record its name); no `select_root_folder` wrapper is kept (only the moved code calls it), so `handler_runner.py` and `snapshot_runner.py` call `connect_flow.select_root_folder(APP_STATE, connect_ports(), ...)`. §5 item 4 for 7.6: the two prints became `console.info` with the same text, and the `except Exception` became `except ports.grid_errors`, with `duckypad_config.CONNECT_GRID_ERRORS` = `(TclError, LookupError, TypeError, ValueError)`; other errors now propagate, and when one does after a tree loaded, Connect also puts the previous model back (`connect_flow._restore_model`: root path, profiles, user header, load report; grid reset), so B6 still holds (decision in tech-debt.md, step 7 row). `CONNECT_FUNCTIONS` and `load_connect_module` are gone from the extractor; `tests/profile/connect_fakes.FakeGui` is every port, `test_connect_restore` kept every assertion, and the AST guards also scan `connect_flow.py`. The dialogs now reach `messagebox` / `filedialog` by keyword; the handler runner checks each Connect dialog's title and message as `TkDialogs` passes them, and that Connect selects profile row 0 (`test_app_state_handlers`). `test_connect_flow` pins `CONNECT_GRID_ERRORS` in the GUI source (AST) and checks that `connect_fakes.GRID_ERRORS` is that tuple without `TclError`. Goldens unchanged.

**7.7 note (as done):** Save, its 4 guardrails, import and the export's temp save live in the Tk-free `save_flow`, each over `(state: AppState, ports: SavePorts)`: `make_save_hooks(status, sleep)` (replaces the module-level `SAVE_HOOKS` and `_show_save_status`; built per save, the same set, `update`, 50 ms pause), `save_everything`, `make_backup_dir_name`, `show_skipped_notice_once`, `confirm_profile_deletes`, `ask_stale_key_files`, `back_up_device`, `save_click` (split into `_sync_to_target` and `_reboot_device` to stay under 50 lines; the B4 order is unchanged; the backup path is `str(Path(backup_path) / name)` instead of `os.path.join`, which the gate rejects (PTH118), the same string for the native platformdirs path), `import_profile` (was `import_profile_click`) and `save_profile_to_temp_dir`. `save_everything` and `make_backup_dir_name` stay injectable through the frozen `SaveSteps` record (`DEFAULT_STEPS` points at `save_flow`'s own functions), which `save_click` and `save_profile_to_temp_dir` take as a parameter; tests pass their own, no module global is patched. `ui_ports` gained `StatusLine.update`, `SaveDialogs` (`Dialogs` plus `showwarning`, `askopenfilename`, `askyesno_warning`: warning icon, No is the default button), frozen `SaveDeps` (`backup_path`, `hid_dump_path`, `temp_dir_path`, `msc_drive`, `eject`, `sw_reset`, `plan_sync`, `apply_sync`, `refresh_hid_mirror`, `progress`, `sleep`, and `now`, which the plan did not list: the handler runner replaces the GUI's `datetime` with a stepping clock, and `make_backup_dir_name` must still see it) and `SavePorts` (`dialogs`, `status`, `grid`, `deps`). The firmware gate, tested through the extractor until now, moved too: the Tk-free `fw_gate` (`fw_update_click`, `show_update_label`, `print_fw_update_label`, `is_dp_fw_valid`, `dpp_is_fw_compatible`) over `ui_ports.FwGatePorts` (`dialogs` with `askokcancel`, `label` as the `UpdateLabelView` protocol a Tk `Label` satisfies, `open_url`, `app_update_click`, `fw_status`, `default_button_color`); `fw_update_click` lost its unused `event` parameter. `duckypad_config` keeps `TkStatusLine` (the `StringVar` plus `root.update`, now also Connect's status port), `TkDialogs` with the three new methods (keyword `title=`/`message=` like 7.6), `save_ports()` and `fw_gate_ports()` built per call like `connect_ports()`, and the wrappers `save_click`, `import_profile_click` (button commands; the snapshots record their names) and `dpp_is_fw_compatible` (Connect's `fw_compatible`, which the handler runner replaces); `export_profile_click` stays and calls `save_flow.save_profile_to_temp_dir`; the startup app-update label calls `fw_gate.show_update_label`. No wrapper is kept for the other firmware functions (only `fw_gate` calls them). §4 item 5: the gate still rejects `except Exception` with a `logger.exception` body (BLE001 plus its broad-except check), so the catch-all became `except (DuckypadError, OSError, ValueError, TypeError)` (`ValueError`: a HID path too long for one frame or not ASCII, from data; `TypeError`: keeps the B18 dialog, owner decision) with `console.exception('save_click: %s', e)` (the same first line as the old `print`, then the traceback; the old extra blank line is gone) and the same `showinfo('save_click', text)`; any other error now propagates out of the button callback, where Tk prints it (decision in tech-debt.md, step 7 row). `gui_glue_extract.py` and `test_gui_glue_extract.py` are deleted. The tests drive `save_flow` and `fw_gate` directly: `tests/profile/save_fakes.py` (`RecordingGui` is every Save port and records each call; `GuiStub` keeps the glue's error, info and status-event lists; `make_save_run` wires a fake and an `AppState`, with the sync and device calls recording only and `plan_sync` real), `tests/profile/app_state_support.make_app_state`; every assertion of the save, scenario, import, export and firmware tests is unchanged. The fakes' old check that the delete and stale questions use the warning icon with No as default moved to the Tk adapter: the handler runner records the options `TkDialogs.askyesno_warning` passes (`test_app_state_handlers`, step `save_declined_delete`), and its `hid_op` stand-in gained raising `eject_drive` / `duckypad_hid_sw_reset`, which `save_ports` reads. `test_save_flow` covers the new seams (hooks order, default steps, import cancel/error/success, the narrowed boundary, no Tk on import); the AST guards also scan `save_flow.py` and `fw_gate.py`. Goldens unchanged.

**7.8 note (as done):** three Tk modules, each with `__all__`, no widget at import time, imported only by `duckypad_config.py`, except that `ui_header_editor` imports `ui_widgets.add_right_click_menu` for its text box (a Tk module using another, which the rule above allows; no Tk-free module imports any `ui_*`). `ui_widgets`: the right-click menu is built from the `RIGHT_CLICK_MENU` table (frozen `MenuEntry` records, `None` for a separator) and `update_menu_states` sets Cut/Copy/Delete from the selection and Paste from the clipboard, each probe `except TclError` instead of `except Exception` (a missing `sel` tag and an empty clipboard both raise `TclError`); `place_at` and `make_slot_label` moved here from 7.4. No `render_status_label` was added: since 7.7 both the app-update and the firmware label go through the Tk-free `fw_gate.show_update_label`, which `fw_gate` itself calls, so moving it into a Tk module would break that. `ui_dialogs`: `pick_duckypad(parent, rows, scale)` (Connect's device picker; -1 when the window is closed) and `pick_profiles_to_export(parent, names, scale, ask_dir, export)` (B43 kept and tagged: the rows are added before the folder dialog and kept when it is cancelled), both modal through `grab_set` and `parent.wait_window(window)` as before (called on the root, so the handler runner's instance patch of `root.wait_window` still reaches them); and the MSC wait as `msc_drive_path(info, MscWait)` with `msc_disk_label` and `_wait_for_drive`, its order unchanged (status, `pump`, 0.5 s sleep) and its `print` now `console.info('disk label should be %s', label)`, the same text (§5 item 4; B46). The firmware prompts, the model question and the one-time "howdy!" notices were not moved: they are one `messagebox` call each, already in `fw_gate` and `connect_flow` or inside handlers that later 7.9 frames own, and the handler runner replaces `messagebox` in the GUI namespace, so a module that imported its own would bypass it. `ui_header_editor`: `open_header_editor(parent, settings, deps)` over the frozen `HeaderEditorDeps` (`dialogs` with `askyesno`, `stdlib_path`, `open_folder`, `recheck_script`, `theme`, `scale`), the `HeaderEditor` object (the pending check's after-id is its attribute; the old `hasattr(textbox, '_syntax_timer')` stash on the widget is gone), `stdlib_fetch_click(settings, deps)` (the `force_fetch=True` call, so `test_ds_stdlib_inject.GUI_SOURCES` gained this file and still finds exactly two calls) and `color_header_button` (`'black'` kept, B41). The Save & Close button is created without a command and configured once with `save_and_close` (the dead lambda is gone); the widget creation and pack order are unchanged. The Fetch Latest call writes the `settings` the window was opened with instead of reading `APP_STATE.settings` again; both are the same object, which nothing rebinds. `duckypad_config` keeps the names the button commands, the snapshots and the runners use: `ask_user_to_select_a_duckypad` (Connect's `pick`), `put_duckypad_in_msc_mode_and_get_drive_path` (`msc_drive`; `msc_wait()` builds the `MscWait` per call from the current `hid_op`, status line and `root.update`), `export_profile_click` (the button command; `ask_export_dir` and `export_profiles` hold its folder dialog and its temp save, zip and "See the Files?" question), `edit_header_button_click` (called by the button's lambda, whose `<lambda>` name the snapshots record; `header_editor_deps()` builds the deps per click) and `update_header_button_color` (`repeat_func` and the snapshot runner call it). Tests: `tests/conftest.py` gained `tk_root`, the session's one withdrawn Tk root (CPython 3.13 on Windows can fail to create a second Tk interpreter in one process), whose children and pending `after` callbacks are removed after each test; `tests/ui/test_ui_widgets.py` (menu entries in order, separators, state toggling with a fake clipboard, the commands, `place_at`, `make_slot_label`), `test_ui_dialogs.py` (the pickers driven through `after` and `invoke`: index or -1, Select without a row, scaled layout, export rows and folder, B43; the MSC wait over a fake clock, drive, status, pump and sleep, including its console line) and `test_ui_header_editor.py` (Save & Close and Escape write `user_header_line_list` and re-check once, a bad line is shown and highlighted, the debounce keeps one pending check, every edit event (`<KeyRelease>`, `<<Paste>>`, `<<Cut>>`, `<<Undo>>`, `<<Redo>>`) is bound and typing queues a check, the text box has the right-click menu, StdLib Docs and Fetch Latest, the button colour per platform); both drive their window through `tests/ui/dialog_driver.driving`, which closes every Toplevel after the driver whatever it did and re-raises what it raised (`DialogActError`), so a broken window fails the test instead of leaving `wait_window` blocked; the handler runner's `stdlib_fetch` step now goes through the window's Fetch Latest button and a new `header_editor` step drives Save & Close and Escape through the real button (both in `tests/ui/header_editor_steps.py`; the shared runner pieces moved to `tests/ui/handler_support.py` to keep `handler_runner.py` under 800 lines; `handler_runner.build_gui` now refuses to start (`UnsandboxedAppDataError`) unless `shared.app_save_path` is under the system temp folder, so a run by hand outside pytest cannot write into the real app-data folder); `test_port_wiring` also checks every field of `msc_wait()` and `header_editor_deps()`; the AST guards also scan the three `ui_*` files. No snapshot of the header Toplevel was added: goldens are per platform (`golden/<platform>/`) and a missing one fails, and only the Windows golden could be generated here, so the window is covered by the behaviour tests above. Goldens unchanged.

**7.9a note (as done):** the Tk module `ui_dashboard` (with `__all__`, no widget at import time, imported only by `duckypad_config.py`; it uses `ui_widgets.place_at`, `ui_layout.resource_buttons`, `ui_theme.Theme`, `app_config.scale_px` and `shared.edit_header_button_name`). `build_dashboard(root, scale, theme, callbacks, initial_status)` builds the Dashboard frame with today's calls in today's order: the status `StringVar` first (before the frame, so its Tk name is unchanged), the frame, `root.update()`, then Connect, the status label (`foreground=theme.link`), Save (disabled), Backups and Edit Headers (disabled). It returns the frozen `Dashboard` (`status`, `save_button`, `backup_button`, `edit_header_button`). The buttons call the frozen `DashboardCallbacks` (`connect`, `save`, `backups`, `edit_header`). `build_footer(root, scale, show_app_update)` builds the Resources and Updates frames and the app-update label, calls `show_app_update(label)` once (the startup update check, §5 item 6, at the same point as before), then builds the firmware label, and returns the frozen `Footer` (`resources_frame`, `fw_update_label`). `build_resource_buttons(frame, scale, commands)` replaces the old loop at its old call site, so the widget order is unchanged. The places stay literals in `ui_dashboard` (1050×50 frame at x 10; buttons at x 5/75, 800/65, 870/65 and 940/100, height 25; label at x 90), not `ui_layout` tables: only one call site reads each, and `test_ui_dashboard` pins them at scale 1 and 1.5 against the old values. The two port adapters moved here as frozen records: `TkStatusLine(var, pump)` (`ui_ports.StatusLine` over the status `StringVar` and `root.update`) and `TkUpdateLabel(widget)` (`ui_ports.UpdateLabelView`). `duckypad_config` keeps the names the handlers and runners use: `dp_root_folder_display`, `save_button`, `backup_button`, `edit_header_button`, `resources_lf` and `dp_fw_update_label` are rebound from `DASHBOARD` and `FOOTER`, and `TkStatusLine` / `TkUpdateLabel` are imported. `status_line()` builds the status port per call for `connect_ports` and `save_ports`, so `root.update` is looked up per click instead of per call; nothing replaces it during a flow. The Edit Headers command is still a lambda created in `duckypad_config` (the snapshots record `<lambda>`), now in `DASHBOARD_CALLBACKS`. `show_app_update(label)` holds the update check; its result is now a local instead of the module global `update_stats`, which nothing read. `RESOURCE_LINKS` stays a dict literal in `duckypad_config` (`test_ui_layout` reads it with `ast`). Names nothing read are gone: `root_folder_lf`, `root_folder_select_button`, `root_folder_path_label`, `updates_lf`, `pc_app_update_label`, `update_stats` and the wrapper `build_resource_buttons`. Tests: `tests/ui/test_ui_dashboard.py` (`gui`, on `tk_root`: widget order, texts and places at scale 1 and 1.5, initial states, each button calls its callback, the status label's text variable and link colour, one `root.update()` after the frame is placed and before any button exists, the footer frames and labels, `show_app_update` called once before the firmware label exists, the resource buttons in table order with their commands, both adapters); `test_port_wiring` checks that `connect_ports` and `save_ports` carry a `TkStatusLine` over `dp_root_folder_display` and `root.update`, and checks every field of `DASHBOARD_CALLBACKS` (Edit Headers: a `<lambda>` in the GUI namespace that calls `edit_header_button_click` with `APP_STATE.settings`); the AST guards also scan `ui_dashboard.py`. Goldens unchanged.

### 7.2 runner requirements

These fix the judges' flaws in the risk-first plan's runner.

- **Environment.** The subprocess env must carry the same `HOME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA` and `XDG_DATA_HOME` sandbox as `conftest.py:17`. `shared.app_save_path` comes from platformdirs at import time, and `ensure_dir` and `ensure_dpds_stdlib` write there.
- **Stubs.** Before execution, monkeypatch the module objects `ds_stdlib.fetch_update`, `ds_stdlib.ensure_dpds_stdlib`, `check_update.get_pc_app_update_status` and `darkdetect.isDark`. All are attribute lookups at call time.
- **Execution.** Exec the source into a `types.ModuleType` the runner keeps, and read state from that module's `__dict__` (the handlers' `__globals__`). Do not use `runpy.run_path`, whose returned dict is a copy that goes stale.
- **What is recorded.** Configured `place_info`, text, state, relief, borderwidth, bind sequences, command `__name__`, and `key_button_list` as widget paths. Normalise fonts and platform colours to tokens.
- **Per-OS goldens.** Values derived from `winfo` (`BUTTON_WIDTH` at 1365, the `name_editor_lf` and `keys_lf` x positions) come from frames placed with explicit sizes, so they are expected to be deterministic. If a value still differs on one OS, key that golden by `sys.platform`. Do not loosen the check.

### Rules for every slice

- No `tests/fixtures/` change.
- No production `assert`.
- No test-only parameters in production code.
- No new top-level import in `duckypad_config.py` of a module that builds widgets at import time. `ui_*` modules arrive only after 7.7 deletes the extractor, so `HEADLESS_SKIP` needs no `ui_*` rule.
- Never press Connect or Save with a device plugged in: Connect on a Pro sends the MSC reboot (line 496). The device picker cannot be checked by hand with one device, because `_pick_duckypad` skips it. Its coverage is the 7.8 `gui` test.

---

## 3. Slice 7.1 implementation spec

Tests only. Nothing under `src/` or `tests/fixtures/` changes.

### 3.1 `tests/profile/gui_glue_extract.py`

1. **Private record:**
   ```python
   @dataclass(frozen=True)
   class _Glue:
       text: str
       reads: frozenset[str]    # ast.Name Load ids + names in ast.Global, over glue bodies only
       rebinds: frozenset[str]  # names in ast.Global statements of the glue
   ```
2. **`_glue_nodes(body, functions, names) -> list[ast.stmt]`.** Filters with the existing `_is_glue`.
3. **`_names_read(nodes) -> frozenset[str]` and `_names_rebound(nodes) -> frozenset[str]`.** Each uses `ast.walk`, which also reaches lambdas and closures; for example `time` in `SAVE_HOOKS`. Only glue nodes are scanned, never the import prelude.
4. **`_extract(functions, names, source: Path) -> _Glue`.** This is today's `extract_source` body, reading `source`, plus the two name sets. Keep the assertion `'a GUI glue function was renamed or removed'` unchanged.
5. **`extract_source(functions=GLUE_FUNCTIONS, names=GLUE_NAMES, source: Path = GUI_SOURCE) -> str`.** Returns `_extract(...).text`. The public signature is backwards compatible.
6. **`_import_source(work_dir, name, glue: _Glue) -> ModuleType`.** Same as today, then `vars(module)[_READS] = glue.reads` and `vars(module)[_REBINDS] = glue.rebinds`, where `_READS = '_glue_reads'` and `_REBINDS = '_glue_rebinds'` are module constants.
7. **`set_globals(glue: ModuleType, **values: object) -> None`.**
   - Compute `unread = sorted(set(values) - vars(glue)[_READS])`.
   - `assert not unread, f'stub(s) the glue never reads: {unread}'`.
   - Then `vars(glue).update(values)`.
8. **`glue_global(glue, name: str) -> object`.** Asserts `name in reads` with the message `'test reads back a name the glue no longer uses: ...'`, then returns `vars(glue)[name]`. Use it for objects mutated in place: `THIS_DUCKYPAD`, `skipped_on_load`.
9. **`rebound_global(glue, name: str) -> object`.** Asserts `name in rebinds` with the message `'test reads back a name the glue no longer rebinds: ...'`. Use it for `dp_root_folder_path` and `profile_list` (`global` in `select_root_folder`). This closes the trap where a later AppState move leaves the injected value in place and `_assert_restored` passes on stale data.
10. **`install_stubs`.** Becomes `set_globals(glue, messagebox=gui, filedialog=gui, root=gui, dp_root_folder_display=gui, **globals_)`. All four are read by the GLUE set; I verified this with an AST scan.
11. **`load_glue_module(work_dir, source: Path = GUI_SOURCE)`.** Uses `set_globals(module, time=..., update_profile_display=...)`. Both are read.
12. **`load_connect_module` and `load_save_click_module`.** Each gains `source: Path = GUI_SOURCE` and passes it through.
13. **`__all__`.** Add `'glue_global'`, `'rebound_global'`, `'set_globals'`, keeping the list sorted. Every function is typed and short, with no `print` and no blind except. The module docstring gains one sentence: stubs must be names the glue reads, and read-backs must be names it still uses or rebinds.

### 3.2 Call sites

The keyword values stay exactly as they are.

- **`test_connect_restore.py`**
  - Lines 116, 144 and 267 become `set_globals(glue, ...)`.
  - `_target` (153–155) reads `glue_global(glue, 'THIS_DUCKYPAD')` and `rebound_global(glue, 'dp_root_folder_path')`.
  - `_assert_restored` (161) and line 219 read `rebound_global(glue, 'profile_list')`.
  - Lines 262 and 269 read `glue_global(glue, 'skipped_on_load')`.
- **`test_save_click_confirm.py:101`**, **`test_save_click_protected.py:99, 131, 151, 166`** and **`test_save_click_stale.py:132`** become `set_globals(...)`. The `glue.skipped_on_load` read-backs (protected 135, 149, 154, 160, 170; stale 183, 200, 222, 232 and any others) become `glue_global(glue, 'skipped_on_load')`.
- **`test_profile_scenarios.py`** needs no change: it already goes through `install_stubs`.
- **Final check:** `grep -rn "vars(glue).update\|vars(module).update" tests/` must only match inside `gui_glue_extract.py`, in `set_globals`.

If the guard flags a stub, delete the stub and name it in the PR. Never weaken the guard. Today's expected result is zero flags.

### 3.3 New `tests/profile/test_gui_glue_extract.py`

- `test_set_globals_rejects_unread_stub`: load the connect module into `tmp_path`, then check that `set_globals(glue, not_a_glue_name=1)` raises `AssertionError` matching `'never reads'`, and that the name is not set afterwards.
- `test_set_globals_accepts_read_name`: `ui_reset` is accepted.
- `test_read_back_guards`: `rebound_global(glue, 'profile_list')` passes. `rebound_global(glue, 'THIS_DUCKYPAD')` raises, because it is mutated in place and never rebound. `glue_global(glue, 'nope')` raises.
- `test_reads_include_lambda_bodies`: the GLUE module's reads contain `time` (from `SAVE_HOOKS`).
- `test_extract_source_reads_given_path`: a tiny source file in `tmp_path` containing `import os` and `def save_click(): return os.sep` extracts correctly. A missing name trips the `'renamed or removed'` assertion.
- `test_all_glue_sets_extract`: each of the three sets extracts from `GUI_SOURCE`, as a regression guard for later slices.

### 3.4 `tests/services/test_ds_stdlib_inject.py`

- Replace `GUI_SOURCE` with `GUI_SOURCES: tuple[Path, ...] = (SRC / 'duckypad_config.py',)`.
- `_fetch_update_calls()` concatenates the calls found across all files.
- The exact-two assertion is unchanged.
- Add a comment that step-7 slices append new UI files here.

### 3.5 Verification

```
python -m venv .venv                                   # the worktree has no .venv yet
.venv/Scripts/python -m pip install -r src/requirements-dev.txt
.venv/Scripts/python -m pytest -p no:cacheprovider tests/profile tests/services/test_ds_stdlib_inject.py -q
.venv/Scripts/python -m pytest -p no:cacheprovider     # full suite: old count + the new tests, all green
git diff --stat -- src tests/fixtures                  # must print nothing
.venv/Scripts/python -m py_compile src/duckypad_config.py
cd src && ../.venv/Scripts/python duckypad_config.py   # launch ~5 s, no traceback, close; no Connect/Save
```

- **Mutation check (not committed):**
  1. Add `bogus=1` to `_prepare`'s `set_globals` and confirm the `AssertionError`.
  2. Rename `global profile_list` in a scratch copy and confirm `rebound_global` fails.
  3. Revert both.
- Run the clean-python gate on the touched test files.
- CI must be green on Windows, macOS and Ubuntu with Python 3.12 and 3.13.

### 3.6 Doc updates

- **`tests/README.md`:** in the `profile/` row (line 21) and the paragraph at line 54, describe `set_globals` (a stub must be read by the glue), `glue_global`/`rebound_global` (a read-back must still be used or rebound), and the `source` parameter.
- **`docs/tech-debt.md`:** in the step-7 row (145), add "7.1 done: glue harness rejects dead stubs and stale read-backs."
- **`CLAUDE.md`:** in "Tests", add one clause: inject glue stubs with `set_globals` and read back with `glue_global`/`rebound_global`.
- Commit message: `test: step 7.1 harden GUI glue harness`.

---

## 4. Owner decisions

**Decided 2026-11-30:** the owner accepted every recommendation below (items 1-8).

1. **B13 UX (blocks 7.11).**
   - (a) Hide column 4 and the expansion frame, or show them disabled or with a teaser? **Recommendation:** hide column 4, and swap the expansion frame for a teaser like `re_tease_lf`.
   - (b) What happens to keys already in hidden slots, for example a Pro tree opened as a 2020 folder? **Recommendation:** keep today's drop-on-save in 7.11, and file a separate B4-style warning as its own documented fix.
   - (c) Should Rotate stay available on a 2020? **Recommendation:** keep it as today unless a firmware check says otherwise.
   - (d) What should an unknown model show? **Recommendation:** all slots, as today, with `b6_unknown_device` unchanged.
2. **Snapshot goldens outside `tests/fixtures/`, in `tests/ui/golden/`.** **Recommendation:** yes. The fixtures rule then holds literally, and only 7.11 and 7.12 may regenerate UI snapshots, with every diff reviewed.
3. **`xvfb-run` on Ubuntu CI for `gui` tests.** **Recommendation:** yes. Otherwise one of the three supported platforms never runs the UI net. The fallback is skipping on Linux, which leaves a known gap.
4. **`print()` in moved code (B46).** The gate forbids `print` in moved code, but the console builds make stdout visible to users. **Recommendation:** in the first slice that converts a `print`, configure `logging.basicConfig(stream=sys.stdout, format='%(message)s', level=logging.INFO)` at startup, and log the same text at INFO. Console output then stays the same, and B46 (GUI part) is recorded as fixed per slice. Do not add bare `logging` without a handler, because that silently drops the output.
   - **Done differently in 7.5a:** a root `logging.basicConfig` at INFO would also print the INFO records of `check_update`, `ds_stdlib`, `duck_objs`, `hid_op` and `profile_store`, which the console never showed. So `console_log.console` is a dedicated, non-propagating `duckypad.console` logger whose handler writes the bare message to the current `sys.stdout` (nothing when it is `None`), and converted prints become `console.info('%s', x)`. Console output is unchanged.
5. **`save_click`'s catch-all at line 1070.** **Recommendation:** keep it as a deliberate top-level boundary, with `logger.exception` and the same `showinfo` text. If the gate rejects it anyway, narrow it to `DuckypadError | OSError` and list that as a tech-debt decision. Narrowing means unexpected errors surface as tracebacks.
6. **Mutable `AppState` and `duck_objs` models.** **Recommendation:** accept one mutable session object in step 7, with its sub-records frozen (`DragState`, flags, editor timer). Defer frozen profile and key records (the step-4 leftover) to their own step, because they touch `compile_service` and `profile_store`.
7. **Naming.** **Recommendation:** flat `ui_*.py` for Tk modules, and no `gui/` subpackage, for the `_zip_source` and open-guard reasons above.
   - **Reversed for after step 7 (2026-12-01):** step L moves everything into a layered package once 7.11 is done ([step-l-layered-layout-plan.md](step-l-layered-layout-plan.md)). Slices 7.8-7.11 still create flat `ui_*.py` modules.
8. **Frozen-build checks.** Is a macOS machine available to run the 7.10 PyInstaller build? **Recommendation:** Windows builds and launches locally. macOS needs the owner's Mac or a one-off CI job. Linux is checked from source only, since there is no Linux build script.

---

## 5. Review corrections

Most important first. Items 1 and 2 are done in 7.1. 7.1 also counts only names read inside function and lambda bodies (module-level and def-time names run before any stub), counts `global x` + `import x` as a rebind, and adds `skipped_global`, a typed `glue_global` for `skipped_on_load`.

1. **Liveness guard counts locals as globals (3.1 item 3).** `_names_read` takes every `ast.Name` Load id across the glue bodies, so function locals count as "reads." My scan found these local names in the read sets: GLUE has `target`, `dp_obj`, `save_path`, `file_path`, `e`, `message`, `this_profile`. CONNECT has `previous`, `loaded`, `root_path`, `user_selected_dp`. SAVE has `plan`, `answer`, `stale`, `text`. A dead stub with any of these names would pass. Fix: build the read set from `symtable` globals or free names, or subtract the names each function binds (parameters and assigned names). Add a test where `set_globals(glue, target=1)` must raise.

2. **The final grep misses one injection.** `tests/profile/test_save_click_confirm.py:219` sets `vars(glue)['file_sync'] = SimpleNamespace(...)`. This bypasses `set_globals`, and the grep `vars(glue).update\|vars(module).update` does not match it. Fix: list this line in 3.2 and widen the grep to `vars(glue)\[|vars(module)\[|setattr(glue`.

3. **The `gui` marker already exists.** `pyproject.toml:11` registers `"gui: needs a display and Tk"`, but no test uses it. `conftest.py:22-31` only skips `hardware`. Fix 7.2: add only the auto-skip and the `tk_root` fixture, not a new marker.

4. **The gate will reject `print` and the blind excepts in 7.6.**
   - The gate reports moved code as introduced code, and `# noqa` does not help. `connect_flow` would carry `print` at `duckypad_config.py:470` and 651, and `except Exception` at 469 in `select_root_folder` (cites at commit `5140f0e`; done in 7.6, see its note).
   - §4 item 5 covers only 1070, and §4 item 4 is left open.
   - Fix: make decision 4 block 7.6, not "unless the owner decides." Specify how 479 is narrowed: the guarded calls are `profile_lstbox.select_set(0)` and `update_profile_display()`. 7.7 needs the same for 1071-1072 (`print` plus `traceback`). 7.8 needs it for the `print` at 490 in the MSC wait.

5. **`ConnectDeps` is missing fields the Connect code reads.** The connect test today injects `sys`, used for `sys.platform` at 620-621. The fields need to be:
   - `platform`
   - `open_mac_linux_instruction`
   - `show_device_progress` (`progress`)
   - `hid_dump_path` and `backup_path`
   - `msc_timeout_s` and `msc_mountpoint` (`USB_MSC_*`, 485-503)
   - `print_fw_update_label`, which does a network firmware check through `dpp_is_fw_compatible` (581-585)

   Evidence: `test_connect_restore.py:116-142`. The 7.6 assertions cannot stay byte for byte unless these are ports.

6. **`main()` order is not today's order.** `check_update.get_pc_app_update_status` runs in the middle of the build (`duckypad_config.py:1929`). The expansion frame, export picker and timer are built after it (2028-2140). The plan's "Tk → build_app → update check" moves the network call after the whole build. Either keep it inside `build_app` at the same point, through an injected checker, or list it as an intended reordering.

7. **`shared.py` import side effects are not mentioned.** `shared.py:5` sets `os.environ["SSL_CERT_FILE"]`, which the frozen builds need for HTTPS. `shared.py:10` prints "NOTE TO MYSELF". The 7.10 "import opens no window and makes no network call" smoke test should state that both stay at import. `SSL_CERT_FILE` must still be set before any fetch in `main()`. Do not move it.

8. **Snapshot coverage leaves out features from the parity list.** The 7.2 scripted steps should explicitly include:
   - **Dark mode:** a golden with `isDark` → True (skyblue1, palegreen and white at 284-294).
   - **Update label:** all three `get_pc_app_update_status` results, 0, 1 and 2 (1931-1939: `bind` vs `unbind`, the orange colour).
   - **2020 load:** a local-folder load of a 2020 tree (`is_dir_for_dp24=False`, `hide_relf`, the 2020 key-name character limit at 1582-1586).
   - **Pro load:** a Pro tree (`show_relf`).
   - **Rotate:** landscape placement, 1591.
   - **Header button colour:** 1203-1212, set only by `repeat_func`.

   The recorded attributes must name `fg`, `bg`, `highlightbackground` and `cursor` explicitly. Today the list has only text, state, relief and borderwidth. Without them, B41/B13/theme regressions and the macOS `highlightbackground` branch are invisible. Because 7.2 guards `root.after(500, repeat_func)` (2140), the runner must call `repeat_func`'s body once, or the header-colour path is never snapshotted.

9. **`ui_session` asymmetry is stated wrong.** `key_name_textbox` is also enabled, at `duckypad_config.py:1108` in `key_button_click`, and disabled at 399, 853 and 2055. "Only ever disabled" is true only inside `ui_reset`/`enable_buttons` (384-418, 702-721). Reword this so 7.9d (KeyConfig) keeps the 1108 enable.

10. **Bare-except replacements in 7.3 are not specified.**
    - `get_clean_key_name_2lines` (1701-1713): the bare excepts at 1707 and 1711 hide `IndexError` when there is only one line. The plan must say what replaces them (a length check) and pin the one-line and empty-string cases.
    - `make_dp_info_str` (513-518): the bare except also catches a missing `'dp_model'` key. The `.get` version must use `dict.get(info.get('dp_model'), 'Unknown')` to keep that.
    - `profile_add_click` at 891 (`curselection()[0]` → `IndexError`) has no slice assigned.

11. **Doc updates are missing after 7.1.** The plan lists docs only for 7.1. Later slices must update:
    - **`CLAUDE.md`:** "builds the whole UI at import time… no `main()`", the `gui_glue_extract` bullet, the "Firmware compatibility window … (`duckypad_config.py`)" line (it moves to `fw_window` in 7.3), and "Tests never import it."
    - **`docs/architecture.md`:** row 9 (module map), §4.1 globals table at 187+, the startup-order line at 164, and "Script-style startup" at 160.
    - **`docs/user-flows.md`:** its `duckypad_config` line cites.
    - **`tests/README.md`:** the GUI section at 52-53 ("enters `mainloop` at import time").
    - **Stale line cites:** `tests/services/test_ds_stdlib_flows.py:3-4`, `tests/compiler/test_compiler_size_limit.py:5`, and the docstrings of `tests/test_release_version.py:3` and `tests/compiler/compiler_harness.py:3,8`.

    Add a doc-update line to 7.3, 7.5a, 7.7 and 7.10.

12. **(Checked in 7.1 and found wrong: `import_profile_click` declares `global profile_list` but only mutates it in place with `.append` and never assigns it, so only the Connect set rebinds it. `test_gui_glue_extract.py` pins this.)** The plan miscounts the glue sets that rebind `profile_list`. The AST scan shows the GLUE set also rebinds `profile_list` (`import_profile_click`), along with CONNECT (`profile_list`, `dp_root_folder_path`). So `test_read_back_guards` should also assert that `rebound_global(glue_module, 'profile_list')` passes on the GLUE module. Also, 7.5a must switch every `rebound_global(...,'profile_list'/'dp_root_folder_path')` call to read from `APP_STATE`. Otherwise the new guard fails on the first AppState PR, which is correct behaviour, but the plan should say so.

13. **PyInstaller and the macOS build.** `_build_mac_pyinstaller.py:47` builds `--onefile` and writes a `run.sh` launcher (56-76). The 7.10 frozen check should launch through `run.sh`, not only the binary. The Windows build is a folder (`_build_windows.py:45-49`, `--collect-all=certifi`), so check that the TLS fetch works in the frozen app after `main()`, which ties to item 7.

I verified these claims and found them correct: `fetch_update` at 316/1215, startup lines 2140/2149, portrait anchors (12, 26) and (228, 250), the `# --noconsole` lines, the absence of `.venv`, and that every stub in `install_stubs` and `test_connect_restore._prepare` is a name the glue reads.
