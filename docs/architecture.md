# Architecture

Current-code references name the module and symbol.

All paths are under `src/` unless noted. The app package is `src/dpconfig/`, with one folder per layer; sections 1.3 to 1.7 list the modules by layer. This page describes the code as it is now. The refactor history is in [step7-ui-split-plan.md](archive/step7-ui-split-plan.md), [step-l-layered-layout-plan.md](archive/step-l-layered-layout-plan.md) and [tech-debt.md](tech-debt.md). Bug IDs (`B<N>`) refer to [tech-debt.md](tech-debt.md).

## 1. Module map

### 1.1 Rules that hold across the modules

- **Tk-free and Tk modules.** Most modules do not import `tkinter`, and the tests import them directly. The Tk modules are `ui_app`, `ui_dashboard`, `ui_profiles`, `ui_key_config`, `ui_script_editor`, `ui_key_grid`, `ui_widgets`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock` and `ui_pending_edits` (B40). They build no widget at import time. Only `tk_gui`, the entry shim and other Tk modules import them; a Tk-free module never does. `ui_ports` and `ui_text` (service layer), `ui_layout` and `ui_theme` are Tk-free despite the `ui_` prefix.
- **Package layout.** `src/dpconfig/` is the app package; every `__init__.py` in it is empty. Code imports a package module as `from dpconfig.<layer> import X` or `from dpconfig.<layer>.X import Y`, never by bare name, and a `dsvm_*` compiler module (package `duckstack-compiler`, §1.8) by bare name. The entry shim `duckypad_config` and the build scripts are flat in `src/`. Modules that log through `logging.getLogger(__name__)` have dotted logger names (`dpconfig.adapters.profile_reader`, for example); `console_log` keeps its fixed logger name `duckypad.console`.
- **Layer contracts.** `tests/test_layer_contract.py` checks every import, also inside functions. Besides the stdlib and its own layer, a module may import only the "May import" column, and never the "Never" column:

  | Contract | Layer | May import | Never |
  |---|---|---|---|
  | `DOMAIN` | `dpconfig.domain` | the six `dsvm_*` modules | `tkinter`, `hid`, `requests`, `platformdirs`, `webbrowser`, `subprocess`, `os`, `shutil`, `http`, `urllib`, `socket`, the other layers |
  | `ADAPTERS` | `dpconfig.adapters` | `dpconfig.domain`, `hid`, `psutil`, `requests`, `platformdirs`, `win32api`, `win32file` | `tkinter`, `webbrowser`, the service layer, the entrypoints |
  | `SERVICE_LAYER` | `dpconfig.service_layer` | `dpconfig.domain`, `dpconfig.adapters`, the six `dsvm_*` modules | `tkinter`, `webbrowser`, `os`, `subprocess`, `http`, `urllib`, `socket`, `dpconfig.adapters.shared`, the entrypoints |
  | `ENTRYPOINTS` | `dpconfig.entrypoints` | the three layers above, `certifi`, `darkdetect`, the six `dsvm_*` modules, the MCP SDK (`mcp`, `pydantic`; `pydantic` also for the core process) | `hid`, `requests`, `psutil`, `platformdirs`, `win32api`, `win32file`, `http`, `urllib`, `socket` |
  | `ENTRY_SHIM` | `duckypad_config` | `dpconfig.entrypoints.tk.tk_gui` | `tkinter` |
  | `CORE_SHIM` | `duckypad_core` | `dpconfig.entrypoints.core_process` | `tkinter` |

  Every app module must be under exactly one contract, so a new flat module or package folder fails the test until it has one. In `dpconfig.entrypoints.tk` the Tk-free modules import neither `tkinter` nor a Tk module. `dpconfig.entrypoints.common` is under `ENTRYPOINTS` like every entrypoint module, and an extra check (`COMMON`) also forbids it `tkinter` and `darkdetect` (also inside functions) and the whole `dpconfig.entrypoints.tk` package. `dpconfig.entrypoints.mcp_server` (F4) is under `ENTRYPOINTS` too, and its extra check (`MCP_SERVER`) forbids it `tkinter`, `darkdetect`, the Tk package and every module that reaches a device: the HID and drive adapters (`dp20_dumpsd`, `hid_common`, `hid_find`, `hid_open`, `hid_op`, `hid_transport`, `posix_volume`, `scan_md5`, `sync_exec`, `win_volume`), `connect_flow`, `drive_wait`, `export_flow`, `file_sync`, `fw_gate`, `save_flow` and `device_wiring`. Only its `mcp_app` imports `mcp` (`test_only_the_mcp_server_imports_the_mcp_sdk`). `dpconfig.entrypoints.core_process` (F2 phase 3) is under `ENTRYPOINTS`, and its extra check (`CORE_PROCESS`) forbids it `tkinter` and `darkdetect` (also inside functions), the Tk package and the MCP server. `dpconfig.entrypoints.cli` (F13, the `push` command) is under `ENTRYPOINTS`, and its extra check (`CLI`) forbids it `tkinter` and `darkdetect` (also inside functions), the Tk package, the MCP server, the core process and the MCP SDK (`mcp`, `pydantic`). `pydantic` is imported only by `mcp_app` and the core process's `protocol` and `records` (`test_only_the_mcp_server_and_the_core_import_pydantic`). `test_flows_import_no_adapter_function` pins the adapter names `connect_flow` and `save_flow` import.
- **Where toolkit-neutral UI code goes.** A module that meets the `SERVICE_LAYER` contract unchanged goes to `dpconfig.service_layer`, beside the `ui_ports` it talks through. A module without Tk that needs what that contract forbids (`os`, `subprocess`, `webbrowser`, `certifi`, `dpconfig.adapters.shared`) goes to `dpconfig.entrypoints.common`, which a second UI could import too. No contract is loosened to place a module. What draws or reads Tk widgets stays in `dpconfig.entrypoints.tk`.
- **Explicit imports.** App modules import each name from the module that defines it. Only the `dsvm_*` compiler files still use `from dsvm_common import *`.
- **`__all__`.** Every module in `src/dpconfig` defines `__all__` (`tests/test_public_names.py`; the empty `__init__.py` files have none). The entry shim `duckypad_config` has none, nor do the build scripts `_build_windows` and `_build_mac_pyinstaller` (`_zip_source` has one).
- **Import guards.** Tests pin the module splits: `tests/test_device_model_imports.py` (the model-only modules import neither `hid` nor `hid_common`), `tests/test_shared_split_imports.py` (who imports `shared`), `tests/test_duck_objs_split_imports.py` (who imports `profile_reader`) and `tests/test_sync_plan_split_imports.py` (`sync_plan` reads no file; only `file_sync` imports `sync_scan`); they share the import scan in `tests/import_scan.py`. `tests/test_layer_contract.py` checks the layer contracts (see Package layout above). `tests/test_import_contracts.py` runs import-linter on the transitive contracts in `[tool.importlinter]` of `pyproject.toml` (a forbidden module reached through a chain of imports also fails).
- **Text files.** Every profile text file is read and written through `text_io`: UTF-8 with LF on every OS, read with a fallback to the old Windows locale codec (B54). No module opens a profile file with a bare `open()` in text mode.
- **Known bugs.** A known bug that is kept on purpose is tagged `# B<N>` where it happens. A fixed bug loses its tag, except in the `dsvm_*` compiler files (in the fork), which keep their `# B<N> fix` comments.

### 1.2 Entry point: `duckypad_config` and `tk_gui`

`src/duckypad_config.py` is the entry shim. It holds the changelog string, `THIS_VERSION_NUMBER` (`'4.1.0-alpha.1'`; the build scripts read the file as text to find it) and `main()`, which calls `tk_gui.main(THIS_VERSION_NUMBER)`. `if __name__ == '__main__': main()` is the entry of the source run and of both PyInstaller builds. It imports only `tk_gui`.

`dpconfig.entrypoints.tk.tk_gui` is the only module that wires the GUI together. It gets the app version as an argument and never imports the shim. Importing it builds nothing: no window, no network call and no app-data write. The one side effect at import is `app_bootstrap.configure_process()`, called right after the import block, which sets `SSL_CERT_FILE`. No other module sets it, and none prints at import.

What it holds:

- **Pure values.** `APP_CONFIG = AppConfig.from_env(os.environ)` with its alias `UI_SCALE`, `APP_STATE` (the one `app_state.AppState`, section 4), `WINDOW` (an empty `ui_app.AppSlot`) and `WELCOME_LINES`.
- **Startup.** `main(version)` calls `start_gui(version)`, arms the 500 ms `repeat_func` timer and runs `root.mainloop()`. `start_gui` calls `prepare_app_data` (the three app-data folders, then the welcome lines through `console_log.console`, B46) and `startup_checks.load_stdlib` (stdlib ensure, load of the cached copy into `APP_STATE.session.settings`, then a fetch on a daemon thread), builds the window with a `Tk()` root, then `ui_app.build_app(lambda: root, spec, app_callbacks(theme, version))`, fills `WINDOW`, installs the close guard (`ui_input_lock.guard_close`), shows expansion module 1 with `key_grid_flow.show_page` and calls `root.update()` once. While no operation runs, `repeat_func` applies the startup results that have arrived (`APP_STATE.background.apply_finished`), then runs the live syntax check when the last script edit is at least 0.75 s old. It always recolours the "Edit Headers" button and re-arms itself.
- **The built window.** `WINDOW` is a fill-once `ui_app.AppSlot`. Every wrapper reads the widgets through `WINDOW.app`, a frozen `ui_app.App`. A read before `start_gui` fills it raises `ui_app.AppSlotError`.
- **Port builders.** Each is built on every call, from the current module names and `WINDOW.app`, so tests and runners can replace a name after import (the device, sync and file adapters in `device_wiring`): `connect_ports`, `save_ports`, `fw_gate_ports`, `profile_list_ports`, `script_editor_ports`, `key_config_ports`, `key_grid_ports`, `session_view`, `status_line` (a `ui_dashboard.TkStatusLine`), `grid_view` (a `ui_key_grid.TkGridView` over `ui_reset`, `update_profile_display`, `enable_buttons`, `show_relf`, `hide_relf` and the profile list), `msc_wait` (a `drive_wait.MscWait`) and `header_editor_deps` (a `ui_header_editor.HeaderEditorDeps`). `TkDialogs` is the port adapter over `messagebox` and `filedialog`, looked up on every call. `CONNECT_GRID_ERRORS` (`TclError` and the Tk-free `ui_ports.GRID_ERRORS`: `LookupError`, `TypeError`, `ValueError`; B96) is defined here and passed to Connect as `ConnectPorts.grid_errors`.
- **Device helpers.** `put_duckypad_in_msc_mode_and_get_drive_path` (Connect's and Save's `msc_drive`, over `drive_wait.msc_drive_path`; it wraps `msc_wait()` with `offload.offload_drive_wait`), `ask_user_to_select_a_duckypad` (Connect's `pick`, over `ui_dialogs.pick_duckypad`; then `ui_input_lock.hold`, because the picker took the grab), `show_device_progress` (the progress callback of the SD dump and the sync, over `status_print.ui_print`) and `dpp_is_fw_compatible` (Connect's `fw_compatible`, over `fw_gate`; it wraps `fw_gate_ports()` with `offload.offload_fw_gate`).
- **Exclusive operations (B11).** `run_exclusive(name, action)` is `operation.run_exclusive` over `APP_STATE` and `ui_input_lock.input_locked`. `connect_button_click`, `save_click`, `import_profile_click` and `export_profiles` run their work through it. A new long operation must do the same. `connect_button_click` and `save_click` wrap their ports with `offload.offload_connect` / `offload_save` over `APP_STATE.jobs`, so `connect_ports` and `save_ports` still carry the real callables; `import_profile_click` and `save_and_zip` use `offload_save` too, for the unzip, the temp folder and the zips. `save_click` and `save_and_zip` first call `startup_checks.finish_stdlib_fetch`, inside the operation. `close_guard` builds the `close_flow.CloseGuard`; its `has_unsaved_changes` first stores what the text boxes still hold (`ui_pending_edits`), then asks `Session.has_unsaved_changes` (B40). `connect_ports` carries the same function (B142).
- **Button commands.** A widget whose click only runs a Tk-free flow function gets `partial(run_flow, <flow function>, <port builder>)` in its callback record: `run_flow` drops a Tk event and calls the flow with `APP_STATE` and fresh ports (B75, no one-line wrapper per button). The wrappers that remain do more, or are called from elsewhere too: `connect_button_click` (`connect_flow`), `save_click` and `import_profile_click` (`save_flow`), the script-editor wrappers `script_textbox_modified`, `script_textbox_event` (it also clears the box's modified flag) and `check_syntax(*, force=False)` (`script_editor_flow`), the key-config wrappers `keyname_textbox_modified_event` (it also clears the name box's modified flag) and `key_rename_click` (`key_config_flow`), and the key-grid wrappers `ui_reset`, `enable_buttons`, `update_profile_display`, `update_key_button_appearances`, `key_button_click` (it passes the slot's index in `WINDOW.app.key_grid.slots`), `key_button_click_event`, `show_relf`, `hide_relf`, `button_drag_start`, `update_keylist_index` and `clear_key_grid` (`key_grid_flow`). `click_selected_key` is Key Config's `reselect_key`; it gets the widget from `selected_key_button()`, which raises `TypeError` when no key is selected. Also here: `backup_button_click` (over `backup_folder.open_backup_folder`), `edit_header_button_click` and `update_header_button_color` (over `ui_header_editor`), `show_app_update` (shows "Checking..." and starts the app-update check in the background; `ui_dashboard.build_footer` calls it once, mid-build), and the export (`export_profile_click` over `ui_dialogs.pick_profiles_to_export`, with `ask_export_dir` and `export_profiles`, which runs `save_and_zip` exclusively over `export_flow.save_and_zip`).
- **Callback records.** `DASHBOARD_CALLBACKS`, `PROFILES_CALLBACKS`, `KEY_GRID_CALLBACKS`, `KEY_CONFIG_CALLBACKS`, `SCRIPT_EDITOR_CALLBACKS` and `TRANSFER_CALLBACKS`, at module level because they hold no widget (`RESOURCE_LINKS` is in `web_links`; `app_callbacks` binds `open_url_safe` to each link); `app_callbacks(theme, version)` joins them into a `ui_app.AppCallbacks` and returns it through `ui_app.guard_callbacks`, so they do nothing while an operation runs; the records themselves stay raw.

Imports: the modules `duck_objs`, `check_update`, `close_flow`, `connect_flow`, `drive_wait`, `export_flow`, `fw_gate`, `save_flow`, `update_label`, `load_notice`, `profile_list_flow`, `script_editor_flow`, `key_config_flow`, `key_grid_flow`, `operation`, `offload`, `startup_checks`, `backup_folder`, `device_wiring`, `ui_app`, `ui_dashboard`, `ui_dialogs`, `ui_header_editor`, `ui_input_lock`, `ui_key_config`, `ui_key_grid`, `ui_profiles`, `ui_script_editor`, `ui_text`, `app_bootstrap`, `web_links` and `darkdetect`; names from `app_state` (`AppState`), `session` (`Session`), `app_config` (`AppConfig`), `console_log` (`console`), `ui_dashboard` (`TkStatusLine`, `TkUpdateLabel`), `ui_key_grid` (`TkGridView`), `ui_ports` (`GRID_ERRORS`, `ConnectPorts`, `DeviceInfo`, `FwGatePorts`, `KeyConfigPorts`, `KeyGridPorts`, `ProfileListPorts`, `SavePorts`, `ScriptEditorPorts`), `ui_theme` (`Theme`), `device_model` (`DuckyPadDevice`), `shared` (the app-data paths, `ensure_dir`, `open_directory_in_file_browser`), `status_print` (`ui_print`) and `tkinter` (`Button`, `Label`, `TclError`, `Tk`, `filedialog`, `simpledialog`, `askcolor`, `messagebox`); stdlib `os`, `sys`, `time`, `functools.partial`, `typing`.

History moved to [archive](archive/architecture-history.md#history-of-tk_gui-section-12).

### 1.3 `dpconfig.entrypoints.tk`: Tk modules

| Module | Responsibility | Imports (app modules; plus `tkinter`) |
|---|---|---|
| `ui_app` | The whole main window in one call. `build_app(make_root, spec, callbacks)` makes the root with `make_root` (`tk_gui` passes a factory that returns the `Tk()` root `start_gui` made first), sets the title (`WINDOW_TITLE_PREFIX` and the version), the size `WINDOW_WIDTH` x `WINDOW_HEIGHT` (1070x605) at the UI scale, not resizable, and scales Tk's named fonts (`ui_widgets.scale_tk_fonts`). It then builds, in this order: Dashboard (`NOT_CONNECTED_STATUS`), Profiles, the encoder frames and Onboard Switches, Key Config, Scripts, Resources and Updates (the startup app-update check runs between the two update labels, through `AppCallbacks.show_app_update`), the resource buttons, Import and Export, the key hint and the Expansion Modules frame. Every `root.update()` stays inside the frame builders. Returns the frozen `App` (`root`, `theme`, `dashboard`, `profiles`, `key_config`, `script_editor`, `footer`, `transfer`, `key_grid`). Frozen `WindowSpec` (`version`, `scale`, `theme`) and `AppCallbacks` (the five frame callback records, `show_app_update`, `resource_links`, `transfer`). `AppSlot` holds the one built window of a process: empty at import, `fill` once; `app` raises `AppSlotError` (a `RuntimeError`) before `fill`, and a second `fill` raises it too. `guard_callbacks(callbacks, busy)` wraps every field of the six frame records (`dashboard`, `profiles`, `key_grid`, `key_config`, `script_editor`, `transfer`) with `operation.unless_busy`, except `UNGUARDED` (`name_modified` and `modified`, the `<<Modified>>` handlers, which must always clear Tk's modified flag); `resource_links` and `show_app_update` stay raw. | `app_config` (`scale_px`), `operation` (`unless_busy`), `ui_dashboard`, `ui_profiles`, `ui_key_grid`, `ui_key_config`, `ui_script_editor`, `ui_theme` |
| `ui_dashboard` | The Dashboard frame and the Resources and Updates frames. Frozen `DashboardCallbacks` (`connect`, `save`, `backups`, `edit_header`), `Dashboard` (status `StringVar`, `save_button`, `backup_button`, `edit_header_button`) and `Footer` (`resources_frame`, `fw_update_label`). Port adapters `TkStatusLine` (`ui_ports.StatusLine` over the status `StringVar` and a `pump`, `root.update`) and `TkUpdateLabel` (`ui_ports.UpdateLabelView` over a `Label`: text, colours, and with a click the `CLICK_CURSOR` and the `<Button-1>` binding, B98). `build_dashboard` (the `StringVar` before the frame, one `root.update()` after the frame is placed), `build_footer` (calls the injected `show_app_update` with the app-update label before the firmware label exists) and `build_resource_buttons` (from `ui_layout.resource_buttons`). | `app_config`, `ui_layout`, `ui_text` (`edit_header_button_name`), `ui_theme`, `ui_widgets` (`place_at`), `update_label` (`UpdateLabel`) |
| `ui_profiles` | The Profiles frame. Frozen `ProfilesCallbacks` (`select`, `shift_up`, `remove`, `shift_down`, `add`, `duplicate`, `rename`, `bg_color`, `kd_color`, `dim_unused`, `halfstep`, `kd_checkbox`), `TransferCallbacks` (`import_profiles`, `export_profiles`), `Toggle` (`var`, `box`), `ProfileButtons`, `ProfileOptions`, `Profiles` (`frame`, `names`, `listbox`, `buttons`, `options`, `scale`; it holds every variable so none is collected) and `TransferButtons`. Port adapters `TkProfileListView` (`ui_ports.ProfileListView`) and `TkProfileDialogs` (`ui_ports.ProfileDialogs` over the injected `askstring`, `askcolor` and `showinfo`; `parent=` always, `initialvalue` only when given). `build_profiles` makes the names `StringVar` before the frame, calls `root.update()` once after it is placed, measures the New/Duplicate width from it and makes each `IntVar` right before its Checkbutton, so the Checkbutton numbers stay as they were. `build_transfer_buttons` builds Import and Export late. | `app_config`, `profile_codec` (`Rgb`) |
| `ui_key_config` | The Key Config frame. Frozen `KeyConfigCallbacks` (`name_modified`, `remove`, `custom_color`, `allow_abort`, `dont_repeat`, `color`) and `KeyConfig` (`frame`, `limit_label`, `name_box`, `remove_button`, the three `ui_profiles.Toggle`s `custom_color`, `allow_abort`, `dont_repeat`, and `color_swatch`); the limit texts `KEY_NAME_LIMIT_PORTRAIT`, `KEY_NAME_LIMIT_LANDSCAPE`, `KEY_NAME_LIMIT_DP20`. Port adapters `TkKeyConfigView` (`ui_ports.KeyConfigView`) and `TkColorPicker` (`ui_ports.ColorPicker` over an injected `askcolor`, no parent). `build_key_config(root, scale, left, callbacks)` places the frame right of `left` (the Profiles frame), keeps three `root.update()` points, makes each `IntVar` right before its Checkbutton and starts the name box disabled. | `app_config`, `profile_codec` (`Rgb`), `ui_profiles` (`Toggle`) |
| `ui_script_editor` | The Scripts frame. Frozen `ScriptEditorCallbacks` (`instructions`, `modified`, `press`, `release`) and `ScriptEditor` (`frame`, `instructions`, `textbox`, `press_tab`, `release_tab`, `status`, `tab`). Port adapter `TkScriptEditorView` (`ui_ports.ScriptEditorView` over the frame and a `Theme`: `ok` / `text` colours for the On Release tab, `ok` or `'red'` for the label, the `error` tag). `build_script_editor(root, scale, theme, callbacks)` builds the frame unplaced, with four `root.update()` points; it makes the tab `IntVar` itself (B95), and the record holds it. The tab width is measured with one `font.Font` right before the box; the `<<Modified>>` binding, the `error` tag (`#ffff00`) and the right-click menu come after the box is placed. | `app_config`, `ui_theme`, `ui_widgets` (`add_right_click_menu`) |
| `ui_key_grid` | The key grid, built in three calls: `build_onboard(root, scale, theme, left, callbacks)` (the Rotary Encoders frame and its 2020 stand-in with the "Check out duckyPad Pro" link, the encoder frame shown, then Onboard Switches right of `left` with Rotate, its `IntVar` made right before it, the instruction, the 20 onboard slots, the 6 encoder slots with their captions and the 10 spare labels; returns the frozen `Onboard`), `build_key_hint` (the "<-- Select a key" label) and `build_expansion` (Expansion Modules: -, +, the module name, CH1 to CH8 and 32 slot labels; it takes the theme and makes the frame's 2020 stand-in last and unplaced; returns the frozen `Expansion`, with `tease` and `scale`). `join_key_grid` returns the frozen `KeyGrid`, whose `slots` tuple is the 68 slots in `key_slots.SLOT_ORDER`, with the places at the UI scale. `check_slot_count` raises `SlotCountError` after each part. `make_key_slot` gives a slot the key look, with the font of `key_slot_font(scale)` (`-size 13` at scale 1; no family, so Tk's fallback one, B81). `show_encoders` / `hide_encoders` and `show_expansion` / `hide_expansion` swap the frames and their 2020 stand-ins (B13). Expansion slots of another page are not placed (`TkKeyGridView.hide_channels`, B82). Frozen `KeyGridCallbacks` (`rotate`, `click`, `drag_start`, `drag_release`, `page_minus`, `page_plus`, `open_dpp`). Port adapters: `TkKeyGridView` (`ui_ports.KeyGridView` over the `KeyGrid`; `hide_keys` is `place_forget` on the given slots, B13), `TkProfilePanel` (`ProfilePanelView` over `ui_profiles.Profiles`), `TkKeyPanel` (`KeyPanelView` over `ui_key_config.KeyConfig`), `TkScriptPanel` (`ScriptPanelView` over a `ui_script_editor.TkScriptEditorView` and the hint), `TkSession` (`SessionView` over the Dashboard, Profiles, transfer buttons, Key Config and Rotate; it keeps the asymmetry between reset and load) and `TkGridView` (`ui_ports.GridView` for Connect and Save: a frozen record of the GUI's functions and the profile list). | `app_config`, `key_slots`, `ui_dashboard`, `ui_key_config`, `ui_layout`, `ui_ports`, `ui_profiles`, `ui_script_editor`, `ui_theme`, `ui_widgets` |
| `ui_widgets` | Widget helpers. The right-click menu of the script and header text boxes, built from the `RIGHT_CLICK_MENU` table of frozen `MenuEntry` records (Cut, Copy, Paste, Delete, separator, Undo, Redo, separator, Select All) and bound to `RIGHT_CLICK_SEQUENCES` (`<Button-3>`, `<Button-2>`, `<Control-Button-1>`); `update_menu_states` (Cut, Copy and Delete need a selection, Paste a clipboard; its two excepts catch only `TclError`); `add_right_click_menu`; `place_at` and `make_slot_label`; `scale_tk_fonts(root, scale)` scales Tk's named fonts (B52). | `ui_theme` (`scale_font_size`), `ui_layout` (`Placement`) |
| `ui_dialogs` | The GUI's own modal windows. `pick_duckypad(parent, rows, scale)` (the device picker), `pick_profiles_to_export` (the export picker), both modal over `parent`. The firmware prompts and other message boxes are plain `messagebox` calls elsewhere. The wait for the Pro's drive is `drive_wait`. `show_root_notice`: the "cannot open the browser as root" box `tk_gui` gives to `web_links.open_url_safe`; it prints only `TclError` and `RuntimeError` (B70). | `app_config`, `console_log`, `web_links` (`ROOT_BROWSER_NOTICE`) |
| `ui_header_editor` | The "Edit Headers" window: the user header editor and the stdlib frame, modal (`grab_set`, `parent.wait_window`). `open_header_editor(parent, settings, deps)` over the frozen `HeaderEditorDeps` (`dialogs`, `stdlib_path`, `open_folder`, `fetch_stdlib`, `recheck_script`, `open_stdlib_docs`, `theme`, `scale`) and the `YesNoDialogs` protocol. `HeaderEditor` checks the text (`header_check.store_and_check`, then the status text and the bad line's highlight), keeps one pending check (`schedule_check`, `CHECK_DELAY_MS` = 500) and saves and closes (then re-checks the selected key's script). `stdlib_fetch_click` starts the stdlib download through `HeaderEditorDeps.fetch_stdlib` and shows its result later (B20); `color_header_button` marks the button when the header has content (the plain colour is the theme's `text`, B41). | `ds_stdlib`, `header_check`, `app_config`, `dp_constants`, `duck_objs`, `ui_text`, `ui_theme`, `ui_widgets` |
| `ui_input_lock` | (B11) Keeps mouse and keyboard away from the main window while an operation runs. `input_locked(root)` is a context manager: `root.update()`, a 1x1 frame named `LOCK_NAME` (`input_lock`) whose only bindtag is its own, `update_idletasks()` to map it, then grab and focus; at the end one more `root.update()` under the lock, then the frame is destroyed and the focus given back if that widget still exists. Meanwhile the root's cursor is `BUSY_CURSOR` (`watch`). `hold(root)` takes the grab and the focus again after a window with its own grab; it does nothing when not locked, and logs a `TclError`. `guard_close(root, guard, platform)` sets `WM_DELETE_WINDOW` and, on macOS, `::tk::mac::Quit`. What a close does is `close_flow`. The frame exists only while locked. | `console_log`, `close_flow` |
| `ui_pending_edits` | (B40, B142) Text the model does not have yet when the window closes or Connect starts: `store_box_edit(box, store)` runs the box's `<<Modified>>` handler when that event is still queued, `store_open_header(root, settings)` stores the text of an open header window (it stores its own text 500 ms after an edit). | `duck_objs`, `header_check`, `ui_text` |

### 1.4 `dpconfig.entrypoints.tk`: Tk-free support

These modules import no Tk but serve the Tk window: pixel places, fonts and colour names, the status `StringVar`. The UI flows, `AppState`, `operation`, `offload`, `startup_checks`, `ui_text` and `app_config` are in section 1.5.

| Module | Responsibility | Imports |
|---|---|---|
| `ui_layout` | Frozen `Placement`, `Caption`, `RotaryRow` and `ResourceButton` records built per UI scale: `portrait_placements` (20 grid keys), `landscape_placements` (`(slot, placement)` in the old call order), `rotary_rows` (6 encoder slots and captions), `expansion_captions` (CH1 to CH8), `expansion_placements` (8 channels of the shown module), `resource_buttons` (5, keyed to their link). Every position, size and gap is scaled (B42). | `app_config` (`scale_px`), `dp_constants`, `key_slots` (`SLOT_ORDER`) |
| `ui_theme` | Frozen `Theme.detect(is_dark=, platform=, scale=)`: `link` (blue / skyblue1), `ok` (green / palegreen), `text` (black / white), `default_button_color` (grey on Linux, else `SystemButtonFace`), `monospace_font` (Consolas / Menlo / Monospace / Courier, size 10 at scale 1). `label_colors` (the update labels, B41). `is_dark_color` tells a dark Tk colour. It never imports `darkdetect`; the GUI passes one `tk_gui.is_window_dark` result. `scale_font_size` is `scale_px` for a Tk font size, never 0. | `app_config` (`scale_px`), `update_label` |
| `status_print` | `ui_print(text, tk_root_obj, ui_text_obj)` with the `StatusVar` and `UiPump` protocols (`str(text)` into the status variable, then `update()`; nothing when either is None). Tk-free. | none |

### 1.4.1 `dpconfig.entrypoints.common`: entrypoint code without Tk

These modules need `os`, `subprocess`, `webbrowser`, `certifi` or `dpconfig.adapters.shared`, so they cannot be in the service layer; they know no toolkit, so a second UI could use them. Dialogs come in as arguments.

| Module | Responsibility | Imports |
|---|---|---|
| `device_wiring` | The composition of the device, sync and file adapters with the ports: `connect_deps(ConnectUi)`, `save_deps(SaveUi, config)` (binds `config.backup_keep` into `backup_retention.prune_backups`), `export_deps(ask_yesno)` and `msc_wait(config, status, pump)`. `ConnectUi` and `SaveUi` are the frozen records of what only a UI can supply (picker, firmware gate, drive wait, progress, pump, unsaved-changes check). The records carry the raw calls; the UI wraps them with `offload`. It is here and not in the service layer because it needs `shared`. The GUI test runner replaces the device modules in its namespace. | `backup_retention`, `device_backup`, `dp20_dumpsd`, `hid_common`, `hid_find`, `hid_op`, `link_check`, `profile_store`, `profile_transfer`, `progress_report`, `shared`, `app_config`, `drive_wait`, `export_flow`, `file_sync`, `ui_ports`, `worker` |
| `flash_device` | (F17) `real_adapters(config, lock, status)`: `flash`'s `FlashAdapters` over the app's calls (`hid_op.scan_duckypads`, the drive lookup by label, the card listing and free space, `firmware_fetch`, `lock`: the CLI passes `core_lock(app_data)`, a `session_lock.SessionLock` opened for the run, the core `flash.HeldByCaller`; `status` shows the drive wait) and the write port `PadWriter` (`open_card` is Save's drive wait `drive_wait.msc_drive_path`; `copy` writes `<name>.part`, syncs and renames it through `write_file`; `eject` and `reboot` are Save's `hid_op` calls; `wait_for_pad` waits for the pad to drop off USB, then to answer again, and returns `PadStayed` when it never drops off). | `firmware_fetch`, `hid_op`, `session_lock`, `console_log`, `flash`, `device_wiring`, `drive_wait`, `app_config`, `ui_ports` |
| `web_links` | `open_url_safe(url, show_root_notice=...)` (on Linux as root it prints the URL and calls the notice the UI passed in, which shows `ROOT_BROWSER_NOTICE`, else `webbrowser.open`), the nine link functions, each taking the UI's `open_url`, `RESOURCE_LINKS` (what each resource button opens), `stdlib_readme_url` and `open_stdlib_doc_url`. Imported by `tk_gui` and `ui_dialogs`. | `console_log` |
| `app_bootstrap` | `configure_process()`: `SSL_CERT_FILE = certifi.where()`. `tk_gui` calls it at import, so it runs before `main()` can fetch anything; `core_process.core.main` calls it after it claims stdout. `end_process()` flushes stdout and ends the process with `os._exit`, for a Yes to the close question. | `console_log`; `certifi` |
| `backup_folder` | `open_backup_folder(path, platform, open_url)`: `open` on macOS, `xdg-open` on Linux, `open_url` elsewhere. Tk-free. | - |
| `log_setup` | (F16) One log format for the core process, `push` and the MCP server; each calls `configure(entry, env)` once at start (`CORE`, `CLI`, `MCP`). It gives the root logger a stderr handler and a `RotatingFileHandler` on `<app data>/logs/<entry>.log` (`LOG_DIR`, `LOG_MAX_BYTES` 1 MB, `LOG_BACKUPS` 3, UTF-8 with backslash escapes; `_SharedRotatingFileHandler`, whose rollover keeps appending to the file when the OS refuses the rename, as Windows does while another process has it open) in `LOG_FORMAT` (ISO local time with ms and offset, level, logger, `[operation]`, message). `log_level` reads `DUCKYPAD_LOG_LEVEL` for the app loggers (`APP_LOGGERS`); other loggers stay at INFO or above. In the core and the MCP server the console's records join the log instead of stdout; `push` keeps the console on stdout (`Entry.console_on_stdout`). `OperationTag` fills `[operation]` from what it `follow`s (the core: `AppState.operation`; `push`: `push`). A log folder that cannot be made leaves the file out with one warning. The Tk app never calls it. Live description: [logging.md](logging.md). | `console_log` (`write_line`), `shared` |

### 1.4.2 `dpconfig.entrypoints.mcp_server`: the MCP server (F4)

The stdio MCP server that lets an agent compile duckyScript and read and write profile trees in local folders; it never reaches a device (owner decision 2026-12-04). Tools, write rules and how to register it: [mcp-server.md](mcp-server.md).

| Module | Responsibility | Imports |
|---|---|---|
| `tree_tools` | Seven of the eight tools (`check_script`, `list_profiles`, `read_profile`, `write_key`, `clear_key`, `write_profile_config`, `create_profile`) as plain functions over a `Workspace` (from `paths`), `Target` (tree, model) and the edit records `KeyEdit` and `ProfileEdit`. Writes go through `tree_change.apply` (each call's files as one change) and `profile_store.config_text` after `compile_service.compile_key` and `size_error`; `config.txt` is rewritten only when nothing on disk would be lost (`_require_lossless_config`, B4), `profile_info.txt` is only appended to. Only `clear_key` deletes: the key's own files (`key<N>.txt`, `.dsb`, `-release.txt`, `-release.dsb`), after rewriting `config.txt` without its lines; never files the load left out. `read_profile` gives each key a `role` (`_role`: grid place in portrait or landscape, encoder 1 the upper knob, expansion module and channel). Compile errors get the header texts (`_no_header_message` for `USE_UH` with no header, `_header_function_hint` for a header function called without `USE_UH`) or the `keywords.hint`. Every tool resolves its paths and checks them with `paths` ([mcp-server.md §4](mcp-server.md)). | `keywords`, `paths`, `tree_change`, `ds_stdlib`, `profile_store`, `load_report`, `text_io`, `device_model`, `domain_errors`, `dp_constants`, `duck_objs`, `key_layout`, `key_slots`, `profile_codec`, `profile_limit`, `profile_names`, `script_text`, `compile_service`, `ui_text` |
| `paths` | The root and write guards: `Workspace` (root, app-data folder, stdlib cache, `label_of`) and `RefusedError`; `under_root` and `inside_root` (a real path inside the root, by file identity), `escaping_links` (links out of the root in a tree, refused with their names), `writable` (refuses a folder named like the Pro's drive label, `DUCKYPAD_MS_MOUNTPOINT` or a Windows volume of that label, via `device_drive_name`, and the app-data folder), and the path texts of refusals: `shown` (under the root; the root as `'.' (the root folder)`) and `shorten` (the root taken out of passed-on messages). | `volume_label`, `app_config` |
| `tree_change` | `apply`: one tool call's file changes (`Put`, `Remove`, `MakeFolder`) made as one, all of them or none. Every path is checked with `paths.writable` before the first change; each file goes to a flushed hidden temp file renamed onto the target, with the old content kept beside it, and a removed entry is first renamed aside. A failure takes back the steps before it; `PartialChangeError` (an `OSError`) names what each step left when that fails too ([mcp-server.md §3](mcp-server.md)). | `paths`, `text_io` |
| `keywords` | The eighth tool, `list_keywords`, and the `hint` of an unknown name that `tree_tools` adds to a compile error: the compiler's names from `dsvm_common` grouped with the `USE_UH` and `USE_STDLIB` directives, and the closest ones (`difflib`; none for a name it already knows). | `dsvm_common` |
| `mcp_app` | `build_server(Workspace)`: an `mcp.server.MCPServer` with the eight tools and their hints; a lock serializes the calls and `RefusedError` becomes `ToolError`. `main(argv)` parses `--root`, starts the log (`log_setup.configure(log_setup.MCP, ...)`, F16) and serves over stdio with `Workspace(root, shared.app_save_path, shared.ext_lib_path)`. | `keywords`, `paths`, `tree_tools`, `ds_stdlib`, `shared`, `log_setup`; `mcp`, `pydantic` |
| `__main__` | `python -m dpconfig.entrypoints.mcp_server` runs `mcp_app.main`. | `mcp_app` |

### 1.4.3 `dpconfig.entrypoints.core_process`: the core as a process (F2 phase 3)

The app without a window, for the new UI's shell: JSON lines over stdio, one flow thread, one operation at a time. Protocol and client rules: [f2-new-ui/core-protocol.md](f2-new-ui/core-protocol.md). The entry file of its frozen build is `src/duckypad_core.py`.

| Module | Responsibility | Imports |
|---|---|---|
| `protocol` | The Pydantic records at the boundary (frozen, strict, no unknown fields): `Hello`, `CommandMessage` and the commands (each with a `CommandKind`: query, edit or operation: `GetState`, the operations `OpenFolder`, `Connect`, `Save`, `ImportProfile`, `ExportProfiles`, `CloseRequest`, the edit `FetchStdlib`, and the editor's edits such as `SelectProfile`, `SelectKey`, `RenameKey`, `UndoKeyEdit`, `StoreScript`, `CheckScript`, `StoreHeader`; colours as `HexColor`), `Answer`, `Flushed` (with `FlushEdit`), `HelloReply`, `State` (with `AppUpdate`, `FirmwareUpdate`, `StdlibFetch`, the editor's `ProfileView`, `KeyView`, `KeyEditor`, `KeyUndo`, `EditorCheck`, `ScriptTab`, `KeyNameLimitKind`), `Reply`, `ErrorMessage`, `Question` (`QuestionKind`, `NO_ANSWER`, the picker's `DeviceChoice` rows), `FlushRequest`, `Status`, `Progress`; `ErrorCode` (with `cancelled`); `PROTOCOL`; `OTHER_SESSION` (`State.operation` behind the one-core gate, phase 6.1); `parse_client_message` (`json.loads`, then strict Python-mode validation, so a lone-surrogate path parses). | `records`, `pydantic` |
| `records` | Part of the contract, kept apart only to keep `protocol` short; `protocol` re-exports all of it: `Record` (the base), `CommandKind`, `HexColor` and the editor's commands (kind edit, `FetchStdlib` included). | `pydantic` |
| `transport` | `claim_stdout()` keeps a duplicate of fd 1 for the protocol and points fd 1 and `sys.stdout` at stderr. `LineWriter` sends one record per line of ASCII JSON (`ensure_ascii`, so a `surrogateescape` path survives) from any thread; the first failed write marks the UI gone, runs the `when_gone` hooks and never raises. `read_lines` yields stdin lines until end of file. | `console_log`, `protocol` |
| `bridge` | The dialog bridge. `Questions` sends a `Question` from the flow thread and blocks until the main thread hands in the `Answer`; `reset` answers the open question with `NO_ANSWER` (end of file, every `hello`, the first failed write) and, while detached, every later one at once. One reentrant lock covers registering and writing a question and a hello's reset and replies, so a reloaded page never gets a question already answered No. `BridgeDialogs`: the `ui_ports` dialog protocols and Connect's device picker over `Questions`. Questions whose No or OK goes on (D17) ask with `unanswered=True`, so no answer (a reset, no UI, a malformed answer) raises `ui_ports.ChoiceUnansweredError`: the model `askyesno` questions and the warning titles in `CHOICE_WARNINGS` (Save's stale key file `askyesno_warning` and its skipped-items `showwarning` notice). `Questions.flush` sends a `FlushRequest` and waits for the `Flushed` edits; no answer raises `ChoiceUnansweredError`. `CoreStatus`: `ui_ports.StatusLine` as `Status` messages, and a `progress` callback as `Progress` messages. | `console_log`, `protocol`, `transport`, `load_notice`, `stale_key_files`, `ui_ports` |
| `operations` | `Operations`: the handlers of `OpenFolder`, `Connect`, `Save`, `ImportProfile`, `ExportProfiles`, `CloseRequest` and `FlashFirmware` on the flow thread, each after the flush (`Editor.run_flushed` of `BridgeDialogs.flush`), and of `FetchStdlib`. `FlashFirmware` (F17) calls `firmware.flash_firmware`; once the copy to the connected Pro's card started (`FlashOutcome.pad_changed`) it resets the grid as a failed Connect does and drops the held firmware label, so nothing is editable until the next Connect or folder load. Import calls `save_flow.import_profile`, Export `export_flow.save_and_zip` (folder from the command or an `askdirectory`), the close request asks `close_flow`'s unsaved question and raises `editor.CommandCancelledError` on No; Connect passes `connect_prompts.open_failed_hint` in `ConnectDeps` (the macOS Input Monitoring hint or the Linux udev rule hint, F6). `start_app_update_check` puts the update label into the `EditorView`. Each builds its ports per call as `tk_gui` does (`BridgeDialogs`, `CoreStatus`, `CoreGrid`, the `device_wiring` deps through `Adapters`), offloads the blocking calls to `AppState.jobs` and calls `connect_flow.open_folder`, `connect_flow.connect_button_click` or `save_flow.save_click`; Save first waits for a running stdlib fetch (`startup_checks.finish_stdlib_fetch`) and passes the selected profile's name (F13); while nothing is editable (no load yet, a failed Connect, a firmware update of the connected pad) Save shows one error (`save_refusal_text`) and writes nothing, and Import and Export show theirs (`transfer_refusal_text`). `Adapters` holds what they call besides the UI (`Adapters.real`: `device_wiring` with `export_deps`, the firmware check, `web_links.open_url_safe`, `startup_checks.load_stdlib`, `fetch_latest_stdlib`, `flash_device.real_adapters` with `flash.HeldByCaller`); tests pass record fakes. `CoreGrid` is Connect's and Save's grid view over the `editor.Editor` (reset, refresh, first-profile selection, edit controls on); `FwLabel` stands in for the firmware label; `prepare_app_data` makes the app-data folders and writes the welcome lines (`WELCOME_LINES`) to the core's log (stderr and `core_process.log`, F16); `CORE_LOCK_PATH` is the one-core lock's file there. | `check_update`, `console_log`, `ds_stdlib`, `session_lock`, `shared`, `device_wiring`, `flash_device`, `web_links`, `bridge`, `editor`, `firmware`, `fw_label`, `protocol`, `close_flow`, `connect_flow`, `connect_prompts`, `drive_wait`, `export_flow`, `flash`, `fw_gate`, `key_grid_flow`, `offload`, `save_flow`, `session`, `startup_checks`, `app_config`, `app_state`, `ui_ports`, `ui_text`, `update_label` |
| `firmware` | (F17) `flash_firmware(command, session, dialogs, progress, adapters)`: F17's button over `flash.flash`. The target is the connected duckyPad (`connected_info`; model and serial, `request_for`) while one is connected, else the one the scan finds; `source` `file` with no path asks `askopenfilename` (`FILE_TITLE`). The `FlashUi` sends the questions, logged, to `BridgeDialogs.askyesno_warning` (no answer is No) and the steps to `CoreStatus.progress`, with `confirm_write` on, `UNSAVED_TITLE` as the write question when the connected pad is the target and the session has unsaved changes, and the app's refusal texts (`not_found_text`: the connected pad by model and serial, else `NO_PAD_TEXT`; `MANY_HINT`). The end is one `showinfo` or `showerror` titled `FLASH_TITLE` (a `FlashError` adds "Nothing was written."; a 2020 gets its manual steps; `RECONNECT_TEXT` when it changed the connected pad); a refused question shows nothing. Returns the `FlashOutcome`, None when no flash ran. | `console_log`, `device_model`, `protocol`, `flash`, `session`, `ui_ports` |
| `core` | `Core`: the main thread parses lines, answers `Hello`, queries and refusals, and gates edits and operations (`AppState.operation`); one flow thread (`core-flow`) runs them in order, then sends the new `State` and the `Reply` (`_finish`: if the state cannot be built, the last one goes out with the gate cleared and the reply is an `internal` error). A command that raises `editor.InvalidCommandError` becomes an `invalid` error, `editor.CommandCancelledError` or `ChoiceUnansweredError` a `cancelled` one, any other exception an `internal` one. A `Flushed` goes to `Questions.flushed`. The last `Hello` decides whether the UI is attached; each one answers the open question No. An `Answer` goes to `Questions`. End of file answers the open question No and lets the flow thread finish its queue. While it waits for a command, the flow thread runs the `idle` hook every `IDLE_S` (`build_core`: apply the finished background calls, then `Editor.recheck`) and sends a new state when it changed something. `take_state` builds the `State` from the `AppState` and the `editor.EditorView`; `new_app_state` is the empty start; `build_core` wires `Operations`, the `Editor` and the bridge into a `Core`; `serve_stdio` makes the app-data folders, holds the one-core lock (`session_lock.SessionLock` on `operations.CORE_LOCK_PATH`) until it ends, loads the stdlib, starts the app update check for `--app-version` and serves stdin; `main()` claims stdout, starts the log (`log_setup.configure(log_setup.CORE, ...)`, F16; `serve_stdio(..., log_tag=...)` makes `[operation]` follow `AppState.operation`) and runs it with `Adapters.real`. One core per app-data folder (phase 6.1): `FlowHooks.take_lock` tries the lock at start; a core that finds it taken starts with `AppState.operation` set to `OTHER_SESSION`, so the gate refuses every edit and operation, `close_request` is `ok` at once (nothing was loaded), and the flow thread tries the lock again before each idle tick and opens the gate when it gets it. | `console_log`, `session_lock`, `device_model`, `duck_objs`, `app_bootstrap`, `log_setup`, `fw_label`, `operations`, `transport`, `bridge`, `editor`, `protocol`, `app_config`, `app_state`, `load_notice`, `session`, `ui_ports` |
| `fw_label` | The firmware label of the loaded duckyPad and the device picker's rows (slice 4.9). `DeviceLabel` holds the label with the info reply the firmware gate checked; `fw_update_view` shows it (`State.fw_update`) only while that reply is the connected device's, by identity, else `FW_UNKNOWN`, so a refused or failed Connect and a local folder never show a label that is not theirs (DV-10); `kept_label` keeps the previous label after a Connect that did not load; `update_url` is the model's update page while an update is offered (`open_link` `firmware_update`). `is_unknown_model` and `UNKNOWN_MODEL_TEXT` are the message for a model this app does not know, where Tk stops silently (DV-9). `device_choice` gives a picker row (`DeviceChoice`). | `device_model`, `fw_window`, `protocol`, `ui_ports` |
| `key_undo` | Undo of the last key swap or Remove key (K10): the frozen records `KeySwap` and `KeyRemoval` (the profile object, the slots, the removed `dp_key` with its scripts), `undoable` (the edit while its profile is selected, its slots are shown and its slot is as the edit left it) and `undo_view` (`State.key_undo`). | `duck_objs`, `protocol` |
| `editor` | The editor commands (kind edit) on the flow thread: each calls the Tk handler of the same widget (`profile_list_flow`, `key_grid_flow`, `key_config_flow`, `script_editor_flow`, `header_check.store_and_check`) with ports built per call. `_View` is every editor view and dialog port at once, over the `EditorView` and one command's values (`_Input`): `askstring` answers the command's name, `pick_color` its colour, a box its state, a text box its text plus the one line break a Tk text box ends with (the model then holds what Tk keeps); drawing does nothing; a drag's `slot_boxes` put only the destination under the pointer (0, 0), so `find_slot` keeps its visible-slot rule. `EditorView` is what Tk keeps in widgets: the selected profile row, the tab, the edit controls' state (`editable`; every edit is `InvalidCommandError` while off) and the last script and header checks; it also holds the last key swap or Remove key (`key_undo`), which `move_key` and `remove_key` record, `undo_key_edit` reverses and every edit drops once it can no longer be undone. `store_script` and `rename_key` name the profile, slot (and tab) their text was typed for; a changed selection is `InvalidCommandError`, so a late text never lands on another key or tab. `state_fields` builds the editor's part of the `State` (the selected profile's keys without scripts through `key_grid_flow.key_face`, the 2020 key numbers through `key_layout.get_appropriate_key_index`, the limits, the selected key's name and shown script). | `console_log`, `duck_objs`, `key_layout`, `key_slots`, `profile_codec`, `profile_limit`, `script_text`, `bridge`, `fw_label`, `key_undo`, `protocol`, `header_check`, `key_config_flow`, `key_grid_flow`, `profile_list_flow`, `script_editor_flow`, `app_state`, `ui_ports`, `ui_text` |
| `ts_types` | `render()` generates `PROTOCOL`, `OTHER_SESSION` and the TypeScript types of the records in `protocol` (every name in its `__all__` and every record or enum a field names; an annotation it does not know, or a field alias, raises `TypeError`); run as a module it writes them to `app/src/generated/core-protocol.ts`. Not imported by the core. | `protocol` |
| `__main__` | `python -m dpconfig.entrypoints.core_process` runs `core.main`. | `core` |

### 1.4.4 `dpconfig.entrypoints.cli`: the `push` and `flash` commands (F13, F17)

`push` is today's Connect and Save without a window, with a local profile folder as the model: `python -m dpconfig.entrypoints.cli push <folder>` from `src/`; rules and options: [hid-dev-loop.md](hid-dev-loop.md) §3.2. `flash` puts a firmware file on a pad: `python -m dpconfig.entrypoints.cli flash (--latest | --file <path>) ...`; checks, writes and recovery: [firmware-update.md](firmware-update.md). No frozen build ships either yet.

| Module | Responsibility | Imports |
|---|---|---|
| `headless` | The ports without a window. `HeadlessDialogs` (`ui_ports.SaveDialogs`): every message goes to the console; `askyesno_warning` (the questions that guard data) answers Yes with `--yes`, else refuses: No, or `ChoiceUnansweredError` for a title in `NO_GOES_ON_TITLES` (Save's stale key file question, whose No goes on writing, D17); `askyesno` (Connect's model questions, the macOS and Linux failed-scan fallback) always raises `ChoiceUnansweredError`; `askokcancel` answers Cancel; the pickers answer ''. It keeps the refused titles and the shown errors. `ConsoleStatus` (`ui_ports.StatusLine` and a progress callback on the console), `HeadlessGrid` (`GridView`; `editable` says whether the last load ended well), `ConsoleLabel` (the firmware label). | `console_log`, `stale_key_files`, `ui_ports`, `update_label` |
| `push` | `push(PushRequest, PushAdapters) -> PushOutcome`, the function F8's Deploy can call. It loads the folder first (`PushError` before any device step for a folder that does not load or has no profile, an unknown `--model`, a `--profile` the folder lacks, `--to-folder` without `--model` or not a folder, and a folder load that left out keys, profiles or lines unless `allow_skipped`; it checks again after Connect, in the target's layout), runs `connect_flow.connect_button_click` with the scan narrowed by `--model` and `--serial` (several matches are refused, never picked) and the real firmware gate, or with `--to-folder` loads that folder as the target through `connect_flow.select_root_folder`; then it loads the folder in the target's layout (or `--folder-model`), logs what the folder holds that the app does not read, puts its profiles (and its user header, when `user_header.txt` is there and was read) in the session, keeps the target's load report (B4), with `allow_skipped` plus the folder's skipped keys and folders, and runs `save_flow.save_click` with `profile_name=--profile`. `PushOutcome.ok` only after "Done!". `PushAdapters.real`: `device_wiring`'s deps and drive wait, no firmware update check (`UNKNOWN`) and the cached stdlib (`cached_stdlib`, no fetch). | `check_update`, `console_log`, `ds_stdlib`, `load_report`, `profile_store`, `shared`, `device_model`, `domain_errors`, `duck_objs`, `headless`, `device_wiring`, `connect_flow`, `drive_wait`, `fw_gate`, `save_flow`, `app_config`, `load_notice`, `session`, `ui_ports`, `update_label` |
| `flash_command` | `add_parser(commands)` adds the `flash` options to the command line; `request_of(args)` makes the `FlashRequest`. | `flash` |
| `__main__` | The command line: `parse_request` (argparse, with `flash_command.add_parser`), `run(argv, adapters, flash_adapters)` dispatches `push` or `flash` with the exit codes `EXIT_DONE` (0), `EXIT_STOPPED` (1: a refused question, an error, no target loaded, a flash that stopped) and `EXIT_BAD_REQUEST` (2: argparse, `PushError` or `FlashError`); `main()` starts the log (`log_setup.configure(log_setup.CLI, ...)`, operation `push`), runs `app_bootstrap.configure_process`, makes the app-data folders and runs with `PushAdapters.real` and `flash_device.real_adapters` with `flash_device.core_lock`. | `console_log`, `shared`, `flash`, `flash_command`, `flash_device`, `push`, `app_bootstrap`, `log_setup`, `app_config` |

### 1.5 `dpconfig.service_layer`: use cases

Every module here is Tk-free. The four UI flows (`profile_list_flow`, `script_editor_flow`, `key_config_flow`, `key_grid_flow`) take the `app_state.AppState` and a frozen record of ports from `ui_ports`, which `tk_gui` builds on every call. They, `app_state`, `operation`, `offload`, `startup_checks`, `ui_text` and `app_config` are here because they fit the `SERVICE_LAYER` contract unchanged and the flows belong beside the ports they talk through; the import direction then needs `AppState` here too. `connect_flow` and `save_flow` take the `session.Session` and a frozen record of ports; they call no adapter function directly: `profile_store`, `device_backup` and `profile_transfer` reach them through `ConnectDeps` / `SaveDeps`. From the adapters they import only `console_log.console` and (`save_flow`) the records `SaveHooks` and `SaveTarget`.

| Module | Responsibility | Imports |
|---|---|---|
| `connect_flow` | Connect. `select_root_folder` (asks for a folder, and for the model when needed through `_ask_target_model`; loads with `ports.deps.load_tree`, which is `profile_store.load_tree`, B4; a `ProfileLoadError` shows a "Cannot load profiles" error and loads nothing, B65; the loaded header always replaces the old one, B16; `_show_first_profile` catches only `ports.grid_errors`). `connect_button_click` and `open_folder` (F2: a local folder through `select_root_folder`, without the scan and the "not found" question; `None` asks for the folder) both run through `_replace_model`, which first asks when there are unsaved changes (`_may_replace_model`; No returns before anything else, B142), then runs the load, restores the previous target in `finally` when no new tree loaded and puts the previous model back through `_capture_model` / `_restore_model` when a tree loaded before an error (B6). A `DeviceError` ends it with a dialog (B9), and so does an `OSError` (B170); `ui_ports.ChoiceUnansweredError`, which a dialog port raises when a Yes/No choice such as the model question gets no answer (the core process's bridge; Tk never raises it), ends it quietly with nothing loaded. `_restore_connection`, `_scan_failed_fallback` (the failed-scan dialog per platform from `connect_prompts`, B17; with `ConnectDeps.open_failed_hint` set, which only the core process does, the OK/Cancel `connect_prompts.open_failed_text` instead, and OK opens the folder picker), `_not_found_fallback`, `_pick_duckypad`, `_load_pro`, `_load_dp20`, `_connect_and_load` (resets the device to unknown / `local_dir` before the scan and clears `info_dict` with that reset, B66). Ports: `ui_ports.ConnectPorts`. | `connect_prompts`, `connect_state`, `session`, `console_log`, `device_model`, `domain_errors`, `duck_objs`, `load_notice`, `ui_ports` |
| `save_flow` | Save, import and the export's temp save. `save_click` (section 3.1), `save_everything` ("Compiling...", compile every key with `SaveDeps.pump` after each, then write the tree), `make_save_hooks` (the status text and a UI update per written file), `make_backup_dir_name`, frozen `SaveSteps` and `DEFAULT_STEPS` (the injectable `save_everything` and backup-name pair), `has_linked_profiles` (a linked profile folder, B108, or a linked file Save could change, B110, stops Save before any write) and its text `linked_profiles_text`, `has_too_many_profiles` (B103) and its text `too_many_profiles_text`, `has_long_names` (B105) and its text `long_names_text`, `has_untrimmed_names` (B120) and its text `untrimmed_names_text`, `show_skipped_notice_once` (B4), `confirm_dropped_keys` (B69), `confirm_profile_deletes`, `ask_stale_key_files` (B4; a `ui_ports.ChoiceUnansweredError` from its question or from the skipped-items notice, D17, cancels Save with "Save cancelled" before any write, keeps the stale files and leaves the notice owed), `back_up_device`, `_ready_target` (B175: a Pro's drive is always looked up again by label through `msc_drive` and Save uses the path it finds; B18: a Pro whose drive is gone is remounted and Save uses the returned path; a gone target cancels Save with `DRIVE_TIMEOUT_TEXT`, `TARGET_GONE_TEXT` or, for a 2020 mirror, `MIRROR_GONE_TEXT`), `_sync_to_target`, `_reboot_device`, `show_profile` (F13: after the reboot, `SaveDeps.show_profile` switches the pad to the profile `save_click(..., profile_name=...)` got; the Tk app passes none, so its Save never switches; not for a local folder; a `DuckypadError` or `OSError` is only logged, "Done!" follows), `import_profile` (B12: a full list is refused before the file dialog, `import_full_text`, and a clashing name after it, `IMPORT_CLASH_TEXT`; B120: the name is trimmed, `IMPORT_NO_NAME_TEXT`), `save_profile_to_temp_dir` and `BACKUP_STATUS` (the status text of the device backup). It writes the tree, names and makes the device backup and unpacks an import only through `SaveDeps`. `save_click` catches `EjectTimeoutError` with the status `EJECT_TIMEOUT_STATUS` and a warning titled `EJECT_TIMEOUT_TITLE`, no reboot and no "Done!"; `DeviceError` (B9) and `SyncDeleteError` (B56) with "Save failed" and no reboot, then `(DuckypadError, OSError)` with `console.exception` and an info dialog (a HID path the device cannot take is a `HidRequestError`, B74; `ValueError` and `TypeError` are bugs and propagate). Each step logs its duration on the logger `dpconfig.save` through `step_timer.timed` by `SaveDeps.clock` (F16: `compile`, `write_tree`, `find_target`, `plan`, `device_backup`, `sync`, `eject`, `reboot`, `mirror`, `show_profile`, `prune`, and the whole Save as `save`; [logging.md](logging.md) §5). Ports: `ui_ports.SavePorts`. | `compile_service`, `dropped_keys`, `load_notice`, `profile_delete_confirm`, `profile_names`, `profile_store` (`SaveHooks`, `SaveTarget`), `save_errors`, `stale_key_files`, `connect_state`, `session`, `console_log`, `device_model`, `domain_errors`, `dp_constants` (`MAX_PROFILE_COUNT_DP20`, `MAX_PROFILE_NAME_LEN`), `profile_limit`, `save_scope`, `step_timer`, `sync_plan` (`SyncPlan`, `renamed_dirs`), `ui_ports` |
| `drive_wait` | The wait for the Pro's USB drive. `msc_disk_label` (`DP<model>_<serial>` from the info reply, or the `DUCKYPAD_MS_MOUNTPOINT` value when set), `msc_drive_path(dp_info_dict, wait)` (the drive path if mounted, else a reboot into MSC mode and `_wait_for_drive`, which polls every `MSC_POLL_S` = 0.5 s up to `wait.timeout_s`, then one last lookup, showing a countdown of the time left at each write and pumping Tk), over the frozen `MscWait` of injected calls (`mountpoint`, `timeout_s`, `get_drive`, `sw_reset`, `status`, `pump`, `sleep`, `clock`, `run_lookup`). `run_lookup(lookup, tick)` runs each drive lookup; the default `run_lookup_here` calls it inline. While a lookup runs, the wait's tick (`_Countdown.tick`) writes the count each time it changed, then pumps (B184). `offload.offload_drive_wait` puts the lookup (through `run_lookup`, pumping the tick), `sw_reset` and `sleep` on the worker. | `console_log`, `ui_ports` (`DeviceInfo`) |
| `flash` | (F17) The firmware flash the CLI's `flash` and the core's `flash_firmware` run. `flash(request, adapters, ui=None) -> FlashOutcome`: every check before the first write (the request, the one-core lock unless `to_card`, the pad by scan with `--model` and `--serial`, the file through `fw_image.check_image`, the firmware window of an official release, the questions through `FlashUi.ask`, without a `FlashUi` refused unless `request.yes`, and with `FlashUi.confirm_write` a last `CONFIRM_TITLE` question before the first write to a pad), then for a Pro the write through the `CardWriter` port (the card checks: no other `DPP_FW_*.bin`, free space; copy, eject, reboot, wait up to `FLASH_WAIT_S` for the pad, check its version against the file and the window; the wait ends in `PadWait`: `PadBack`, `PadSilent` or `PadStayed`, a pad that never dropped off USB and so did not restart; an `OSError` or `DuckypadError` during the write ends the flash stopped, with the leftover `<name>.part` (`PART_SUFFIX`) or the file on the card named) or a copy to `to_card`; for a 2020 it logs the manual DFU steps (`_manual_2020`, also in `FlashOutcome.manual`) and writes nothing. Every step goes to the console and to `FlashUi.progress`; `FlashUi.refused_hint`, `not_found` and `many_hint` word the refusal texts (the CLI's name `--yes`, `--model` and `--serial`); without a `FlashUi` each question logs `push`'s headless lines. `FlashUi.write_question` is one more question before `CONFIRM_TITLE`. `FlashOutcome.pad_changed` is True once the copy to a pad's card started (not `to_card`, not a dry run). `DryRunWriter` is the write port of `--dry-run`: it looks only for a mounted drive and logs each write it skips. `HeldLock` is the lock port, `HeldByCaller` the lock of a caller that holds it already (the core); a request that cannot start raises `FlashError`. | `console_log`, `firmware_fetch`, `device_model`, `domain_errors`, `fw_image`, `fw_window`, `version_order`, `ui_ports` |
| `fw_gate` | Connect's firmware gate and the firmware update label. `fw_update_click` (opens the model's update page), `show_update_label` (only a clickable label gets the click), `print_fw_update_label`, `is_dp_fw_valid` (the too-old and too-new dialogs), `dpp_is_fw_compatible`. Ports: `ui_ports.FwGatePorts`. | `fw_window`, `update_label`, `ui_ports` |
| `syntax_check` | The live check of the script editor (B32, B51): `check_listing` (compiles the editor's lines; `tests/compiler/compiler_harness.check_syntax_compile` calls it too) and `syntax_report` (frozen `SyntaxReport`: `is_ok`, label `text`, `highlight_line`). An error in an imported line names its import from `compile_result.error_source_fn`: `USE_UH` (or unknown) keeps the 'Click "Edit Headers" Button.' text; another import shows "Errors in <import>" and the compiler's message. | `compile_service`, `dsvm_make_bytecode`, `dsvm_common`, `dp_constants` |
| `step_timer` | (F16) `timed(clock, step)`: a context manager that logs `step <name> done in <s> s` (or `stopped` on an exception) at INFO on the logger `dpconfig.save`; `Clock` is `Callable[[], float]`. `save_flow` wraps each Save step in it. | none |
| `ui_ports` | The ports a Tk-free flow talks through. Protocols: `Dialogs` (`askyesno`, `askokcancel`, `showinfo`, `showerror` with tkinter's `title` / `message` keywords, `askdirectory`, `askyesno_warning`: warning icon, No is the default button), `StatusLine` (`set`, `get`, `update`), `GridView` (`ui_reset`, `update_profile_display`, `enable_buttons`, `show_relf`, `hide_relf`, `select_first_profile`), `SaveDialogs` (`Dialogs` plus `showwarning`, `askopenfilename`), `OkCancelDialogs`, `UpdateLabelView` (`show(style, on_click)`), `ProfileListView` (`selection`, `reselect(index, row_count)`, `dim_unused`, `halfstep`, `kd_checked`), `ProfileDialogs` (`askstring`, `pick_color`, `askyesno_warning`, `showinfo`), `ProfileSelection` (`selection`), `ScriptEditorView` (`on_release`, `text`, `show_text`, `mark_release_tab`, `clear_error`, `highlight_error`, `show_status`), `KeyConfigView` (`name_text`, `custom_color_checked`, `allow_abort_value`, `dont_repeat_value`), `ColorPicker` (`pick_color`), `KeyGridView`, `ProfilePanelView`, `KeyPanelView`, `ScriptPanelView`, `SessionView` and `LoadTree` (the call of `profile_store.load_tree`). `DeviceInfo` is one scan entry. Frozen records: `ConnectDeps` (`platform`, `scan`, `pick`, `fw_compatible`, `sync_rtc`, `sleep`, `msc_drive`, `dump_sd`, `progress`, `hid_dump_path`, `backup_path`, `open_mac_linux_instruction`, `load_tree`, `has_unsaved_changes`, `open_failed_hint`: None in Tk, the core process's F6 hint for a failed scan), `ConnectPorts` (`dialogs`, `status`, `grid`, `deps`, `grid_errors`), `SaveDeps` (`backup_path`, `hid_dump_path`, `temp_dir_path`, `msc_drive`, `eject`, `sw_reset`, `linked_profiles`, `linked_files`, `plan_sync`, `apply_sync`, `refresh_hid_mirror`, `progress`, `pump` (`root.update`, after each compiled key), `sleep`, `now`, `write_tree`, `backup_dir_name`, `free_backup_path`, `back_up_tree`, `import_zip`, `prune_backups`, `show_profile` (F13), `clock` (F16, the seconds Save logs per step; `time.monotonic` by default); `file_job` (B11, a `worker.FileJob`) runs the flow's own file checks), `SavePorts` (`dialogs`, `status`, `grid`, `deps`), `FwGatePorts` (`dialogs`, `label`, `open_url`, `app_update_click`, `fw_status`, `label_colors`), `ProfileListPorts` (`view`, `dialogs`, `refresh`, `clear_keys`), `ScriptEditorPorts` (`view`, `profiles`, `show_info`, `clock`), `KeyConfigPorts` (`view`, `profiles`, `dialogs`, `redraw_keys`, `renumber_keys`, `reselect_key`), `SlotBox`, `ProfileLook` and `KeyGridPorts` (`grid`, `profiles`, `keys`, `scripts`, `session`, `check_syntax`, `pump`, `scale`, `default_color`); the enum `KeyNameLimit` (`PORTRAIT`, `LANDSCAPE`, `DP20`); `ChoiceUnansweredError`, which a dialog port raises when a choice whose No goes on writing gets no answer (D17). | `device_model`, `duck_objs`, `sync_plan` (`SyncPlan`), `profile_codec` (`Rgb`), `profile_store` (`LoadedTree`, `SaveHooks`, `SaveTarget`), `progress_report`, `worker` (`FileJob`) |
| `session` | `Session`, the state Connect, Save, import and export work on, without UI state: a plain `__slots__` class, keyword-only, every field required: `device` (`device_model.DuckyPadDevice`), `settings` (`duck_objs.dp_global_settings`), `profiles` (list of `dp_profile`), `root_path` (str), `skipped_on_load` (`load_notice.SkippedOnLoad`). `connect_flow` and `save_flow` change the fields in place. Not a constructor argument: `saved` (None, or the `ModelSnapshot` of the last load or Save, B40), set by `mark_saved()` and compared by `has_unsaved_changes()`; `mark_sync_started()` sets it to `TargetUnknown`, which no model equals (B144). Tests build one with `tests/profile/app_state_support.make_session(...)`. | `device_model`, `duck_objs`, `load_notice`, `model_snapshot` |
| `model_snapshot` | (B40) `take_snapshot(profiles, settings)` returns a frozen `ModelSnapshot`: names, settings, keys by slot and the user header, without key indexes, paths, bytecode, load-report fields and the stdlib. Names and scripts are compared as the text boxes show them, because selecting a key stores them back cleaned. | `duck_objs`, `profile_codec`, `profile_store` (`clean_input`), `script_text`, `dp_constants` |
| `update_label` | `UpdateLabel` with `app_checking_label` ("This app (x): Checking...", not clickable, until the check's result is applied), `app_update_label` / `fw_update_label` (normal colours from `LabelColors`, an available update always black on orange, B41; the status is `check_update.UpdateStatus`). Used by `fw_gate` and the GUI's `show_app_update`. | `check_update` |
| `load_notice` | The once-per-load Save notice (B4): `skipped_notice_text` (lists cut at `MAX_LISTED` with "...and N more"), `NOTICE_TITLE`, and `SkippedOnLoad`, the GUI's holder of the last report. It hands out the notice once per load (`pending_notice` reads it, `take_notice` marks it shown; Save marks it only after the dialog returned), releases the protected files a finished sync wrote over or deleted (`synced(model_root, deleted, renamed)`, through `LoadReport.released_by`; the other paths follow the folders the sync `renamed`, B118), and records with `keep` / `kept` the old key files the user chose to keep until the next load. `written_over` and `sync_started` release what a stopped sync wrote over (B148). These two and `synced` read files only inside the `file_job` they get (B11). | `load_report`, `stopped_save`, `sync_plan` (`SyncPlan`), `worker` (`FileJob`, `run_here`) |
| `save_errors` | (B152) `save_failed_text(error)`: what Save's error dialogs say (cause, `KEEP_EDITS_TEXT`, advice by error type), and `CONNECT_STEPS` (Export, Connect, Import). | `domain_errors` |
| `app_state` | `AppState`, the GUI's one mutable state object: a plain `__slots__` class, keyword-only, not frozen because the handlers change it in place. The model is the one required field `session` (`session.Session`), never rebound. UI fields, set by the constructor: `selected_key` (None), `last_rgb` (`INITIAL_LAST_RGB` = `(238, 130, 238)`), `drag` (frozen `DragState`), `expansion_page` (0), `notices` (frozen `Notices`), `editor` (frozen `EditorState`), `keys_landscape` (None until the first place), `operation` (None, or the name of the running operation), `jobs` (the one `worker.JobRunner`) and `background` (the one `background.BackgroundCalls`). Handlers replace the frozen records with `dataclasses.replace`. `has_selected_key(state, profile_selection)` is the one "is a key selected" rule, used by `script_editor_flow`, `key_config_flow` and `key_grid_flow.rotate`. `has_one_line_labels(state)` is True for a 2020 target (B50). Flow tests build one with `tests/profile/app_state_support.make_app_state(...)`. | `session`, `background` (`BackgroundCalls`), `worker` (`JobRunner`), `profile_codec` (`Rgb`) |
| `operation` | (B11) The one-operation-at-a-time gate over `AppState.operation`: `is_busy(state)`, `run_exclusive(state, name, action, lock)` (while another one runs: one console line, nothing else; otherwise runs `action` inside `lock()` and opens the gate in `finally`; exceptions propagate) and `unless_busy(callback, busy)` (a wrapper that returns None while busy). Tk-free. | `app_state`, `console_log` |
| `offload` | (B11) `offload_connect(ports, jobs)`, `offload_save(ports, jobs)`, `offload_drive_wait(wait, jobs)` (the drive lookup through `MscWait.run_lookup`, so the job pumps the wait's tick and the count moves during one lookup, B184) and `offload_fw_gate(ports, jobs, pump)`: the same record, with the blocking file, sync, zip, device and firmware-check calls (`SaveDeps.file_job` included) run through a `JobRunner` that pumps Tk (`root.update`) meanwhile. Tk-free. | `worker`, `drive_wait`, `ui_ports`, `progress_report`, `device_model`, `sync_plan` |
| `startup_checks` | (B20) The stdlib fetches and the startup update check, over `AppState.background`. `load_stdlib(state, lib_path)`: the cached stdlib into the settings, then the fetch (5 s timeout) on a daemon thread; when it ends the cache is read again, whatever the result; if the lines differ they replace the old ones and `editor.last_listing` is cleared, so the next idle tick checks the shown script again. `fetch_latest_stdlib(state, lib_path, show)` ("Fetch Latest", B20): the forced download (30 s timeout) under the same call name; then the cache is read and `show` gets the result. `finish_stdlib_fetch(state, status)`: the wait of Save and Export for both; while the fetch runs the status line shows `STDLIB_WAIT_STATUS`, then its old text again. `start_app_update_check(state, version, show)`: `show` gets the status on the Tk thread, `UNKNOWN` when the check raised. The call names are `STDLIB_FETCH` and `APP_UPDATE_CHECK`. Tk-free. | `app_state`, `check_update`, `ds_stdlib`, `ui_ports` |
| `profile_list_flow` | The Profiles frame's edits: `shift_up`, `shift_down`, `add_profile`, `remove_selected` (asks Yes/No first, B40), `duplicate_selected`, `rename_selected`, `pick_bg_color` (sets `last_rgb`), `pick_kd_color`, `set_dim_unused`, `set_halfstep` (the one-time notice; `Notices` replaced), `set_kd_color_enabled`. Changes `state.session.profiles` in place. B12: New, Duplicate and Rename refuse a clashing name silently, and Duplicate respects the limit (`max_profile_count`: 31 on a 2020, B103, else 63, B106). Ports: `ui_ports.ProfileListPorts`. | `app_state`, `dp_constants`, `duck_objs`, `profile_limit`, `profile_names`, `profile_store` (`clean_input`), `ui_ports` |
| `script_editor_flow` | The Scripts frame's logic: `store_edit` (`last_edit` from `ports.clock`; the box text, `lstrip(' \t')`, into `script` or `script_on_release`, B48; then the On Release tab colour, marked unless the stored release script is blank), `show_press_script`, `show_release_script` (the one-time notice) and `check_syntax(force=)` (the `last_listing` memo, `syntax_check.check_listing` / `syntax_report`, the error highlight). Its key guard is `app_state.has_selected_key`. The tab handlers do nothing without a selected key. Changes the selected `dp_key` in place. Ports: `ui_ports.ScriptEditorPorts`. | `compile_service`, `syntax_check`, `app_state`, `duck_objs`, `script_text`, `ui_ports`, `ui_text` |
| `key_config_flow` | The Key Config frame's logic: `rename_key` (names the key, or creates one in an empty slot, then `renumber_keys` and `reselect_key`; on a 2020 a typed line 2 is ignored and the key keeps its own, B50), `remove_key`, `pick_key_color` (initial colour the key's or the profile's `bg_color`; title `'Key color for ' + name`, `''` for a key with no name, B68; sets `last_rgb`), `set_custom_color` (applies `last_rgb` or `None`), `set_allow_abort` and `set_dont_repeat` (store a `bool` and print it through `console`). Its key guard is `app_state.has_selected_key`; the selection is then read again for the profile index. Ports: `ui_ports.KeyConfigPorts`. | `app_state`, `console_log`, `duck_objs`, `ui_ports`, `ui_text` |
| `key_grid_flow` | The key grid's logic and the refreshes that span the frames: `redraw_keys` (the key-name limit first, then the portrait or landscape places, then each slot's text and colours; the `dim_unused is False` test kept; an encoder slot shows `ui_text.key_name_text`), `clear_keys`, `renumber_keys`, `click_key` (border scaled 7 or 5; the On Press tab chosen before the script is read; a key colour becomes `last_rgb`; on a 2020 the name box gets label line 1 only, B50), `rotate`, `key_face(profile, slot)` (a slot's text, background and label colour, `ui_text.adapt_color`; None for an empty slot; also the core process's `KeyView`), `key_name_limit(state, landscape=...)`, `shown_slots(state)` (the model's slots and the shown expansion module's), `find_slot(boxes, x, y, visible)` (the pure hit test; it skips hidden slots, the other expansion pages' included, B82), `start_drag` / `release_drag` (the drag border of 7 stays unscaled), `show_page` / `next_page` / `previous_page` (hides every expansion slot, places the page's 8, pumps once at the end), `refresh_profile` (clears the key selection and hides the Scripts frame), `select_profile`, `reset_ui` (the name box disabled before it is cleared) and `show_model`. B13: `_place_keys` hides the onboard slots `key_slots.visible_slots` leaves out (a 2020 only) and stores the layout in `AppState.keys_landscape`; `show_model` places the slots again for the current model and is called by the GUI's `show_relf` / `hide_relf`, so the B6 restore of a failed Connect puts them back. Ports: `ui_ports.KeyGridPorts`. | `app_config`, `app_state`, `dp_constants`, `duck_objs`, `key_slots`, `script_text`, `ui_ports`, `ui_text` |
| `ui_text` | Text and colours for widgets: `clean_key_name_2lines`, `key_button_text`, `key_name_text` (`''` for a key with no `z<N>` line, B68), `adapt_color` (luma threshold 145), `dp_info_str` (a device-picker row), `script_text_for` (the script per tab), `rgb_to_hex` (an f-string; a malformed tuple raises `ValueError`, B70) and `edit_header_button_name`. | `dp_constants`, `duck_objs`, `fw_window`, `profile_codec`, `profile_store` (`clean_input`) |
| `app_config` | Frozen `AppConfig.from_env(Mapping)`: `ui_scale` (`DUCKYPAD_UI_SCALE`, `float`), `msc_mountpoint` (`DUCKYPAD_MS_MOUNTPOINT`), `msc_timeout_s` (`DUCKYPAD_MS_TIMEOUT`, `int`); a bad value raises `ValueError`. `backup_keep` (`DUCKYPAD_BACKUP_KEEP`, F10) goes through `parse_backup_keep`: unset, or not a whole number of at least 1, gives `DEFAULT_BACKUP_KEEP` (20), the bad value logged. `scale_px(size, scale)` truncates with `int()`. | `console_log` |
| `close_flow` | What a request to close the window does. `close_handler(window, guard)` over the frozen `CloseWindow` (`destroy`, `bell`, `hold`) and `CloseGuard` (`is_busy`, `is_job_running`, `has_unsaved_changes` (B40), `ask`, `end_process`). Idle: `destroy`, after the `UNSAVED_TEXT` question when the model has unsaved changes (also when that check raises). While a worker job runs: the `CLOSE_TEXT` question, Yes calls `end_process`, then `hold`. Otherwise while busy, or while either question is open: `bell` and a console line. | `console_log` |
| `export_flow` | `save_and_zip(state, ports, deps, selected, out)`: the running stdlib fetch first, then the temp save with a Pro device, the zips through `ports.deps.file_job`, then the "See the Files?" question. Frozen `ExportDeps` (`zip_profiles`, `zip_directory`, `ask_yesno`, `open_folder`). | `save_flow`, `startup_checks`, `app_state`, `device_model`, `duck_objs`, `ui_ports` |
| `header_check` | `store_header(settings, text)` puts an editor's text into `user_header_line_list`; `store_and_check` then compiles it alone with `remove_unused_func=False` and returns a `syntax_check.SyntaxReport` whose `highlight_line` is the bad line. | `dsvm_make_bytecode`, `dsvm_common`, `syntax_check`, `dp_constants`, `duck_objs` |
| `dropped_keys` | Keys a Save to a non-Pro target leaves out (B69): `find_dropped(profiles, device_type)` returns a frozen `DroppedKey` (profile, Pro key number, name) for each key `key_layout.get_appropriate_key_index` maps to None; `slot_label` (column 4 key, encoder action, spare slot, expansion module and channel); `dropped_question_text` (the Yes/No text, cut at `MAX_LISTED`) and `DROPPED_TITLE`. | `dp_constants`, `duck_objs`, `key_layout` |
| `stale_key_files` | Protected key files the firmware would run after this Save (B4): `find_stale(protected, device_root, model_root)` returns frozen `StaleKeyFile`s, the protected `key<N>[-release].txt/.dsb` files (directly, or inside a protected profile folder the model now also has) in a profile where the new model tree holds key N but not that file, so the kept file would belong to the new key. In a protected profile folder key N need not be in the model (the rest of a stopped Save, B114). The model folder may have another spelling when the device takes both for one folder (`_model_folder`, B118). `release(protected, paths, device_root)` returns the protected set without them (a protected folder is replaced by its other device entries). `stale_question_text` (one line per profile, key and kind, cut at `MAX_LISTED`) and `STALE_TITLE`. `StaleKeyFile.is_unknown` marks a placeholder of a stopped 2020 Save, which the copy before the sync leaves out; the text then says so (B148). | `stopped_save` (`is_placeholder`), `save_scope` (`KEY_FILE`), `profile_names` |
| `profile_delete_confirm` | Which profiles a planned sync deletes: `profile_changes(ops, model_root)` returns a frozen `ProfileChanges` (`removed`: `profile_*` folders the plan deletes or empties that the new tree lacks; `added`: top-level `profile_*` mkdirs; names without the prefix, sorted; `needs_confirm`). `confirm_delete_text` (the Yes/No text; lists cut at `MAX_LISTED`; a rename note when the plan also adds profiles), `target_name` ('folder' for local-folder mode, else 'duckyPad'), `CONFIRM_TITLE`. | `sync_plan` (`op_rel_path`), `device_model`, `file_op` |
| `background` | (B20) `BackgroundCalls`: `start(name, call, apply)` runs `call` on a daemon thread; `apply` gets its result on the Tk thread, None when it raised. `apply_finished()` applies what has ended and returns at once; `is_running(name)` is True until the call ends; `finish(name, jobs, pump)` waits for one call through a `JobRunner`, then applies it. A result is applied once. The cyclic garbage collector is off while any result is pending. A call touches no widget, model, setting or HID device; every method belongs to the Tk thread. | `worker` (`JobRunner`) |
| `worker` | (B11) `JobRunner.run(job, pump, show)`: runs `job(report)` on a worker thread, pumps and shows the queued progress texts on the caller's thread, and returns the result or raises the job's own exception. It never returns while the job runs, refuses a second job (`JobRunningError`) and pauses the cyclic garbage collector meanwhile. `is_running` is for the close guard. `FileJob` is the type of `SaveDeps.file_job`, which runs a file check and gives its result or its own exception; `run_here` is the plain one. | `progress_report` |
| `compile_service` | The Save-path compile: `make_final_script` (the flag lines, then the script), `build_import_dict` (also used by the live check), `save_line_objs` (the compiler lines of Save: the flag lines as line 0, then the script from line 1), `compile_save_listing` (each compile deep-copies the import dict, B2; it calls `make_dsb_no_exception`, so it never raises, B63), `compile_key` (B5, B48; takes an optional prebuilt import dict), `describe_error` (the dialog text of a failed `compile_save_listing`), `size_error` (why a compiled key is too large for a model, or None; the MCP server's check) and `compile_all_scripts` (builds the import dict once per Save, when the first key compiles; calls the optional `after_key` after each compiled key; B38: the limit is the Pro firmware's; B121: `device_type` of a 2020 lowers it to `MAX_DSB_SIZE_DP20`). Raises `CompileError` / `ScriptTooLargeError`. A failed compile's text names the script line (without the flag lines), its text and the compiler message, or an import line (`USE_UH line N`), and no line for `WHOLE_PROGRAM_ERRORS` (`_error_location`, `_error_text`; B21). | `dsvm_make_bytecode`, `dsvm_preprocessor`, `dsvm_common`, `domain_errors`, `dp_constants` (the two import tags), `duck_objs`, `script_text` |
| `file_sync` | Dispatch by connection type: `plan_sync` (plan only, returns a frozen `sync_plan.SyncPlan` of `device_root`, `model_root`, `ops`; writes nothing; calls `sync_scan.get_file_sync_ops`) and `apply_sync` (runs a plan: the HID executor for `hidmsg`, which returns without opening the device when the plan is empty, finds the duckyPad again first otherwise (`hid_find`, B154), and leaves out `sync_plan.without_alias_deletes`, else `sync_exec.apply_ops_msc`; a HID sync with no connected duckyPad is a `DeviceError`, B93). `duckypad_file_sync` is `plan_sync` then `apply_sync`; `duckypad_file_sync_hid` is plan, then the HID executor. They take the `protected` paths (B4). `refresh_hid_mirror` rebuilds the 2020 `hid_dump` mirror after a HID save from the backup plus the protected paths the card kept (B4); it takes `delete_path` as a required keyword argument, and `device_wiring` binds `shared.delete_path` to it. | `hid_find`, `hid_transport` (`Pacing`), `sync_exec`, `sync_scan`, `connect_state`, `device_model`, `sync_plan` (`SyncPlan`, `respell_path`, `without_alias_deletes`), `progress_report` |
| `connect_state` | The previous Connect target (B6): frozen `ConnectionState` (`device_type`, `connection_type`, `info_dict`, status text), `capture_connection`, `apply_connection` (writes it back onto the `DuckyPadDevice`), `rotary_panel_visible` (only a 2020 hides the encoder panel), and `connected_info` (the connected duckyPad's info reply, or a `NotConnectedError` with `NOT_CONNECTED_TEXT`; B72, B73, B93). | `device_model`, `domain_errors` |
| `connect_prompts` | Connect's unsaved-changes question (`UNSAVED_TITLE`, `UNSAVED_TEXT`, B142) and the failed-scan dialog text when `scan_duckypads()` returns None (B17): `scan_failed_text(platform)` (macOS permissions, Linux sudo, otherwise Windows-style hints) and `scan_failed_asks_yes_no(platform)` (macOS only). F6: `open_failed_hint(platform)`, the Input Monitoring guidance `INPUT_MONITORING_HINT` on macOS and the udev rule guidance `UDEV_RULE_HINT` on Linux (naming `UDEV_RULE_PATH`, where the new app's `.deb` and `.rpm` install the rule; F2 5.4), None elsewhere, for the new UI's Connect error; and `open_failed_text(hint)`, the OK/Cancel text around it ("duckyPad detected, but I couldn't open it.", the hint, "Click OK to select a folder manually."); the Tk dialog keeps its text (D16). | none |

### 1.6 `dpconfig.adapters`: files, device, network, console

`dp20_dumpsd.dump_sd` and the sync functions take an optional `progress` callback (`progress_report.ProgressCallback`); the GUI passes `show_device_progress`.

| Module | Responsibility | Imports |
|---|---|---|
| `console_log` | `console`: logger `duckypad.console`, INFO, `propagate = False`, with one handler that writes the bare message and a newline to the current `sys.stdout` (looked up per record; nothing when it is `None`) (B46). A write that raises `OSError` (a pipe whose reader is gone) goes to `logging.Handler.handleError`, as in the stdlib `StreamHandler`, so the caller goes on (B177). A line the stream's codec cannot encode (a cp1252 pipe on Windows) is written again with those characters as backslash escapes (`errors='backslashreplace'`); if that write fails too, it goes to `handleError` (B178); `write_line` is that write, which `log_setup` reuses for its stderr handler. It does not configure the root logger: in the Tk app the INFO records of other modules stay hidden, while the core, `push` and the MCP server configure it through `log_setup` (F16). | none |
| `progress_report` | `ProgressCallback = Callable[[str], None]`, and `report_progress` (no-op without a callback). | none |
| `profile_reader` | The file readers, through `text_io` (B54): `get_script` (`''` for a missing file; raises for one it cannot read, B57), `load_profile(path)` (returns a new profile; each key gets `index = slot + 1`, B26; a key whose script file cannot be read is left out, its file listed in `dp_profile.unreadable_key_files` and its `config.txt` lines kept as lost lines, B57), `read_profile_order_file`, `read_profile_order_skips` (ignored `profile_info.txt` lines, B4), `listed_folders` (the folder of each listed profile, also under another spelling that the card takes for the same, B118, B120), `build_profile` (raises `ProfileLoadError` when `profile_info.txt` is a folder, B65; legacy folder numbers by `_legacy_profile_number`, B34) and `import_profile_single`. Paths use native separators (B71, open). Logger `dpconfig.adapters.profile_reader`. Only `load_report`, `profile_store`, `profile_transfer` and `sync_scan` import it. | `profile_codec`, `profile_names` (`same_folder`), `console_log`, `domain_errors`, `dp_constants`, `duck_objs`, `text_io` |
| `profile_store` | Profile tree load and save: `clean_input` (a filename also loses dots at its end, B120), `make_backup_dir_name`, `read_user_header` (`[]` for a missing file, None for an unreadable one), `load_tree` (returns the frozen `LoadedTree` with the `load_report.LoadReport` of what it skipped, B4, after the 2020 key-order conversion; `LoadedTree.user_header` is never None: a missing header loads empty, an unreadable one loads empty and is reported `UNREADABLE`, B16), `validate_data_objs`, `config_text` (the `config.txt` Save writes for a profile and model, through `profile_codec.format_config`; also the MCP server's writer), and `write_profile_tree` with the frozen `SaveTarget` (save path, device type) and `SaveHooks` (status callback). `write_profile_tree` refuses profile names that clash ignoring case before any write (`profile_names`, B12) and keys without bytecode (B77), writes text through `text_io` and raises `SaveError` for the errors in `_WRITE_ERRORS` (`OSError`, `ValueError`; any other error propagates, B78). | `load_report`, `profile_reader`, `device_model`, `domain_errors`, `dp_constants`, `duck_objs`, `key_layout`, `profile_codec`, `profile_names`, `script_text`, `shared` (`delete_path`, `ensure_dir`, `last_two_levels`), `text_io` |
| `profile_transfer` | Zip import and export: `import_profile_zip` (raises `ProfileImportError` for the errors a bad zip can cause, `_UNZIP_ERRORS`; any other error propagates, B97) and `zip_profiles` (the GUI passes a `zip_folder` that zips on the worker, B11). | `profile_reader`, `domain_errors`, `duck_objs`, `shared` (zip helpers, `get_profile_dir`) |
| `load_report` | What a load left out (B4): `scan_load` compares the tree with the freshly built profiles and returns a frozen `LoadReport`. `skipped` lists `SkippedPath(path, SkipReason)` for unlisted profile folders, key files of keys not in the model, files that could not be read (`SkipReason.UNREADABLE`, "file could not be read": a key file in `dp_profile.unreadable_key_files`, B57, and `user_header.txt`, added by `profile_store` through `with_skipped`, B16), and other names the sync would delete. `lost_lines` lists `LostLine`s for `config.txt` / `profile_info.txt` lines not loaded. Also `protected_paths` (they go to the sync, which never deletes them), `is_empty`, `released_by`, `following` (paths after folder renames, B118). Paths are POSIX, relative to the tree root. | `profile_reader`, `dp_constants`, `duck_objs`, `key_layout`, `sync_plan` (`is_duckypad_file`) |
| `device_backup` | The copy of the device's current tree made before each sync: `back_up_device_tree(device_root, destination, target)` copies the top-level names `sync_plan.is_duckypad_file` accepts (each with everything inside) to a new folder and returns a frozen `DeviceBackup` (`source`, `destination`, `entries`); any failure raises `DeviceBackupError` with `backup_failed_text`, which stops Save. `device_backup_path` (the new backup's path plus `_device_before_save`), `free_device_backup_path` (that path, or `_<n>_device_before_save` when a Save in the same second took it), `is_device_backup_name` (used by `scan_md5`). Placeholders of the 2020 mirror are left out (B148). | `stopped_save`, `domain_errors`, `sync_plan` (`is_duckypad_file`) |
| `backup_retention` | F10, old Save backups: `plan_prune(names, keep, in_use, mtimes)` (pure) names the folders to delete: model backups outside the newest `keep` by name (both pad types together) and the newest `keep` by `mtimes`, not among the newest `MIN_KEPT_PER_MODEL` (5) of their pad type (`scan_md5`'s cache) and not `in_use` (a device copy in use keeps its model backup), each preceded by its `_device_before_save` copies; any other name is left alone. `prune_backups(backup_root, in_use_paths, keep)` lists the real folders (no symlink or junction) with their mtimes, maps the in-use paths (the new backup, the Save's target) to the backup folder that holds them by file identity (`st_dev`, `st_ino` of the path or its nearest existing ancestor, so case, firmlinks and links in the spelling do not matter; a path that cannot be checked means nothing is pruned), deletes the plan with `sync_exec.delete_tree` and logs each failure (that backup's model folder then stays); it raises only when the folder cannot be listed. | `console_log`, `device_backup` (`DEVICE_BACKUP_SUFFIX`), `sync_exec` (`delete_tree`), `domain_errors` |
| `text_io` | Profile text I/O (B54): `read_text` (UTF-8, fallback `legacy_encoding`, universal newlines), `open_text_reader`, `open_text_writer` and `write_text` (UTF-8, LF on every OS). | none |
| `shared` | The app-data paths (`appname`, `appauthor`, `app_save_path`, `backup_path`, `hid_dump_path`, `temp_dir_path`, `ext_lib_path`, computed at import) and the file, zip and folder helpers: `ensure_dir`, `last_two_levels`, `delete_path`, `zip_directory`, `open_directory_in_file_browser`, the zip limits, `is_safe_path` (a real path-containment test, B39), `reset_directory`, `unzip_to_own_directory`, `get_profile_dir`. Imported only by `tk_gui`, `device_wiring`, `profile_store` and `profile_transfer`. | `console_log`; `platformdirs` |
| `sync_scan` | The tree reads of the planner: `is_file_different` (MD5 of both files), `compare_dir` (returns a `sync_plan.DirDiff`), `scan_trees(orig, new, protected)` (reads the trees and returns the frozen `TreeScan`; `os.scandir` and a stat-based `_is_dir`, so empty roots and permission errors behave as `os.listdir` / `os.path.isdir` did) and `get_file_sync_ops(orig, new, protected)` = `sync_plan.plan_sync_ops(scan_trees(...))`. `TreeScan.unfinished_dirs` names the folders on both sides that the device's `profile_info.txt` does not list or that have no `config.txt` (B114). A device folder the model has under another spelling is scanned as a kept folder (B118). Only `file_sync` imports it. | `profile_reader`, `dp_constants`, `file_op`, `sync_plan` |
| `link_check` | Symlinks and junctions: `is_link` (raises `OSError` when the OS does not say) and `linked_profile_dirs(device_root)` (the sorted `profile_*` folder names that are links; Save refuses them, B108) and `linked_files(device_root, scope)` (the linked files Save could change; refused too, B110). | `dp_constants`, `save_scope`, `sync_plan` (`is_duckypad_file`) |
| `sync_exec` | The executors: `apply_ops_msc` (filesystem ops for MSC and local folder, a `Saving: <path>` progress line per op; a delete the OS refuses, or an op whose root is gone, raises `SyncDeleteError`, B56; `shared.delete_path` is not used; the tree delete walks by hand on purpose, B92, and removes symlinks and junctions as links, B101; `delete_tree` is public because `backup_retention` deletes with it too) and `apply_ops_hid` (one HID handle closed in `finally`, a `Saving: <path>` progress line per op, `hid_op.do_hid_fileop`; a `DeviceError` stops the sync, B9; a `mkdir` of a folder that is on the card already goes on when the folder is the rest of a stopped Save, and never when the mirror or the plan has it under another spelling, B113; an `rmdir` of a folder the card says is gone goes on, B119; the local mirror follows every op, else `MirrorUpdateError`, B119). `mvdir` renames a folder on a drive or local folder and sends nothing over HID (B118). | `dp20_dumpsd`, `hid_op`, `hid_open`, `hid_transport`, `domain_errors`, `dp_constants`, `file_op`, `profile_names` (`name_key`), `sync_plan` (file names, `op_rel_path`), `link_check`, `progress_report`, `stopped_save`; `hid` |
| `stopped_save` | (B148) Placeholders in the 2020 mirror (`mark_unknown`, `mark_opened`, `is_placeholder`) and the proof that a stopped Save wrote over a protected file (frozen `ProtectedWrite`, `protected_writes`, `is_written_over`). It writes only placeholders. | `file_op`, `sync_plan` |
| `hid_transport` | One HID frame builder and the request rules (B9, B11): the `HID_COMMAND_*` opcodes and `HID_READ_FILE_PATH_SIZE_MAX`, `make_frame`, `text_payload`, `exchange` (write and read with `READ_TIMEOUT_MS` = 5000; `DeviceTimeoutError` when there is no reply) and `request` (`exchange` plus a BUSY resend every 50 ms for up to 10 s; `DeviceReplyError` on any status but OK). `make_frame` and `text_payload` raise `HidRequestError` for a payload over 61 bytes or a character above 255 (B74). The frozen `Pacing` holds the timeouts, sleep and clock, so tests run without waiting; `HidHandle` is the protocol of an open `hid.device`. | `domain_errors` |
| `hid_common` | HID enumeration (VID `0x0483`, PIDs `0xd11c` / `0xd11d`; `usage == 58` filter on Windows only) in `get_duckypad_path` and `scan_duckypads`, the info query (`query_info` reads through `hid_transport.exchange` with a timeout and closes the handle, B11) and `make_dp_info_dict`, `hid_txrx` (read with a timeout), and the RTC sync `duckypad_sync_rtc`. It owns `PC_TO_DUCKYPAD_HID_BUF_SIZE` / `DUCKYPAD_TO_PC_HID_BUF_SIZE` and the `HID_RESPONSE_*` codes. | `console_log`, `hid_open`, `hid_transport`; `hid` |
| `hid_open` | `open_path(handle, path)` (F6), the one HID open of the app: on macOS it first sets hidapi's non-exclusive open mode (`hid_darwin_set_open_exclusive(0)` through `ctypes`) and reads it back, so a normal user with the Input Monitoring permission can open the pads; when the symbol is missing it logs that once and opens with hidapi's default. Other platforms open as before. `hid_common`, `hid_find`, `hid_op`, `dp20_dumpsd` and `sync_exec` open through it. | `hid` |
| `hid_op` | `duckypad_hid_sw_reset` (reboot, optionally into MSC mode; handle closed in `finally`), `show_profile` (F13: waits for the pad with the given serial and sends opcode 23, go to profile by name, as UTF-8; asks again while the pad is gone, BUSY or `NO_PROFILE` for up to `SHOW_PROFILE_TIMEOUT_S` = 20 s, then `DeviceTimeoutError`; another status raises `DeviceReplyError`), the MSC drive finders `get_duckypad_drive` (by platform: `get_duckypad_drive_windows` matches the volume label of a removable FAT drive, `get_duckypad_drive_mac` and `get_duckypad_drive_linux` match the mount-point path; both case-insensitive substring tests), `eject_drive` (macOS and Linux: `_eject_posix` flushes with `posix_volume.flush`, B174, then unmounts through `_run_eject`, a `Popen` with an argument list, no shell, B19, each with a limit of `EJECT_TIMEOUT_S` = 30 s; on a timeout the command is left running and `EjectTimeoutError` is raised; Windows: `win_volume.eject` with the same limit, then a 1 s sleep, B76; `EjectUnconfirmedError` when Windows cannot flush the drive or the limit passes, and on macOS and Linux when the flush fails or hangs, or is refused and the unmount does not succeed either), and the HID file operations `make_hid_file_path`, `hid_write_file` and `do_hid_fileop` (runs one sync op through `hid_transport.request`, B9). It holds no sync loop and imports no sync module. | `console_log`, `hid_open`, `hid_transport`, `posix_volume`, `win_volume`, `domain_errors` (`DeviceReplyError`, `DeviceTimeoutError`, `EjectTimeoutError`, `EjectUnconfirmedError`), `file_op`, `hid_common` (`scan_duckypads`); `hid`, `psutil`; `win32api` on Windows only (`pywin32` has a `sys_platform == "win32"` marker, B23) |
| `hid_find` | `find_connected_path` (B154): the current HID path of the 2020 that Connect found, by the serial and model of its info reply, with a wait of up to 10 s, then 5 s for one that was away or has a new path to start. Another firmware version, or after a new path another `profile_info.txt` than the mirror's, is a `DeviceChangedError`. A mirror without a known list is refused on a new path too. One at its old path whose info reply has no current profile gets the 5 s too (B158); `wait_for_start` does that for Connect. Writes nothing to the card. Runs in `apply_sync`, and for Connect through `offload`, so on the worker. | `dp20_dumpsd` (`hid_dump_file`), `hid_common`, `hid_open`, `hid_transport`, `stopped_save` (`is_placeholder`), `progress_report`, `domain_errors`, `dp_constants`; `hid` |
| `posix_volume` | (B174) macOS and Linux only in use, importable everywhere: `flush(root, timeout_s, calls)` flushes the one mounted volume at `root` (`syncfs` on Linux, `fsync_volume_np` on macOS, through `ctypes`), on a daemon thread it can leave behind. True: flushed; False: the system refuses the call; `OSError`: failed, drive gone, or over the limit. `VolumeCalls` is the injectable record of system calls (`POSIX_CALLS`). | stdlib only |
| `win_volume` | (B76) Windows only in use, importable everywhere: `eject(root, timeout_s, calls)` flushes the Pro's drive through its root folder, then locks (retries for `LOCK_TIMEOUT_S` = 5 s), flushes and dismounts the volume, on a daemon thread that it leaves behind after `timeout_s` (`TimeoutError`). `VolumeError` when no flush succeeded or one failed; a volume that is only flushed is logged and counts as ejected. `VolumeCalls` holds the Win32 calls, so the tests inject fakes. | `domain_errors`; `win32api` and `win32file` on Windows only |
| `session_lock` | (F2 phase 6.1) One core per app-data folder. `SessionLock(path, calls)`: an exclusive lock on `path` (`LOCK_NAME`, `core.lock`), held until `release` or the end of the process (the OS drops it also for a crashed or killed process); a context manager. `try_acquire` never waits: True when this process holds it, False while another open of the file holds it (errno `EWOULDBLOCK`, `EAGAIN`, `EACCES` or `EDEADLK`); any other `OSError` (no locks on this file system, a folder that cannot be written) logs a warning and runs without the lock. `platform_calls(platform)`: `fcntl.flock` with `LOCK_EX \| LOCK_NB` on macOS and Linux, `msvcrt.locking` with `LK_NBLCK` on the first byte on Windows; `LockCalls` holds the two calls, so the tests inject fakes. The file is never deleted. | stdlib only |
| `volume_label` | (F4) `volume_label(path)`: the label of the Windows volume that holds `path` (`win32api.GetVolumeInformation`), None on macOS and Linux, for a path with no drive, or when it cannot be read. The MCP server refuses to write to a drive labelled like the Pro's. | none; `win32api` (Windows only) |
| `dp20_dumpsd` | The duckyPad 2020 SD walk over HID: `dump_sd` (the `HID_COMMAND_DUMP_SD` walk through `_walk_sd` and `_Walk`, then the MD5 cache via `scan_md5`), `hid_dump_file` (open and read one file). Every read has a timeout (B11) and the handle is closed in `finally`; `user_header.txt` is fetched by name and skipped when missing (`_dump_optional_file`, B15); `_mirror_card` walks the card a second time when the first walk started part way (B107) and refuses a device that works from an old profile list (`_refuse_stale_list`, B112); a file record before any `NEW_DIR` raises `OSError` only in that second walk (B49). | `hid_open`, `hid_transport`, `scan_md5`, `dp_constants`, `domain_errors`, `profile_codec`, `profile_names` (`trim_name`), `hid_common`, `progress_report`; `hid` |
| `scan_md5` | `get_md5_dict`: an `{md5: path}` index of the 5 newest (by reverse-sorted name) `duckyPad_backup*` and the 5 newest `duckyPad_Pro_backup*` folders; `device_backup.is_device_backup_name` keeps the `_device_before_save` folders out. | `device_backup` |
| `http_fetch` | The `HttpGet` protocol: a call `(url, timeout_s) -> str` that returns the body as text or raises `NetworkError`. Defaults `urllib_get` (update checks; https URLs only; the body is decoded as `json.loads(bytes)` would decode it, encoding detected and BOM dropped; transport `OSError` / `HTTPException` become `NetworkError`) and `requests_get` (stdlib download; `raise_for_status`; `RequestException` becomes `NetworkError`; returns `response.text`). `urllib_get_bytes(url, timeout_s, max_bytes)` is `urllib_get` returning `FetchedBytes`: the body as bytes, read up to `max_bytes` plus one byte (a longer body raises `NetworkError`), and the final URL after any redirect (F17's firmware download, https only). All look up `urllib.request.urlopen` / `requests.get` on each call, so tests patch the library functions. | `domain_errors`; `requests` |
| `check_update` | App and firmware version checks against the GitHub API. Each check returns an `UpdateStatus` `IntEnum` (`NO_UPDATE` 0, `UPDATE_AVAILABLE` 1, `UNKNOWN` 2), takes an injectable `fetch: HttpGet` (default `http_fetch.urllib_get`) and waits `UPDATE_CHECK_TIMEOUT_S` = 2 s (B20). Versions are compared with `version_order.version_key` (B44): a pre-release tag sorts below its release, a firmware listing is sorted with it, and a version that is not a string reports `UNKNOWN`. Network and payload errors (`_CHECK_ERRORS`) report `UNKNOWN` and are logged. `get_pc_app_update_status`, `get_firmware_update_status` (dispatch on the model), `get_firmware_update_status_dpp` / `_dp20` over `_check_firmware`. | `device_model`, `domain_errors`, `http_fetch`, `version_order` |
| `firmware_fetch` | (F17) The firmware file `flash` writes. `newest_release(model, fetch)` reads the update check's GitHub listing (`check_update.firmware_url_dpp`, `firmware_url_dp20`) and picks the highest version named as `fw_image` expects (`FirmwareRelease`); `download(release, fetch_bytes)` fetches it from `DOWNLOAD_HOST` (`http_fetch.urllib_get_bytes`, at most the listed size plus one byte), refuses a download that a redirect took off `DOWNLOAD_HOST`, and checks its size against the listing; `read_local(path)` reads a local file. Errors raise `FirmwareFetchError`. Nothing is stored. | `check_update`, `http_fetch`, `fw_image`, `device_model`, `domain_errors`, `version_order` |
| `ds_stdlib` | The duckyScript standard library: the built-in fallback source `default_stdlib_code` (its `ABS` does not read the undefined `_UNSIGNED_MATH`, B33), `ensure_dpds_stdlib` (writes that source as `dpds_stdlib_0.txt` when no copy exists; stamp 0 counts as no cached copy, B111), `get_latest_stdlib_lines` (falls back on `OSError` / `ValueError`), `fetch_update` (12 h interval, `STDLIB_CHECK_INTERVAL_HOURS`; keyword-only `timeout_s` (default `STDLIB_FETCH_TIMEOUT_S` = 30), `fetch: HttpGet` (default `http_fetch.requests_get`) and `clock`; writes the new copy through a temporary file before it deletes the old ones, and deletes temporary files that a cut-off write left at least `STALE_TEMP_HOURS` = 24 h ago; returns a `stdlib_fetch_result`). Startup passes `STARTUP_FETCH_TIMEOUT_S` = 5 (B20); the "Fetch Latest" button keeps 30 s. Logs instead of printing. | `domain_errors`, `http_fetch`, `text_io`; `requests` |

### 1.7 `dpconfig.domain`: model and rules

| Module | Responsibility | Imports |
|---|---|---|
| `fw_window` | The firmware window per model: `FW_WINDOWS` (`3.0.0`..`3.10.0` for both models), `FwStatus` (an `IntEnum`, 0 to 3), pure `check(model, version)` (an unknown model is `UNKNOWN` before the version is parsed; versions compared with `version_order.version_key`, so a pre-release sorts below its release, B44), `model_name`, `fw_update_url`. | `device_model`, `version_order` |
| `fw_image` | (F17) What a firmware file must be before `flash` writes it, pure: `check_image(model, name, data) -> FirmwareImage` (a Pro: `DPP_FW_<version>_<crc32>.bin`, at most one OTA partition `PRO_MAX_SIZE`, the ESP32-S3 image header and app description, the CRC32 in the name; a 2020: `duckypad_v<version>.dfu`, the DfuSe prefix, targets, suffix, DFU CRC, 0483:df11, at least one target and one element in each, every element inside the image and the 64 KB flash, and the targets ending exactly at the image's end), `pro_file_name` (the right name of a Pro file), `version_in_name`; refusals raise `FirmwareImageError`. | `device_model`, `domain_errors` |
| `duck_objs` | The data model only: `dp_key`, `dp_profile` (`unparsed_config_lines`, B4, and `unreadable_key_files`, B57, are filled by `profile_reader`) and `dp_global_settings` (the user header and stdlib lines; each instance gets its own default lists, B35). | `profile_codec`, `dp_constants` |
| `profile_codec` | The `config.txt` / `profile_info.txt` grammar without file I/O: frozen `ProfileSettings`, `KeyConfig`, `ParsedConfig` (`key_lines`: each slot's lines as read, which become lost lines when that key's file cannot be read, B57); reader `parse_config` (stops at the first bad line, B4), `parse_profile_order` and `profile_order_skips`; line formatters `format_key_lines` (a key with no name gets no `z<N>` line, or `z<N> ` when it has no other line, never `z<N> None`, B68), `format_profile_lines`, `format_color_line`, `format_config` (a whole `config.txt`: key lines, profile lines, colour lines), `format_profile_info` (B50 tagged). | `dp_constants` |
| `profile_limit` | `max_profile_count(device_type)`: 31 on a 2020 (B103), else 63 (B106). | `device_model`, `dp_constants` |
| `profile_names` | Profile name clashes (B12): `name_key` (`lower` after dropping trailing dots and spaces; the SD card and the default Windows and macOS file systems ignore case, and Windows and FAT drop trailing dots; not `casefold`, which would join `ß` and `ss`), `is_name_taken(name, names, skip_index=None)` (Rename passes its own index; New, Duplicate and Import pass none), `find_name_clashes` (groups of two or more, in first-appearance order), `clash_text`. Name length (B105): `find_long_names` (over `MAX_PROFILE_NAME_LEN` UTF-8 bytes). Dots and spaces at the end (B120): `trim_name`, `find_untrimmed_names`. One folder under two spellings (B118, B120): `folder_key` (only what every FAT code page joins: the trimmed name with ASCII letters in lower case) and `same_folder`. | `dp_constants` |
| `key_layout` | 2020 <-> Pro slot tables `DP24_TO_DP20_LOOKUP_1IDX` / `DP20_TO_DP24_LOOKUP_0IDX` (read-only `MappingProxyType`), `get_appropriate_key_index` (B6, B13), `dp20_keylist_to_dp24` (returns renumbered copies of the moved keys, B26, B87). | `device_model`, `dp_constants`, `duck_objs` |
| `key_slots` | `SLOT_ORDER` (grid 0-19, rotary 20-25, spare 26-35, expansion 36-67): the order of `keylist` and of `KeyGrid.slots`; building it raises `RuntimeError` if it disagrees with `dp_constants.MAX_KEY_COUNT` or `EXP_BUTTON_START`. `page_slots(page)`: the 8 expansion slots of one module. `visible_slots(model)` (B13): the slots the grid shows per model (a 2020: the 15 slots `key_layout.DP24_TO_DP20_LOOKUP_1IDX` keeps; any other model: grid, rotary and expansion; spare pads never). | `device_model`, `dp_constants`, `key_layout` |
| `save_scope` | `make_save_scope` and the frozen `SaveScope` (`may_touch`, `may_enter`), and the key file name pattern `KEY_FILE`: which target files a Save could write or delete, by name, before the compile (B110). | `dp_constants`, `duck_objs`, `key_layout`, `profile_names` (`name_key`), `sync_plan` |
| `script_text` | `is_blank_script`: the one "script is empty" rule (only whitespace and newlines, B48), used by `compile_service`, `profile_store` and `script_editor_flow.store_edit`. | none |
| `dp_constants` | (no imports) `MAX_PROFILE_NAME_LEN` (15, B105), `MAX_EXPANSION_MODULE_COUNT` (4), `CHANNELS_PER_EXPANSION_MODULE` (8), `MAX_EXPANSION_CHANNEL`, the slot constants `BUTTON_RE1_CW` ... `BUTTON_RE2_PUSH` (20 to 25), `EXP_BUTTON_START` (36), `SW_MATRIX_NUM_COLS` / `SW_MATRIX_NUM_ROWS`, `MECH_OBSW_COUNT` (20), `ROTARY_ENCODER_SW_COUNT` (6), `ONBOARD_SPARE_GPIO_COUNT` (10), `MAX_PROFILE_COUNT` (64, the highest number the loader reads), `MAX_PROFILE_COUNT_DP20` (31), `MAX_PROFILE_COUNT_PRO` (63, B106), `MAX_KEY_COUNT` (68), `KEY_NAME_MAX_CHAR_PER_LINE` (7, the OLED limit), the file names `profile_info_dot_txt` / `user_header_dot_txt`, the import tags `STDLIB_SOURCE_TAG_NO_SPACE` (`USE_STDLIB`) / `USER_HEADER_SOURCE_TAG_NO_SPACE` (`USE_UH`), `is_rotary_encoder_button` and `is_expansion_button` (36 to 67). | none |
| `domain_errors` | `DuckypadError` > `CompileError` > `ScriptTooLargeError`, `SaveError`, `ProfileImportError`, `ProfileLoadError` (B65), `DeviceBackupError`, `SyncDeleteError` (B56), `MirrorUpdateError` (B119), `EjectTimeoutError` > `EjectUnconfirmedError` (B76), `HidRequestError` (B74), `DeviceError` > `DeviceTimeoutError`, `DeviceBusyError`, `DeviceReplyError` (B9, B11) > `FolderTakenError` (B113), `DeviceUnreachableError`, `NotConnectedError`, `NetworkError`; `str(error)` is the dialog text. Save uses `DeviceError.problem`, the text without Connect's advice (B152). | none |
| `sync_plan` | The pure sync planner; it reads no file. It also holds the frozen `SyncPlan` record (`device_root`, `model_root`, `ops`). `plan_sync_ops(scan)` turns a frozen `TreeScan` (`DirDiff` per folder, `DirEntry` listings of removed folders emptied around protected paths, `protected`) into the `DpFileOp` list: writes before removals, a changed file copied over without a delete (B10), one level deep inside folders (B36). The B4 protected-path rules: `rel_path_in`, `op_rel_path`, `is_protected`, `holds_protected`, `must_empty_around`; no delete or rmdir touches a protected path. Also `make_file_op`, `get_remove_sps_ops` (device-side folder, B14), `is_duckypad_file` and `DUCKYPAD_FILE_WHITELIST` / `DUCKYPAD_FILE_BLACKLIST`. `profile_info.txt` is written after the files of the new folders (B114, `_writes`). A folder under another spelling is updated in place and renamed last (B118, B120): `pair_renamed_dirs`, `renamed_dirs`, `respell_path`, `without_alias_deletes`. | `dp_constants`, `file_op`, `profile_names` |
| `file_op` | (no app imports) `FileAction` (`StrEnum` of the action names, B79) and `DpFileOp`: one planned sync step (`action`, the source and destination parent and path, `local_dir`; `device_parent` and `device_path` give the device side), a frozen dataclass (B80); its `str()` still starts `dp_file_op(`; `==` and `hash` over the six fields. Import it as `from dpconfig.domain.file_op import DpFileOp`, because `hid_op` has parameters named `file_op`. | none |
| `device_model` | `DP_MODEL_OG_DUCKYPAD` = 20, `DP_MODEL_DUCKYPAD_PRO` = 24 and `DuckyPadDevice`, the mutable device record in `AppState.session.device` (`dp20` / `dp24`, `local_dir`, `usbmsc`, `hidmsg`, `unknown`, `device_type`, `connection_type`, `info_dict`). It does not import `hid`. Its `str()` still starts `dp_type(`. | none |
| `version_order` | (imports only `re`) `versiontuple` (dot-separated numbers, a leading or trailing `v` stripped; still rejects pre-release tags) and `version_key` with the types `VersionKey` and `PreReleaseId` (B44: a pre-release sorts below its release; a plain `x.y.z` keeps `(versiontuple(v), 1, ())`). `fw_window` and `check_update` import it, so `fw_window` does not pull in the network modules. | none |

### 1.8 Compiler (package `duckstack-compiler`)

The `dsvm_*` modules come from our fork `msetsma/DuckStack` (`ds_compiler/`, a fork of `duckyPad/DuckStack`) as the dependency `duckstack-compiler`, pinned to a full commit ([build-and-release.md §7](build-and-release.md)). They have no dependency on the app and can run standalone (`python -m dsvm_make_bytecode script.txt [out.dsb]`). Their constants (opcodes, `DS_VM_VERSION`, `MAX_BIN_SIZE`, the memory map) must match the device firmware.

> **Note.** The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens.

| Module | Responsibility | Imports |
|---|---|---|
| `dsvm_common` | Compiler constants: keywords, the HID key table, the opcode table, the memory map (`MAX_BIN_SIZE`), reserved variables, `ds_line`, `compile_result`, helpers such as `make_list_of_ds_line_obj_from_str_listing`, and the C header generator `generate_c_code`. | stdlib only |
| `dsvm_preprocessor` | Line-level validation and expansion (DEFINE, blocks, LOOP, REPEAT, combos, imports); `run_all`. | `dsvm_common *` |
| `dsvm_ds2py` | duckyScript lines to Python-syntax lines; `run_all`. | `dsvm_common *`, `dsvm_preprocessor` |
| `dsvm_myast` | Post-order walk of the Python `ast` (`postorder_walk`); emits pseudo-nodes for code generation. Its `@dataclass` comes from `dsvm_common`'s star import. | `dsvm_common *` |
| `dsvm_optimizer` | AST dead-function removal and constant folding (`optimize_ast`); instruction peephole (`optimize_pass`). | `dsvm_common *` |
| `dsvm_make_bytecode` | Compiler driver and back end: code generation, label and address resolution, binary output (`make_dsb_with_exception`, `make_dsb_no_exception`, both over `_make_dsb`), and a CLI under `if __name__ == "__main__"`. | `dsvm_common *`, `dsvm_preprocessor`, `dsvm_ds2py`, `dsvm_myast`, `dsvm_optimizer` |

With `should_print=True`, `_make_dsb` writes `pgmlst0_preprocessed.txt`, `pgmlst1_unoptimized.py` and `pgmlst2_optimized.py` into the working directory. The app never passes `should_print=True`; only the CLI does. Do not commit those files.

### 1.9 Packaging and other files

| File | Responsibility |
|---|---|
| `_build_windows.py`, `_build_mac_pyinstaller.py`, `_zip_source.py` | Release packaging (see [build-and-release.md](build-and-release.md)). All three get the version from `_zip_source.main_version`, which scrapes the `THIS_VERSION_NUMBER` line (B91). |
| `requirements.txt` | The dependencies (unpinned except `duckstack-compiler`) for pip users of the source zip: `platformdirs`, `hidapi`, `psutil`, `pyinstaller`, `requests`, `darkdetect`, `certifi`, `mcp>=2.3,<3`, `duckstack-compiler` (a commit URL), `pywin32; sys_platform == "win32"` (B23). The same list is `[project].dependencies` in `../pyproject.toml`, which uv locks in `../uv.lock`; the dev group is `pytest`, `pytest-xdist` and `packaging`. `tests/test_requirements.py` keeps the two lists equal. |
| `../resources/dumpsd_standalone.py` | Old standalone 2020 SD dumper (no MD5 cache). Not imported. It imports each name from its owning module (the `HID_*` names from `hid_transport`, `profile_info_dot_txt` from `dpconfig.domain.dp_constants`). |

## 2. Dependency graph

The two graphs below are generated from the `import` statements in `src/*.py`, `src/dpconfig/domain/*.py`, `src/dpconfig/adapters/*.py`, `src/dpconfig/service_layer/*.py`, `src/dpconfig/entrypoints/common/*.py` and `src/dpconfig/entrypoints/tk/*.py` (app modules only; stdlib and third-party imports are left out, except the `dsvm_*` modules, whose edges come from the installed `duckstack-compiler` package). A package module is drawn by its last name part (`sync_plan`, not `dpconfig.domain.sync_plan`; `sync_scan`, not `dpconfig.adapters.sync_scan`). The first shows the GUI side: `duckypad_config`, `tk_gui`, the Tk modules, the flows and the GUI support modules. The second shows the services, the sync and device layer, the network modules and the compiler.

GUI side:

```mermaid
graph LR
    duckypad_config --> tk_gui
    tk_gui --> duck_objs
    tk_gui --> check_update
    tk_gui --> connect_flow
    tk_gui --> drive_wait
    tk_gui --> fw_gate
    tk_gui --> save_flow
    tk_gui --> load_notice
    tk_gui --> profile_list_flow
    tk_gui --> script_editor_flow
    tk_gui --> key_config_flow
    tk_gui --> key_grid_flow
    tk_gui --> app_state
    tk_gui --> session
    tk_gui --> operation
    tk_gui --> ui_app
    tk_gui --> ui_dashboard
    tk_gui --> ui_dialogs
    tk_gui --> ui_header_editor
    tk_gui --> ui_input_lock
    tk_gui --> offload
    tk_gui --> startup_checks
    tk_gui --> backup_folder
    tk_gui --> ui_key_config
    tk_gui --> ui_key_grid
    tk_gui --> ui_pending_edits
    tk_gui --> ui_profiles
    tk_gui --> ui_script_editor
    tk_gui --> ui_text
    tk_gui --> update_label
    tk_gui --> app_config
    tk_gui --> console_log
    tk_gui --> ui_ports
    tk_gui --> ui_theme
    tk_gui --> device_model
    tk_gui --> shared
    tk_gui --> web_links
    tk_gui --> status_print
    tk_gui --> app_bootstrap
    tk_gui --> close_flow
    tk_gui --> device_wiring
    tk_gui --> export_flow
    app_bootstrap --> console_log
    web_links --> console_log
    ui_app --> app_config
    ui_app --> operation
    ui_app --> ui_dashboard
    ui_app --> ui_key_config
    ui_app --> ui_key_grid
    ui_app --> ui_profiles
    ui_app --> ui_script_editor
    ui_app --> ui_theme
    ui_app --> ui_widgets
    ui_dashboard --> app_config
    ui_dashboard --> ui_layout
    ui_dashboard --> ui_text
    ui_dashboard --> ui_theme
    ui_dashboard --> ui_widgets
    ui_dashboard --> update_label
    ui_profiles --> app_config
    ui_profiles --> profile_codec
    ui_key_config --> app_config
    ui_key_config --> profile_codec
    ui_key_config --> ui_profiles
    ui_script_editor --> app_config
    ui_script_editor --> ui_theme
    ui_script_editor --> ui_widgets
    ui_key_grid --> app_config
    ui_key_grid --> ui_dashboard
    ui_key_grid --> ui_key_config
    ui_key_grid --> ui_layout
    ui_key_grid --> ui_ports
    ui_key_grid --> ui_profiles
    ui_key_grid --> ui_script_editor
    ui_key_grid --> ui_theme
    ui_key_grid --> ui_widgets
    ui_key_grid --> key_slots
    ui_widgets --> ui_layout
    ui_widgets --> ui_theme
    ui_dialogs --> app_config
    ui_dialogs --> console_log
    ui_dialogs --> web_links
    ui_header_editor --> ds_stdlib
    ui_header_editor --> app_config
    ui_header_editor --> dp_constants
    ui_header_editor --> duck_objs
    ui_header_editor --> ui_text
    ui_pending_edits --> duck_objs
    ui_pending_edits --> ui_text
    ui_pending_edits --> header_check
    ui_header_editor --> ui_theme
    ui_header_editor --> ui_widgets
    ui_header_editor --> header_check
    connect_flow --> connect_prompts
    connect_flow --> connect_state
    connect_flow --> session
    connect_flow --> console_log
    connect_flow --> device_model
    connect_flow --> domain_errors
    connect_flow --> duck_objs
    connect_flow --> load_notice
    connect_flow --> ui_ports
    save_flow --> compile_service
    save_flow --> dropped_keys
    save_flow --> load_notice
    save_flow --> profile_delete_confirm
    save_flow --> profile_store
    save_flow --> stale_key_files
    stale_key_files --> save_scope
    stale_key_files --> stopped_save
    stale_key_files --> profile_names
    save_flow --> connect_state
    save_flow --> session
    save_flow --> console_log
    save_flow --> device_model
    save_flow --> domain_errors
    save_flow --> dp_constants
    save_flow --> sync_plan
    save_flow --> profile_limit
    save_flow --> profile_names
    save_flow --> ui_ports
    save_flow --> save_errors
    save_flow --> save_scope
    save_flow --> step_timer
    drive_wait --> console_log
    drive_wait --> ui_ports
    fw_gate --> fw_window
    fw_gate --> update_label
    fw_gate --> ui_ports
    profile_list_flow --> app_state
    profile_list_flow --> dp_constants
    profile_list_flow --> duck_objs
    profile_list_flow --> profile_limit
    profile_list_flow --> profile_names
    profile_list_flow --> profile_store
    profile_list_flow --> ui_ports
    script_editor_flow --> compile_service
    script_editor_flow --> syntax_check
    script_editor_flow --> app_state
    script_editor_flow --> duck_objs
    script_editor_flow --> script_text
    script_editor_flow --> ui_ports
    script_editor_flow --> ui_text
    key_config_flow --> app_state
    key_config_flow --> console_log
    key_config_flow --> duck_objs
    key_config_flow --> ui_ports
    key_config_flow --> ui_text
    key_grid_flow --> app_config
    key_grid_flow --> app_state
    key_grid_flow --> dp_constants
    key_grid_flow --> duck_objs
    key_grid_flow --> ui_ports
    key_grid_flow --> ui_text
    key_grid_flow --> key_slots
    key_grid_flow --> script_text
    syntax_check --> dsvm_make_bytecode
    syntax_check --> compile_service
    syntax_check --> dp_constants
    syntax_check --> dsvm_common
    ui_ports --> device_model
    ui_ports --> duck_objs
    ui_ports --> profile_store
    ui_ports --> sync_plan
    ui_ports --> profile_codec
    ui_ports --> progress_report
    ui_ports --> worker
    ui_ports --> save_scope
    ui_ports --> update_label
    ui_text --> dp_constants
    ui_text --> duck_objs
    ui_text --> fw_window
    ui_text --> profile_codec
    ui_text --> profile_store
    ui_layout --> app_config
    ui_layout --> dp_constants
    ui_layout --> key_slots
    operation --> app_state
    operation --> console_log
    ui_input_lock --> console_log
    ui_input_lock --> close_flow
    app_state --> session
    app_state --> background
    app_state --> worker
    background --> worker
    startup_checks --> app_state
    startup_checks --> check_update
    startup_checks --> ds_stdlib
    startup_checks --> ui_ports
    offload --> worker
    offload --> drive_wait
    offload --> ui_ports
    offload --> progress_report
    offload --> device_model
    offload --> sync_plan
    worker --> progress_report
    worker --> console_log
    app_state --> profile_codec
    session --> device_model
    session --> duck_objs
    session --> load_notice
    session --> model_snapshot
    model_snapshot --> dp_constants
    model_snapshot --> duck_objs
    model_snapshot --> profile_codec
    model_snapshot --> profile_store
    model_snapshot --> script_text
    close_flow --> console_log
    device_wiring --> app_config
    device_wiring --> backup_retention
    app_config --> console_log
    backup_retention --> console_log
    backup_retention --> device_backup
    backup_retention --> sync_exec
    backup_retention --> domain_errors
    device_wiring --> device_backup
    device_wiring --> dp20_dumpsd
    device_wiring --> drive_wait
    device_wiring --> export_flow
    device_wiring --> file_sync
    device_wiring --> hid_common
    device_wiring --> hid_find
    device_wiring --> hid_op
    device_wiring --> link_check
    device_wiring --> profile_store
    device_wiring --> profile_transfer
    device_wiring --> progress_report
    device_wiring --> shared
    device_wiring --> ui_ports
    device_wiring --> worker
    log_setup --> console_log
    log_setup --> shared
    export_flow --> app_state
    export_flow --> device_model
    export_flow --> duck_objs
    export_flow --> save_flow
    export_flow --> startup_checks
    export_flow --> ui_ports
    header_check --> dp_constants
    header_check --> dsvm_common
    header_check --> dsvm_make_bytecode
    header_check --> duck_objs
    header_check --> syntax_check
    ui_theme --> app_config
    ui_theme --> update_label
```

Services, sync, device, network and compiler:

```mermaid
graph LR
    file_sync --> sync_exec
    file_sync --> hid_find
    file_sync --> hid_transport
    file_sync --> sync_scan
    file_sync --> connect_state
    file_sync --> device_model
    file_sync --> sync_plan
    file_sync --> progress_report
    sync_scan --> profile_reader
    sync_scan --> dp_constants
    sync_scan --> file_op
    sync_scan --> sync_plan
    sync_plan --> dp_constants
    sync_plan --> file_op
    sync_plan --> profile_names
    hid_find --> dp20_dumpsd
    hid_find --> hid_common
    hid_find --> hid_transport
    hid_find --> stopped_save
    hid_find --> progress_report
    hid_find --> domain_errors
    hid_find --> dp_constants
    sync_exec --> dp20_dumpsd
    sync_exec --> hid_op
    sync_exec --> hid_transport
    sync_exec --> domain_errors
    sync_exec --> dp_constants
    sync_exec --> file_op
    sync_exec --> profile_names
    sync_exec --> sync_plan
    sync_exec --> link_check
    link_check --> dp_constants
    link_check --> sync_plan
    link_check --> save_scope
    sync_exec --> progress_report
    sync_exec --> stopped_save
    hid_op --> hid_transport
    hid_op --> posix_volume
    hid_op --> win_volume
    win_volume --> domain_errors
    hid_op --> domain_errors
    hid_op --> file_op
    hid_op --> hid_common
    hid_common --> hid_transport
    hid_common --> hid_open
    hid_find --> hid_open
    hid_op --> hid_open
    dp20_dumpsd --> hid_open
    sync_exec --> hid_open
    hid_transport --> domain_errors
    dp20_dumpsd --> hid_transport
    dp20_dumpsd --> scan_md5
    dp20_dumpsd --> dp_constants
    dp20_dumpsd --> hid_common
    dp20_dumpsd --> progress_report
    dp20_dumpsd --> domain_errors
    dp20_dumpsd --> profile_codec
    dp20_dumpsd --> profile_names
    scan_md5 --> device_backup
    device_backup --> domain_errors
    device_backup --> sync_plan
    device_backup --> stopped_save
    profile_delete_confirm --> sync_plan
    profile_delete_confirm --> device_model
    profile_delete_confirm --> file_op
    dropped_keys --> dp_constants
    dropped_keys --> duck_objs
    dropped_keys --> key_layout
    load_notice --> load_report
    load_notice --> worker
    load_notice --> stopped_save
    load_notice --> sync_plan
    load_report --> profile_reader
    load_report --> dp_constants
    load_report --> duck_objs
    load_report --> key_layout
    load_report --> sync_plan
    profile_store --> load_report
    profile_store --> profile_reader
    profile_store --> device_model
    profile_store --> domain_errors
    profile_store --> dp_constants
    profile_store --> duck_objs
    profile_store --> key_layout
    profile_store --> profile_codec
    profile_store --> profile_names
    profile_limit --> device_model
    profile_limit --> dp_constants
    profile_store --> script_text
    profile_store --> shared
    profile_store --> text_io
    profile_transfer --> profile_reader
    profile_transfer --> domain_errors
    profile_transfer --> duck_objs
    profile_transfer --> shared
    profile_reader --> profile_codec
    profile_reader --> console_log
    shared --> console_log
    hid_common --> console_log
    hid_op --> console_log
    profile_reader --> domain_errors
    profile_reader --> dp_constants
    profile_reader --> duck_objs
    profile_reader --> text_io
    profile_reader --> profile_names
    duck_objs --> profile_codec
    duck_objs --> dp_constants
    profile_codec --> dp_constants
    key_layout --> device_model
    key_layout --> dp_constants
    key_layout --> duck_objs
    compile_service --> dsvm_make_bytecode
    compile_service --> dsvm_preprocessor
    compile_service --> domain_errors
    compile_service --> dp_constants
    compile_service --> dsvm_common
    compile_service --> duck_objs
    compile_service --> script_text
    compile_service --> device_model
    compile_service --> key_layout
    check_update --> device_model
    check_update --> domain_errors
    check_update --> http_fetch
    check_update --> version_order
    firmware_fetch --> check_update
    firmware_fetch --> device_model
    firmware_fetch --> domain_errors
    firmware_fetch --> fw_image
    firmware_fetch --> http_fetch
    firmware_fetch --> version_order
    ds_stdlib --> domain_errors
    ds_stdlib --> http_fetch
    ds_stdlib --> text_io
    http_fetch --> domain_errors
    fw_window --> device_model
    fw_window --> version_order
    fw_image --> device_model
    fw_image --> domain_errors
    connect_state --> device_model
    connect_state --> domain_errors
    dsvm_make_bytecode --> dsvm_common
    dsvm_make_bytecode --> dsvm_preprocessor
    dsvm_make_bytecode --> dsvm_ds2py
    dsvm_make_bytecode --> dsvm_myast
    dsvm_make_bytecode --> dsvm_optimizer
    dsvm_ds2py --> dsvm_common
    dsvm_ds2py --> dsvm_preprocessor
    dsvm_myast --> dsvm_common
    dsvm_optimizer --> dsvm_common
    dsvm_preprocessor --> dsvm_common
    key_slots --> device_model
    key_slots --> dp_constants
    key_slots --> key_layout
    profile_names --> dp_constants
    save_errors --> domain_errors
    save_scope --> dp_constants
    save_scope --> duck_objs
    save_scope --> key_layout
    save_scope --> profile_names
    save_scope --> sync_plan
    stopped_save --> file_op
    stopped_save --> sync_plan
    update_label --> check_update
```

Layering in practice:

- **Compiler (`dsvm_*`)** has no dependency on the app (section 1.8).
- **Domain** (section 1.7): no I/O.
- **Adapters** (section 1.6): profile files (`text_io`, `profile_reader`, `profile_store`, `profile_transfer`, `load_report`, `device_backup`, `backup_retention`, `shared`), the device (`hid_transport`, `hid_common`, `hid_find`, `hid_open`, `hid_op`, `posix_volume`, `win_volume`, `dp20_dumpsd`, `scan_md5`, `sync_scan`, `sync_exec`, `link_check`), the network (`http_fetch`, `check_update`, `ds_stdlib`), the console and progress output (`console_log`, `progress_report`) and the core process's one-core lock (`session_lock`).
- **Service layer** (section 1.5): Connect (`connect_flow`, `connect_state`, `connect_prompts`, `drive_wait`, `fw_gate`, `update_label`), Save (`save_flow`, `file_sync`, `load_notice`, `dropped_keys`, `stale_key_files`, `profile_delete_confirm`), the compile (`compile_service`, `syntax_check`), the session model (`session`), the GUI state and its flows (`close_flow`, `export_flow`, `header_check`, `app_state`, `operation`, `offload`, `startup_checks`, `profile_list_flow`, `script_editor_flow`, `key_config_flow`, `key_grid_flow`, `ui_text`, `app_config`), the job runner (`worker`), the background calls (`background`) and the ports (`ui_ports`).
- **Entrypoint** (sections 1.2 to 1.4): `common` holds the entrypoint code without Tk, the Tk modules hold the widgets, and `tk_gui` wires them and the service layer's flows to the adapters.
- **A sync crosses three layers.** `file_sync` (service) asks `sync_scan` (adapter) to read the two trees (listings, MD5) into a frozen `TreeScan`, `sync_plan.plan_sync_ops` (domain) turns it into ops without touching a file, and `sync_exec` (adapter) applies them. Progress goes through a callback: the GUI's `show_device_progress` calls `status_print.ui_print(text, root, status)`, which also runs `root.update()` after each message. The per-op records are `logging` DEBUG.
- **No GUI globals below the entrypoint.** The service and adapter modules take the profiles, the settings, the target device type and the save path as parameters, and raise instead of calling `messagebox`. `save_flow.save_everything` is thin glue: the "Compiling..." status, `compile_all_scripts`, the "Saving..." status, `write_profile_tree` and the error dialogs; it serves both Save (the backup folder) and the export (`temp_dir`).

The sync imports run `file_sync -> sync_exec -> hid_op` and `file_sync -> sync_scan -> sync_plan`, and the entry shim `duckypad_config` imports only `tk_gui`. History moved to [archive](archive/architecture-history.md#history-of-the-import-web-section-2).

## 3. Runtime model

- **Startup through `main()`.** Importing `duckypad_config` (and with it `tk_gui`) defines functions and pure values only, then runs `app_bootstrap.configure_process()`. `main()` builds the window with `start_gui`, arms `repeat_func` and blocks in `root.mainloop()`. Handlers read the widgets through `WINDOW.app` when they run. The order inside `start_gui`: `prepare_app_data` (app-data folders, welcome lines), `startup_checks.load_stdlib` (ensure, load into `APP_STATE.session.settings`, start the fetch), `Tk()`, the dark-window check (`is_window_dark`: `darkdetect` on macOS, else the root's background, B41) into `Theme.detect`, `ui_app.build_app` (the frames; `show_app_update` starts the app-update check inside `build_footer`), `WINDOW.fill`, expansion module 1 (`key_grid_flow.show_page`), `root.update()`. The close guard goes in right after `WINDOW.fill`. Detail in [user-flows.md](user-flows.md).
- **Background calls.** The startup stdlib fetch (B20; `STARTUP_FETCH_TIMEOUT_S` = 5 s) and the app update check (2 s timeout) each run on a daemon thread of `APP_STATE.background`, and so does "Fetch Latest" (30 s). They may run next to a worker job. Their results are applied on the Tk thread: by `repeat_func` while no operation runs, or, for a stdlib fetch, at the start of Save and Export, which wait for it through `APP_STATE.jobs` and repaint meanwhile.
- **Tk thread and worker.** `worker.JobRunner` runs `dump_sd`, `load_tree`, `linked_profiles`, `linked_files`, `plan_sync`, `back_up_tree`, `apply_sync` and `refresh_hid_mirror` on a worker thread, one job at a time, while the flow waits and pumps Tk. It also runs `scan`, `wait_for_start` (B158), `sync_rtc`, `eject`, `sw_reset`, the drive wait's lookup, `sw_reset` and `sleep` (`drive_wait`, up to `DUCKYPAD_MS_TIMEOUT`, default 20 s, polling every 0.5 s), and the firmware check on Connect (`fw_status`; 2 s for both models, B20), on every platform. It also runs Connect's 0.1 s `sleep` after the RTC sync, `free_backup_path`, `import_zip`, Save's `prune_backups` (F10) and what `SaveDeps.file_job` gets: Save's file checks, the clearing of Export's temp folder and the export zips (B11). A job touches no widget, no dialog and no live profile or setting; its progress texts are queued and shown on the Tk thread. Everything else runs on the Tk main thread: the flows, every dialog and state write, the compile of every key and the tree write. HID reads block their thread, but with the 5 s `hid_transport.READ_TIMEOUT_MS` (B11 device part: a silent device makes the info-query scan return None instead of hanging, and file ops raise `DeviceTimeoutError`; a plugged-in Pro in normal mode was once seen not to answer the info query within 3 s on its usage-58 interface, cause unknown, see B11).
- **Progress by re-entrancy.** Long operations call `root.update()` to repaint: `status_print.ui_print` through the GUI's `show_device_progress` for the dump and the sync; the MSC wait through `MscWait.pump` (`root.update`); the Save status through `save_flow.make_save_hooks` (`ports.status.update()`, which is `TkStatusLine.update`), which `profile_store.write_profile_tree` calls through `SaveHooks.status` once per written file; and `save_flow.save_everything`, after each compiled key (`SaveDeps.pump`), at "Compiling..." and at "Saving...". Such an update also runs queued user input and timers. So that a click cannot start Save, Connect or Remove in the middle of an operation (B11), three layers contain it: the gate (`APP_STATE.operation`, `operation.run_exclusive`) refuses a second operation; the guarded callbacks (`ui_app.guard_callbacks`) do nothing while one runs; and `ui_input_lock.input_locked` holds the grab and the focus on a 1x1 frame, so clicks and typed keys end there. No widget is disabled for it. The last update, still under the lock, drops input queued while a step blocked. `ui_input_lock.guard_close` (over `close_flow`) refuses to close the window meanwhile, or asks while a worker job runs. `JobRunner.run` pumps the same way every `worker.POLL_S` (50 ms). Calls still on the Tk thread freeze the window. Plan and limits: [step8-concurrency-plan.md](archive/step8-concurrency-plan.md).
- **Timers.** `repeat_func` re-arms itself with `root.after(500, ...)`. While no operation runs, it applies the startup results that have arrived and runs `check_syntax()` (the GUI wrapper over `script_editor_flow.check_syntax`, which builds `script_editor_ports()` on every tick) when the last script edit was at least 0.75 s ago. It recolours the "Edit Headers" button on every tick. The header editor window has its own 500 ms debounce (`ui_header_editor.HeaderEditor.schedule_check`; the pending check's after-id is an attribute of the `HeaderEditor` object).
- **How the GUI is tested.** No test builds the Tk window (owner decision 2026-12-09, F2 D19); only `mcp_server/test_mcp_app.py` imports `duckypad_config`, in a subprocess. The flows are tested directly over port fakes, which are records, so a stub cannot go dead: `tests/profile/connect_fakes.py` (`FakeGui` is every port; `make_connect_run(tmp_path, gui, state, **deps)`), `tests/profile/save_fakes.py` (`RecordingGui` records every port call and each dialog's title in `titles`; `GuiStub` keeps error, info and status-event lists; `make_save_run(tmp_path, gui, state, steps=..., **deps)`; `SaveRun.with_deps` / `with_steps`), a fake `FwGatePorts` for `fw_gate`, `tests/profile/profile_list_fakes.py` (`FakeProfileView` keeps the selection like Tk, `FakeProfileDialogs` answers from queues, `make_profile_list_ports(view, dialogs)`), `tests/profile/script_editor_fakes.py` (`FakeScriptView`, `make_script_editor_run`), `tests/profile/key_config_fakes.py` (`FakeKeyConfigView`, `make_key_config_run`) and `tests/profile/key_grid_fakes.py` (`FakeGridView`, `FakeProfilePanel`, `FakeKeyPanel`, `FakeScriptPanel`, `FakeSession` writing to one shared log; `make_key_grid_run`).

### 3.1 Save

Drawn from `save_flow.save_click` and `save_flow._sync_to_target`. Before them, `tk_gui.save_click` waits for a running startup fetch (`startup_checks.finish_stdlib_fetch`).

```mermaid
flowchart TD
    A["save_flow.save_click"] --> A1{"has_linked_profiles (B108, B110): a profile folder, or a file Save could change, is a link?"}
    A1 -->|"yes, or the check failed"| Z5["error dialog; 'Save cancelled'; nothing written"]
    A1 -->|"no"| A2{"has_too_many_profiles (B103): more than the model loads?"}
    A2 -->|"yes"| Z5
    A2 -->|"no"| A3{"has_long_names (B105): a name too long to load?"}
    A3 -->|"yes"| Z5
    A3 -->|"no"| A3b{"has_non_ascii_names (B180): a name not in printable ASCII?"}
    A3b -->|"yes"| Z5
    A3b -->|"no"| A4{"has_untrimmed_names (B120): a name that ends in a dot or a space?"}
    A4 -->|"yes"| Z5
    A4 -->|"no"| B{"confirm_dropped_keys (B69): keys the target has no slot for?"}
    B -->|"No"| Z0["cancel; nothing written"]
    B -->|"Yes, or none dropped"| C["backup path: deps.backup_path / steps.backup_dir_name"]
    C --> D["save_everything: compile_service.compile_all_scripts"]
    D -->|"CompileError"| X["error dialog, 'Save FAILED!', then 'Backup save failed'; stop"]
    D -->|"ok"| E["profile_store.write_profile_tree: profile_info.txt, user_header.txt, config.txt, keyN.txt, keyN.dsb"]
    E -->|"SaveError"| X
    E --> F["show_skipped_notice_once (B4)"]
    F --> G0{"_ready_target: connection_type"}
    G0 -->|"Pro over MSC (B175)"| G1["deps.msc_drive: the drive with the Pro's label; if none, reboot into MSC and wait"]
    G1 -->|"drive path"| I
    G1 -->|"None"| Z1["DRIVE_TIMEOUT_TEXT; 'Save cancelled'"]
    G0 -->|"local folder or HID mirror"| G{"root_path is a folder?"}
    G -->|"no"| Z2["TARGET_GONE_TEXT or MIRROR_GONE_TEXT; 'Save cancelled'"]
    G -->|"yes"| I["deps.plan_sync (file_sync.plan_sync) with the protected paths"]
    I --> J{"confirm_profile_deletes"}
    J -->|"No"| Z3["'Save cancelled'"]
    J -->|"Yes, or no deletes"| K["ask_stale_key_files (B4); if any are deleted: stale_key_files.release, plan again"]
    K --> L{"back_up_device (device_backup)"}
    L -->|"DeviceBackupError"| Z4["error dialog; 'Save cancelled'"]
    L -->|"ok"| M["deps.apply_sync: hidmsg -> hid_find.find_connected_path, then sync_exec.apply_ops_hid; otherwise sync_exec.apply_ops_msc"]
    M --> N["skipped_on_load.synced"]
    N --> O{"_reboot_device: connection_type"}
    O -->|"usbmsc"| P["'Ejecting...', hid_op.eject_drive, sw reset"]
    O -->|"hidmsg"| Q["sw reset, file_sync.refresh_hid_mirror (B4)"]
    O -->|"local_dir"| R["nothing"]
    P -->|"EjectTimeoutError"| Z6["'Saved, but not ejected'; warning 'Do not unplug yet'; no reset"]
    P --> S["'Done!'"]
    Q --> S
    R --> S
```

`save_click` wraps `_sync_to_target`: a `DeviceError` (B9), a `MirrorUpdateError` (B119) or a `SyncDeleteError` (B56) raised there sets "Save failed" and shows a "Save failed" dialog, with no reboot. An `EjectTimeoutError` sets "Saved, but not ejected" and shows a warning titled "Do not unplug yet", with no reboot: the files are copied, but the drive may still be writing. After its subclass `EjectUnconfirmedError` (Windows, B76) the model also counts as unsaved. Any other `DuckypadError` (a `HidRequestError` included, B74) or `OSError` is logged with `console.exception` and shown in an info dialog titled `save_click`. The dialog texts come from `save_errors.save_failed_text` (B152).

## 4. Global state

### 4.1 `tk_gui` module globals

`tk_gui` has no `global` statement. Its mutable state is the one `APP_STATE` object and the fill-once `WINDOW`.

| Global | Initial | Written by | Notes |
|---|---|---|---|
| `APP_STATE` (`app_state.AppState`) | built at import | never rebound, and neither is `APP_STATE.session` (`session.Session`); their fields are changed in place | One row per field below. |
| `APP_STATE.session.device` (`device_model.DuckyPadDevice`) | `device_type` and `connection_type` unknown (255) | `connect_flow._connect_and_load` (reset to unknown / `local_dir` before the scan, then the scanned values), `_load_pro`, `_load_dp20`, `_ask_target_model` (from `select_root_folder`); `connect_flow._restore_connection` puts the previous values back on any exit without a loaded tree (B6) | Decides the save layout (2020 or Pro, `key_layout.get_appropriate_key_index` through `SaveTarget.device_type`), the backup name (`save_flow.make_backup_dir_name`) and the sync method (`file_sync.apply_sync`). For a Pro, `connection_type` becomes `usbmsc` only after `select_root_folder` returns True (`connect_flow._load_pro`). |
| `APP_STATE.session.settings` (`duck_objs.dp_global_settings`) | empty lists | `startup_checks.load_stdlib` (the cached stdlib lines; later, on the Tk thread, the fetched ones); "Fetch Latest" (`startup_checks.fetch_latest_stdlib`); the header load in `connect_flow.select_root_folder` (from `LoadedTree.user_header`, always replaced, B16); the header editor (`HeaderEditor.check`, through `open_header_editor`'s `settings` argument, which the Edit Headers lambda binds to `APP_STATE.session.settings`) | Holds `user_header_line_list` and `stdlib_line_list`. Each instance has its own lists (B35). Nothing rebinds the object. |
| `APP_STATE.session.profiles` | `[]` | replaced by `connect_flow.select_root_folder`; changed by the profile-list edits (`profile_list_flow.add_profile` and `duplicate_selected` insert, `remove_selected` pops, `_move` swaps for Up and Down); `profile_store.validate_data_objs` (inside `write_profile_tree`) and `compile_service.compile_all_scripts` rewrite paths, indices and bytecode in place; `save_flow.import_profile` appends | The whole in-memory document. |
| `APP_STATE.session.root_path` | `''` | `connect_flow.select_root_folder`; `save_flow._ready_target` (the Pro drive's path that the lookup by label returns, B18, B175) | The device root: the Pro drive, `hid_dump`, or a local folder. For a local folder or the mirror, `save_flow._ready_target` tests `state.root_path and Path(state.root_path).is_dir()` (the first part is there because `Path('')` is `.`). |
| `APP_STATE.session.skipped_on_load` (`load_notice.SkippedOnLoad`) | empty | `connect_flow.select_root_folder` (`loaded(report)` after a tree loads, B4); `save_flow._sync_to_target` (`synced(backup, deleting)` after a finished sync); `save_flow.ask_stale_key_files` (`keep(paths)` when the user keeps old key files) | Its `report.protected_paths` go to every sync (`save_flow.save_click`); `save_flow.show_skipped_notice_once` takes the notice on the first Save after a load that skipped anything. |
| `APP_STATE.session.saved` (`session.SavedModel`: a `model_snapshot.ModelSnapshot`, `TargetUnknown` or None) | None | `Session.mark_sync_started` before `apply_sync` (B144); `Session.mark_saved`: `connect_flow.select_root_folder` after a load, `save_flow` when a Save ended (also after an eject timeout, not after an `EjectUnconfirmedError`, B76); `connect_flow._restore_model` puts the old one back | The close guard (B40) and Connect (B142) ask when the model differs from it. |
| `APP_STATE.selected_key` | None | `key_grid_flow.reset_ui`, `refresh_profile` and `click_key` (GUI wrappers `ui_reset`, `update_profile_display`, `key_button_click`) | Slot index 0..67 (`dp_constants.MAX_KEY_COUNT` = 68). `key_grid_flow.rotate` clicks the selected slot again by index; `key_config_flow` reaches the key again through the ports' `reselect_key`, the GUI's `click_selected_key`, which gets the widget from `selected_key_button()`; that raises `TypeError` when none is selected. `script_editor_flow._selected_key` does the same for the tab handlers (B67). |
| `APP_STATE.last_rgb` | `app_state.INITIAL_LAST_RGB` `(238, 130, 238)` | the colour pickers (`profile_list_flow.pick_bg_color`, `key_config_flow.pick_key_color`), key selection (`key_grid_flow.click_key`) | Seeds new colours: read by `profile_list_flow.set_kd_color_enabled` and `key_config_flow.set_custom_color` (a hidden coupling, kept). |
| `APP_STATE.drag` (frozen `DragState`) | `DragState()` (both None) | `key_grid_flow.start_drag` and `release_drag` (GUI wrapper `button_drag_start`; `release_drag` through `run_flow`) | Replaced, never changed in place. |
| `APP_STATE.editor` (frozen `EditorState`) | `EditorState()` (0.0, `()`) | `script_editor_flow.store_edit` (`last_edit`, from `ports.clock`, which is `time.time`), `script_editor_flow.check_syntax` (`last_listing`, a tuple compared with `tuple(listing)`), `startup_checks.load_stdlib` (clears `last_listing` when the fetch brought other lines) | The debounce of `repeat_func` and the check's memo. |
| `APP_STATE.expansion_page` | 0 | `key_grid_flow.next_page`, `previous_page` and `select_profile` | 0..3 |
| `APP_STATE.notices` (frozen `Notices`) | `Notices()` (both False) | first use (`profile_list_flow.set_halfstep`, `script_editor_flow.show_release_script`) | One-shot warnings. |
| `APP_STATE.keys_landscape` | None | `key_grid_flow._place_keys` | The layout the onboard slots were last placed in; read by `key_grid_flow.show_model` (B13). |
| `APP_STATE.jobs` | `JobRunner()` | never rebound; `JobRunner.run` sets its running flag | Runs Connect's and Save's blocking calls, one at a time, and the wait of Save and Export for the startup fetch. The close guard reads `is_running`. |
| `APP_STATE.background` | `BackgroundCalls()` | never rebound; `start` adds a call, `apply_finished` and `finish` remove it | The startup stdlib fetch and app update check whose results are not applied yet. |
| `APP_STATE.operation` | None | `operation.run_exclusive` only (set before the input lock is taken, cleared in `finally` after it is released) | The name of the running Connect, Save, Import or Export. `operation.is_busy` reads it for the guarded callbacks and the close guard. |
| `APP_CONFIG`, `UI_SCALE` | at import, from the environment | read-only | The theme is detected in `start_gui` and read as `WINDOW.app.theme`. |
| `WINDOW` (`ui_app.AppSlot`) | empty at import | `start_gui` (`fill`, once) | The built `ui_app.App` (root, theme, every frame's record) that the wrappers read the widgets from. A read before `fill`, or a second `fill`, raises `ui_app.AppSlotError`. |

The selected **profile** is not stored anywhere; every handler reads the list box's `curselection()[0]` (the profile-list edits through `ui_profiles.TkProfileListView.selection`, the script editor through the same view, the key grid through `ui_key_grid.TkProfilePanel.selection`).

### 4.2 Compiler state (per compile since step 3)

The compiler keeps no module-global state; each compile keeps its state in its own objects:

- Context: the compile's `rdict`, handed to `make_dsb_no_exception` through a per-call holder (`_make_dsb`). The error line of an exception comes from this compile; before preprocessing finished it is 0.
- Debug listings: `rdict['print_asm']` (from `should_print`); they print only when asked, and other diagnostics go to `logging`.
- Header imports: a local set in `dsvm_preprocessor.run_all`, passed to `get_import_lineobjs`; each `USE_*` import is spliced once per compile.
- Labels are numbered per compile (`ctx_dict['label_count']`).
- `make_dsb_with_exception` deep-copies the import dict it is given, so callers may pass the same dict to several compiles (B2 holds inside the compiler too).

History moved to [archive](archive/architecture-history.md#42-compiler-state-per-compile-since-step-3).

### 4.3 App-data directory

`shared.app_save_path` is `user_data_dir('duckypad_config', 'dekuNukem', roaming=True)`, that is `%APPDATA%\dekuNukem\duckypad_config\` on Windows:

| Subfolder | Path name in `shared` | Created | Use |
|---|---|---|---|
| `profile_backups/` | `backup_path` | at startup (`tk_gui.prepare_app_data`; the core: `core_process.operations.prepare_app_data`) | One full tree per Save, named `duckyPad_backup_<ts>` / `duckyPad_Pro_backup_<ts>` (`profile_store.make_backup_dir_name`, called from `save_flow.make_backup_dir_name`); also, before each sync, a `<name>_device_before_save` copy of the device's tree (`device_backup`, called from `save_flow.back_up_device`). Old ones are deleted after each finished Save (`backup_retention`, F10; [user-flows.md §7](user-flows.md)). |
| `hid_dump/` | `hid_dump_path` | at startup (both `prepare_app_data`) | The local mirror of a 2020's SD card; rebuilt after a HID save from the backup plus the protected paths the card kept (`file_sync.refresh_hid_mirror`, through `ports.deps` from `save_flow._reboot_device`, B4). |
| `temp_dir/` | `temp_dir_path` | lazily (`shared.reset_directory`, `profile_store.write_profile_tree`) | Import and export staging. |
| `dpds_libs/` | `ext_lib_path` | `ds_stdlib.ensure_dpds_stdlib` | The cached stdlib, `dpds_stdlib_<unixtime>.txt` (`dpds_stdlib_0.txt` is the built-in copy, B111). |
| `logs/` | none (`log_setup.LOG_DIR`) | when the core, `push` or the MCP server starts (`log_setup.configure`) | F16: `core_process.log`, `cli.log`, `mcp_server.log`, each rotated at 1 MB with 3 old files ([logging.md](logging.md)). The Tk app writes none. |
| `core.lock` (a file) | `core_process.operations.CORE_LOCK_PATH` | when the core process starts (`core.serve_stdio`) | The one-core lock (`session_lock`, F2 phase 6.1): each core holds it until it ends; a second core waits behind the `other_session` gate. Empty; never deleted. The Tk app does not use it. |

## 5. Environment variables

The first four are read once, at import of `tk_gui`, by `app_config.AppConfig.from_env`; `DUCKYPAD_LOG_LEVEL` only by `log_setup` ([logging.md](logging.md)). The MCP server (F4) reads `DUCKYPAD_MS_MOUNTPOINT` at each write and refuses a path that contains it (`paths.device_drive_name`, [mcp-server.md §4](mcp-server.md)).

| Variable | Default | Effect |
|---|---|---|
| `DUCKYPAD_UI_SCALE` | `1` | A float multiplier, applied through `app_config.scale_px`. Fonts follow through `app_config.scale_font_size` (B52): the key slots (`ui_key_grid.key_slot_font`, 13), both script editors (`ui_theme.Theme.monospace_font`, 10) and Tk's own named fonts (`ui_widgets.scale_tk_fonts`), which every other widget uses. A drag's border stays 7. |
| `DUCKYPAD_MS_MOUNTPOINT` | None | Replaces the computed label `DP{model}_{hid_msg[9]:02X}{hid_msg[10]:02X}` (for example `DP24_XXYY`; `drive_wait.msc_disk_label`). Matched case-insensitively as a substring of the volume label on Windows (`hid_op.get_duckypad_drive_windows`) and of the mount-point path on macOS and Linux (`hid_op.get_duckypad_drive_mac`, `get_duckypad_drive_linux`). |
| `DUCKYPAD_MS_TIMEOUT` | `20` | Seconds to wait for the Pro's drive to appear (`drive_wait._wait_for_drive`, through `MscWait.timeout_s`). |
| `DUCKYPAD_BACKUP_KEEP` | `20` | How many model backups Save keeps in `profile_backups/` (F10, `backup_retention`; the newest 5 of each pad type are kept anyway). |
| `DUCKYPAD_LOG_LEVEL` | INFO | The level of the app's loggers (`dpconfig.*`, `duckypad.*`) in the core, `push` and the MCP server (F16, `log_setup.log_level`; any level name, any case; an unknown name gives INFO). Library loggers stay at INFO or above. Read by `log_setup.configure` at start, not by `AppConfig`; the Tk app ignores it. |

A malformed value raises `ValueError` at startup (plain `float()` / `int()`, so `DUCKYPAD_MS_TIMEOUT=20.5` also fails), except `DUCKYPAD_BACKUP_KEEP`: a value that is not a whole number of at least 1 is logged and the default is used.
