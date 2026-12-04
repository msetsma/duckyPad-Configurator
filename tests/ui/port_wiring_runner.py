"""Build the real GUI and write, per port field, whether it carries the GUI's real callable or path.

Run as a script by ``test_port_wiring.py``, in one subprocess:

    python port_wiring_runner.py <output json>

``handler_runner.build_gui`` builds the GUI with the network and dark-mode
detection stubbed; nothing here replaces the device layer, so the ports read
the real ``hid_op``, ``file_sync``, ``dp20_dumpsd`` and ``check_update``. No
port is called: the runner only compares what ``connect_ports``,
``save_ports``, ``fw_gate_ports`` and (step 7.8)
``msc_wait`` and ``header_editor_deps`` (and, step 7.9a, ``DASHBOARD_CALLBACKS``;
step 7.9b, ``profile_list_ports``, ``PROFILES_CALLBACKS`` and ``TRANSFER_CALLBACKS``;
step 7.9c, ``script_editor_ports`` and ``SCRIPT_EDITOR_CALLBACKS``;
step 7.9d, ``key_config_ports`` and ``KEY_CONFIG_CALLBACKS``;
step 7.9e, ``key_grid_ports``, ``KEY_GRID_CALLBACKS`` and the ``TkGridView`` of Connect and Save)
put in each field, so no step can reach a device. Since step 7.7 these builders are the only place the real callables
are wired in (the flow tests use fakes), so a swapped or stubbed field fails
here.
"""

import json
import sys
import threading
import time
import tkinter.colorchooser
import tkinter.messagebox
import tkinter.simpledialog
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from handler_runner import build_gui
from handler_support import app_of


__all__ = ['main', 'wiring']

Checks = dict[str, bool]


def _carries(g: dict[str, Any], callback: Any, target: str) -> bool:
    """``callback`` is the GUI function ``target``, or runs the flow function ``target`` (``<flow>.<function>``, B75).

    A flow callback is ``partial(run_flow, <flow>.<function>, <that flow's port builder>)``.
    """
    flow, _, function = target.rpartition('.')
    if not flow:
        return callback is g[target]
    ports = g[flow.removesuffix('_flow') + '_ports']
    return (
        isinstance(callback, partial)
        and callback.func is g['run_flow']
        and callback.args == (getattr(g[flow], function), ports)
        and not callback.keywords
    )


def _is_status_line(g: dict[str, Any], status: Any) -> bool:
    """Step 7.9a: the Dashboard's ``TkStatusLine`` over its status ``StringVar`` and ``root.update``."""
    return (
        type(status) is g['TkStatusLine']
        and status.var is app_of(g).dashboard.status
        and status.pump == app_of(g).root.update
    )


def _grid_view(g: dict[str, Any], grid: Any) -> Checks:
    """Step 7.9e: Connect's and Save's ``ui_key_grid.TkGridView`` over the GUI's own functions and profile list."""
    return {
        'grid': type(grid) is g['TkGridView'],
        'reset': grid.reset is g['ui_reset'],
        'refresh': grid.refresh is g['update_profile_display'],
        'enable': grid.enable is g['enable_buttons'],
        'show_encoders': grid.show_encoders is g['show_relf'],
        'hide_encoders': grid.hide_encoders is g['hide_relf'],
        'listbox': grid.listbox is app_of(g).profiles.listbox,
    }


def _connect(g: dict[str, Any]) -> Checks:
    ports = g['connect_ports']()
    deps = ports.deps
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'status': _is_status_line(g, ports.status),
        **_grid_view(g, ports.grid),
        'platform': deps.platform == sys.platform,
        'scan': deps.scan is sys.modules['dpconfig.adapters.hid_op'].scan_duckypads,
        'pick': deps.pick is g['ask_user_to_select_a_duckypad'],
        'fw_compatible': deps.fw_compatible is g['dpp_is_fw_compatible'],
        'wait_for_start': deps.wait_for_start is sys.modules['dpconfig.adapters.hid_find'].wait_for_start,
        'sync_rtc': deps.sync_rtc is sys.modules['dpconfig.adapters.hid_common'].duckypad_sync_rtc,
        'sleep': deps.sleep is time.sleep,
        'msc_drive': deps.msc_drive is g['put_duckypad_in_msc_mode_and_get_drive_path'],
        'dump_sd': deps.dump_sd is sys.modules['dpconfig.adapters.dp20_dumpsd'].dump_sd,
        'progress': deps.progress is g['show_device_progress'],
        'hid_dump_path': deps.hid_dump_path == g['hid_dump_path'],
        'backup_path': deps.backup_path == g['backup_path'],
        'open_mac_linux_instruction': deps.open_mac_linux_instruction is g['open_mac_linux_instruction'],
        'load_tree': deps.load_tree is sys.modules['dpconfig.adapters.profile_store'].load_tree,
        'has_unsaved_changes': deps.has_unsaved_changes is g['has_unsaved_changes'],
        'grid_errors': ports.grid_errors == (tkinter.TclError, LookupError, TypeError, ValueError),
    }


def _save(g: dict[str, Any]) -> Checks:
    ports = g['save_ports']()
    deps = ports.deps
    file_sync = sys.modules['dpconfig.service_layer.file_sync']
    store = sys.modules['dpconfig.adapters.profile_store']
    backup = sys.modules['dpconfig.adapters.device_backup']
    hid_op = sys.modules['dpconfig.adapters.hid_op']
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'status': _is_status_line(g, ports.status),
        **_grid_view(g, ports.grid),
        'backup_path': deps.backup_path == g['backup_path'],
        'hid_dump_path': deps.hid_dump_path == g['hid_dump_path'],
        'temp_dir_path': deps.temp_dir_path == sys.modules['dpconfig.adapters.shared'].temp_dir_path,
        'paths_distinct': len({deps.backup_path, deps.hid_dump_path, deps.temp_dir_path}) == 3,
        'msc_drive': deps.msc_drive is g['put_duckypad_in_msc_mode_and_get_drive_path'],
        'eject': deps.eject is hid_op.eject_drive,
        'sw_reset': deps.sw_reset is hid_op.duckypad_hid_sw_reset,
        'linked_profiles': deps.linked_profiles is sys.modules['dpconfig.adapters.link_check'].linked_profile_dirs,
        'linked_files': deps.linked_files is sys.modules['dpconfig.adapters.link_check'].linked_files,
        'plan_sync': deps.plan_sync is file_sync.plan_sync,
        'apply_sync': deps.apply_sync is file_sync.apply_sync,
        'refresh_hid_mirror': deps.refresh_hid_mirror.func is file_sync.refresh_hid_mirror
        and not deps.refresh_hid_mirror.args
        and deps.refresh_hid_mirror.keywords == {'delete_path': sys.modules['dpconfig.adapters.shared'].delete_path},
        'progress': deps.progress is g['show_device_progress'],
        'pump': deps.pump == app_of(g).root.update,
        'now': deps.now == datetime.now,
        'write_tree': deps.write_tree is store.write_profile_tree,
        'backup_dir_name': deps.backup_dir_name is store.make_backup_dir_name,
        'free_backup_path': deps.free_backup_path is backup.free_device_backup_path,
        'back_up_tree': deps.back_up_tree is backup.back_up_device_tree,
        'import_zip': deps.import_zip is sys.modules['dpconfig.adapters.profile_transfer'].import_profile_zip,
        'prune_backups': deps.prune_backups.func is sys.modules['dpconfig.adapters.backup_retention'].prune_backups
        and not deps.prune_backups.args
        and deps.prune_backups.keywords == {'keep': g['APP_CONFIG'].backup_keep},
        'file_job': deps.file_job is sys.modules['dpconfig.service_layer.worker'].run_here,
    }


def _fw_status_runs_on_worker(g: dict[str, Any]) -> bool:
    """Step 8.4: Connect's ``fw_compatible`` runs the update check on the worker."""
    check_update = sys.modules['dpconfig.adapters.check_update']
    real = check_update.get_firmware_update_status
    on_worker: list[bool] = []

    def fw_status(info: object) -> int:
        del info
        on_worker.append(threading.current_thread() is not threading.main_thread())
        return 0

    vars(check_update)['get_firmware_update_status'] = fw_status
    try:
        is_compatible = g['dpp_is_fw_compatible'](
            {'dp_model': check_update.DP_MODEL_DUCKYPAD_PRO, 'fw_version': '3.0.0'}
        )
    finally:
        vars(check_update)['get_firmware_update_status'] = real
    return is_compatible and on_worker == [True]


def _fw_gate(g: dict[str, Any]) -> Checks:
    ports = g['fw_gate_ports']()
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'label': ports.label.widget is app_of(g).footer.fw_update_label,
        'open_url': ports.open_url is g['open_url_safe'],
        'app_update_click': ports.app_update_click is g['app_update_click'],
        'fw_status': ports.fw_status is sys.modules['dpconfig.adapters.check_update'].get_firmware_update_status,
        'fw_status_on_worker': _fw_status_runs_on_worker(g),
        'label_colors': ports.label_colors is app_of(g).theme.label_colors,
    }


def _msc_wait(g: dict[str, Any]) -> Checks:
    """Step 7.8: what ``put_duckypad_in_msc_mode_and_get_drive_path`` wraps for ``drive_wait.msc_drive_path``."""
    wait = g['msc_wait']()
    hid_op = sys.modules['dpconfig.adapters.hid_op']
    return {
        'mountpoint': wait.mountpoint == g['APP_CONFIG'].msc_mountpoint,
        'timeout_s': wait.timeout_s == g['APP_CONFIG'].msc_timeout_s,
        'get_drive': wait.get_drive is hid_op.get_duckypad_drive,
        'sw_reset': wait.sw_reset is hid_op.duckypad_hid_sw_reset,
        'status': wait.status == app_of(g).dashboard.status.set,
        'pump': wait.pump == app_of(g).root.update,
        'sleep': wait.sleep is time.sleep,
        'clock': wait.clock is time.time,
    }


def _header_editor(g: dict[str, Any]) -> Checks:
    """Step 7.8: the header window's deps."""
    deps = g['header_editor_deps']()
    recheck, fetch, docs = deps.recheck_script, deps.fetch_stdlib, deps.open_stdlib_docs
    return {
        'dialogs': type(deps.dialogs) is g['TkDialogs'],
        'stdlib_path': deps.stdlib_path == g['ext_lib_path'],
        'open_folder': deps.open_folder is g['open_directory_in_file_browser'],
        'fetch_stdlib': isinstance(fetch, partial)
        and fetch.func is g['startup_checks'].fetch_latest_stdlib
        and fetch.args == (g['APP_STATE'], g['ext_lib_path'])
        and not fetch.keywords,
        'recheck_script': isinstance(recheck, partial)
        and recheck.func is g['check_syntax']
        and recheck.args == ()
        and recheck.keywords == {'force': True},
        'open_stdlib_docs': isinstance(docs, partial)
        and docs.func is g['web_links'].open_stdlib_doc_url
        and docs.args == (g['open_url_safe'],)
        and not docs.keywords,
        'theme': deps.theme is app_of(g).theme,
        'scale': deps.scale == g['UI_SCALE'],
    }


def _dashboard(g: dict[str, Any]) -> Checks:
    """Step 7.9a: what the Dashboard buttons call (``DASHBOARD_CALLBACKS``), read without calling them."""
    callbacks = g['DASHBOARD_CALLBACKS']
    return {
        'connect': callbacks.connect is g['connect_button_click'],
        'save': callbacks.save is g['save_click'],
        'backups': callbacks.backups is g['backup_button_click'],
        'edit_header': callbacks.edit_header is g['edit_header_button_click'],
    }


def _profile_list_ports(g: dict[str, Any]) -> Checks:
    """Step 7.9b: the profile-list ports, with the real Tk dialogs looked up per click."""
    ports = g['profile_list_ports']()
    ui_profiles = g['ui_profiles']
    view = ports.view
    dialogs = ports.dialogs
    return {
        'view': type(view) is ui_profiles.TkProfileListView and view.profiles is app_of(g).profiles,
        'dialogs': type(dialogs) is ui_profiles.TkProfileDialogs,
        'parent': dialogs.parent is app_of(g).profiles.frame,
        'ask_string': dialogs.ask_string is tkinter.simpledialog.askstring,
        'ask_color': dialogs.ask_color is tkinter.colorchooser.askcolor,
        'show_info': dialogs.show_info is tkinter.messagebox.showinfo,
        'ask_yesno_warning': dialogs.ask_yesno_warning.__func__ is g['TkDialogs'].askyesno_warning,
        'refresh': ports.refresh is g['update_profile_display'],
        'clear_keys': ports.clear_keys is g['clear_key_grid'],
    }


_PROFILES_TARGETS = {
    'select': 'key_grid_flow.select_profile',
    'shift_up': 'profile_list_flow.shift_up',
    'remove': 'profile_list_flow.remove_selected',
    'shift_down': 'profile_list_flow.shift_down',
    'add': 'profile_list_flow.add_profile',
    'duplicate': 'profile_list_flow.duplicate_selected',
    'rename': 'profile_list_flow.rename_selected',
    'bg_color': 'profile_list_flow.pick_bg_color',
    'kd_color': 'profile_list_flow.pick_kd_color',
    'dim_unused': 'profile_list_flow.set_dim_unused',
    'halfstep': 'profile_list_flow.set_halfstep',
    'kd_checkbox': 'profile_list_flow.set_kd_color_enabled',
}


def _profiles_callbacks(g: dict[str, Any]) -> Checks:
    """Step 7.9b: what the Profiles frame calls (``PROFILES_CALLBACKS``), each a flow function (B75)."""
    callbacks = g['PROFILES_CALLBACKS']
    return {field: _carries(g, getattr(callbacks, field), target) for field, target in _PROFILES_TARGETS.items()}


def _transfer_callbacks(g: dict[str, Any]) -> Checks:
    """Step 7.9b: what Import and Export call (``TRANSFER_CALLBACKS``)."""
    callbacks = g['TRANSFER_CALLBACKS']
    return {
        'import_profiles': callbacks.import_profiles is g['import_profile_click'],
        'export_profiles': callbacks.export_profiles is g['export_profile_click'],
    }


def _script_editor_ports(g: dict[str, Any]) -> Checks:
    """Step 7.9c: the script editor's ports, with ``messagebox.showinfo`` looked up per call.

    ``tab`` checks that the variable the flow reads (through the view) is the one both tabs write
    (the key grid reaches the same editor through its ``TkScriptPanel``, checked in ``_key_grid_ports``).
    """
    ports = g['script_editor_ports']()
    view = ports.view
    profiles = ports.profiles
    return {
        'view': type(view) is g['ui_script_editor'].TkScriptEditorView,
        'editor': view.editor is app_of(g).script_editor,
        'theme': view.theme is app_of(g).theme,
        'tab': {str(tab.cget('variable')) for tab in (view.editor.press_tab, view.editor.release_tab)}
        == {str(view.editor.tab)},
        'profiles': type(profiles) is g['ui_profiles'].TkProfileListView and profiles.profiles is app_of(g).profiles,
        'show_info': ports.show_info is tkinter.messagebox.showinfo,
        'clock': ports.clock is time.time,
    }


_SCRIPT_EDITOR_TARGETS = {
    'instructions': 'script_instruction_click',
    'modified': 'script_textbox_event',
    'press': 'script_editor_flow.show_press_script',
    'release': 'script_editor_flow.show_release_script',
}


def _script_editor_callbacks(g: dict[str, Any]) -> Checks:
    """Step 7.9c: what the Scripts frame calls (``SCRIPT_EDITOR_CALLBACKS``), each a GUI function or a flow function (B75)."""
    callbacks = g['SCRIPT_EDITOR_CALLBACKS']
    return {field: _carries(g, getattr(callbacks, field), target) for field, target in _SCRIPT_EDITOR_TARGETS.items()}


def _key_config_ports(g: dict[str, Any]) -> Checks:
    """Step 7.9d: the key config's ports, with ``askcolor`` looked up per call."""
    ports = g['key_config_ports']()
    view = ports.view
    profiles = ports.profiles
    dialogs = ports.dialogs
    ui_key_config = g['ui_key_config']
    return {
        'view': type(view) is ui_key_config.TkKeyConfigView,
        'key_config': view.key_config is app_of(g).key_config,
        'profiles': type(profiles) is g['ui_profiles'].TkProfileListView and profiles.profiles is app_of(g).profiles,
        'dialogs': type(dialogs) is ui_key_config.TkColorPicker,
        'ask_color': dialogs.ask_color is tkinter.colorchooser.askcolor,
        'redraw_keys': ports.redraw_keys is g['update_key_button_appearances'],
        'renumber_keys': ports.renumber_keys is g['update_keylist_index'],
        'reselect_key': ports.reselect_key is g['click_selected_key'],
    }


_KEY_CONFIG_TARGETS = {
    'name_modified': 'keyname_textbox_modified_event',
    'remove': 'key_config_flow.remove_key',
    'custom_color': 'key_config_flow.set_custom_color',
    'allow_abort': 'key_config_flow.set_allow_abort',
    'dont_repeat': 'key_config_flow.set_dont_repeat',
    'color': 'key_config_flow.pick_key_color',
}


def _key_config_callbacks(g: dict[str, Any]) -> Checks:
    """Step 7.9d: what the Key Config frame calls (``KEY_CONFIG_CALLBACKS``), each a GUI function or a flow function (B75)."""
    callbacks = g['KEY_CONFIG_CALLBACKS']
    return {field: _carries(g, getattr(callbacks, field), target) for field, target in _KEY_CONFIG_TARGETS.items()}


def _key_grid_ports(g: dict[str, Any]) -> Checks:
    """Step 7.9e: the key grid's ports, over the built frames, with ``check_syntax`` and ``root.update`` per call."""
    ports = g['key_grid_ports']()
    ui_key_grid = g['ui_key_grid']
    scripts = ports.scripts
    session = ports.session
    return {
        'grid': type(ports.grid) is ui_key_grid.TkKeyGridView and ports.grid.grid is app_of(g).key_grid,
        'profiles': type(ports.profiles) is ui_key_grid.TkProfilePanel
        and ports.profiles.profiles is app_of(g).profiles
        and session.profiles is app_of(g).profiles,
        'keys': type(ports.keys) is ui_key_grid.TkKeyPanel,
        'key_config': ports.keys.key_config is app_of(g).key_config and session.key_config is app_of(g).key_config,
        'scripts': type(scripts) is ui_key_grid.TkScriptPanel,
        'view': type(scripts.view) is g['ui_script_editor'].TkScriptEditorView
        and scripts.view.editor is app_of(g).script_editor
        and scripts.view.theme is app_of(g).theme,
        'hint': scripts.hint is app_of(g).key_grid.hint,
        'session': type(session) is ui_key_grid.TkSession,
        'dashboard': session.dashboard is app_of(g).dashboard,
        'transfer': session.transfer is app_of(g).transfer,
        'rotate': session.rotate is app_of(g).key_grid.onboard.rotate,
        'check_syntax': ports.check_syntax is g['check_syntax'],
        'pump': ports.pump == app_of(g).root.update,
        'scale': ports.scale == g['UI_SCALE'] and scripts.scale == g['UI_SCALE'],
        'default_color': ports.default_color == app_of(g).theme.default_button_color,
    }


_KEY_GRID_TARGETS = {
    'rotate': 'key_grid_flow.rotate',
    'click': 'key_button_click_event',
    'drag_start': 'button_drag_start',
    'drag_release': 'key_grid_flow.release_drag',
    'page_minus': 'key_grid_flow.previous_page',
    'page_plus': 'key_grid_flow.next_page',
    'open_dpp': 'open_dpp_page',
}


def _key_grid_callbacks(g: dict[str, Any]) -> Checks:
    """Step 7.9e: what the key grid calls (``KEY_GRID_CALLBACKS``), each a GUI function or a flow function (B75)."""
    callbacks = g['KEY_GRID_CALLBACKS']
    return {field: _carries(g, getattr(callbacks, field), target) for field, target in _KEY_GRID_TARGETS.items()}


def wiring(g: dict[str, Any]) -> dict[str, Checks]:
    """Per builder, per field: does the port carry the GUI's real callable or path."""
    return {
        'connect_ports': _connect(g),
        'save_ports': _save(g),
        'fw_gate_ports': _fw_gate(g),
        'msc_wait': _msc_wait(g),
        'header_editor_deps': _header_editor(g),
        'dashboard_callbacks': _dashboard(g),
        'profile_list_ports': _profile_list_ports(g),
        'profiles_callbacks': _profiles_callbacks(g),
        'transfer_callbacks': _transfer_callbacks(g),
        'script_editor_ports': _script_editor_ports(g),
        'script_editor_callbacks': _script_editor_callbacks(g),
        'key_config_ports': _key_config_ports(g),
        'key_config_callbacks': _key_config_callbacks(g),
        'key_grid_ports': _key_grid_ports(g),
        'key_grid_callbacks': _key_grid_callbacks(g),
    }


def main(argv: list[str]) -> int:
    g = build_gui()
    try:
        result = wiring(g)
    finally:
        app_of(g).root.destroy()
    Path(argv[1]).write_text(json.dumps(result, indent=1, sort_keys=True), encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
