"""B105 (fixed): neither duckyPad loads a profile whose name has 16 or more bytes, so the app stops at 15.

Both firmwares strip the newline of a ``profile_info.txt`` line from the first 16 characters of the name only. New,
Duplicate and Rename cut a name at 15. Save refuses a longer name that came from a device, a backup or an import
before it writes anything; Import takes it, so the user can rename it.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_app_state, make_session
from profile_list_fakes import FakeProfileDialogs, FakeProfileView, make_profile_list_ports
from save_fakes import GuiStub, make_save_run

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_names import find_long_names
from dpconfig.entrypoints.tk import profile_list_flow
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.service_layer import file_sync, save_flow
from dpconfig.service_layer.ui_ports import ProfileListPorts


ProfileEdit = Callable[[AppState, ProfileListPorts], None]
NAME_15 = 'abcdefghijklmno'
NAME_16 = 'abcdefghijklmnop'
MODELS = [DP_MODEL_OG_DUCKYPAD, DP_MODEL_DUCKYPAD_PRO, DuckyPadDevice().unknown]
MODEL_IDS = ['2020', 'pro', 'unknown']


def _profile(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


def _device(device_type: int) -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.device_type = device_type
    device.connection_type = device.local_dir
    return device


def test_find_long_names_counts_utf8_bytes() -> None:
    accented = 'é' * 8
    assert find_long_names([NAME_15, NAME_16, 'é' * 7, accented]) == (NAME_16, accented)


def test_text_lists_the_names() -> None:
    assert save_flow.long_names_text([NAME_16]) == (
        'A duckyPad does not load a profile whose name is longer than 15 characters '
        '(an accented letter counts as 2 or more):\n'
        '- abcdefghijklmnop\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        'Rename it, then Save again.'
    )
    assert 'Rename them, then Save again.' in save_flow.long_names_text([NAME_16, NAME_16 + 'q'])


@pytest.mark.parametrize('device_type', MODELS, ids=MODEL_IDS)
def test_save_refuses_a_16_character_name_before_any_write(tmp_path: Path, device_type: int) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    profiles = [_profile('Main'), _profile(NAME_16)]
    state = make_session(device=_device(device_type), profiles=profiles, root_path=str(target))
    make_save_run(tmp_path, gui, state).save_click()
    assert gui.errors == [save_flow.long_names_text([NAME_16])]
    assert gui.events == ['Save cancelled']
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'backups').exists()
    assert [profile.name for profile in state.profiles] == ['Main', NAME_16]


@pytest.mark.parametrize('device_type', MODELS[:2], ids=MODEL_IDS[:2])
def test_save_writes_a_15_character_name(tmp_path: Path, device_type: int) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    state = make_session(device=_device(device_type), profiles=[_profile(NAME_15)], root_path=str(target))
    make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
    assert (target / f'profile_{NAME_15}' / 'config.txt').is_file()


@pytest.mark.parametrize(
    ('edit', 'names'),
    [
        (profile_list_flow.add_profile, [NAME_16, NAME_15]),
        (profile_list_flow.duplicate_selected, [NAME_16, NAME_15]),
        (profile_list_flow.rename_selected, [NAME_15]),
    ],
    ids=['new', 'duplicate', 'rename'],
)
def test_a_typed_name_is_cut_at_15(edit: ProfileEdit, names: list[str]) -> None:
    """Rename with the old 16-character name left as it is makes it fit."""
    state = make_app_state(profiles=[_profile(NAME_16)])
    view = FakeProfileView(state, [0], dim=False, upper=False, lower=False, kd=False)
    ports, _ = make_profile_list_ports(view, FakeProfileDialogs(strings=[NAME_16]))
    edit(state, ports)
    assert [profile.name for profile in state.session.profiles] == names
