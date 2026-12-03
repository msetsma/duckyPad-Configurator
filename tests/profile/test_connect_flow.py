"""Step 7.6: connect_flow's console lines and the narrowed first-profile guard."""

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run
from profile_support import TREES, make_dp_type, make_setting

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.service_layer import connect_flow
from dpconfig.service_layer.model_snapshot import take_snapshot
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import GRID_ERRORS


REPO = Path(__file__).resolve().parents[2]
USBMSC = 3
OLD_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'OLD', 'hid_path': b'old'}
PRO_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'NEWPRO', 'hid_path': b'pro', 'fw_version': '3.0.0'}


@dataclass(frozen=True)
class SelectFails(FakeGui):
    error: type[Exception] = IndexError

    def select_first_profile(self) -> None:
        raise self.error('no row')


def _state() -> Session:
    return make_session(device=make_dp_type(DP_MODEL_DUCKYPAD_PRO), settings=make_setting())


def test_grid_errors_are_the_step_7_6_decision() -> None:
    """The GUI adds only ``TclError`` (``tests/ui/test_port_wiring.py``)."""
    assert (LookupError, TypeError, ValueError) == GRID_ERRORS


def test_grid_error_on_first_profile_goes_to_the_console(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gui = SelectFails()
    run = make_connect_run(tmp_path, gui, _state())
    assert (
        connect_flow.select_root_folder(run.state, run.ports, str(TREES / 'pro_typical'), is_dir_for_dp24=True) is True
    )
    assert capsys.readouterr().out == 'select_root_folder: no row\n'
    assert gui.calls[-3:] == ['ui_reset', 'display', 'enable_buttons']


def test_other_error_on_first_profile_propagates(tmp_path: Path) -> None:
    run = make_connect_run(tmp_path, SelectFails(error=AttributeError), _state())
    with pytest.raises(AttributeError, match='no row'):
        connect_flow.select_root_folder(run.state, run.ports, str(TREES / 'pro_typical'), is_dir_for_dp24=True)


def test_other_error_on_first_profile_during_connect_restores_the_whole_previous_target(tmp_path: Path) -> None:
    """Step 7.6 decision (B6): an error outside ``grid_errors`` propagates after the load.

    Connect then puts back the previous device record, status text, root path,
    profiles, user header and load report, and resets the grid, so the new tree
    never stays under the old device. Before 7.6 ``except Exception`` swallowed
    the error and Connect succeeded.
    """
    device = DuckyPadDevice()
    device.device_type = DP_MODEL_DUCKYPAD_PRO
    device.connection_type = USBMSC
    device.info_dict = OLD_INFO
    old_profiles: list[Any] = ['old profiles']
    settings = make_setting()
    old_header = ['OLD HEADER']
    settings.user_header_line_list = old_header
    state = make_session(device=device, settings=settings, profiles=old_profiles, root_path='E:/')
    old_report = state.skipped_on_load.report
    state.saved = old_saved = take_snapshot([], settings)
    gui = SelectFails(error=AttributeError, scan=[PRO_INFO], drive=str(TREES / 'pro_typical'))
    run = make_connect_run(tmp_path, gui, state, has_unsaved_changes=lambda: False)
    with pytest.raises(AttributeError, match='no row'):
        run.connect_button_click()
    assert (device.device_type, device.connection_type, device.info_dict, state.root_path) == (
        DP_MODEL_DUCKYPAD_PRO,
        USBMSC,
        OLD_INFO,
        'E:/',
    )
    assert gui.display == OLD_DISPLAY
    assert state.profiles is old_profiles
    assert state.settings.user_header_line_list is old_header
    assert state.skipped_on_load.report is old_report
    assert state.saved is old_saved
    assert gui.calls.count('ui_reset') == 3


def _tree_with_profile_info_folder(root: Path) -> Path:
    (root / 'profile_info.txt').mkdir(parents=True)
    (root / 'profile_A').mkdir()
    (root / 'profile_A' / 'config.txt').write_bytes(b'z1 a\n')
    return root


def test_profile_info_folder_fails_the_folder_load_with_a_dialog(tmp_path: Path) -> None:
    """B65 fixed: a folder named profile_info.txt shows an error and loads nothing.

    It used to switch the load to legacy profile<N>_<name> discovery.
    """
    root = _tree_with_profile_info_folder(tmp_path / 'card')
    old_profiles: list[Any] = ['old profiles']
    state = make_session(
        device=make_dp_type(DP_MODEL_DUCKYPAD_PRO), settings=make_setting(), profiles=old_profiles, root_path='E:/'
    )
    gui = FakeGui()
    run = make_connect_run(tmp_path, gui, state)
    assert connect_flow.select_root_folder(run.state, run.ports, str(root), is_dir_for_dp24=True) is False
    assert state.profiles is old_profiles
    assert state.root_path == 'E:/'
    assert gui.display == OLD_DISPLAY
    [error] = [call for call in gui.calls if call.startswith('error:')]
    assert 'profile_info.txt is a folder, not a file' in error
    assert str(root / 'profile_info.txt') in error
    assert 'ui_reset' not in gui.calls


def test_profile_info_folder_on_the_drive_restores_the_previous_target(tmp_path: Path) -> None:
    """B65 fixed: Connect to a Pro whose drive has a profile_info.txt folder keeps the previous target (B6)."""
    device = DuckyPadDevice()
    device.device_type = DP_MODEL_DUCKYPAD_PRO
    device.connection_type = USBMSC
    device.info_dict = OLD_INFO
    old_profiles: list[Any] = ['old profiles']
    state = make_session(device=device, settings=make_setting(), profiles=old_profiles, root_path='E:/')
    drive = _tree_with_profile_info_folder(tmp_path / 'drive')
    gui = FakeGui(scan=[PRO_INFO], drive=str(drive))
    make_connect_run(tmp_path, gui, state).connect_button_click()
    assert (device.device_type, device.connection_type, device.info_dict, state.root_path) == (
        DP_MODEL_DUCKYPAD_PRO,
        USBMSC,
        OLD_INFO,
        'E:/',
    )
    assert state.profiles is old_profiles
    assert gui.display == OLD_DISPLAY
    assert any('profile_info.txt is a folder, not a file' in call for call in gui.calls)


def test_connect_prints_like_before(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gui = FakeGui(scan=[PRO_INFO], drive=str(TREES / 'pro_typical'))
    state = _state()
    run = make_connect_run(tmp_path, gui, state)
    run.connect_button_click()
    out = capsys.readouterr().out
    assert f'user selected: {PRO_INFO}\n' in out
    assert out.endswith(f'{state.device}\n')


def test_connect_lets_only_a_dp20_start_first(tmp_path: Path) -> None:
    """B158: before the RTC sync and the dump. A Pro is not asked to wait."""
    dp20 = FakeGui(scan=[{**PRO_INFO, 'dp_model': DP_MODEL_OG_DUCKYPAD}])
    make_connect_run(tmp_path, dp20, _state()).connect_button_click()
    steps = [call for call in dp20.calls if call in {'wait_for_start', 'rtc', 'dump_sd'}]
    assert steps == ['wait_for_start', 'rtc', 'dump_sd']
    pro = FakeGui(scan=[PRO_INFO], drive=str(TREES / 'pro_typical'))
    make_connect_run(tmp_path, pro, _state()).connect_button_click()
    assert 'rtc' in pro.calls
    assert 'wait_for_start' not in pro.calls


def test_connect_modules_do_not_load_tk() -> None:
    r = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys; from dpconfig.service_layer import connect_flow, ui_ports; sys.exit('tkinter' in sys.modules)",
        ],
        cwd=REPO / 'src',
        check=False,
    )
    assert r.returncode == 0
