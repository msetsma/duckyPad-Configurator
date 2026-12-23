"""dpc-7yv: the model a folder says it is for, read once for Open folder, pad copies and Connect's card."""

import shutil
from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run
from profile_support import TREES, make_dp_type, make_setting

from dpconfig.adapters.pad_copy_store import PadCopyStore, PadModel
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.service_layer import connect_flow
from dpconfig.service_layer.session import Session


DP20_BACKUP = 'duckyPad_backup_2026-12-10T08-00-00'
PRO_BACKUP = 'duckyPad_Pro_backup_2026-12-10T08-00-00'
SERIAL = '000000A1'
DP20_INFO = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'NEW20', 'hid_path': b'dp20', 'fw_version': '3.0.4'}


def _state(model: int = DP_MODEL_DUCKYPAD_PRO) -> Session:
    device = make_dp_type(model)
    device.connection_type = device.usbmsc
    state = make_session(device=device, settings=make_setting(), root_path='E:/')
    state.mark_saved()
    return state


def _named(tmp_path: Path, name: str, tree: str) -> Path:
    folder = tmp_path / 'from' / name
    shutil.copytree(TREES / tree, folder)
    return folder


def _pad_copy(tmp_path: Path, model: PadModel, tree: str, serial: str | None = SERIAL) -> Path:
    copy = PadCopyStore(tmp_path / 'library').create(model, serial=serial)
    shutil.copytree(TREES / tree, copy.folder, dirs_exist_ok=True)
    return copy.folder


def _errors(gui: FakeGui) -> list[str]:
    return [call for call in gui.calls if call.startswith('error:')]


def _open(tmp_path: Path, folder: Path, gui: FakeGui, state: Session | None = None) -> Session:
    state = state or _state()
    connect_flow.open_folder(state, make_connect_run(tmp_path, gui, state).ports, str(folder))
    return state


@pytest.mark.parametrize(
    ('name', 'tree', 'model'),
    [
        (f'{DP20_BACKUP}_device_before_save', 'dp20_typical', DP_MODEL_OG_DUCKYPAD),
        (f'{PRO_BACKUP}_3_device_before_save', 'pro_typical', DP_MODEL_DUCKYPAD_PRO),
    ],
    ids=['2020', 'pro'],
)
def test_the_device_copy_next_to_a_backup_tells_its_model(tmp_path: Path, name: str, tree: str, model: int) -> None:
    """Save copies the target there, and the target is the model the backup's name tells, so nothing is asked."""
    gui = FakeGui()
    state = _open(tmp_path, _named(tmp_path, name, tree), gui)
    assert (gui.asked, state.device.device_type) == ([], model)


@pytest.mark.parametrize(('model', 'serial'), [('2020', SERIAL), ('pro', SERIAL), ('2020', None), ('pro', None)])
def test_a_pad_copy_folder_tells_its_model(tmp_path: Path, model: PadModel, serial: str | None) -> None:
    """A linked copy by its name and its pad.json, an unlinked one (``new-1``) by its pad.json alone."""
    tree = 'pro_typical' if model == 'pro' else 'dp20_typical'
    gui = FakeGui()
    state = _open(tmp_path, _pad_copy(tmp_path, model, tree, serial), gui)
    assert gui.asked == []
    assert state.device.device_type == (DP_MODEL_DUCKYPAD_PRO if model == 'pro' else DP_MODEL_OG_DUCKYPAD)


def test_a_name_and_pad_json_that_disagree_are_refused_and_both_named(tmp_path: Path) -> None:
    folder = _pad_copy(tmp_path, '2020', 'dp20_typical')
    folder = folder.rename(folder.with_name(f'pro-{SERIAL}'))
    gui = FakeGui()
    state = _open(tmp_path, folder, gui)
    [error] = _errors(gui)
    assert all(part in error for part in ('pad.json', 'its name', 'duckyPad Pro', 'duckyPad 2020'))
    assert (gui.asked, state.root_path, gui.display) == ([], 'E:/', OLD_DISPLAY)


def test_a_folder_of_the_other_model_is_refused_when_the_target_is_known(tmp_path: Path) -> None:
    """A pad copy reload, or push's ``--to-folder``: the target's model is set, and the name tells the other."""
    state = _state(DP_MODEL_OG_DUCKYPAD)
    gui = FakeGui()
    run = make_connect_run(tmp_path, gui, state)
    folder = _named(tmp_path, PRO_BACKUP, 'dp20_typical')
    assert connect_flow.select_root_folder(state, run.ports, str(folder)) is False
    [error] = _errors(gui)
    assert 'is for a duckyPad Pro, and the target is a duckyPad 2020' in error
    assert state.root_path == 'E:/'


def test_a_pro_tree_in_a_2020_pad_copy_names_its_pad_json(tmp_path: Path) -> None:
    """dpc-7yv: a pull that made an unlinked copy's pad.json say 2020 over a Pro's files; pad.json is what to fix."""
    state = _state(DP_MODEL_OG_DUCKYPAD)
    gui = FakeGui()
    run = make_connect_run(tmp_path, gui, state)
    folder = _pad_copy(tmp_path, '2020', 'pro_typical', serial=None)
    assert connect_flow.select_root_folder(state, run.ports, str(folder)) is False
    [error] = _errors(gui)
    assert 'for a duckyPad Pro, not a duckyPad 2020' in error
    assert str(folder / 'pad.json') in error


def _card_with_key_16(tmp_path: Path) -> Path:
    card = tmp_path / 'hid_dump'
    shutil.copytree(TREES / 'dp20_typical', card)
    with (card / 'profile_Default' / 'config.txt').open('a', encoding='utf-8') as f:
        f.write('z16 Extra\n')
    (card / 'profile_Default' / 'key16.txt').write_text('STRING extra\n', encoding='utf-8')
    return card


def test_a_2020_card_with_a_pros_key_says_what_to_remove_on_the_card(tmp_path: Path) -> None:
    """dpc-7yv: Connect refuses the card and says which line to remove with a card reader, not "open as a Pro"."""
    state = _state()
    gui = FakeGui(scan=[DP20_INFO])
    run = make_connect_run(tmp_path, gui, state, hid_dump_path=str(_card_with_key_16(tmp_path)))
    run.connect_button_click()
    [error] = _errors(gui)
    assert 'SD card' in error
    assert 'z16' in error
    assert 'profile_Default' in error
    assert 'card reader' in error
    assert 'Open them as a duckyPad Pro' not in error
    assert state.root_path == 'E:/'
