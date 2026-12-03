"""B142: Connect asks before it replaces a model with unsaved changes, before the scan."""

import tkinter
from dataclasses import replace
from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run
from profile_support import TREES, make_dp_type, make_setting
from save_fakes import GuiStub, make_save_run

from dpconfig.adapters import profile_store, profile_transfer
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import save_flow
from dpconfig.service_layer.connect_prompts import UNSAVED_TEXT, UNSAVED_TITLE
from dpconfig.service_layer.model_snapshot import take_snapshot
from dpconfig.service_layer.session import Session


PRO_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'NEWPRO', 'hid_path': b'pro', 'fw_version': '3.0.0'}
OLD_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'OLD', 'hid_path': b'old'}
QUESTION = f'warning:{UNSAVED_TITLE}:{UNSAVED_TEXT}'


def _edited() -> Session:
    """A connected Pro whose model has one profile more than the last load."""
    device = make_dp_type(DP_MODEL_DUCKYPAD_PRO)
    device.connection_type = device.usbmsc
    device.info_dict = OLD_INFO
    state = make_session(device=device, settings=make_setting(), root_path='E:/')
    state.mark_saved()
    state.profiles.append(dp_profile())
    return state


def _pro_found(*, replace_answers: list[bool]) -> FakeGui:
    return FakeGui(scan=[PRO_INFO], drive=str(TREES / 'pro_typical'), replace_answers=replace_answers)


def test_no_leaves_everything_as_it_was(tmp_path: Path) -> None:
    """No scan, no device call, no grid or status change."""
    state = _edited()
    profiles, saved = state.profiles, state.saved
    gui = _pro_found(replace_answers=[False])

    def scan() -> None:
        raise AssertionError('scanned')

    make_connect_run(tmp_path, gui, state, scan=scan).connect_button_click()
    assert gui.calls == [QUESTION]
    assert gui.shown == [OLD_DISPLAY]
    assert (state.profiles, state.saved, state.root_path) == (profiles, saved, 'E:/')
    device = state.device
    assert (device.device_type, device.connection_type, device.info_dict) == (device.dp24, device.usbmsc, OLD_INFO)
    assert state.has_unsaved_changes() is True


def test_yes_asks_once_then_connects(tmp_path: Path) -> None:
    state = _edited()
    gui = _pro_found(replace_answers=[True])
    make_connect_run(tmp_path, gui, state).connect_button_click()
    assert gui.calls[0] == QUESTION
    assert gui.calls.count(QUESTION) == 1
    assert state.root_path == str(TREES / 'pro_typical')
    assert state.has_unsaved_changes() is False


def test_the_question_also_comes_before_a_local_folder(tmp_path: Path) -> None:
    state = _edited()
    gui = FakeGui(
        scan=[], ok_cancel=[True], folder=str(TREES / 'pro_typical'), yes_no=[True, True], replace_answers=[True]
    )
    make_connect_run(tmp_path, gui, state).connect_button_click()
    assert gui.calls.count(QUESTION) == 1
    assert state.root_path == str(TREES / 'pro_typical')


def test_yes_and_a_failed_connect_keep_the_edits_unsaved(tmp_path: Path) -> None:
    state = _edited()
    gui = FakeGui(scan=[PRO_INFO], drive=None, replace_answers=[True])
    make_connect_run(tmp_path, gui, state).connect_button_click()
    assert len(state.profiles) == 1
    assert state.has_unsaved_changes() is True


@pytest.mark.parametrize('is_loaded', [True, False])
def test_without_unsaved_changes_there_is_no_question(tmp_path: Path, *, is_loaded: bool) -> None:
    state = make_session(settings=make_setting())
    if is_loaded:
        state.mark_saved()
    gui = _pro_found(replace_answers=[])
    make_connect_run(tmp_path, gui, state).connect_button_click()
    assert QUESTION not in gui.calls
    assert state.root_path == str(TREES / 'pro_typical')


@pytest.mark.parametrize('answer', [True, False])
def test_a_check_that_fails_asks_and_yes_still_connects(tmp_path: Path, *, answer: bool) -> None:
    """A colour above 255 in config.txt makes the key redraw raise when a queued edit is stored."""
    state = make_session(settings=make_setting())
    state.mark_saved()
    gui = _pro_found(replace_answers=[answer])

    def failing_check() -> bool:
        raise tkinter.TclError('invalid color name')

    run = make_connect_run(tmp_path, gui, state, has_unsaved_changes=failing_check)
    ports = replace(run.ports, grid_errors=(tkinter.TclError,))
    replace(run, ports=ports).connect_button_click()
    assert gui.calls[0] == QUESTION
    assert (state.root_path != '') is answer


def test_a_2020s_edits_survive_connect_through_export_and_import(tmp_path: Path) -> None:
    """What ``save_flow.MIRROR_GONE_TEXT`` tells the user to do when the 2020's mirror is gone."""
    loaded = profile_store.load_tree(str(TREES / 'dp20_typical'), is_dir_for_dp24=False)
    state = make_session(device=make_dp_type(DP_MODEL_OG_DUCKYPAD), profiles=loaded.profiles)
    state.root_path = str(tmp_path / 'gone')
    key = next(key for key in state.profiles[0].keylist if key is not None)
    key.script = 'STRING edited\n'
    edited = take_snapshot(state.profiles[:1], state.settings)
    run = make_save_run(tmp_path, GuiStub(), state)
    assert save_flow.save_profile_to_temp_dir(state, run.ports, make_dp_type(DP_MODEL_DUCKYPAD_PRO)) is True
    profile_transfer.zip_profiles(state.profiles, [0], str(tmp_path))
    [archive] = tmp_path.glob('duckyPad_Profile_*.zip')
    imported = profile_transfer.import_profile_zip(str(archive), str(tmp_path / 'import'))
    assert take_snapshot([imported], state.settings) == edited
