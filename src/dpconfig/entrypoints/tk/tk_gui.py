"""The GUI's handlers, port builders and startup: what the entry script ``duckypad_config`` runs.

Step L5b moved them out of ``duckypad_config.py``, which keeps the changelog,
``THIS_VERSION_NUMBER`` and the call of ``main``; the version is passed in, so
this module never imports the entry script. The behaviour lives in the flow
modules; each handler here passes ``APP_STATE`` and the ports it builds on every
call from this module's current globals.

Importing it builds nothing: no window, no network call, no app-data write. Only
``app_bootstrap.configure_process()`` runs at import, before the environment is
read. ``main`` builds the window with ``start_gui``, arms the 500 ms timer and
runs Tk.
"""

import os
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from functools import partial
from tkinter import Button, Label, TclError, Tk, filedialog, messagebox, simpledialog
from tkinter.colorchooser import askcolor
from typing import Any, cast

import darkdetect

from dpconfig.adapters import (
    check_update,
    device_backup,
    dp20_dumpsd,
    hid_find,
    hid_op,
    link_check,
    profile_store,
    profile_transfer,
)
from dpconfig.adapters.console_log import console
from dpconfig.adapters.hid_common import duckypad_sync_rtc
from dpconfig.adapters.shared import (
    app_save_path,
    backup_path,
    delete_path,
    ensure_dir,
    ext_lib_path,
    hid_dump_path,
    open_directory_in_file_browser,
    temp_dir_path,
    zip_directory,
)
from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.entrypoints.common import app_bootstrap, backup_folder, web_links
from dpconfig.entrypoints.tk import (
    ui_app,
    ui_dashboard,
    ui_dialogs,
    ui_header_editor,
    ui_input_lock,
    ui_key_config,
    ui_key_grid,
    ui_pending_edits,
    ui_profiles,
    ui_script_editor,
)
from dpconfig.entrypoints.tk.status_print import ui_print
from dpconfig.entrypoints.tk.ui_dashboard import TkStatusLine, TkUpdateLabel
from dpconfig.entrypoints.tk.ui_key_grid import TkGridView
from dpconfig.entrypoints.tk.ui_theme import Theme, is_dark_color
from dpconfig.service_layer import (
    connect_flow,
    drive_wait,
    file_sync,
    fw_gate,
    key_config_flow,
    key_grid_flow,
    load_notice,
    offload,
    operation,
    profile_list_flow,
    save_flow,
    script_editor_flow,
    startup_checks,
    ui_text,
    update_label,
)
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import (
    GRID_ERRORS,
    ConnectDeps,
    ConnectPorts,
    DeviceInfo,
    FwGatePorts,
    KeyConfigPorts,
    KeyGridPorts,
    ProfileListPorts,
    SaveDeps,
    SavePorts,
    ScriptEditorPorts,
)
from dpconfig.service_layer.worker import run_here


__all__ = ['main', 'start_gui']

app_bootstrap.configure_process()

APP_CONFIG = AppConfig.from_env(os.environ)
UI_SCALE = APP_CONFIG.ui_scale
USB_MSC_MOUNTPOINT = APP_CONFIG.msc_mountpoint
USB_MSC_SECONDS_TO_WAIT = APP_CONFIG.msc_timeout_s

APP_STATE = AppState(
    session=Session(
        device=DuckyPadDevice(),
        settings=duck_objs.dp_global_settings(),
        profiles=[],
        root_path='',
        skipped_on_load=load_notice.SkippedOnLoad(),
    )
)

WINDOW = ui_app.AppSlot()

open_url_safe = partial(web_links.open_url_safe, show_root_notice=ui_dialogs.show_root_notice)
open_mac_linux_instruction = partial(web_links.open_mac_linux_instruction, open_url_safe)

WELCOME_LINES = (
    '\n\n--------------------------',
    '\n\nWelcome to duckyPad Configurator!\n',
    'This window prints debug information.',
)


def prepare_app_data() -> None:
    """The app-data folders, then the console's welcome lines (step 7.10: was import time, same order)."""
    ensure_dir(app_save_path)
    ensure_dir(backup_path)
    ensure_dir(hid_dump_path)
    for line in WELCOME_LINES:
        console.info('%s', line)


def ui_reset() -> None:
    """Before a load (Connect's ``ui_reset``): ``key_grid_flow.reset_ui``."""
    key_grid_flow.reset_ui(APP_STATE, key_grid_ports())


def app_update_click(event: object) -> None:
    """The update label's ``<Button-1>``: the latest Configurator release."""
    del event
    web_links.app_update_click(open_url_safe)


def script_instruction_click(event: object) -> None:
    """The script instruction label's ``<Button-1>``: the duckyScript documentation."""
    del event
    web_links.script_instruction_click(open_url_safe)


def open_dpp_page(event: object) -> None:
    """The key grid's duckyPad Pro label: the Pro's README."""
    del event
    web_links.open_dpp_page(open_url_safe)


def msc_wait() -> drive_wait.MscWait:
    """What the MSC wait calls, built on every call from this module's current globals (like ``connect_ports``)."""
    app = WINDOW.app
    return drive_wait.MscWait(
        mountpoint=USB_MSC_MOUNTPOINT,
        timeout_s=USB_MSC_SECONDS_TO_WAIT,
        get_drive=hid_op.get_duckypad_drive,
        sw_reset=hid_op.duckypad_hid_sw_reset,
        status=app.dashboard.status.set,
        pump=app.root.update,
        sleep=time.sleep,
        clock=time.time,
    )


def put_duckypad_in_msc_mode_and_get_drive_path(dp_info_dict: DeviceInfo) -> str | None:
    """Connect's and Save's ``msc_drive``: ``drive_wait.msc_drive_path``, its blocking calls on the worker."""
    return drive_wait.msc_drive_path(dp_info_dict, offload.offload_drive_wait(msc_wait(), APP_STATE.jobs))


make_dp_info_str = ui_text.dp_info_str


def ask_user_to_select_a_duckypad(dp_info_list: Sequence[DeviceInfo]) -> int:
    """Connect's ``pick``: the device picker (``ui_dialogs.pick_duckypad``) over the main window."""
    root = WINDOW.app.root
    picked = ui_dialogs.pick_duckypad(root, [make_dp_info_str(x) for x in dp_info_list], UI_SCALE)
    ui_input_lock.hold(root)  # the picker took the grab
    return picked


def show_device_progress(text: str) -> None:
    """Progress callback for dump_sd and file sync: show text in the status line, then root.update()."""
    app = WINDOW.app
    ui_print(text, app.root, app.dashboard.status)


CONNECT_GRID_ERRORS = (TclError, *GRID_ERRORS)


class TkDialogs:
    """``ui_ports.Dialogs`` over ``messagebox`` and ``filedialog``, looked up on every call."""

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        return messagebox.askyesno(title=title, message=message)

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        return messagebox.askokcancel(title=title, message=message)

    def showinfo(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showinfo(title=title, message=message)

    def showerror(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showerror(title=title, message=message)

    def askdirectory(self) -> str:
        return filedialog.askdirectory()

    def showwarning(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showwarning(title=title, message=message)

    def askopenfilename(self, title: str) -> str:
        return filedialog.askopenfilename(title=title)

    def askyesno_warning(self, title: str, message: str) -> bool:
        return messagebox.askyesno(title=title, message=message, icon=messagebox.WARNING, default=messagebox.NO)


def status_line() -> TkStatusLine:
    """The Dashboard's status line as a ``ui_ports.StatusLine``, built per call (``root.update`` looked up then)."""
    app = WINDOW.app
    return TkStatusLine(app.dashboard.status, app.root.update)


def grid_view() -> TkGridView:
    """Connect's and Save's ``ui_ports.GridView`` over this module's functions, built per call (like ``connect_ports``)."""
    return TkGridView(
        reset=ui_reset,
        refresh=update_profile_display,
        enable=enable_buttons,
        show_encoders=show_relf,
        hide_encoders=hide_relf,
        listbox=WINDOW.app.profiles.listbox,
    )


def connect_ports() -> ConnectPorts:
    """Connect's ports, built on every call from this module's current globals.

    Not at import: the status line and widgets exist only once ``start_gui`` has
    built the window, and the dialog and device names can be replaced after import.
    """
    return ConnectPorts(
        dialogs=TkDialogs(),
        status=status_line(),
        grid=grid_view(),
        deps=ConnectDeps(
            platform=sys.platform,
            scan=hid_op.scan_duckypads,
            pick=ask_user_to_select_a_duckypad,
            fw_compatible=dpp_is_fw_compatible,
            wait_for_start=hid_find.wait_for_start,
            sync_rtc=duckypad_sync_rtc,
            sleep=time.sleep,
            msc_drive=put_duckypad_in_msc_mode_and_get_drive_path,
            dump_sd=dp20_dumpsd.dump_sd,
            progress=show_device_progress,
            hid_dump_path=hid_dump_path,
            backup_path=backup_path,
            open_mac_linux_instruction=open_mac_linux_instruction,
            load_tree=profile_store.load_tree,
            has_unsaved_changes=has_unsaved_changes,
        ),
        grid_errors=CONNECT_GRID_ERRORS,
    )


def run_exclusive(name: str, action: Callable[[], object]) -> None:
    """Run Connect, Save, Import or Export with the input locked; ignored while another one runs (B11)."""
    operation.run_exclusive(APP_STATE, name, action, partial(ui_input_lock.input_locked, WINDOW.app.root))


def connect_button_click() -> None:
    """The Connect button: ``connect_flow.connect_button_click`` over ``APP_STATE`` and this GUI's ports."""
    ports = offload.offload_connect(connect_ports(), APP_STATE.jobs)
    run_exclusive('Connect', lambda: connect_flow.connect_button_click(APP_STATE.session, ports))


def save_ports() -> SavePorts:
    """Save's, import's and export's ports, built on every call like ``connect_ports``."""
    return SavePorts(
        dialogs=TkDialogs(),
        status=status_line(),
        grid=grid_view(),
        deps=SaveDeps(
            backup_path=backup_path,
            hid_dump_path=hid_dump_path,
            temp_dir_path=temp_dir_path,
            msc_drive=put_duckypad_in_msc_mode_and_get_drive_path,
            eject=hid_op.eject_drive,
            sw_reset=hid_op.duckypad_hid_sw_reset,
            linked_profiles=link_check.linked_profile_dirs,
            linked_files=link_check.linked_files,
            plan_sync=file_sync.plan_sync,
            apply_sync=file_sync.apply_sync,
            refresh_hid_mirror=partial(file_sync.refresh_hid_mirror, delete_path=delete_path),
            progress=show_device_progress,
            pump=WINDOW.app.root.update,
            now=datetime.now,
            write_tree=profile_store.write_profile_tree,
            backup_dir_name=profile_store.make_backup_dir_name,
            free_backup_path=device_backup.free_device_backup_path,
            back_up_tree=device_backup.back_up_device_tree,
            import_zip=profile_transfer.import_profile_zip,
            file_job=run_here,
        ),
    )


def fw_gate_ports() -> FwGatePorts:
    """The firmware gate's ports, built on every call (the firmware label exists once the window is built)."""
    app = WINDOW.app
    return FwGatePorts(
        dialogs=TkDialogs(),
        label=TkUpdateLabel(app.footer.fw_update_label),
        open_url=open_url_safe,
        app_update_click=app_update_click,
        fw_status=check_update.get_firmware_update_status,
        label_colors=app.theme.label_colors,
    )


def dpp_is_fw_compatible(dp_info_dict: DeviceInfo) -> bool:
    """Connect's ``fw_compatible``: the firmware gate (``fw_gate``), its update check on the worker."""
    ports = offload.offload_fw_gate(fw_gate_ports(), APP_STATE.jobs, WINDOW.app.root.update)
    return fw_gate.dpp_is_fw_compatible(ports, dp_info_dict)


def clear_key_grid() -> None:
    """Remove's ``clear_keys``: ``key_grid_flow.clear_keys`` (blank key grid, plain relief)."""
    key_grid_flow.clear_keys(APP_STATE, key_grid_ports())


def profile_list_ports() -> ProfileListPorts:
    """The profile-list ports, built on every click like ``connect_ports`` (dialogs looked up now)."""
    profiles = WINDOW.app.profiles
    return ProfileListPorts(
        view=ui_profiles.TkProfileListView(profiles),
        dialogs=ui_profiles.TkProfileDialogs(
            profiles.frame, simpledialog.askstring, askcolor, messagebox.showinfo, TkDialogs().askyesno_warning
        ),
        refresh=update_profile_display,
        clear_keys=clear_key_grid,
    )


def script_editor_ports() -> ScriptEditorPorts:
    """The script editor's ports, built on every call like ``connect_ports`` (``messagebox`` looked up now)."""
    app = WINDOW.app
    return ScriptEditorPorts(
        view=ui_script_editor.TkScriptEditorView(app.script_editor, app.theme),
        profiles=ui_profiles.TkProfileListView(app.profiles),
        show_info=messagebox.showinfo,
        clock=time.time,
    )


def session_view() -> ui_key_grid.TkSession:
    """The edit controls a reset disables and a load enables, built per call over the built window."""
    app = WINDOW.app
    return ui_key_grid.TkSession(app.dashboard, app.profiles, app.transfer, app.key_config, app.key_grid.onboard.rotate)


def key_grid_ports() -> KeyGridPorts:
    """The key grid's ports, built on every call like ``connect_ports`` (``check_syntax`` looked up now)."""
    app = WINDOW.app
    return KeyGridPorts(
        grid=ui_key_grid.TkKeyGridView(app.key_grid),
        profiles=ui_key_grid.TkProfilePanel(app.profiles),
        keys=ui_key_grid.TkKeyPanel(app.key_config),
        scripts=ui_key_grid.TkScriptPanel(
            ui_script_editor.TkScriptEditorView(app.script_editor, app.theme), app.key_grid.hint, UI_SCALE
        ),
        session=session_view(),
        check_syntax=check_syntax,
        pump=app.root.update,
        scale=UI_SCALE,
        default_color=app.theme.default_button_color,
    )


def enable_buttons() -> None:
    """After a load (Connect's ``enable_buttons``): enable the edit controls (``ui_key_grid.TkSession``)."""
    session_view().enable_controls()


def update_profile_display() -> None:
    """Show the profile names and the selected profile: ``key_grid_flow.refresh_profile``."""
    key_grid_flow.refresh_profile(APP_STATE, key_grid_ports())


def update_key_button_appearances(profile_index: int | None) -> None:
    """Draw the key slots of a profile, or blank them for None: ``key_grid_flow.redraw_keys``."""
    key_grid_flow.redraw_keys(APP_STATE, key_grid_ports(), profile_index)


def save_click() -> None:
    """The Save button: ``save_flow.save_click`` over ``APP_STATE`` and this GUI's ports."""
    ports = offload.offload_save(save_ports(), APP_STATE.jobs)

    def save() -> None:
        startup_checks.finish_stdlib_fetch(APP_STATE, ports.status)
        save_flow.save_click(APP_STATE.session, ports)

    run_exclusive('Save', save)


def backup_button_click() -> None:
    """The Backups button: an info box, then the backup folder in the file browser."""
    messagebox.showinfo('Backups', 'All your backups are here!\n\nCopy back to SD card to restore')
    backup_folder.open_backup_folder(backup_path, sys.platform, open_url_safe)


def key_button_click_event(event: Any) -> None:
    """A slot's ``<Button-1>``: ``key_button_click`` for that slot."""
    key_button_click(event.widget)


def key_button_click(button_widget: Label) -> None:
    """A click on a key slot: ``key_grid_flow.click_key`` for its index in the grid's slots."""
    key_grid_flow.click_key(APP_STATE, key_grid_ports(), WINDOW.app.key_grid.slots.index(button_widget))


def update_header_button_color(btn_widget: Button, setting_obj: duck_objs.dp_global_settings) -> None:
    """Mark the "Edit Headers" button when the user header has content (``repeat_func`` and the editor's close)."""
    ui_header_editor.color_header_button(btn_widget, setting_obj.user_header_line_list, WINDOW.app.theme, sys.platform)


def header_editor_deps() -> ui_header_editor.HeaderEditorDeps:
    """The header window's deps, built on every click like ``connect_ports`` (``check_syntax`` looked up now)."""
    return ui_header_editor.HeaderEditorDeps(
        dialogs=TkDialogs(),
        stdlib_path=ext_lib_path,
        open_folder=open_directory_in_file_browser,
        fetch_stdlib=partial(startup_checks.fetch_latest_stdlib, APP_STATE, ext_lib_path),
        recheck_script=partial(check_syntax, force=True),
        open_stdlib_docs=partial(web_links.open_stdlib_doc_url, open_url_safe),
        theme=WINDOW.app.theme,
        scale=UI_SCALE,
    )


def edit_header_button_click() -> None:
    """The "Edit Headers" button: the modal header window, then the button's colour unless the app was closed (B143)."""
    app, settings = WINDOW.app, APP_STATE.session.settings
    ui_header_editor.open_header_editor(app.root, settings, header_editor_deps())
    if app.root.tk.call('info', 'commands', '.'):  # empty once the root is destroyed; ``winfo`` would raise then
        update_header_button_color(app.dashboard.edit_header_button, settings)


def hide_relf() -> None:
    """A 2020: the "None on this duckyPad" frames instead of the encoder and expansion ones, its 15 slots (B13)."""
    key_grid = WINDOW.app.key_grid
    ui_key_grid.hide_encoders(key_grid.onboard)
    ui_key_grid.hide_expansion(key_grid.expansion)
    key_grid_flow.show_model(APP_STATE, key_grid_ports())


def show_relf() -> None:
    """A Pro or an unknown model: the encoder and expansion frames and every onboard slot (B13)."""
    key_grid = WINDOW.app.key_grid
    ui_key_grid.show_encoders(key_grid.onboard)
    ui_key_grid.show_expansion(key_grid.expansion)
    key_grid_flow.show_model(APP_STATE, key_grid_ports())


def button_drag_start(event: Any) -> None:
    """A slot's ``<B1-Motion>``: ``key_grid_flow.start_drag`` from that slot, to the pointer."""
    slot = WINDOW.app.key_grid.slots.index(event.widget)
    key_grid_flow.start_drag(APP_STATE, key_grid_ports(), slot, event.x_root, event.y_root)


def update_keylist_index() -> None:
    """Number the selected profile's keys by slot: ``key_grid_flow.renumber_keys``."""
    key_grid_flow.renumber_keys(APP_STATE, key_grid_ports())


def click_selected_key() -> None:
    """Click the selected key again (``key_config_flow``'s ``reselect_key``): redraws Key Config and Scripts."""
    key_button_click(selected_key_button())


def key_config_ports() -> KeyConfigPorts:
    """The key config's ports, built on every call like ``connect_ports`` (``askcolor`` looked up now)."""
    app = WINDOW.app
    return KeyConfigPorts(
        view=ui_key_config.TkKeyConfigView(app.key_config),
        profiles=ui_profiles.TkProfileListView(app.profiles),
        dialogs=ui_key_config.TkColorPicker(askcolor),
        redraw_keys=update_key_button_appearances,
        renumber_keys=update_keylist_index,
        reselect_key=click_selected_key,
    )


def keyname_textbox_modified_event(event: object) -> None:
    """The name box's ``<<Modified>>``: rename the key, then clear Tk's modified flag so the next edit fires again."""
    del event
    key_rename_click()
    WINDOW.app.key_config.name_box.edit_modified(False)


def key_rename_click() -> None:
    """The name box changed: ``key_config_flow.rename_key``."""
    key_config_flow.rename_key(APP_STATE, key_config_ports())


def selected_key_button() -> Label:
    """The slot widget of the selected key; callers check ``app_state.has_selected_key`` first (key_config_flow's guard)."""
    key = APP_STATE.selected_key
    if key is None:
        raise TypeError('no key is selected')
    return WINDOW.app.key_grid.slots[key]


def script_textbox_modified() -> None:
    """The script box changed: ``script_editor_flow.store_edit``."""
    script_editor_flow.store_edit(APP_STATE, script_editor_ports())


def script_textbox_event(event: object) -> None:
    """The box's ``<<Modified>>``: store the edit, then clear Tk's modified flag so the next edit fires again."""
    del event
    script_textbox_modified()
    WINDOW.app.script_editor.textbox.edit_modified(False)


def check_syntax(*, force: bool = False) -> None:
    """The live syntax check (``repeat_func``, a key click, the header window): ``script_editor_flow.check_syntax``."""
    script_editor_flow.check_syntax(APP_STATE, script_editor_ports(), force=force)


def show_app_update(label: Label, colors: update_label.LabelColors, version: str) -> None:
    """Show "Checking..." and start the app-update check (B20); ``build_footer`` calls it once, mid-build."""

    def show(style: update_label.UpdateLabel) -> None:
        fw_gate.show_update_label(TkUpdateLabel(label), style, app_update_click)

    show(update_label.app_checking_label(version, colors))
    startup_checks.start_app_update_check(
        APP_STATE, version, lambda status: show(update_label.app_update_label(status, version, colors))
    )


def import_profile_click() -> None:
    """The Import button: ``save_flow.import_profile`` over ``APP_STATE`` and this GUI's ports."""
    ports = offload.offload_save(save_ports(), APP_STATE.jobs)
    run_exclusive('Import', lambda: save_flow.import_profile(APP_STATE.session, ports))


def ask_export_dir() -> str:
    """The export's folder dialog; '' when cancelled."""
    return filedialog.askdirectory(title='Export Location')


def export_profiles(selected_profiles: Sequence[int], zip_output_dir: str) -> None:
    """The export window's ``export``, once that window (and its grab) is gone: ``save_and_zip``, exclusively."""
    run_exclusive('Export', partial(save_and_zip, selected_profiles, zip_output_dir))


def save_and_zip(selected_profiles: Sequence[int], zip_output_dir: str) -> None:
    """Save every profile to the temp folder, zip the selected ones into ``zip_output_dir``, offer to show them."""
    ports = offload.offload_save(save_ports(), APP_STATE.jobs)

    def zip_folder(source: str, zip_path: str) -> None:
        ports.deps.file_job(partial(zip_directory, source, zip_path))

    startup_checks.finish_stdlib_fetch(APP_STATE, ports.status)
    temp_dp = DuckyPadDevice()
    temp_dp.device_type = temp_dp.dp24
    if save_flow.save_profile_to_temp_dir(APP_STATE.session, ports, temp_dp):
        profile_transfer.zip_profiles(APP_STATE.session.profiles, selected_profiles, zip_output_dir, zip_folder)
        if messagebox.askyesno('Info', 'Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?'):
            open_directory_in_file_browser(zip_output_dir)


def export_profile_click() -> None:
    """The Export button: pick profiles and a folder (``ui_dialogs.pick_profiles_to_export``), then ``export_profiles``."""
    names = [cast('str', x.name) for x in APP_STATE.session.profiles]
    ui_dialogs.pick_profiles_to_export(WINDOW.app.root, names, UI_SCALE, ask_export_dir, export_profiles)


def run_flow[Ports](flow: Callable[[AppState, Ports], object], ports: Callable[[], Ports], *event: object) -> None:
    """A widget callback, bound with ``partial``: ``flow`` over ``APP_STATE`` and ports built now; drops a Tk event."""
    del event
    flow(APP_STATE, ports())


DASHBOARD_CALLBACKS = ui_dashboard.DashboardCallbacks(
    connect=connect_button_click, save=save_click, backups=backup_button_click, edit_header=edit_header_button_click
)
PROFILES_CALLBACKS = ui_profiles.ProfilesCallbacks(
    select=partial(run_flow, key_grid_flow.select_profile, key_grid_ports),
    shift_up=partial(run_flow, profile_list_flow.shift_up, profile_list_ports),
    remove=partial(run_flow, profile_list_flow.remove_selected, profile_list_ports),
    shift_down=partial(run_flow, profile_list_flow.shift_down, profile_list_ports),
    add=partial(run_flow, profile_list_flow.add_profile, profile_list_ports),
    duplicate=partial(run_flow, profile_list_flow.duplicate_selected, profile_list_ports),
    rename=partial(run_flow, profile_list_flow.rename_selected, profile_list_ports),
    bg_color=partial(run_flow, profile_list_flow.pick_bg_color, profile_list_ports),
    kd_color=partial(run_flow, profile_list_flow.pick_kd_color, profile_list_ports),
    dim_unused=partial(run_flow, profile_list_flow.set_dim_unused, profile_list_ports),
    halfstep=partial(run_flow, profile_list_flow.set_halfstep, profile_list_ports),
    kd_checkbox=partial(run_flow, profile_list_flow.set_kd_color_enabled, profile_list_ports),
)
KEY_GRID_CALLBACKS = ui_key_grid.KeyGridCallbacks(
    rotate=partial(run_flow, key_grid_flow.rotate, key_grid_ports),
    click=key_button_click_event,
    drag_start=button_drag_start,
    drag_release=partial(run_flow, key_grid_flow.release_drag, key_grid_ports),
    page_minus=partial(run_flow, key_grid_flow.previous_page, key_grid_ports),
    page_plus=partial(run_flow, key_grid_flow.next_page, key_grid_ports),
    open_dpp=open_dpp_page,
)
KEY_CONFIG_CALLBACKS = ui_key_config.KeyConfigCallbacks(
    name_modified=keyname_textbox_modified_event,
    remove=partial(run_flow, key_config_flow.remove_key, key_config_ports),
    custom_color=partial(run_flow, key_config_flow.set_custom_color, key_config_ports),
    allow_abort=partial(run_flow, key_config_flow.set_allow_abort, key_config_ports),
    dont_repeat=partial(run_flow, key_config_flow.set_dont_repeat, key_config_ports),
    color=partial(run_flow, key_config_flow.pick_key_color, key_config_ports),
)
SCRIPT_EDITOR_CALLBACKS = ui_script_editor.ScriptEditorCallbacks(
    instructions=script_instruction_click,
    modified=script_textbox_event,
    press=partial(run_flow, script_editor_flow.show_press_script, script_editor_ports),
    release=partial(run_flow, script_editor_flow.show_release_script, script_editor_ports),
)
TRANSFER_CALLBACKS = ui_profiles.TransferCallbacks(
    import_profiles=import_profile_click, export_profiles=export_profile_click
)


def app_callbacks(theme: Theme, version: str) -> ui_app.AppCallbacks:
    """Every frame's callbacks; the update check compares ``version`` and uses ``theme``'s label colours."""
    callbacks = ui_app.AppCallbacks(
        dashboard=DASHBOARD_CALLBACKS,
        profiles=PROFILES_CALLBACKS,
        key_grid=KEY_GRID_CALLBACKS,
        key_config=KEY_CONFIG_CALLBACKS,
        script_editor=SCRIPT_EDITOR_CALLBACKS,
        show_app_update=partial(show_app_update, colors=theme.label_colors, version=version),
        resource_links={key: partial(link, open_url_safe) for key, link in web_links.RESOURCE_LINKS.items()},
        transfer=TRANSFER_CALLBACKS,
    )
    return ui_app.guard_callbacks(callbacks, partial(operation.is_busy, APP_STATE))


def has_unsaved_changes() -> bool:
    """The close's and Connect's check (B40, B142): store what the text boxes still hold, then ask the session."""
    app, session = WINDOW.app, APP_STATE.session
    ui_pending_edits.store_box_edit(app.key_config.name_box, keyname_textbox_modified_event)
    ui_pending_edits.store_box_edit(app.script_editor.textbox, script_textbox_event)
    ui_pending_edits.store_open_header(app.root, session.settings)
    return session.has_unsaved_changes()


def close_guard() -> ui_input_lock.CloseGuard:
    """What closing the window checks: an operation (step 8.1), its worker job (step 8.3), unsaved changes (B40)."""
    return ui_input_lock.CloseGuard(
        is_busy=partial(operation.is_busy, APP_STATE),
        is_job_running=lambda: APP_STATE.jobs.is_running,
        has_unsaved_changes=has_unsaved_changes,
        ask=lambda title, text: TkDialogs().askyesno_warning(title, text),
        end_process=app_bootstrap.end_process,
    )


def is_window_dark(root: Tk) -> bool:
    """Whether ``root`` is dark: macOS follows the system's dark mode, elsewhere only its background tells (B41)."""
    if sys.platform == 'darwin':
        return bool(darkdetect.isDark())  # None when the OS has no dark mode
    return is_dark_color(root.winfo_rgb(root.cget('background')))


def start_gui(version: str) -> ui_app.App:
    """Build the main window in the order import used to (step 7.10), hold it in ``WINDOW`` and return it.

    The app-data folders and welcome lines, the cached stdlib (its fetch starts on a
    background thread, B20), the root, the dark-window check, the window (``ui_app.build_app``;
    the app-update check starts inside it, between the two update labels), the
    close guard, then expansion module 1 and one ``root.update()``. ``main`` calls it, and so do the UI
    test runners.
    """
    prepare_app_data()
    startup_checks.load_stdlib(APP_STATE, ext_lib_path)
    root = Tk()
    theme = Theme.detect(is_dark=is_window_dark(root), platform=sys.platform, scale=UI_SCALE)
    spec = ui_app.WindowSpec(version=version, scale=UI_SCALE, theme=theme)
    app = ui_app.build_app(lambda: root, spec, app_callbacks(theme, version))
    WINDOW.fill(app)
    ui_input_lock.guard_close(app.root, close_guard())
    key_grid_flow.show_page(APP_STATE, key_grid_ports())
    app.root.update()
    return app


def repeat_func() -> None:
    """The 500 ms timer: startup results and live check (no operation running), the header button's colour, re-arm."""
    if not operation.is_busy(APP_STATE):
        APP_STATE.background.apply_finished()
        if time.time() - APP_STATE.editor.last_edit >= 0.75:
            check_syntax()
    app = WINDOW.app
    update_header_button_color(app.dashboard.edit_header_button, APP_STATE.session.settings)
    app.root.after(500, repeat_func)


def main(version: str) -> None:
    """Build the window for app ``version``, arm the timer, run Tk; ``duckypad_config.main`` calls it."""
    root = start_gui(version).root
    root.after(500, repeat_func)
    root.mainloop()
