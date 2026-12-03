"""B120 (fixed): a profile name does not end in a dot or a space, which Windows and the card's FAT drop.

New, Duplicate, Rename and Import drop them. The load keeps the name it finds, with the
folder the card has for it, and Save refuses such a name before it writes anything.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_app_state, make_session
from profile_list_fakes import FakeProfileDialogs, FakeProfileView, make_profile_list_ports
from save_fakes import GuiStub, make_save_run

from dpconfig.adapters import profile_store
from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_names import find_untrimmed_names, folder_key, same_folder
from dpconfig.entrypoints.tk import profile_list_flow
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.service_layer import file_sync, save_flow
from dpconfig.service_layer.ui_ports import ProfileListPorts


ProfileEdit = Callable[[AppState, ProfileListPorts], None]


def _profile(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        ('Work.', 'Work'),
        ('Work. ', 'Work'),
        ('Work . . ', 'Work'),
        ('v1.2', 'v1.2'),
        ('.hidden', '.hidden'),
        ('. ..', ''),
        ('abcdefghijklmn.xyz', 'abcdefghijklmn'),
    ],
)
def test_clean_input_drops_dots_and_spaces_at_the_end(raw: str, expected: str) -> None:
    """After the cut at 15, which may leave a dot at the end."""
    assert clean_input(raw, MAX_PROFILE_NAME_LEN) == expected


def test_key_names_keep_their_dots() -> None:
    assert clean_input('Wait...', 7, is_filename=False) == 'Wait...'


@pytest.mark.parametrize(
    ('edit', 'typed', 'names'),
    [
        (profile_list_flow.add_profile, 'New. ', ['Work', 'New', 'Home']),
        (profile_list_flow.add_profile, '...', ['Work', 'Home']),
        (profile_list_flow.add_profile, 'home.', ['Work', 'Home']),
        (profile_list_flow.duplicate_selected, 'Copy.', ['Work', 'Copy', 'Home']),
        (profile_list_flow.duplicate_selected, 'Work.', ['Work', 'Home']),
        (profile_list_flow.duplicate_selected, '. .', ['Work', 'Home']),
        (profile_list_flow.rename_selected, 'Job. .', ['Job', 'Home']),
        (profile_list_flow.rename_selected, 'Work.', ['Work', 'Home']),
        (profile_list_flow.rename_selected, 'Home.', ['Work', 'Home']),
        (profile_list_flow.rename_selected, ' . ', ['Work', 'Home']),
    ],
)
def test_typed_name(edit: ProfileEdit, typed: str, names: list[str]) -> None:
    state = make_app_state(profiles=[_profile('Work'), _profile('Home')])
    view = FakeProfileView(state, [0], dim=False, upper=False, lower=False, kd=False)
    ports, _ = make_profile_list_ports(view, FakeProfileDialogs(strings=[typed]))
    edit(state, ports)
    assert [profile.name for profile in state.session.profiles] == names


def test_rename_with_the_text_left_as_it_is_fixes_a_loaded_name() -> None:
    state = make_app_state(profiles=[_profile('Work.')])
    view = FakeProfileView(state, [0], dim=False, upper=False, lower=False, kd=False)
    ports, _ = make_profile_list_ports(view, FakeProfileDialogs(strings=['Work.']))
    profile_list_flow.rename_selected(state, ports)
    assert [profile.name for profile in state.session.profiles] == ['Work']


@pytest.mark.parametrize(
    ('name', 'names', 'errors'),
    [
        ('Work. ', ['Home', 'Work'], []),
        ('home.', ['Home'], [save_flow.IMPORT_CLASH_TEXT.format(name='home')]),
        ('. .', ['Home'], [save_flow.IMPORT_NO_NAME_TEXT]),
    ],
)
def test_import(tmp_path: Path, name: str, names: list[str], errors: list[str]) -> None:
    gui = GuiStub(open_path='p.zip')
    state = make_session(profiles=[_profile('Home')])
    run = make_save_run(tmp_path, gui, state, import_zip=lambda zip_path, temp_dir: _profile(name))
    save_flow.import_profile(state, run.ports)
    assert [profile.name for profile in state.profiles] == names
    assert gui.errors == errors


def test_find_untrimmed_names() -> None:
    assert find_untrimmed_names(['Work', 'Work.', 'A ', '.a', 'v1.2', '...']) == ('Work.', 'A ', '...')


def test_text_shows_the_end_of_each_name() -> None:
    assert save_flow.untrimmed_names_text(['Work. ']) == (
        'A profile name must not end in a dot or a space, because the SD card drops them from the folder name:\n'
        '- "Work. "\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        'Rename it, then Save again.'
    )
    assert 'Rename them, then Save again.' in save_flow.untrimmed_names_text(['A.', 'B.'])


@pytest.mark.parametrize('connection', ['local_dir', 'usbmsc', 'hidmsg'])
@pytest.mark.parametrize('device_type', [DP_MODEL_OG_DUCKYPAD, DP_MODEL_DUCKYPAD_PRO], ids=['2020', 'pro'])
def test_save_refuses_before_any_write(tmp_path: Path, device_type: int, connection: str) -> None:
    target = tmp_path / 'target'
    target.mkdir()
    device = DuckyPadDevice()
    device.device_type = device_type
    device.connection_type = getattr(device, connection)
    gui = GuiStub()
    state = make_session(device=device, profiles=[_profile('Main'), _profile('Work.')], root_path=str(target))
    make_save_run(tmp_path, gui, state).save_click()
    assert gui.errors == [save_flow.untrimmed_names_text(['Work.'])]
    assert gui.events == ['Save cancelled']
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'backups').exists()
    assert [profile.name for profile in state.profiles] == ['Main', 'Work.']


def _write(root: Path, files: dict[str, str]) -> str:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode())
    return str(root)


@pytest.mark.parametrize('listed', ['Work.', 'Work. .', 'work'])
def test_listed_name_finds_the_folder_the_card_has_for_it(tmp_path: Path, listed: str) -> None:
    """The profile keeps its name, its folder is loaded (not protected), and the user can rename it and save."""
    key = {'profile_Work/key1.txt': 'STRING x', 'profile_Work/key1.dsb': 'old'}
    root = _write(
        tmp_path / 'device', {'profile_info.txt': f'1 {listed}\n', 'profile_Work/config.txt': 'z1 a\n', **key}
    )
    tree = profile_store.load_tree(root, is_dir_for_dp24=True)
    assert [profile.name for profile in tree.profiles] == [listed]
    assert tree.profiles[0].keylist[0] is not None
    assert tree.report.is_empty
    device = DuckyPadDevice()
    device.device_type, device.connection_type = DP_MODEL_DUCKYPAD_PRO, device.local_dir
    gui = GuiStub()
    tree.profiles[0].name = 'Work'
    state = make_session(device=device, profiles=tree.profiles, root_path=root)
    make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).save_click()
    assert gui.events[-1] == 'Done!'
    assert (tmp_path / 'device' / 'profile_info.txt').read_bytes() == b'1 Work\n'
    assert (tmp_path / 'device' / 'profile_Work' / 'key1.txt').read_bytes() == b'STRING x'


def test_one_folder_belongs_to_one_profile_and_the_exact_name_comes_first(tmp_path: Path) -> None:
    files = {'profile_info.txt': '1 Work.\n2 Work\n3 Gone.\n', 'profile_Work/config.txt': 'z1 a\n'}
    tree = profile_store.load_tree(_write(tmp_path, files), is_dir_for_dp24=True)
    assert [profile.name for profile in tree.profiles] == ['Work']


def test_two_listed_spellings_load_one_folder_once(tmp_path: Path) -> None:
    """Neither is the exact name: the first one listed gets the folder, and the keys are not loaded twice."""
    files = {'profile_info.txt': '1 Work.\n2 work\n', 'profile_Work/config.txt': 'z1 a\n'}
    tree = profile_store.load_tree(_write(tmp_path, files), is_dir_for_dp24=True)
    assert [profile.name for profile in tree.profiles] == ['Work.']


def test_save_of_a_rename_in_case_keeps_protecting_the_skipped_files(tmp_path: Path) -> None:
    """B4, B118: ``save_click`` tells the load report that the folder has another name now."""
    files = {
        'profile_info.txt': '1 work\n',
        'profile_work/config.txt': 'z1 a\n',
        'profile_work/key1.txt': 'STRING x',
        'profile_work/key9.txt': 'STRING not loaded',
    }
    root = _write(tmp_path / 'device', files)
    tree = profile_store.load_tree(root, is_dir_for_dp24=True)
    device = DuckyPadDevice()
    device.device_type, device.connection_type = DP_MODEL_DUCKYPAD_PRO, device.local_dir
    tree.profiles[0].name = 'Work'
    state = make_session(device=device, profiles=tree.profiles, root_path=root)
    state.skipped_on_load.loaded(tree.report)
    assert tree.report.protected_paths == {'profile_work/key9.txt'}
    run = make_save_run(tmp_path, GuiStub(), state, apply_sync=file_sync.apply_sync)
    run.save_click()
    assert state.skipped_on_load.report.protected_paths == {'profile_Work/key9.txt'}
    run.save_click()
    assert (tmp_path / 'device' / 'profile_Work' / 'key9.txt').read_bytes() == b'STRING not loaded'


def test_folder_key_joins_only_what_every_code_page_joins() -> None:
    assert folder_key('profile_Work. .') == folder_key('PROFILE_work')
    assert folder_key('É') != folder_key('é')
    assert same_folder('a.', ['a', 'A']) is None
    assert same_folder('A', ['a', 'A']) == 'A'
    assert same_folder('b', ['a', 'A']) is None
