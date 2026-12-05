"""F2: ``connect_flow.open_folder`` loads a local folder with Connect's guards, without the scan.

The real flow runs over the ``connect_fakes`` port fakes; nothing talks to a device.
"""

from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run
from profile_support import TREES, make_dp_type, make_setting

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import connect_flow
from dpconfig.service_layer.connect_prompts import UNSAVED_TEXT, UNSAVED_TITLE
from dpconfig.service_layer.session import Session


OLD_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'OLD', 'hid_path': b'old'}
QUESTION = f'warning:{UNSAVED_TITLE}:{UNSAVED_TEXT}'
PRO = str(TREES / 'pro_typical')


def _connected(*, edited: bool) -> Session:
    device = make_dp_type(DP_MODEL_DUCKYPAD_PRO)
    device.connection_type = device.usbmsc
    device.info_dict = OLD_INFO
    state = make_session(device=device, settings=make_setting(), root_path='E:/')
    state.mark_saved()
    if edited:
        state.profiles.append(dp_profile())
    return state


def _no_scan() -> None:
    raise AssertionError('open_folder never scans')


def test_a_given_path_loads_without_the_folder_dialog(tmp_path: Path) -> None:
    """The device is forgotten: a local folder, both model questions asked, the tree loaded."""
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[True, True], folder='never asked')
    run = make_connect_run(tmp_path, gui, state, scan=_no_scan)
    connect_flow.open_folder(state, run.ports, PRO)
    device = state.device
    assert (device.device_type, device.connection_type, device.info_dict) == (device.dp24, device.local_dir, None)
    assert state.root_path == PRO
    assert [p.name for p in state.profiles] == ['Coding', 'Media', 'Gaming']
    assert len(gui.asked) == 2
    assert gui.display == f'Selected: {PRO}'
    assert state.has_unsaved_changes() is False


def test_no_path_asks_for_a_folder_and_cancel_keeps_the_target(tmp_path: Path) -> None:
    """B6: a cancelled folder dialog puts the previous device and model back."""
    state = _connected(edited=False)
    profiles = state.profiles
    gui = FakeGui(folder='')
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports)
    device = state.device
    assert (device.device_type, device.connection_type, device.info_dict) == (device.dp24, device.usbmsc, OLD_INFO)
    assert (state.profiles, state.root_path) == (profiles, 'E:/')
    assert gui.display == OLD_DISPLAY


def test_unsaved_changes_ask_first_and_no_changes_nothing(tmp_path: Path) -> None:
    """B142: with unsaved changes it asks before the folder dialog; No keeps the edits."""
    state = _connected(edited=True)
    gui = FakeGui(replace_answers=[False])
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, PRO)
    assert gui.calls == [QUESTION]
    assert state.root_path == 'E:/'
    assert state.has_unsaved_changes() is True


def test_a_folder_that_fails_to_load_keeps_the_target(tmp_path: Path) -> None:
    """The error, then the previous target and its encoder panel back (B6)."""
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[True, True])
    missing = str(tmp_path / 'missing')
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, missing)
    assert [call.split(':')[0] for call in gui.calls] == ['show_relf', 'error', 'show_relf']
    assert state.root_path == 'E:/'
    assert state.device.connection_type == state.device.usbmsc


class _GoneGui(FakeGui):
    """A UI that answers the first ``answered`` Yes/No choices, then is gone (the core's bridge raises)."""

    def __init__(self, answered: int) -> None:
        super().__init__(yes_no=[True] * answered)

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        if not self.yes_no:
            raise connect_flow.ChoiceUnansweredError
        return super().askyesno(title, message)


@pytest.mark.parametrize('answered', [0, 1], ids=['made_from', 'use_on'])
def test_a_model_choice_without_an_answer_keeps_the_target(tmp_path: Path, answered: int) -> None:
    """No would mean the duckyPad 2020, so no answer cancels the load: the previous target stays (B6)."""
    state = _connected(edited=False)
    state.device.device_type = state.device.unknown  # so the use-on question is asked too
    profiles = state.profiles
    gui = _GoneGui(answered)
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, PRO)
    assert (state.profiles, state.root_path) == (profiles, 'E:/')
    assert (state.device.device_type, state.device.connection_type) == (state.device.unknown, state.device.usbmsc)
    assert gui.display == OLD_DISPLAY
