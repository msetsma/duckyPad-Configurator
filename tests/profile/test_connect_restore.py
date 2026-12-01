"""Connect puts the previous target back when it does not load a new tree (B6).

B6 (fixed in the data-loss pass): ``connect_button_click`` resets the device
record to "unknown, local folder" before it scans. A cancelled or failed
Connect used to leave that reset in place with the old profiles still loaded,
so Save used the 2020 key layout and a plain folder sync on what may be a
mounted Pro drive. Now every exit that loads no new tree restores the device
type, connection type, device info, root folder path and status text, and the
encoder panel, from before Connect was clicked.

The real ``connect_button_click``, its helpers and ``select_root_folder`` are
lifted out of ``src/duckypad_config.py`` (``gui_glue_extract``); dialogs, the
HID layer and the widgets are stubbed. Nothing talks to a device.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from gui_glue_extract import app_state_of, load_connect_module, make_app_state, set_globals, skipped_global
from profile_support import TREES, load_tree, make_setting, model_snapshot

import connect_state
from domain_errors import DeviceTimeoutError
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, dp_type


LOCAL_DIR = 2
USBMSC = 3
HIDMSG = 4
UNKNOWN = 255
OLD_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'OLD', 'hid_path': b'old'}
OLD_PATH = 'E:/'
OLD_DISPLAY = 'Selected: E:/'
PRO_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'NEWPRO', 'hid_path': b'pro', 'fw_version': '3.0.0'}
DP20_INFO = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'NEW20', 'hid_path': b'dp20', 'fw_version': '3.0.0'}
NOT_FOUND_TEXT = (
    'duckyPad not found!\n\n* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n'
    '* Try Another Cable\n\n* Try an USB Hub\n\nClick OK to Select a Local Folder'
)
MADE_FROM_TEXT = (
    'Which duckyPad model was this backup made from?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)
USE_ON_TEXT = (
    'Which duckyPad are you planning to use this backup on?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)


@dataclass(frozen=True)
class FakeGui:
    """Dialogs, widgets and the device layer that Connect and ``select_root_folder`` call."""

    scan: list[Mapping[str, object]] | None = None
    platform: str = 'win32'
    yes_no: list[bool] = field(default_factory=list)
    ok_cancel: list[bool] = field(default_factory=list)
    folder: str = ''
    picked: int = 0
    fw_ok: bool = True
    drive: str | None = None
    dump_ok: bool = True
    shown: list[str] = field(default_factory=lambda: [OLD_DISPLAY])
    calls: list[str] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)

    def askyesno(self, title: str = '', message: str = '') -> bool:
        del title
        self.asked.append(message)
        return self.yes_no.pop(0)

    def askokcancel(self, title: str, message: str) -> bool:
        del title
        self.asked.append(message)
        return self.ok_cancel.pop(0)

    def showinfo(self, title: str, message: str) -> None:
        self.calls.append(f'info:{message}')
        del title

    def showerror(self, title: str, message: str) -> None:
        self.calls.append(f'error:{message}')
        del title

    def askdirectory(self) -> str:
        return self.folder

    @property
    def display(self) -> str:
        """The status text last shown."""
        return self.shown[-1]

    def set(self, text: str) -> None:
        self.shown.append(text)

    def get(self) -> str:
        return self.display

    def scan_duckypads(self) -> list[Mapping[str, object]] | None:
        return self.scan

    def dump_sd(self, hid_path: bytes, dump: str, backup: str, progress: object) -> bool:
        del hid_path, dump, backup, progress
        self.calls.append('dump_sd')
        return self.dump_ok

    def pick(self, dp_list: list[Mapping[str, object]]) -> int:
        del dp_list
        self.calls.append('picker')
        return self.picked

    def msc_drive(self, info: Mapping[str, object]) -> str | None:
        """Like the real wait: it always ends by blanking the status line."""
        del info
        self.set('')
        return self.drive

    def select_set(self, index: int) -> None:
        self.calls.append(f'select:{index}')

    def record(self, name: str) -> Callable[..., None]:
        def recorder(*args: object, **kwargs: object) -> None:
            del args, kwargs
            self.calls.append(name)

        return recorder


def _previous_device() -> dp_type:
    device = dp_type()
    device.device_type = DP_MODEL_DUCKYPAD_PRO
    device.connection_type = USBMSC
    device.info_dict = OLD_INFO
    return device


def _prepare(tmp_path: Path, gui: FakeGui, **overrides: object) -> ModuleType:
    """The real Connect glue, stubbed, with a loaded Pro (MSC) target as the previous state."""
    glue = load_connect_module(tmp_path)
    old_profiles: list[Any] = ['old profiles']
    set_globals(
        glue,
        APP_STATE=make_app_state(
            device=_previous_device(), settings=make_setting(), profiles=old_profiles, root_path=OLD_PATH
        ),
        dp_root_folder_display=gui,
        messagebox=gui,
        filedialog=gui,
        sys=SimpleNamespace(platform=gui.platform),
        hid_op=SimpleNamespace(scan_duckypads=gui.scan_duckypads),
        dp20_dumpsd=SimpleNamespace(dump_sd=gui.dump_sd),
        time=SimpleNamespace(sleep=lambda seconds: None),
        ask_user_to_select_a_duckypad=gui.pick,
        dpp_is_fw_compatible=lambda info: gui.fw_ok,
        put_duckypad_in_msc_mode_and_get_drive_path=gui.msc_drive,
        duckypad_sync_rtc=gui.record('rtc'),
        open_mac_linux_instruction=gui.record('instructions'),
        ui_reset=gui.record('ui_reset'),
        update_profile_display=gui.record('display'),
        enable_buttons=gui.record('enable_buttons'),
        show_relf=gui.record('show_relf'),
        hide_relf=gui.record('hide_relf'),
        profile_lstbox=gui,
        show_device_progress=None,
        hid_dump_path=str(TREES / 'dp20_typical'),
        backup_path=str(tmp_path / 'backups'),
    )
    set_globals(glue, **overrides)
    return glue


def _connect(tmp_path: Path, gui: FakeGui) -> ModuleType:
    """Run Connect once from the previous Pro target and return the module."""
    glue = _prepare(tmp_path, gui)
    glue.connect_button_click()
    return glue


def _target(glue: ModuleType) -> tuple[object, ...]:
    state = app_state_of(glue)
    device = state.device
    return (device.device_type, device.connection_type, device.info_dict, state.root_path)


def _relf_calls(gui: FakeGui) -> list[str]:
    return [c for c in gui.calls if c.endswith('_relf')]


def _assert_loaded_like_load_tree(glue: ModuleType, root: Path, *, is_dir_for_dp24: bool) -> None:
    """Profiles and user header equal a plain load of ``root`` with that model's key layout."""
    profiles, setting = load_tree(root, is_dir_for_dp24)
    state = app_state_of(glue)
    loaded = model_snapshot(state.profiles, state.settings, root)
    assert loaded == model_snapshot(profiles, setting, root)


def _assert_restored(glue: ModuleType, gui: FakeGui) -> None:
    assert _target(glue) == (DP_MODEL_DUCKYPAD_PRO, USBMSC, OLD_INFO, OLD_PATH)
    assert gui.display == OLD_DISPLAY
    assert app_state_of(glue).profiles == ['old profiles']
    assert gui.calls[-1] == 'show_relf'
    assert 'enable_buttons' not in gui.calls


CANCEL_PATHS: dict[str, Callable[[], FakeGui]] = {
    'scan_failed_windows_cancel': lambda: FakeGui(scan=None, ok_cancel=[False]),
    'scan_failed_windows_ok_folder_cancelled': lambda: FakeGui(scan=None, ok_cancel=[True]),
    'scan_failed_linux_cancel': lambda: FakeGui(scan=None, platform='linux', ok_cancel=[False]),
    'scan_failed_mac_instructions': lambda: FakeGui(scan=None, platform='darwin', yes_no=[True]),
    'scan_failed_mac_folder_cancelled': lambda: FakeGui(scan=None, platform='darwin', yes_no=[False]),
    'not_found_cancel': lambda: FakeGui(scan=[], ok_cancel=[False]),
    'not_found_ok_folder_cancelled': lambda: FakeGui(scan=[], ok_cancel=[True]),
    'picker_closed': lambda: FakeGui(scan=[PRO_INFO, DP20_INFO], picked=-1),
    'firmware_rejected': lambda: FakeGui(scan=[PRO_INFO], fw_ok=False),
    'pro_storage_timeout': lambda: FakeGui(scan=[PRO_INFO], drive=None),
    'dp20_empty_hid_response': lambda: FakeGui(scan=[DP20_INFO], dump_ok=False),
}


@pytest.mark.parametrize('name', sorted(CANCEL_PATHS))
def test_b6_connect_without_new_tree_restores_previous_target(tmp_path: Path, name: str) -> None:
    gui = CANCEL_PATHS[name]()
    glue = _connect(tmp_path, gui)
    _assert_restored(glue, gui)


def test_b6_exception_during_connect_restores_and_propagates(tmp_path: Path) -> None:
    gui = FakeGui(scan=[PRO_INFO])

    def broken_rtc(hid_path: bytes) -> None:
        del hid_path
        raise OSError('rtc failed')

    glue = _prepare(tmp_path, gui, duckypad_sync_rtc=broken_rtc)
    with pytest.raises(OSError, match='rtc failed'):
        glue.connect_button_click()
    _assert_restored(glue, gui)


def test_b6_tree_load_failure_keeps_previous_path(tmp_path: Path) -> None:
    """The drive vanished between mount and load: the old target stays, path included."""
    gui = FakeGui(scan=[PRO_INFO], drive=str(tmp_path / 'gone'))
    glue = _prepare(tmp_path, gui)
    with pytest.raises(FileNotFoundError):
        glue.connect_button_click()
    _assert_restored(glue, gui)


# B66: locked as is (docs/tech-debt.md).
def test_local_folder_after_failed_scan_becomes_the_new_target(tmp_path: Path) -> None:
    folder = str(TREES / 'pro_typical')
    # OK on "not found", then the folder, then "made from" Yes (Pro), "use on" No (2020).
    gui = FakeGui(scan=[], ok_cancel=[True], folder=folder, yes_no=[True, False])
    glue = _connect(tmp_path, gui)
    assert _target(glue) == (DP_MODEL_OG_DUCKYPAD, LOCAL_DIR, OLD_INFO, folder)
    assert gui.display == 'Selected: ' + folder
    assert app_state_of(glue).profiles != ['old profiles']
    assert 'enable_buttons' in gui.calls


def test_pro_connect_targets_the_drive(tmp_path: Path) -> None:
    """One device skips the picker; the drive loads with the Pro layout and its user header."""
    drive = TREES / 'pro_typical'
    gui = FakeGui(scan=[PRO_INFO], drive=str(drive))
    glue = _connect(tmp_path, gui)
    assert _target(glue) == (DP_MODEL_DUCKYPAD_PRO, USBMSC, PRO_INFO, str(drive))
    assert 'enable_buttons' in gui.calls
    assert 'picker' not in gui.calls
    assert _relf_calls(gui) == ['show_relf']
    assert app_state_of(glue).settings.user_header_line_list != []
    _assert_loaded_like_load_tree(glue, drive, is_dir_for_dp24=True)


def test_dp20_connect_targets_the_hid_dump(tmp_path: Path) -> None:
    """The HID dump loads with the 2020 layout."""
    gui = FakeGui(scan=[DP20_INFO])
    glue = _connect(tmp_path, gui)
    assert _target(glue) == (DP_MODEL_OG_DUCKYPAD, HIDMSG, DP20_INFO, str(TREES / 'dp20_typical'))
    assert 'enable_buttons' in gui.calls
    assert 'picker' not in gui.calls
    assert _relf_calls(gui) == ['hide_relf']
    _assert_loaded_like_load_tree(glue, TREES / 'dp20_typical', is_dir_for_dp24=False)


@pytest.mark.parametrize(
    ('device_type', 'visible'), [(DP_MODEL_DUCKYPAD_PRO, True), (DP_MODEL_OG_DUCKYPAD, False), (UNKNOWN, True)]
)
def test_rotary_panel_hidden_only_for_2020(device_type: int, visible: bool) -> None:
    assert connect_state.rotary_panel_visible(device_type) is visible


def test_folder_load_records_what_it_skipped(tmp_path: Path) -> None:
    """B4: a successful load hands its report to Save; a Connect that loads nothing keeps the old one."""
    folder = str(TREES / 'orphan_keys')
    gui = FakeGui(scan=[], ok_cancel=[True], folder=folder, yes_no=[True, True])
    glue = _connect(tmp_path, gui)
    report = skipped_global(glue).report
    assert report.protected_paths == frozenset(
        {'profile_Orphans/key3-release.txt', 'profile_Orphans/key3.txt', 'profile_Orphans/key5.dsb'}
    )
    cancelled = FakeGui(scan=[], ok_cancel=[False])
    set_globals(glue, messagebox=cancelled, dp_root_folder_display=cancelled)
    glue.connect_button_click()
    assert skipped_global(glue).report is report


def test_device_error_shows_a_dialog_and_restores(tmp_path: Path) -> None:
    """B9/B11 (step 5): a silent or failing device ends Connect with its error text, not a traceback."""
    gui = FakeGui(scan=[DP20_INFO])

    def silent_dump(hid_path: bytes, dump: str, backup: str, progress: object) -> bool:
        del hid_path, dump, backup, progress
        raise DeviceTimeoutError('duckyPad did not answer')

    glue = _prepare(tmp_path, gui, dp20_dumpsd=SimpleNamespace(dump_sd=silent_dump))
    glue.connect_button_click()
    assert 'error:duckyPad did not answer' in gui.calls
    _assert_restored(glue, gui)


def test_picker_choice_is_the_target(tmp_path: Path) -> None:
    """Two devices open the picker; the row picked (here the second) is the device Connect loads."""
    gui = FakeGui(scan=[PRO_INFO, DP20_INFO], picked=1)
    glue = _connect(tmp_path, gui)
    assert 'picker' in gui.calls
    assert _target(glue) == (DP_MODEL_OG_DUCKYPAD, HIDMSG, DP20_INFO, str(TREES / 'dp20_typical'))


SCAN_FAILED_FOLDER: dict[str, Callable[[str], FakeGui]] = {
    # OK, then "made from" Yes (Pro), "use on" No (2020).
    'windows_ok': lambda folder: FakeGui(scan=None, ok_cancel=[True], folder=folder, yes_no=[True, False]),
    'linux_ok': lambda folder: FakeGui(
        scan=None, platform='linux', ok_cancel=[True], folder=folder, yes_no=[True, False]
    ),
    # macOS: No means "select a folder", then the same two model questions.
    'mac_no': lambda folder: FakeGui(scan=None, platform='darwin', folder=folder, yes_no=[False, True, False]),
}


# B66: locked as is (docs/tech-debt.md).
@pytest.mark.parametrize('name', sorted(SCAN_FAILED_FOLDER))
def test_folder_picked_after_failed_scan_becomes_the_new_target(tmp_path: Path, name: str) -> None:
    """A folder loaded from the failed-scan dialog is the new target; the old one is not restored over it."""
    folder = str(TREES / 'pro_typical')
    gui = SCAN_FAILED_FOLDER[name](folder)
    glue = _connect(tmp_path, gui)
    assert _target(glue) == (DP_MODEL_OG_DUCKYPAD, LOCAL_DIR, OLD_INFO, folder)
    assert gui.display == 'Selected: ' + folder
    assert 'enable_buttons' in gui.calls
    assert 'instructions' not in gui.calls
    assert _relf_calls(gui) == ['hide_relf']


def test_scan_failed_mac_yes_opens_the_instructions(tmp_path: Path) -> None:
    gui = FakeGui(scan=None, platform='darwin', yes_no=[True])
    glue = _connect(tmp_path, gui)
    assert 'instructions' in gui.calls
    _assert_restored(glue, gui)


def test_folder_load_asks_the_model_questions_then_refreshes(tmp_path: Path) -> None:
    """The not-found and model prompts' text, the encoder panel for "use on Pro", then the refresh order."""
    folder = str(TREES / 'pro_typical')
    gui = FakeGui(scan=[], ok_cancel=[True], folder=folder, yes_no=[True, True])
    glue = _connect(tmp_path, gui)
    assert gui.asked == [NOT_FOUND_TEXT, MADE_FROM_TEXT, USE_ON_TEXT]
    assert _target(glue) == (DP_MODEL_DUCKYPAD_PRO, LOCAL_DIR, OLD_INFO, folder)
    assert _relf_calls(gui) == ['show_relf']
    assert gui.calls[-5:] == ['ui_reset', 'display', 'enable_buttons', 'select:0', 'display']


@pytest.mark.parametrize(
    ('make_gui', 'dialog'),
    [
        (lambda: FakeGui(scan=[PRO_INFO], drive=None), "info:duckyPad didn't show up in time!"),
        (lambda: FakeGui(scan=[DP20_INFO], dump_ok=False), 'error:Empty HID response!'),
    ],
    ids=['pro_storage_timeout', 'dp20_empty_hid_response'],
)
def test_device_that_loads_nothing_says_why(tmp_path: Path, make_gui: Callable[[], FakeGui], dialog: str) -> None:
    gui = make_gui()
    glue = _connect(tmp_path, gui)
    assert any(c.startswith(dialog) for c in gui.calls)
    _assert_restored(glue, gui)


def test_failed_connect_hides_the_encoder_panel_again_for_a_2020_target(tmp_path: Path) -> None:
    """The Pro load shows the panel before the storage wait; restoring a 2020 target hides it again."""
    gui = FakeGui(scan=[PRO_INFO], drive=None)
    previous = _previous_device()
    previous.device_type = DP_MODEL_OG_DUCKYPAD
    glue = _prepare(tmp_path, gui)
    app_state_of(glue).device = previous
    glue.connect_button_click()
    assert _relf_calls(gui) == ['show_relf', 'hide_relf']
    assert app_state_of(glue).device.device_type == DP_MODEL_OG_DUCKYPAD
    assert gui.display == OLD_DISPLAY
