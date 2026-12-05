"""F4: the MCP server's tools on temp-dir trees: compile checks, reads, writes, and every refusal.

Owner decision 2026-12-04: local folders only, never a device. The writes must leave the tree as Save
would write it, never delete a file, and never write into a folder that looks like a mounted duckyPad
drive or into the app's data folder.
"""

import os
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib, profile_store
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, RefusedError, Target, Workspace
from dpconfig.service_layer import compile_service
from dpconfig.service_layer.app_config import ENV_MSC_MOUNTPOINT
from mcp_server.mcp_support import make_workspace, snapshot, write_files


PRO = Target('pad')
DP20 = Target('pad', '2020')
DEFAULT_CONFIG = b'BG_COLOR 84 22 180\n'


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path)


def _tree(ws: Workspace, name: str = 'pad') -> Path:
    return ws.root / name


def _new_profile(ws: Workspace, name: str = 'Work', target: Target = PRO) -> None:
    tree_tools.create_profile(ws, name, target)


def _refused(call: Callable[[], object], *, match: str) -> None:
    with pytest.raises(RefusedError, match=match):
        call()


# --- check_script ---


def test_check_script_ok_reports_the_sizes(ws: Workspace) -> None:
    result = tree_tools.check_script(ws, KeyEdit('STRING hello\nENTER', 'STRING bye'))
    assert result['ok'] is True
    assert result['errors'] == []
    assert result['press_bytes'] > 0
    assert result['release_bytes'] > 0


def test_check_script_error_names_the_script_line(ws: Workspace) -> None:
    result = tree_tools.check_script(ws, KeyEdit('STRING hello\r\nENTER\r\nFOO BAR'))
    assert result['ok'] is False
    assert result['errors'] == [
        {
            'script': 'press',
            'line': 3,
            'message': 'Unknown command or invalid syntax',
            'text': 'Line 3: FOO BAR\nUnknown command or invalid syntax',
        }
    ]


def test_check_script_error_in_the_release_script(ws: Workspace) -> None:
    errors = tree_tools.check_script(ws, KeyEdit('ENTER', 'ENTER\nNOPE'))['errors']
    assert [(e['script'], e['line']) for e in errors] == [('release', 2)]
    assert errors[0]['text'].startswith('Line 2 (release script): NOPE')


def test_check_script_reads_the_tree_user_header(ws: Workspace) -> None:
    write_files(_tree(ws), {'user_header.txt': 'FUN HELLO()\n    STRING hello\nEND_FUN\n'})
    script = 'USE_UH\nHELLO()'
    assert tree_tools.check_script(ws, KeyEdit(script), 'pad')['ok'] is True
    assert tree_tools.check_script(ws, KeyEdit(script))['ok'] is False


def test_check_script_error_in_the_header_names_the_import(ws: Workspace) -> None:
    write_files(_tree(ws), {'user_header.txt': 'FUN BROKEN(\n'})
    (error,) = tree_tools.check_script(ws, KeyEdit('USE_UH\nENTER'), 'pad')['errors']
    assert error['line'] is None
    assert error['imported_from'] == 'USE_UH'
    assert error['imported_line'] == 1


def test_check_script_size_limit_follows_the_model(ws: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compile_service, 'MAX_DSB_SIZE_DP20', 4)
    assert tree_tools.check_script(ws, KeyEdit('STRING hello'))['ok'] is True
    (error,) = tree_tools.check_script(ws, KeyEdit('STRING hello'), model='2020')['errors']
    assert error['message'] == 'A duckyPad 2020 runs compiled scripts of at most 4 bytes.'


# --- create_profile ---


def test_create_profile_starts_a_new_tree(ws: Workspace) -> None:
    result = tree_tools.create_profile(ws, 'Work', PRO)
    assert result == {'number': 1, 'written': ['pad/profile_Work/config.txt', 'pad/profile_info.txt']}
    assert snapshot(_tree(ws)) == {
        'profile_Work': None,
        'profile_Work/config.txt': DEFAULT_CONFIG,
        'profile_info.txt': b'1 Work\n',
    }


def test_create_profile_appends_and_keeps_every_line(ws: Workspace) -> None:
    write_files(_tree(ws), {'profile_info.txt': '1 Home\nnot a profile line\n3 Gone', 'profile_Home/config.txt': ''})
    assert tree_tools.create_profile(ws, 'Work', PRO)['number'] == 4
    assert (_tree(ws) / 'profile_info.txt').read_bytes() == b'1 Home\nnot a profile line\n3 Gone\n4 Work\n'


@pytest.mark.parametrize('name', ['work', 'WORK', 'Work.', 'Home'])
def test_create_profile_refuses_a_taken_name(ws: Workspace, name: str) -> None:
    _new_profile(ws)
    write_files(_tree(ws), {'profile_home/config.txt': ''})
    before = snapshot(ws.root)
    _refused(lambda: tree_tools.create_profile(ws, name, PRO), match='already in|not allowed')
    assert snapshot(ws.root) == before


@pytest.mark.parametrize(
    ('name', 'saved_as'),
    [
        ('a/b', 'ab'),
        ('This name is too long', 'This name is to'),
        ('Dots...', 'Dots'),
        ('Café', 'Caf'),
        (' x', 'x'),
        ('', ''),
    ],
)
def test_create_profile_refuses_a_name_the_app_would_change(ws: Workspace, name: str, saved_as: str) -> None:
    _refused(lambda: tree_tools.create_profile(ws, name, PRO), match=f'would save it as {saved_as!r}')
    assert not _tree(ws).exists()


def test_create_profile_refuses_an_old_layout_tree(ws: Workspace) -> None:
    write_files(_tree(ws), {'profile1_Home/config.txt': ''})
    _refused(lambda: tree_tools.create_profile(ws, 'Work', PRO), match='old layout')


def test_create_profile_keeps_to_the_profile_limit(ws: Workspace) -> None:
    write_files(_tree(ws), {'profile_info.txt': '31 Last\n'})
    _refused(lambda: tree_tools.create_profile(ws, 'Work', DP20), match='up to 31')
    assert tree_tools.create_profile(ws, 'Work', PRO)['number'] == 32


# --- write_key ---


def test_write_key_writes_the_files_save_writes(ws: Workspace) -> None:
    _new_profile(ws)
    edit = KeyEdit('STRING hi\r\nENTER', 'STRING bye', name='Hi', name_line2='there', color='#FF8800', dont_repeat=True)
    result = tree_tools.write_key(ws, 'Work', 3, edit, PRO)
    assert result['ok'] is True
    assert result['written'] == [
        'pad/profile_Work/key3.txt',
        'pad/profile_Work/key3.dsb',
        'pad/profile_Work/key3-release.txt',
        'pad/profile_Work/key3-release.dsb',
        'pad/profile_Work/config.txt',
    ]
    folder = _tree(ws) / 'profile_Work'
    assert (folder / 'key3.txt').read_bytes() == b'STRING hi\nENTER'
    assert (folder / 'config.txt').read_bytes() == b'z3 Hi\nx3 there\ndr 3\nBG_COLOR 84 22 180\nSWCOLOR_3 255 136 0\n'
    assert (folder / 'key3.dsb').read_bytes() == _reference_bytecode('STRING hi\nENTER', dont_repeat=True)


def _reference_bytecode(script: str, *, dont_repeat: bool) -> bytes:
    key = profile_store.dp_key()
    key.script, key.dont_repeat = script, dont_repeat
    settings = dp_global_settings([], ds_stdlib.default_stdlib_code.splitlines())
    return compile_service.compile_key(key, settings)


def test_write_key_leaves_config_alone_when_only_the_script_changes(ws: Workspace) -> None:
    write_files(_tree(ws), {
        'profile_info.txt': '1 Work\n',
        'profile_Work/config.txt': 'z1   Old\r\nBG_COLOR 1 2 3\r\n',
        'profile_Work/key1.txt': 'ENTER',
    })  # fmt: skip
    result = tree_tools.write_key(ws, 'Work', 1, KeyEdit('STRING new'), PRO)
    assert result['written'] == ['pad/profile_Work/key1.txt', 'pad/profile_Work/key1.dsb']
    assert (_tree(ws) / 'profile_Work/config.txt').read_bytes() == b'z1   Old\r\nBG_COLOR 1 2 3\r\n'


def test_write_key_that_does_not_compile_writes_nothing(ws: Workspace) -> None:
    _new_profile(ws)
    tree_tools.write_key(ws, 'Work', 2, KeyEdit('ENTER', name='Old'), PRO)
    before = snapshot(ws.root)
    result = tree_tools.write_key(ws, 'Work', 2, KeyEdit('ENTER\nBROKEN LINE', name='New'), PRO)
    assert result['ok'] is False
    assert result['written'] == []
    assert [(e['script'], e['line']) for e in result['errors']] == [('press', 2)]
    assert snapshot(ws.root) == before


def test_write_key_needs_a_name_for_a_new_key(ws: Workspace) -> None:
    _new_profile(ws)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER'), PRO), match='give a name')
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name=''), PRO), match='cannot be empty')


@pytest.mark.parametrize(
    ('edit', 'match'),
    [
        (KeyEdit(name='TooLongX'), "would save it as 'TooLong'"),
        (KeyEdit(name='a  b'), "would save it as 'a b'"),
        (KeyEdit(name='ok', name_line2=' x'), "would save it as 'x'"),
        (KeyEdit(name='ok', color='red'), 'must be a colour'),
        (KeyEdit(name='ok', color='#12345'), 'must be a colour'),
    ],
)
def test_write_key_refuses_a_bad_label_or_colour(ws: Workspace, edit: KeyEdit, match: str) -> None:
    _new_profile(ws)
    before = snapshot(ws.root)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, edit, PRO), match=match)
    assert snapshot(ws.root) == before


@pytest.mark.parametrize(('key', 'target'), [(0, PRO), (27, PRO), (36, PRO), (69, PRO), (16, DP20), (0, DP20)])
def test_write_key_refuses_a_key_the_model_does_not_have(ws: Workspace, key: int, target: Target) -> None:
    _new_profile(ws, target=target)
    _refused(lambda: tree_tools.write_key(ws, 'Work', key, KeyEdit('ENTER', name='k'), target), match=f'no key {key}')


def test_write_key_on_an_encoder_and_an_expansion_key(ws: Workspace) -> None:
    _new_profile(ws)
    for key in (21, 68):
        assert tree_tools.write_key(ws, 'Work', key, KeyEdit('ENTER', name=f'k{key}'), PRO)['ok'] is True
    keys = tree_tools.read_profile(ws, 'Work', PRO)['keys']
    assert [(k['number'], k['kind']) for k in keys] == [(21, 'encoder'), (68, 'expansion')]


def test_write_key_on_a_2020_tree_uses_its_key_numbers(ws: Workspace) -> None:
    _new_profile(ws, target=DP20)
    for key in (4, 15):
        tree_tools.write_key(ws, 'Work', key, KeyEdit('ENTER', name=f'k{key}'), DP20)
    folder = _tree(ws) / 'profile_Work'
    assert (folder / 'config.txt').read_bytes() == b'z4 k4\nz15 k15\nBG_COLOR 84 22 180\n'
    assert {p.name for p in folder.iterdir()} == {'config.txt', 'key4.txt', 'key4.dsb', 'key15.txt', 'key15.dsb'}
    assert tree_tools.list_profiles(ws, DP20)['profiles'][0]['keys'] == [4, 15]


def test_write_key_refuses_to_clear_a_release_script(ws: Workspace) -> None:
    _new_profile(ws)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', 'ENTER', name='k'), PRO)
    before = snapshot(ws.root)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit(release_script=' \n'), PRO), match='never deletes')
    assert snapshot(ws.root) == before


@pytest.mark.parametrize('orphan', ['key4.txt', 'key4-release.txt', 'key4-release.dsb'])
def test_write_key_never_takes_over_files_the_load_left_out(ws: Workspace, orphan: str) -> None:
    _new_profile(ws)
    write_files(_tree(ws), {f'profile_Work/{orphan}': 'STRING old'})
    before = snapshot(ws.root)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 4, KeyEdit('ENTER', name='k'), PRO), match=f'{orphan} of profile')
    assert snapshot(ws.root) == before


def test_write_key_refuses_config_lines_it_would_lose(ws: Workspace) -> None:
    write_files(_tree(ws), {'profile_info.txt': '1 Work\n', 'profile_Work/config.txt': 'z1 a\nWHAT IS THIS\n'})
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER'), PRO), match="line 2: 'WHAT IS THIS'")


def test_write_key_refuses_a_pro_tree_read_as_a_2020(ws: Workspace) -> None:
    files = {'profile_info.txt': '1 Work\n', 'profile_Work/config.txt': 'z1 a\nz20 b\n', 'profile_Work/key20.txt': 'X'}
    write_files(_tree(ws), files)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER'), DP20), match='Check the model')
    assert tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER'), PRO)['ok'] is True


def test_write_key_refuses_an_unreadable_user_header(ws: Workspace) -> None:
    _new_profile(ws)
    (_tree(ws) / 'user_header.txt').mkdir()
    _refused(lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), PRO), match='cannot be read')


def test_write_key_finds_a_profile_ignoring_case(ws: Workspace) -> None:
    _new_profile(ws)
    assert tree_tools.write_key(ws, 'work', 1, KeyEdit('ENTER', name='k'), PRO)['ok'] is True
    _refused(lambda: tree_tools.write_key(ws, 'Nope', 1, KeyEdit('ENTER', name='k'), PRO), match="Profiles: 'Work'")


# --- write_profile_config ---


def test_write_profile_config_changes_only_what_is_given(ws: Workspace) -> None:
    _new_profile(ws)
    edit = ProfileEdit(bg_color='#000000', keydown_color='#ffffff', dim_unused_keys=False, landscape=True)
    assert tree_tools.write_profile_config(ws, 'Work', edit, PRO) == {'written': ['pad/profile_Work/config.txt']}
    config = _tree(ws) / 'profile_Work/config.txt'
    assert config.read_bytes() == b'BG_COLOR 0 0 0\nKEYDOWN_COLOR 255 255 255\nDIM_UNUSED_KEYS 0\nIS_LANDSCAPE 1\n'
    assert tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=True), PRO) == {'written': []}
    tree_tools.write_profile_config(ws, 'Work', ProfileEdit(keydown_color='', upper_encoder_halfstep=True), PRO)
    assert config.read_bytes() == b'BG_COLOR 0 0 0\nDIM_UNUSED_KEYS 0\nIS_LANDSCAPE 1\nUPPER_HS 1\n'


# --- list_profiles and read_profile ---


def test_list_and_read_report_what_the_load_left_out(ws: Workspace) -> None:
    write_files(_tree(ws), {
        'profile_info.txt': '1 Work\n2 Games\nnonsense\n',
        'profile_Work/config.txt': 'z1 Copy\nSWCOLOR_1 1 2 3\n',
        'profile_Work/key1.txt': 'CTRL c',
        'profile_Work/key5.txt': 'orphan',
        'profile_Games/config.txt': '',
        'profile_Other/config.txt': '',
        'user_header.txt': 'DEFINE X 1\n',
    })  # fmt: skip
    listed = tree_tools.list_profiles(ws, PRO)
    assert [(p['number'], p['name'], p['keys']) for p in listed['profiles']] == [(1, 'Work', [1]), (2, 'Games', [])]
    assert listed['user_header'] == 'DEFINE X 1'
    assert listed['max_profiles'] == 63
    assert listed['not_loaded'] == [
        'profile_Other (profile folder not loaded)',
        'profile_Work/key5.txt (key file with no key in config.txt)',
    ]
    assert listed['lost_lines'] == ['profile_info.txt line 3: nonsense']
    profile = tree_tools.read_profile(ws, 'Work', PRO)
    assert profile['keys'][0] == {
        'number': 1,
        'kind': 'key',
        'name': 'Copy',
        'name_line2': None,
        'color': '#010203',
        'allow_abort': False,
        'dont_repeat': False,
        'script': 'CTRL c',
        'release_script': '',
    }
    assert profile['not_loaded'] == ['profile_Work/key5.txt (key file with no key in config.txt)']
    assert profile['bg_color'] == '#5416b4'


def test_list_profiles_refuses_a_missing_or_damaged_tree(ws: Workspace) -> None:
    _refused(lambda: tree_tools.list_profiles(ws, PRO), match='There is no folder')
    (_tree(ws) / 'profile_info.txt').mkdir(parents=True)
    _refused(lambda: tree_tools.list_profiles(ws, PRO), match='is a folder, not a file')


# --- the folder-only rule ---


WRITES = {
    'create_profile': lambda ws, tree: tree_tools.create_profile(ws, 'New', Target(tree)),
    'write_key': lambda ws, tree: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), Target(tree)),
    'write_profile_config': lambda ws, tree: tree_tools.write_profile_config(
        ws, 'Work', ProfileEdit(landscape=True), Target(tree)
    ),
}


@pytest.mark.parametrize('write', WRITES)
@pytest.mark.parametrize('tree', ['DP24_1A2B', 'dp24_beef', 'DP20_0000 1/sub', 'mount/DP24_00FF/profiles'])
def test_writes_refuse_a_duckypad_drive_folder(tmp_path: Path, write: str, tree: str) -> None:
    ws = make_workspace(tmp_path)
    write_files(ws.root / tree, {'profile_info.txt': '1 Work\n', 'profile_Work/config.txt': ''})
    before = snapshot(ws.root)
    _refused(lambda: WRITES[write](ws, tree), match='looks like a mounted duckyPad drive')
    assert snapshot(ws.root) == before
    assert tree_tools.list_profiles(ws, Target(tree))['profiles'][0]['name'] == 'Work'


@pytest.mark.parametrize('write', WRITES)
def test_writes_refuse_a_drive_by_its_windows_label(tmp_path: Path, write: str) -> None:
    ws = make_workspace(tmp_path, label='DP24_9C41')
    write_files(ws.root / 'pad', {'profile_info.txt': '1 Work\n', 'profile_Work/config.txt': ''})
    _refused(lambda: WRITES[write](ws, 'pad'), match="drive \\('DP24_9C41'\\)")


def test_writes_refuse_the_mountpoint_override(ws: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_MSC_MOUNTPOINT, 'MyPad')
    _refused(lambda: tree_tools.create_profile(ws, 'Work', Target('backup of mypad')), match='duckyPad drive')
    monkeypatch.setenv(ENV_MSC_MOUNTPOINT, '')
    assert tree_tools.create_profile(ws, 'Work', Target('backup of mypad'))['number'] == 1


def test_a_mountpoint_override_with_a_separator_matches_the_whole_path(
    ws: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The app matches the override against the whole mount point (``hid_op.get_duckypad_drive_mac``)."""
    monkeypatch.setenv(ENV_MSC_MOUNTPOINT, str(ws.root.resolve() / 'media' / 'PAD').upper())
    _refused(lambda: tree_tools.create_profile(ws, 'Work', Target('media/pad/profiles')), match='duckyPad drive')
    assert not (ws.root / 'media').exists()
    assert tree_tools.create_profile(ws, 'Work', Target('media/other'))['number'] == 1


def test_drive_name_check_needs_the_label_pattern() -> None:
    def no_label(path: str) -> None:
        del path

    assert tree_tools.device_drive_name(Path('/Volumes/DP24_A1B2'), no_label, None) == 'DP24_A1B2'
    assert tree_tools.device_drive_name(Path('/home/me/DP24_profiles'), no_label, None) is None
    assert tree_tools.device_drive_name(Path('/home/me/DP_1234'), no_label, None) is None
    assert tree_tools.device_drive_name(Path('E:/'), lambda path: 'DP24_0A0B', None) == 'DP24_0A0B'
    linked = Path('/media/me/PAD/x')
    assert tree_tools.device_drive_name(linked, no_label, '/media/me/pad') == str(linked)
    assert tree_tools.device_drive_name(linked, no_label, '/media/me/pad/') == str(linked)
    assert tree_tools.device_drive_name(Path('/media/me/PADS'), no_label, '/media/you/pad') is None


@pytest.mark.parametrize('write', WRITES)
def test_writes_refuse_the_app_data_folder(tmp_path: Path, write: str) -> None:
    ws = make_workspace(tmp_path)
    ws = Workspace(ws.root, str(ws.root / 'appdata'), ws.stdlib_dir, ws.label_of)
    tree = 'appdata/profile_backups/duckyPad_Pro_backup_x'
    write_files(ws.root / tree, {'profile_info.txt': '1 Work\n', 'profile_Work/config.txt': ''})
    before = snapshot(ws.root)
    _refused(lambda: WRITES[write](ws, tree), match='data folder')
    assert snapshot(ws.root) == before


@pytest.mark.parametrize('tree', ['..', '../elsewhere', '/'])
def test_every_tool_stays_under_the_root(ws: Workspace, tree: str) -> None:
    _refused(lambda: tree_tools.list_profiles(ws, Target(tree)), match='outside the root')
    _refused(lambda: tree_tools.create_profile(ws, 'X', Target(tree)), match='outside the root')
    _refused(lambda: tree_tools.check_script(ws, KeyEdit('ENTER'), tree), match='outside the root')


def test_a_link_out_of_the_root_is_outside(ws: Workspace, tmp_path: Path) -> None:
    outside = tmp_path / 'outside'
    outside.mkdir()
    try:
        (ws.root / 'link').symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('this account cannot make symlinks')
    _refused(lambda: tree_tools.create_profile(ws, 'X', Target('link')), match='outside the root')
    assert list(outside.iterdir()) == []


def _link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip('this account cannot make symlinks')


def test_a_linked_profile_folder_on_a_drive_is_not_written(ws: Workspace, tmp_path: Path) -> None:
    drive = tmp_path / 'DP24_ABCD'
    write_files(drive, {'profile_Work/config.txt': ''})
    write_files(_tree(ws), {'profile_info.txt': '1 Work\n'})
    _link(_tree(ws) / 'profile_Work', drive / 'profile_Work')
    before = snapshot(drive)
    _refused(lambda: WRITES['write_key'](ws, 'pad'), match='outside the root')
    _refused(lambda: WRITES['write_profile_config'](ws, 'pad'), match='outside the root')
    assert snapshot(drive) == before


def test_a_linked_profile_folder_to_a_drive_under_the_root_is_not_written(ws: Workspace) -> None:
    drive = ws.root / 'DP24_ABCD'
    write_files(drive, {'profile_Work/config.txt': ''})
    write_files(_tree(ws), {'profile_info.txt': '1 Work\n'})
    _link(_tree(ws) / 'profile_Work', drive / 'profile_Work')
    before = snapshot(drive)
    _refused(lambda: WRITES['write_key'](ws, 'pad'), match='looks like a mounted duckyPad drive')
    _refused(lambda: WRITES['write_profile_config'](ws, 'pad'), match='looks like a mounted duckyPad drive')
    assert snapshot(drive) == before


@pytest.mark.parametrize('name', ['key1.txt', 'key1.dsb', 'config.txt'])
def test_a_linked_key_or_config_file_out_of_the_root_is_not_written(ws: Workspace, tmp_path: Path, name: str) -> None:
    _new_profile(ws)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), PRO)
    path = _tree(ws) / 'profile_Work' / name
    outside = tmp_path / 'outside'
    outside.write_bytes(path.read_bytes())
    path.unlink()
    _link(path, outside)
    _refused(
        lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('STRING new', name='n', allow_abort=True), PRO),
        match='outside the root',
    )
    assert outside.read_bytes() == _tree(ws).joinpath('profile_Work', name).read_bytes()


def test_a_linked_profile_info_out_of_the_root_is_not_written(ws: Workspace, tmp_path: Path) -> None:
    outside = tmp_path / 'outside.txt'
    outside.write_bytes(b'')
    _link(_tree(ws) / 'profile_info.txt', outside)
    _refused(lambda: tree_tools.create_profile(ws, 'Work', PRO), match='outside the root')
    assert outside.read_bytes() == b''


HARD_LINK_WRITES = {
    'key1.txt': lambda ws: tree_tools.write_key(ws, 'Work', 1, KeyEdit('STRING new'), PRO),
    'key1.dsb': lambda ws: tree_tools.write_key(ws, 'Work', 1, KeyEdit('STRING new'), PRO),
    'config.txt': lambda ws: tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=True), PRO),
    'profile_info.txt': lambda ws: tree_tools.create_profile(ws, 'Games', PRO),
}


@pytest.mark.parametrize('name', HARD_LINK_WRITES)
def test_a_hard_link_out_of_the_root_is_replaced_not_written_through(ws: Workspace, tmp_path: Path, name: str) -> None:
    _new_profile(ws)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), PRO)
    path = _tree(ws) / (name if name == 'profile_info.txt' else f'profile_Work/{name}')
    outside = tmp_path / 'outside'
    outside.write_bytes(path.read_bytes())
    kept = outside.read_bytes()
    path.unlink()
    try:
        os.link(outside, path)
    except OSError:
        pytest.skip('this file system cannot make hard links')
    HARD_LINK_WRITES[name](ws)
    assert outside.read_bytes() == kept
    assert not path.samefile(outside)
    assert path.read_bytes() != kept
    assert [p.name for p in path.parent.iterdir() if p.name.endswith('.tmp')] == []


def test_a_mountpoint_override_matches_either_unicode_spelling(ws: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    """APFS opens the NFC and NFD spellings of a name as one folder."""
    monkeypatch.setenv(ENV_MSC_MOUNTPOINT, unicodedata.normalize('NFC', 'D\u00fccky'))
    tree = unicodedata.normalize('NFD', 'D\u00fccky') + '/profiles'
    _refused(lambda: tree_tools.create_profile(ws, 'Work', Target(tree)), match='duckyPad drive')


@pytest.mark.parametrize('value', [' ', '\t  '])
def test_a_blank_mountpoint_override_refuses_every_write(
    ws: Workspace, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """The app takes a blank value as set; stripped, it matches every mount point."""
    monkeypatch.setenv(ENV_MSC_MOUNTPOINT, value)
    _refused(lambda: tree_tools.create_profile(ws, 'Work', PRO), match='DUCKYPAD_MS_MOUNTPOINT is blank')
    assert snapshot(ws.root) == {}


# --- Save writes the same tree, and nothing is ever deleted ---


@pytest.mark.parametrize(('target', 'device_type'), [(PRO, DP_MODEL_DUCKYPAD_PRO), (DP20, DP_MODEL_OG_DUCKYPAD)])
def test_save_of_the_written_tree_writes_the_same_files(
    ws: Workspace, tmp_path: Path, target: Target, device_type: int
) -> None:
    write_files(_tree(ws), {'user_header.txt': 'FUN HI()\n    STRING hi\nEND_FUN\n'})
    tree_tools.create_profile(ws, 'Work', target)
    tree_tools.create_profile(ws, 'Games', target)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('USE_UH\nHI()', 'ENTER', name='Hi', color='#102030'), target)
    tree_tools.write_key(ws, 'Work', 7, KeyEdit('STRING x', name='X', name_line2='two', allow_abort=True), target)
    tree_tools.write_key(ws, 'Games', 12, KeyEdit('DELAY 10', name='D', dont_repeat=True), target)
    tree_tools.write_profile_config(ws, 'Games', ProfileEdit(keydown_color='#aabbcc', dim_unused_keys=False), target)
    loaded = profile_store.load_tree(str(_tree(ws)), is_dir_for_dp24=target.model == 'pro')
    settings = dp_global_settings(loaded.user_header, ds_stdlib.default_stdlib_code.splitlines())
    compile_service.compile_all_scripts(loaded.profiles, settings, device_type=device_type)
    saved = tmp_path / 'saved'
    profile_store.write_profile_tree(loaded.profiles, settings, SaveTarget(str(saved), device_type), SaveHooks())
    assert snapshot(_tree(ws)) == snapshot(saved)


def test_writes_never_delete_a_file(ws: Workspace) -> None:
    write_files(_tree(ws), {
        'profile_info.txt': '1 Work\n',
        'profile_Work/config.txt': 'z2 a\n',
        'profile_Work/key2.txt': 'ENTER',
        'profile_Work/key9.dsb': b'\x00orphan',
        'profile_Work/readme.md': 'mine',
        'profile_Old/config.txt': '',
    })  # fmt: skip
    before = set(snapshot(ws.root))
    tree_tools.write_key(ws, 'Work', 2, KeyEdit('STRING b', name='b'), PRO)
    _refused(lambda: tree_tools.write_key(ws, 'Work', 9, KeyEdit('STRING n', name='n'), PRO), match='key9.dsb')
    tree_tools.write_key(ws, 'Work', 10, KeyEdit('STRING n', 'STRING r', name='n'), PRO)
    tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#010101'), PRO)
    tree_tools.create_profile(ws, 'New', PRO)
    assert before <= set(snapshot(ws.root))


# --- reads stay under the root (symlinks) ---

SECRET = 'STRING top secret from outside the root\n'


def _tree_with_key(ws: Workspace) -> Path:
    """A Pro tree with profile Work and key 1 (ENTER), and a user header."""
    _new_profile(ws)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), PRO)
    (_tree(ws) / 'user_header.txt').write_text('DEFINE HDR 1\n')
    return _tree(ws)


def _outside(tmp_path: Path) -> Path:
    outside = tmp_path / 'outside'
    write_files(
        outside, {'secret.txt': SECRET, 'profile_Evil/config.txt': 'BG_COLOR 1 2 3\n', 'profile_Evil/key1.txt': SECRET}
    )
    return outside


def _leaks(result: object) -> bool:
    return 'top secret' in str(result) or 'Evil' in str(result)


def test_a_file_link_out_of_the_root_is_left_out_of_the_read_and_reported(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    key = tree / 'profile_Work' / 'key1.txt'
    key.unlink()
    _link(key, _outside(tmp_path) / 'secret.txt')
    listing = tree_tools.list_profiles(ws, PRO)
    profile = tree_tools.read_profile(ws, 'Work', PRO)
    assert not _leaks(listing)
    assert not _leaks(profile)
    assert profile['keys'][0]['script'] == ''
    for result in (listing, profile):
        (text,) = result['escaping_links']
        assert text.startswith('profile_Work/key1.txt (a symlink to ')
        assert 'outside the root' in text


def test_a_profile_info_link_out_of_the_root_reads_as_no_profiles(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    info = tree / 'profile_info.txt'
    info.unlink()
    _link(info, _outside(tmp_path) / 'secret.txt')
    listing = tree_tools.list_profiles(ws, PRO)
    assert not _leaks(listing)
    assert listing['escaping_links'][0].startswith('profile_info.txt (a symlink to ')


def test_a_user_header_link_out_of_the_root_is_not_read(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    header = tree / 'user_header.txt'
    header.unlink()
    _link(header, _outside(tmp_path) / 'secret.txt')
    listing = tree_tools.list_profiles(ws, PRO)
    assert listing['user_header'] == ''
    assert not _leaks(listing)
    _refused(lambda: tree_tools.check_script(ws, KeyEdit('USE_UH'), 'pad'), match='outside the root')


def test_a_folder_link_out_of_the_root_is_left_out_of_the_read_and_reported(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    profile_info = tree / 'profile_info.txt'
    profile_info.write_text(profile_info.read_text() + '2 Evil\n')
    _link(tree / 'profile_Evil', _outside(tmp_path) / 'profile_Evil')
    listing = tree_tools.list_profiles(ws, PRO)
    assert [p['name'] for p in listing['profiles']] == ['Work']
    assert not _leaks({k: v for k, v in listing.items() if k not in {'escaping_links', 'lost_lines'}})
    assert listing['escaping_links'][0].startswith('profile_Evil (a symlink to ')
    _refused(lambda: tree_tools.read_profile(ws, 'Evil', PRO), match='There is no profile')
    assert tree_tools.read_profile(ws, 'Work', PRO)['escaping_links'] == []


def test_a_tree_folder_link_out_of_the_root_is_refused_by_every_read(ws: Workspace, tmp_path: Path) -> None:
    _link(ws.root / 'pad', _outside(tmp_path))
    _refused(lambda: tree_tools.list_profiles(ws, PRO), match='outside the root')
    _refused(lambda: tree_tools.read_profile(ws, 'Evil', PRO), match='outside the root')
    _refused(lambda: tree_tools.check_script(ws, KeyEdit('ENTER'), 'pad'), match='outside the root')


def test_a_link_inside_the_root_is_followed_like_on_the_write_side(ws: Workspace) -> None:
    tree = _tree_with_key(ws)
    (ws.root / 'shared').mkdir()
    shared = ws.root / 'shared' / 'key1.txt'
    shared.write_text('STRING from inside the root\n')
    key = tree / 'profile_Work' / 'key1.txt'
    key.unlink()
    _link(key, shared)
    result = tree_tools.read_profile(ws, 'Work', PRO)
    assert result['keys'][0]['script'] == 'STRING from inside the root\n'
    assert result['escaping_links'] == []
    _link(ws.root / 'alias', tree)
    assert [p['name'] for p in tree_tools.list_profiles(ws, Target('alias'))['profiles']] == ['Work']
    assert tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=True), PRO)['written'] == [
        'pad/profile_Work/config.txt'
    ]


def test_a_chain_of_links_is_judged_by_where_it_ends(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    outside = _outside(tmp_path)
    inside = ws.root / 'shared.txt'
    inside.write_text('STRING inside\n')
    key = tree / 'profile_Work' / 'key1.txt'
    key.unlink()
    hops = tree.parent / 'hops'
    _link(hops / 'one', inside)
    _link(hops / 'two', hops / 'one')
    _link(key, hops / 'two')  # key1.txt -> two -> one -> shared.txt, all inside
    assert tree_tools.read_profile(ws, 'Work', PRO)['keys'][0]['script'] == 'STRING inside\n'
    key.unlink()
    out_chain = ws.root / 'chain'
    _link(out_chain / 'one', outside / 'secret.txt')
    _link(out_chain / 'two', out_chain / 'one')
    _link(key, out_chain / 'two')  # key1.txt -> two -> one -> outside
    result = tree_tools.read_profile(ws, 'Work', PRO)
    assert not _leaks(result)
    assert len(result['escaping_links']) == 1
    _refused(lambda: WRITES['write_key'](ws, 'pad'), match='outside the root')


def test_a_loop_or_dangling_link_reads_as_a_missing_file(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    folder = tree / 'profile_Work'
    try:
        (folder / 'key9.txt').symlink_to('key9.txt')
        (folder / 'key8.txt').symlink_to('nowhere.txt')
        (folder / 'key7.txt').symlink_to(tmp_path / 'outside' / 'nowhere.txt')
    except OSError:
        pytest.skip('this account cannot make symlinks')
    result = tree_tools.read_profile(ws, 'Work', PRO)  # the copy path runs: key7 escapes
    assert [k['number'] for k in result['keys']] == [1]
    assert [t.split(' ')[0] for t in result['escaping_links']] == ['profile_Work/key7.txt']


@pytest.mark.parametrize('write', ['write_key', 'write_profile_config', 'create_profile'])
def test_a_write_refuses_a_tree_with_a_link_out_of_the_root_anywhere(ws: Workspace, tmp_path: Path, write: str) -> None:
    tree = _tree_with_key(ws)
    _link(tree / 'profile_Work' / 'key7.txt', _outside(tmp_path) / 'secret.txt')
    before = snapshot(ws.root)
    _refused(lambda: WRITES[write](ws, 'pad'), match='symlinks that lead outside the root')
    assert snapshot(ws.root) == before
    _refused(lambda: WRITES[write](ws, 'pad'), match='key7.txt')


def test_a_read_leaves_no_copy_behind_and_changes_nothing(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    _link(tree / 'profile_Work' / 'key7.txt', _outside(tmp_path) / 'secret.txt')
    before = snapshot(ws.root)
    tree_tools.list_profiles(ws, PRO)
    assert snapshot(ws.root) == before


def test_a_hop_outside_the_root_that_ends_inside_is_read(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    shared = ws.root / 'shared.txt'
    shared.write_text('STRING inside\n')
    hop = tmp_path / 'outside' / 'hop'
    _link(hop, shared)
    key = tree / 'profile_Work' / 'key1.txt'
    key.unlink()
    _link(key, hop)  # key1.txt -> outside/hop -> root/shared.txt
    result = tree_tools.read_profile(ws, 'Work', PRO)
    assert result['keys'][0]['script'] == 'STRING inside\n'
    assert result['escaping_links'] == []


def test_a_link_inside_the_root_is_still_read_next_to_one_that_escapes(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    shared = ws.root / 'shared.txt'
    shared.write_text('STRING inside\n')
    key = tree / 'profile_Work' / 'key1.txt'
    key.unlink()
    _link(key, shared)
    _link(tree / 'profile_Work' / 'key7.txt', _outside(tmp_path) / 'secret.txt')
    (tree / 'profile_Work' / 'key9.txt').symlink_to('nowhere.txt')  # dangling, as before the copy
    result = tree_tools.read_profile(ws, 'Work', PRO)  # loaded from the copy
    assert result['keys'][0]['script'] == 'STRING inside\n'
    assert [t.split(' ')[0] for t in result['escaping_links']] == ['profile_Work/key7.txt']
    assert not _leaks(result)


def test_a_link_in_a_folder_the_load_never_opens_is_not_a_reason_to_refuse(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    _link(tree / 'notes' / 'x.txt', _outside(tmp_path) / 'secret.txt')
    assert tree_tools.list_profiles(ws, PRO)['escaping_links'] == []
    assert tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=True), PRO)['written']


def test_a_profile_folder_name_does_not_pick_up_another_folders_links(ws: Workspace, tmp_path: Path) -> None:
    tree = _tree_with_key(ws)
    tree_tools.create_profile(ws, 'Work Foo', PRO)
    _link(tree / 'profile_Work Foo' / 'key7.txt', _outside(tmp_path) / 'secret.txt')
    assert tree_tools.read_profile(ws, 'Work', PRO)['escaping_links'] == []
    assert len(tree_tools.read_profile(ws, 'Work Foo', PRO)['escaping_links']) == 1


def test_a_dangling_relative_link_cannot_reach_outside_from_the_copy(ws: Workspace, tmp_path: Path) -> None:
    """In the real tree the link dangles inside the root; copied with its text it would reach the outside file."""
    target = Target('/'.join('abcdefghijkl') + '/pad')  # deeper than the temp copy, so extra ".." stop at "/" there
    tree_tools.create_profile(ws, 'Work', target)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), target)
    folder = ws.root / target.tree / 'profile_Work'
    outside = _outside(tmp_path) / 'secret.txt'
    _link(folder / 'key7.txt', outside)  # makes the read load the copy
    (folder / 'key1.txt').unlink()
    ups = len(Path(target.tree).parts) + 1  # from profile_Work up to exactly the root
    try:
        (folder / 'key1.txt').symlink_to('../' * ups + str(outside).lstrip('/'))
    except OSError:
        pytest.skip('this account cannot make symlinks')
    assert (folder / 'key1.txt').resolve().is_relative_to(ws.root.resolve())
    assert not _leaks(tree_tools.read_profile(ws, 'Work', target))
