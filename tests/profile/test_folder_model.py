"""dpc-7yv: the model a folder says it is for, read once for Open folder, pad copies and Connect's card."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run
from profile_support import TREES, make_dp_type, make_setting

from dpconfig.adapters import profile_store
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
    ('name', 'tree', 'answer'),
    [
        (f'{PRO_BACKUP}_device_before_save', 'dp20_typical', False),
        (f'{DP20_BACKUP}_3_device_before_save', 'pro_typical', True),
    ],
    ids=['2020 files in a Pro name', 'Pro files in a 2020 name'],
)
def test_the_device_copy_next_to_a_backup_asks_its_model(tmp_path: Path, name: str, tree: str, answer: bool) -> None:
    """An older version's cross-model Save left the other model's files under that name, so Open folder asks."""
    gui = FakeGui(yes_no=[answer])
    state = _open(tmp_path, _named(tmp_path, name, tree), gui)
    assert gui.asked == ['Which duckyPad model was this backup made from?']
    assert (state.device.device_type, _errors(gui)) == (DP_MODEL_DUCKYPAD_PRO if answer else DP_MODEL_OG_DUCKYPAD, [])


@pytest.mark.parametrize(
    'name', ['duckyPad_backup_mine', 'duckyPad_Pro_backup_2026-12-10', 'duckyPad_backup_2026-12-10T08-00-00x']
)
def test_a_name_the_app_never_writes_is_no_sign(tmp_path: Path, name: str) -> None:
    gui = FakeGui(yes_no=[True])
    state = _open(tmp_path, _named(tmp_path, name, 'pro_typical'), gui)
    assert (gui.asked, state.device.device_type) == (
        ['Which duckyPad model was this backup made from?'],
        DP_MODEL_DUCKYPAD_PRO,
    )


def _spellings(tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """``.`` from inside, ``sub/..``, and the name in other case where the file system ignores case."""
    (folder / 'sub').mkdir()
    monkeypatch.chdir(folder)
    spelled = ['.', str(folder / 'sub' / '..')]
    other_case = folder.with_name(folder.name.upper())
    if other_case.exists():
        spelled.append(str(other_case))
    return spelled


def test_the_name_is_read_from_the_folder_however_its_path_is_spelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')
    for spelled in _spellings(tmp_path, folder, monkeypatch):
        gui = FakeGui()
        state = _open(tmp_path, Path(spelled), gui)
        assert (spelled, gui.asked, state.device.device_type) == (spelled, [], DP_MODEL_OG_DUCKYPAD)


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
    assert ('its name says so' in error, 'rename' in error) == (True, True)
    assert state.root_path == 'E:/'


def test_a_pro_drive_with_a_2020_pad_json_names_it_and_says_to_remove_it(tmp_path: Path) -> None:
    """A whole 2020 pad copy copied onto a Pro's card: Connect to that Pro names the pad.json to remove."""
    state = _state(DP_MODEL_DUCKYPAD_PRO)
    gui = FakeGui()
    run = make_connect_run(tmp_path, gui, state)
    drive = _pad_copy(tmp_path, '2020', 'pro_typical', serial=None)
    assert connect_flow.select_root_folder(state, run.ports, str(drive)) is False
    [error] = _errors(gui)
    assert str(drive / 'pad.json') in error
    assert 'remove' in error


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


def test_a_link_to_a_backup_reads_the_backups_name(tmp_path: Path) -> None:
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')
    link = tmp_path / 'mine'
    try:
        link.symlink_to(folder, target_is_directory=True)
    except OSError as e:
        pytest.skip(f'no symlinks here: {e}')
    sign = profile_store.folder_model(str(link))
    assert sign is not None
    assert (sign.model, sign.by_name) == (DP_MODEL_OG_DUCKYPAD, True)


def test_a_folder_that_is_not_there_says_nothing(tmp_path: Path) -> None:
    assert profile_store.folder_model(str(tmp_path / 'gone' / DP20_BACKUP / '..' / 'x')) is None


@pytest.mark.parametrize('line', ['x16 1', 'ab 16', 'dr 16', 'SWCOLOR_16 1 2 3'])
def test_every_kind_of_key_16_line_is_named_on_the_card_and_in_a_folder(tmp_path: Path, line: str) -> None:
    """dpc-7yv: a line that is not z16 also makes key 16; the texts name every such line form, and say "key 16"."""
    card = tmp_path / 'hid_dump'
    shutil.copytree(TREES / 'dp20_typical', card)
    with (card / 'profile_Default' / 'config.txt').open('a', encoding='utf-8') as f:
        f.write(f'{line}\n')
    gui = FakeGui(scan=[DP20_INFO])
    make_connect_run(tmp_path, gui, _state(), hid_dump_path=str(card)).connect_button_click()
    folder = _named(tmp_path, 'plain', 'dp20_typical')
    shutil.copy(card / 'profile_Default' / 'config.txt', folder / 'profile_Default' / 'config.txt')
    gui2 = FakeGui(yes_no=[False])
    _open(tmp_path / 'other', folder, gui2)
    for [error] in (_errors(gui), _errors(gui2)):
        assert 'key 16' in error
        assert all(form in error for form in ('z16', 'x16', 'ab 16', 'dr 16', 'SWCOLOR_16'))
        assert 'has z16' not in error


def test_a_parent_that_cannot_be_listed_still_reads_the_resolved_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')
    (folder / 'sub').mkdir()

    def refuse(self: Path) -> Iterator[Path]:
        raise PermissionError(13, 'denied', str(self))

    monkeypatch.setattr(Path, 'iterdir', refuse)
    sign = profile_store.folder_model(str(folder / 'sub' / '..'))
    assert sign is not None
    assert sign.model == DP_MODEL_OG_DUCKYPAD
