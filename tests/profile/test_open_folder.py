"""F2: ``connect_flow.open_folder`` loads a local folder with Connect's guards, without the scan.

The real flow runs over the ``connect_fakes`` port fakes; nothing talks to a device.
"""

import shutil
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


def _relf_calls(gui: FakeGui) -> list[str]:
    return [call for call in gui.calls if call.endswith('_relf')]


def _no_scan() -> None:
    raise AssertionError('open_folder never scans')


def test_a_given_path_loads_without_the_folder_dialog(tmp_path: Path) -> None:
    """The device is forgotten: a local folder, the one model question asked, the tree loaded."""
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[True], folder='never asked')
    run = make_connect_run(tmp_path, gui, state, scan=_no_scan)
    connect_flow.open_folder(state, run.ports, PRO)
    device = state.device
    assert (device.device_type, device.connection_type, device.info_dict) == (device.dp24, device.local_dir, None)
    assert state.root_path == PRO
    assert [p.name for p in state.profiles] == ['Coding', 'Media', 'Gaming']
    assert len(gui.asked) == 1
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
    gui = FakeGui(yes_no=[True])
    missing = str(tmp_path / 'missing')
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, missing)
    assert [call.split(':')[0] for call in gui.calls] == ['show_relf', 'error', 'show_relf']
    assert state.root_path == 'E:/'
    assert state.device.connection_type == state.device.usbmsc


@pytest.mark.parametrize(
    ('name', 'tree', 'slot'),
    [
        ('duckyPad_Pro_backup_2026-12-10T08-00-00', 'pro_typical', 3),
        ('duckyPad_backup_2026-12-10T08-00-00', 'dp20_typical', 4),
    ],
    ids=['pro', 'dp20'],
)
def test_a_save_backup_tells_its_model_so_nothing_is_asked(tmp_path: Path, name: str, tree: str, slot: int) -> None:
    """F18 R7: a backup Save named says its model; the 2020 tree's key 4 lands in the Pro's slot 5 in memory.

    dpc-7yv: the folder is used as the model it is for, so the target is that model too.
    """
    folder = tmp_path / 'backups' / name
    shutil.copytree(TREES / tree, folder)
    state = _connected(edited=False)
    gui = FakeGui()
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, str(folder))
    assert gui.asked == []
    expected = state.device.dp24 if tree == 'pro_typical' else state.device.dp20
    assert state.device.device_type == expected
    assert state.root_path == str(folder)
    key = state.profiles[0].keylist[slot]
    assert key is not None
    assert key.index == slot + 1


@pytest.mark.parametrize('name', ['duckyPad_Pro_backup_2026-12-10T08-00-00_device_before_save', 'target'])
def test_any_other_folder_asks_which_model_made_it(tmp_path: Path, name: str) -> None:
    """The copy of the target next to a backup keeps the target's own layout, so it is asked too."""
    folder = tmp_path / name
    shutil.copytree(TREES / 'pro_typical', folder)
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[True])
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, str(folder))
    assert gui.asked == ['Which duckyPad model was this backup made from?']


@pytest.mark.parametrize(('answer', 'tree'), [(True, 'pro_typical'), (False, 'dp20_typical')], ids=['pro', 'dp20'])
def test_the_folder_is_used_as_the_model_it_was_made_for(tmp_path: Path, answer: bool, tree: str) -> None:
    """dpc-7yv: no "use on" question; the target is the model the files are for, and the encoder panel matches."""
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[answer])
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, str(TREES / tree))
    assert state.device.device_type == (state.device.dp24 if answer else state.device.dp20)
    assert _relf_calls(gui)[-1] == ('show_relf' if answer else 'hide_relf')


def test_a_pro_folder_answered_as_a_2020_is_refused_and_keeps_the_target(tmp_path: Path) -> None:
    """dpc-7yv: the Pro tree has keys a 2020 lacks, so "Open as 2020" ends in the load error, nothing loaded."""
    state = _connected(edited=False)
    gui = FakeGui(yes_no=[False])
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, PRO)
    errors = [call for call in gui.calls if call.startswith('error:')]
    assert len(errors) == 1
    assert 'for a duckyPad Pro, not a duckyPad 2020' in errors[0]
    assert (state.root_path, state.device.device_type) == ('E:/', state.device.dp24)


class _GoneGui(FakeGui):
    """A UI that is gone at the first Yes/No choice (the core's bridge raises)."""

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        del title, message, buttons
        raise connect_flow.ChoiceUnansweredError


def test_a_model_choice_without_an_answer_keeps_the_target(tmp_path: Path) -> None:
    """No would mean the duckyPad 2020, so no answer cancels the load: the previous target stays (B6)."""
    state = _connected(edited=False)
    state.device.device_type = state.device.unknown
    profiles = state.profiles
    gui = _GoneGui()
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state, scan=_no_scan).ports, PRO)
    assert (state.profiles, state.root_path) == (profiles, 'E:/')
    assert (state.device.device_type, state.device.connection_type) == (state.device.unknown, state.device.usbmsc)
    assert gui.display == OLD_DISPLAY
