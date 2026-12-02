"""B103 (fixed): a duckyPad 2020 loads profile numbers 1 to 31 only, so the app stops there on a 2020 target.

New and Duplicate do nothing at the limit, Import shows an error before its file dialog, and Save refuses a model
with more profiles before it writes anything. B106 (fixed): a Pro loads numbers 1 to 63 only, so a Pro and an
unknown model stop at 63. The loader still reads number 64 (B3), so a profile saved there is not lost.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_app_state, make_session
from profile_list_fakes import FakeProfileDialogs, FakeProfileView, make_profile_list_ports
from save_fakes import GuiStub, make_save_run

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT_DP20, MAX_PROFILE_COUNT_PRO
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.entrypoints.tk import profile_list_flow
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.service_layer import file_sync, save_flow
from dpconfig.service_layer.ui_ports import ProfileListPorts


ProfileEdit = Callable[[AppState, ProfileListPorts], None]
UNKNOWN_MODEL = DuckyPadDevice().unknown
CONNECTIONS = ['hidmsg', 'local_dir']
EDITS = [profile_list_flow.add_profile, profile_list_flow.duplicate_selected]


def _profile(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


def _profiles(count: int) -> list[dp_profile]:
    return [_profile(f'P{index}') for index in range(count)]


def _device(device_type: int, connection: str = 'local_dir') -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.device_type = device_type
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    return device


@pytest.mark.parametrize(
    ('device_type', 'limit'), [(DP_MODEL_OG_DUCKYPAD, 31), (DP_MODEL_DUCKYPAD_PRO, 63), (UNKNOWN_MODEL, 63)]
)
def test_limit_per_model(device_type: int, limit: int) -> None:
    assert max_profile_count(device_type) == limit


@pytest.mark.parametrize('edit', EDITS, ids=['new', 'duplicate'])
@pytest.mark.parametrize(('before', 'after'), [(30, 31), (31, 31), (40, 40)])
def test_new_and_duplicate_stop_at_31_on_a_2020(edit: ProfileEdit, before: int, after: int) -> None:
    state = make_app_state(device=_device(DP_MODEL_OG_DUCKYPAD), profiles=_profiles(before))
    view = FakeProfileView(state, [0], dim=False, upper=False, lower=False, kd=False)
    dialogs = FakeProfileDialogs(strings=['Extra'])
    ports, _ = make_profile_list_ports(view, dialogs)
    edit(state, ports)
    assert len(state.session.profiles) == after
    assert bool(dialogs.calls) == (after > before)


@pytest.mark.parametrize('edit', EDITS, ids=['new', 'duplicate'])
def test_new_and_duplicate_go_past_31_on_a_pro(edit: ProfileEdit) -> None:
    state = make_app_state(device=_device(DP_MODEL_DUCKYPAD_PRO), profiles=_profiles(31))
    view = FakeProfileView(state, [0], dim=False, upper=False, lower=False, kd=False)
    ports, _ = make_profile_list_ports(view, FakeProfileDialogs(strings=['Extra']))
    edit(state, ports)
    assert len(state.session.profiles) == 32


def test_import_stops_at_31_on_a_2020_before_the_file_dialog(tmp_path: Path) -> None:
    gui = GuiStub(open_path='never read')
    state = make_session(device=_device(DP_MODEL_OG_DUCKYPAD), profiles=_profiles(31))
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert len(state.profiles) == 31
    assert gui.errors == ['A duckyPad 2020 holds at most 31 profiles.\n\nRemove one, then import again.']
    assert gui.titles == [('error', 'Error')]


@pytest.mark.parametrize(
    ('device_type', 'count'), [(DP_MODEL_OG_DUCKYPAD, 30), (DP_MODEL_DUCKYPAD_PRO, 31)], ids=['2020', 'pro']
)
def test_import_below_the_limit_opens_the_file_dialog(tmp_path: Path, device_type: int, count: int) -> None:
    gui = GuiStub(open_path='')
    state = make_session(device=_device(device_type), profiles=_profiles(count))
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert gui.errors == []
    assert ('askopenfilename', 'Select a file') in gui.titles


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_save_refuses_32_profiles_on_a_2020_before_any_write(tmp_path: Path, connection: str) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    device = _device(DP_MODEL_OG_DUCKYPAD, connection)
    state = make_session(device=device, profiles=_profiles(32), root_path=str(target))
    make_save_run(tmp_path, gui, state).save_click()
    assert gui.errors == [save_flow.too_many_profiles_text(32, MAX_PROFILE_COUNT_DP20)]
    assert 'Remove 1 profile,' in gui.errors[0]
    assert gui.events == ['Save cancelled']
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'backups').exists()
    assert len(state.profiles) == 32


@pytest.mark.parametrize('device_type', [DP_MODEL_DUCKYPAD_PRO, UNKNOWN_MODEL], ids=['pro', 'unknown'])
def test_b106_save_refuses_a_64th_profile(tmp_path: Path, device_type: int) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    state = make_session(device=_device(device_type), profiles=_profiles(64), root_path=str(target))
    make_save_run(tmp_path, gui, state).save_click()
    assert gui.errors == [save_flow.too_many_profiles_text(64, MAX_PROFILE_COUNT_PRO)]
    assert gui.events == ['Save cancelled']
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'backups').exists()


@pytest.mark.parametrize(
    ('device_type', 'count'),
    [(DP_MODEL_OG_DUCKYPAD, MAX_PROFILE_COUNT_DP20), (DP_MODEL_DUCKYPAD_PRO, 32), (DP_MODEL_DUCKYPAD_PRO, 63)],
)
def test_save_at_the_limit_writes_every_profile(tmp_path: Path, device_type: int, count: int) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    state = make_session(device=_device(device_type), profiles=_profiles(count), root_path=str(target))
    make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
    assert len([path for path in target.iterdir() if path.is_dir()]) == count


def test_texts_count_the_profiles_to_remove() -> None:
    assert 'Remove 9 profiles,' in save_flow.too_many_profiles_text(40, MAX_PROFILE_COUNT_DP20)
    assert save_flow.import_full_text(MAX_PROFILE_COUNT_PRO) == (
        'A duckyPad holds at most 63 profiles.\n\nRemove one, then import again.'
    )
