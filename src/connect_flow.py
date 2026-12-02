"""Connect, and the folder load it ends in, without Tk (step 7.6).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
dialogs in the same order, the same status text and console lines. Every
function takes the session state (``app_state.AppState``) and the ports
(``ui_ports.ConnectPorts``); the GUI's ``connect_button_click`` builds the
ports per click.

B6 (fixed in the data-loss pass): a Connect that loads no new tree puts the
previous target back (``connect_state``). B9/B11 (step 5): a ``DeviceError``
ends Connect with a dialog. B17 (step 2): every platform gets a failed-scan
dialog (``connect_prompts``). B65: a ``ProfileLoadError`` from the load ends
it with a dialog and loads nothing.
"""

import copy
from collections.abc import Sequence
from dataclasses import dataclass

import connect_prompts
import connect_state
import profile_store
from app_state import AppState
from console_log import console
from device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from domain_errors import DeviceError, ProfileLoadError
from duck_objs import dp_profile
from load_notice import SkippedOnLoad
from ui_ports import ConnectPorts, DeviceInfo


__all__ = ['connect_button_click', 'select_root_folder']

_MADE_FROM_TEXT = (
    'Which duckyPad model was this backup made from?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)
_USE_ON_TEXT = (
    'Which duckyPad are you planning to use this backup on?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)
_NOT_FOUND_TEXT = (
    'duckyPad not found!\n\n* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n'
    '* Try Another Cable\n\n* Try an USB Hub\n\nClick OK to Select a Local Folder'
)
_STORAGE_TIMEOUT_TEXT = "duckyPad didn't show up in time!\n\nTry pressing the connect button again."
_EMPTY_HID_TEXT = 'Empty HID response!\n\nTry a different USB Port\nOr a USB Hub'
_LOAD_FAILED_TITLE = 'Cannot load profiles'


def _ask_target_model(state: AppState, ports: ConnectPorts) -> None:
    """Unknown device: ask which model the folder is for, and show or hide the encoder panel to match."""
    if ports.dialogs.askyesno(message=_USE_ON_TEXT):
        state.device.device_type = state.device.dp24
        ports.grid.show_relf()
    else:
        state.device.device_type = state.device.dp20
        ports.grid.hide_relf()


def _show_first_profile(ports: ConnectPorts) -> None:
    """Select and show the first profile; a ``grid_errors`` failure only goes to the console."""
    try:
        ports.grid.select_first_profile()
        ports.grid.update_profile_display()
    except ports.grid_errors as e:
        console.info('select_root_folder: %s', e)


def select_root_folder(
    state: AppState, ports: ConnectPorts, root_path: str | None = None, is_dir_for_dp24: bool | None = None
) -> bool:
    """Load the tree at ``root_path`` (ask for a folder when None) as the new target; False when cancelled."""
    if root_path is None:
        root_path = ports.dialogs.askdirectory()
    if len(root_path) <= 0:
        return False

    if is_dir_for_dp24 is None:
        is_dir_for_dp24 = ports.dialogs.askyesno(message=_MADE_FROM_TEXT)

    if state.device.device_type == state.device.unknown:
        _ask_target_model(state, ports)

    try:
        loaded = profile_store.load_tree(root_path, is_dir_for_dp24=is_dir_for_dp24)
    except ProfileLoadError as e:
        # B65 fixed: a tree that cannot be loaded as it stands loads nothing.
        ports.dialogs.showerror(_LOAD_FAILED_TITLE, str(e))
        return False
    # B6: the target path changes only once the tree has loaded, so a failed
    # load during Connect leaves the previous target in place.
    state.root_path = root_path
    ports.status.set('Selected: ' + root_path)
    state.profiles = loaded.profiles
    # B4 (fixed in data-loss pass): what the load left out stays on the device;
    # the first Save after this load says so once.
    state.skipped_on_load.loaded(loaded.report)
    # B16 (fixed): a folder without a readable header loads an empty one.
    state.settings.user_header_line_list = loaded.user_header

    ports.grid.ui_reset()
    ports.grid.update_profile_display()
    ports.grid.enable_buttons()
    _show_first_profile(ports)
    return True


@dataclass(frozen=True)
class _ModelBefore:
    """The model fields ``select_root_folder`` replaces, as they were before Connect."""

    root_path: str
    profiles: list[dp_profile]
    user_header: list[str]
    skipped: SkippedOnLoad


def _capture_model(state: AppState) -> _ModelBefore:
    return _ModelBefore(
        root_path=state.root_path,
        profiles=state.profiles,
        user_header=state.settings.user_header_line_list,
        skipped=copy.copy(state.skipped_on_load),
    )


def _restore_model(state: AppState, ports: ConnectPorts, before: _ModelBefore) -> None:
    """Put the model back when a tree loaded but Connect still failed (B6, step 7.6).

    Only an error outside ``grid_errors`` in the first-profile step gets here.
    Without this the new tree would stay under the previous device record, and
    a later Save could sync it with the wrong layout. The grid is reset like on
    the other failed device paths, so Save stays off until the next load.
    """
    if state.profiles is before.profiles:
        return
    state.root_path = before.root_path
    state.profiles = before.profiles
    state.settings.user_header_line_list = before.user_header
    state.skipped_on_load = before.skipped
    ports.grid.ui_reset()


def _restore_connection(state: AppState, ports: ConnectPorts, previous: connect_state.ConnectionState) -> None:
    connect_state.apply_connection(state.device, previous)
    ports.status.set(previous.root_folder_display)
    if connect_state.rotary_panel_visible(previous.device_type):
        ports.grid.show_relf()
    else:
        ports.grid.hide_relf()


def connect_button_click(state: AppState, ports: ConnectPorts) -> None:
    """Scan, pick a duckyPad and load its tree; on any exit that loads nothing, restore the previous target."""
    # B6 (fixed in data-loss pass): a Connect that loads no new tree (cancel,
    # no device, failed scan, firmware rejected, storage timeout, empty HID
    # response, exception) puts the previous target back, so Save does not use
    # the 2020 layout or a plain folder sync on the old tree. The root folder
    # path changes only when select_root_folder loads a tree.
    previous = connect_state.capture_connection(state.device, ports.status.get())
    model_before = _capture_model(state)
    connected = False
    try:
        connected = _connect_and_load(state, ports)
    except DeviceError as e:
        # B9/B11 (step 5): a silent or failing device ends Connect with a dialog.
        ports.dialogs.showerror('Connect failed', str(e))
    finally:
        if not connected:
            _restore_model(state, ports, model_before)
            _restore_connection(state, ports, previous)


def _scan_failed_fallback(state: AppState, ports: ConnectPorts) -> bool:
    # B17 (fixed in step 2): every platform, Windows included, now gets a message.
    scan_failed_text = connect_prompts.scan_failed_text(ports.deps.platform)
    if connect_prompts.scan_failed_asks_yes_no(ports.deps.platform):
        box_result = ports.dialogs.askyesno('Info', scan_failed_text)
        if box_result is True:
            ports.deps.open_mac_linux_instruction()
        elif box_result is False:
            return select_root_folder(state, ports)
    elif ports.dialogs.askokcancel('Info', scan_failed_text):
        return select_root_folder(state, ports)
    return False


def _not_found_fallback(state: AppState, ports: ConnectPorts) -> bool:
    if ports.dialogs.askokcancel('Info', _NOT_FOUND_TEXT) is False:
        return False
    return select_root_folder(state, ports)


def _pick_duckypad(ports: ConnectPorts, all_dp_info_list: Sequence[DeviceInfo]) -> DeviceInfo | None:
    if len(all_dp_info_list) == 1:
        return all_dp_info_list[0]
    selected_index = ports.deps.pick(all_dp_info_list)
    if selected_index == -1:
        return None
    return all_dp_info_list[selected_index]


def _load_pro(state: AppState, ports: ConnectPorts, user_selected_dp: DeviceInfo) -> bool:
    ports.grid.show_relf()
    duckypad_drive_path = ports.deps.msc_drive(user_selected_dp)
    if duckypad_drive_path is None:
        ports.dialogs.showinfo('Oops', _STORAGE_TIMEOUT_TEXT)
        return False
    if not select_root_folder(state, ports, duckypad_drive_path, is_dir_for_dp24=True):
        return False
    state.device.connection_type = state.device.usbmsc
    return True


def _load_dp20(state: AppState, ports: ConnectPorts, user_selected_dp: DeviceInfo) -> bool:
    ports.grid.hide_relf()
    deps = ports.deps
    if deps.dump_sd(user_selected_dp['hid_path'], deps.hid_dump_path, deps.backup_path, deps.progress) is False:
        ports.dialogs.showerror('Error', _EMPTY_HID_TEXT)
        return False
    if not select_root_folder(state, ports, deps.hid_dump_path, is_dir_for_dp24=False):
        return False
    state.device.connection_type = state.device.hidmsg
    return True


def _connect_and_load(state: AppState, ports: ConnectPorts) -> bool:
    state.device.device_type = state.device.unknown
    state.device.connection_type = state.device.local_dir
    # B66 (fixed): a local folder target has no device; a device path sets it below.
    state.device.info_dict = None
    all_dp_info_list = ports.deps.scan()
    if all_dp_info_list is None:
        return _scan_failed_fallback(state, ports)
    if len(all_dp_info_list) == 0:
        return _not_found_fallback(state, ports)
    user_selected_dp = _pick_duckypad(ports, all_dp_info_list)
    if user_selected_dp is None:
        return False
    console.info('user selected: %s', user_selected_dp)
    if ports.deps.fw_compatible(user_selected_dp) is False:
        return False

    state.device.device_type = user_selected_dp['dp_model']
    state.device.info_dict = user_selected_dp
    ports.grid.ui_reset()

    ports.deps.sync_rtc(user_selected_dp['hid_path'])
    ports.deps.sleep(0.1)

    if user_selected_dp['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        connected = _load_pro(state, ports, user_selected_dp)
    elif user_selected_dp['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        connected = _load_dp20(state, ports, user_selected_dp)
    else:
        connected = False
    if connected:
        console.info('%s', state.device)
    return connected
