"""Connect, and the folder load it ends in (step 7.6).

The same dialogs in the same order, the same status text and console lines.
Every function takes the session state (``session.Session``) and the ports
(``ui_ports.ConnectPorts``); the core process and the CLI ``push`` build the
ports per call.

B6 (fixed in the data-loss pass): a Connect that loads no new tree puts the
previous target back (``connect_state``). B9/B11 (step 5): a ``DeviceError``
ends Connect with a dialog; so does an ``OSError``, e.g. of an unplugged
duckyPad (B170). B17 (step 2): every platform gets a failed-scan
dialog (``connect_prompts``). B65: a ``ProfileLoadError`` from the load ends
it with a dialog and loads nothing. B142: with unsaved changes Connect asks
first, before the scan.
"""

import copy
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from dpconfig.adapters.console_log import console
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DeviceError, ProfileLoadError
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import connect_prompts, connect_state
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import KnownFiles, SavedModel, Session
from dpconfig.service_layer.ui_ports import GRID_ERRORS, Buttons, ChoiceUnansweredError, ConnectPorts, DeviceInfo


__all__ = [
    'ChoiceUnansweredError',
    'connect_button_click',
    'may_replace_model',
    'open_copy_folder',
    'open_folder',
    'reload_folder',
    'select_root_folder',
]

_MADE_FROM_TEXT = 'Which duckyPad model was this backup made from?'
_MADE_FROM_BUTTONS = Buttons(yes='Open as Pro', no='Open as 2020')
_USE_ON_TEXT = 'Which duckyPad are you planning to use this backup on?'
_USE_ON_BUTTONS = Buttons(yes='Use on Pro', no='Use on 2020')
_STORAGE_TIMEOUT_TEXT = "duckyPad didn't show up in time!\n\nTry pressing the connect button again."
_EMPTY_HID_TEXT = 'Empty HID response!\n\nTry a different USB Port\nOr a USB Hub'
_CONNECT_FAILED_TITLE = 'Connect failed'
_OS_ERROR_TEXT = (
    'Connect stopped because of an error:\n\n{error}\n\nNo profiles were loaded.\n\n'
    'The duckyPad may have been unplugged, or its drive or the folder is gone or cannot be read. '
    'Check it, then press Connect and try again.'
)
_LOAD_FAILED_TITLE = 'Cannot load profiles'
_MIRROR_HINT = (
    '\n\nThis path is a copy of the SD card that Connect makes again each time. '
    'Change the file on the SD card itself, with a card reader.'
)


def _ask_target_model(state: Session, ports: ConnectPorts) -> None:
    """Unknown device: ask which model the folder is for, and show or hide the encoder panel to match."""
    if ports.dialogs.askyesno(message=_USE_ON_TEXT, buttons=_USE_ON_BUTTONS):
        state.device.device_type = state.device.dp24
        ports.grid.show_relf()
    else:
        state.device.device_type = state.device.dp20
        ports.grid.hide_relf()


def _show_first_profile(ports: ConnectPorts) -> None:
    """Select and show the first profile; a ``ui_ports.GRID_ERRORS`` failure only goes to the console."""
    try:
        ports.grid.select_first_profile()
        ports.grid.update_profile_display()
    except GRID_ERRORS as e:
        console.info('select_root_folder: %s', e)


def select_root_folder(
    state: Session, ports: ConnectPorts, root_path: str | None = None, is_dir_for_dp24: bool | None = None
) -> bool:
    """Load the tree at ``root_path`` (ask for a folder when None) as the new target; False when cancelled."""
    if root_path is None:
        root_path = ports.dialogs.askdirectory()
    if len(root_path) <= 0:
        return False

    if is_dir_for_dp24 is None:
        is_dir_for_dp24 = ports.deps.backup_is_pro(root_path)
    if is_dir_for_dp24 is None:  # F18 R7: asked only when the folder's name does not tell
        is_dir_for_dp24 = ports.dialogs.askyesno(message=_MADE_FROM_TEXT, buttons=_MADE_FROM_BUTTONS)

    if state.device.device_type == state.device.unknown:
        _ask_target_model(state, ports)

    try:
        loaded = ports.deps.load_tree(root_path, is_dir_for_dp24=is_dir_for_dp24)
    except ProfileLoadError as e:
        hint = _MIRROR_HINT if root_path == ports.deps.hid_dump_path else ''
        ports.dialogs.showerror(_LOAD_FAILED_TITLE, f'{e}{hint}')
        return False
    state.root_path = root_path
    state.loads += 1
    ports.status.set('Selected: ' + root_path)
    state.profiles = loaded.profiles
    state.skipped_on_load.loaded(loaded.report)
    state.settings.user_header_line_list = loaded.user_header
    state.folder_is_pro = is_dir_for_dp24
    state.disk = (loaded.files,)
    state.mark_saved()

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
    saved: SavedModel
    disk: KnownFiles
    folder_is_pro: bool


def _capture_model(state: Session) -> _ModelBefore:
    return _ModelBefore(
        root_path=state.root_path,
        profiles=state.profiles,
        user_header=state.settings.user_header_line_list,
        skipped=copy.copy(state.skipped_on_load),
        saved=state.saved,
        disk=state.disk,
        folder_is_pro=state.folder_is_pro,
    )


def _restore_model(state: Session, ports: ConnectPorts, before: _ModelBefore) -> None:
    """Put the model back when a tree loaded but Connect still failed (B6, step 7.6).

    Only an error outside ``ui_ports.GRID_ERRORS`` in the first-profile step gets here.
    Without this the new tree would stay under the previous device record, and
    a later Save could sync it with the wrong layout. The grid is reset like on
    the other failed device paths, so Save stays off until the next load.
    """
    if state.profiles is before.profiles:
        return
    state.root_path = before.root_path
    state.loads += 1
    state.profiles = before.profiles
    state.settings.user_header_line_list = before.user_header
    state.skipped_on_load = before.skipped
    state.saved = before.saved
    state.disk = before.disk
    state.folder_is_pro = before.folder_is_pro
    ports.grid.ui_reset()


def _restore_connection(state: Session, ports: ConnectPorts, previous: connect_state.ConnectionState) -> None:
    connect_state.apply_connection(state.device, previous)
    ports.status.set(previous.root_folder_display)
    if connect_state.rotary_panel_visible(previous.device_type):
        ports.grid.show_relf()
    else:
        ports.grid.hide_relf()


def may_replace_model(ports: ConnectPorts) -> bool:
    """B142: ask when there are unsaved changes; also when the check fails, so Yes can always connect."""
    try:
        is_unsaved = ports.deps.has_unsaved_changes()
    except GRID_ERRORS as e:
        console.exception('has_unsaved_changes: %s', e)
        is_unsaved = True
    return not is_unsaved or ports.dialogs.askyesno_warning(
        connect_prompts.UNSAVED_TITLE, connect_prompts.UNSAVED_TEXT, buttons=connect_prompts.UNSAVED_BUTTONS
    )


def connect_button_click(state: Session, ports: ConnectPorts) -> None:
    """Scan, pick a duckyPad and load its tree; on any exit that loads nothing, restore the previous target.

    With unsaved changes it asks first; No changes nothing (B142).
    """
    _replace_model(state, ports, _connect_and_load)


def open_folder(state: Session, ports: ConnectPorts, root_path: str | None = None) -> None:
    """F2: load a local folder as Connect's "not found" path does after its OK, without the scan and that question.

    The same guards as Connect: the unsaved-changes question first (B142), and a load that
    fails or is cancelled puts the previous target back (B6). ``root_path`` None asks for a folder.
    """

    def load(state: Session, ports: ConnectPorts) -> bool:
        _forget_device(state)
        return select_root_folder(state, ports, root_path)

    _replace_model(state, ports, load)


def open_copy_folder(state: Session, ports: ConnectPorts, root_path: str, *, is_pro: bool, ask: bool = True) -> bool:
    """F8: load the pad copy at ``root_path`` in its model's layout, with Open folder's guards; True when loaded.

    ``ask`` False: the caller asked about unsaved changes already. The caller sets ``Session.pad_copy``.
    """

    return _replace_model(state, ports, _load_as(root_path, folder_is_pro=is_pro, target_is_pro=is_pro), ask=ask)


def reload_folder(state: Session, ports: ConnectPorts, *, folder_is_pro: bool, target_is_pro: bool) -> bool:
    """F5: load the open folder again after a pull changed its files, with no question; True when loaded."""
    load = _load_as(state.root_path, folder_is_pro=folder_is_pro, target_is_pro=target_is_pro)
    return _replace_model(state, ports, load, ask=False)


def _load_as(root_path: str, *, folder_is_pro: bool, target_is_pro: bool) -> Callable[[Session, ConnectPorts], bool]:
    """A load of ``root_path`` with both models known: the one its files are for and the one it is used on."""

    def load(state: Session, ports: ConnectPorts) -> bool:
        _forget_device(state)
        state.device.device_type = state.device.dp24 if target_is_pro else state.device.dp20
        if target_is_pro:
            ports.grid.show_relf()
        else:
            ports.grid.hide_relf()
        return select_root_folder(state, ports, root_path, is_dir_for_dp24=folder_is_pro)

    return load


def _replace_model(
    state: Session, ports: ConnectPorts, load: Callable[[Session, ConnectPorts], bool], *, ask: bool = True
) -> bool:
    """Ask about unsaved changes, then ``load``; on any exit that loads nothing, restore the previous target.

    True when ``load`` loaded a tree; ``ask`` False skips the question (the caller asked it).
    """
    if ask and not may_replace_model(ports):
        return False
    previous = connect_state.capture_connection(state.device, ports.status.get())
    model_before = _capture_model(state)
    connected = False
    try:
        connected = load(state, ports)
    except ChoiceUnansweredError:
        console.info('a choice got no answer: nothing loaded')
    except DeviceError as e:
        # B11
        ports.dialogs.showerror(_CONNECT_FAILED_TITLE, str(e))
    except OSError as e:
        # B170
        console.exception('connect_button_click: %s', e)
        ports.dialogs.showerror(_CONNECT_FAILED_TITLE, _OS_ERROR_TEXT.format(error=e))
    finally:
        if not connected:
            _restore_model(state, ports, model_before)
            _restore_connection(state, ports, previous)
    return connected


def _scan_failed_fallback(state: Session, ports: ConnectPorts) -> bool:
    hint = ports.deps.open_failed_hint
    if hint is not None:
        if ports.dialogs.askokcancel(
            'Info', connect_prompts.open_failed_text(hint), buttons=connect_prompts.OPEN_FOLDER
        ):
            return select_root_folder(state, ports)
        return False
    scan_failed_text = connect_prompts.scan_failed_text(ports.deps.platform)
    if connect_prompts.scan_failed_asks_yes_no(ports.deps.platform):
        box_result = ports.dialogs.askyesno('Info', scan_failed_text, buttons=connect_prompts.MAC_SCAN_FAILED_BUTTONS)
        if box_result is True:
            ports.deps.open_mac_linux_instruction()
        elif box_result is False:
            return select_root_folder(state, ports)
    elif ports.dialogs.askokcancel('Info', scan_failed_text, buttons=connect_prompts.OPEN_FOLDER):
        return select_root_folder(state, ports)
    return False


def _not_found_fallback(state: Session, ports: ConnectPorts) -> bool:
    if ports.dialogs.askokcancel('Info', connect_prompts.NOT_FOUND_TEXT, buttons=connect_prompts.OPEN_FOLDER) is False:
        return False
    return select_root_folder(state, ports)


def _pick_duckypad(ports: ConnectPorts, all_dp_info_list: Sequence[DeviceInfo]) -> DeviceInfo | None:
    if len(all_dp_info_list) == 1:
        return all_dp_info_list[0]
    selected_index = ports.deps.pick(all_dp_info_list)
    if selected_index == -1:
        return None
    return all_dp_info_list[selected_index]


def _load_pro(state: Session, ports: ConnectPorts, user_selected_dp: DeviceInfo) -> bool:
    ports.grid.show_relf()
    duckypad_drive_path = ports.deps.msc_drive(user_selected_dp)
    if duckypad_drive_path is None:
        ports.dialogs.showinfo('Oops', _STORAGE_TIMEOUT_TEXT)
        return False
    if not select_root_folder(state, ports, duckypad_drive_path, is_dir_for_dp24=True):
        return False
    state.device.connection_type = state.device.usbmsc
    return True


def _load_dp20(state: Session, ports: ConnectPorts, user_selected_dp: DeviceInfo) -> bool:
    ports.grid.hide_relf()
    deps = ports.deps
    if deps.dump_sd(user_selected_dp['hid_path'], deps.hid_dump_path, deps.backup_path, deps.progress) is False:
        ports.dialogs.showerror('Error', _EMPTY_HID_TEXT)
        return False
    if not select_root_folder(state, ports, deps.hid_dump_path, is_dir_for_dp24=False):
        return False
    state.device.connection_type = state.device.hidmsg
    return True


def _forget_device(state: Session) -> None:
    """No device is known yet: the model unknown, a local folder as the target."""
    state.device.device_type = state.device.unknown
    state.device.connection_type = state.device.local_dir
    state.device.info_dict = None


def _connect_and_load(state: Session, ports: ConnectPorts) -> bool:
    _forget_device(state)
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

    if user_selected_dp['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        ports.deps.wait_for_start(user_selected_dp, ports.deps.progress)  # B158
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
