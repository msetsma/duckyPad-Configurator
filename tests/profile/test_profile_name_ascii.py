"""B180 (fixed): the Pro does not load a profile whose name is not printable ASCII, so Save refuses it.

Found on the owner's Pro (fw 3.3.5): a Save of ``DPTEST ü`` wrote the folder and its ``profile_info.txt`` line
and ended "Done!", but the pad skipped the profile. New, Duplicate and Rename already keep only printable ASCII
(``profile_store.clean_input``); a name loaded from a device, a backup, an import or a folder keeps its letters,
so Save refuses it before it writes anything, like a name that is too long (B105).
"""

from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import GuiStub, make_save_run

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_names import find_non_ascii_names
from dpconfig.service_layer import file_sync, save_flow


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


def test_find_non_ascii_names() -> None:
    names = ['Main', 'DPTEST ü', 'Café', 'tab\there', 'a~b !', '日本']
    assert find_non_ascii_names(names) == ('DPTEST ü', 'Café', 'tab\there', '日本')


def test_text_lists_the_names() -> None:
    assert save_flow.non_ascii_names_text(['Café']) == (
        'A duckyPad does not load a profile whose name has letters or signs outside plain English '
        '(A to Z, digits, spaces and common punctuation):\n'
        '- Café\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        'Rename it, then Save again.'
    )
    assert 'Rename them, then Save again.' in save_flow.non_ascii_names_text(['Café', 'ü'])


@pytest.mark.parametrize('device_type', MODELS, ids=MODEL_IDS)
def test_save_refuses_a_non_ascii_name_before_any_write(tmp_path: Path, device_type: int) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    profiles = [_profile('Main'), _profile('DPTEST ü')]
    state = make_session(device=_device(device_type), profiles=profiles, root_path=str(target))
    make_save_run(tmp_path, gui, state).save_click()
    assert gui.errors == [save_flow.non_ascii_names_text(['DPTEST ü'])]
    assert gui.events == ['Save cancelled']
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'backups').exists()
    assert [profile.name for profile in state.profiles] == ['Main', 'DPTEST ü']


def test_save_writes_an_ascii_name_with_punctuation(tmp_path: Path) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    gui = GuiStub()
    device = _device(DP_MODEL_DUCKYPAD_PRO)
    state = make_session(device=device, profiles=[_profile('a~b !(c)')], root_path=str(target))
    make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
