"""F12 P9: ``clear_key``, the one tool that deletes (owner decision 2026-12-05).

It removes one key the load read: its lines in ``config.txt`` and its ``key<N>.txt``, ``key<N>.dsb``,
``key<N>-release.txt`` and ``key<N>-release.dsb``. Nothing else, and never files the load left out (B4).
"""

from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib, profile_store
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, RefusedError, Target, Workspace
from dpconfig.service_layer import compile_service
from mcp_server.mcp_support import make_workspace, snapshot, write_files


PRO = Target('pad')
DP20 = Target('pad', '2020')


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path)


def _work(ws: Workspace, target: Target = PRO) -> Path:
    """Profile Work with key 1 (press and release, a colour, a second label line), key 2 and key 21."""
    tree_tools.create_profile(ws, 'Work', target)
    tree_tools.write_key(
        ws, 'Work', 1, KeyEdit('CTRL c', 'STRING up', name='Copy', name_line2='it', color='#102030'), target
    )
    tree_tools.write_key(ws, 'Work', 2, KeyEdit('CTRL v', name='Paste', dont_repeat=True), target)
    if target.model == 'pro':
        tree_tools.write_key(ws, 'Work', 21, KeyEdit('MK_VOLUP', name='Up'), target)
    return ws.root / 'pad' / 'profile_Work'


def _save(ws: Workspace, folder: Path, target: Target, device_type: int) -> dict[str, bytes | None]:
    loaded = profile_store.load_tree(str(ws.root / target.tree), is_dir_for_dp24=target.model == 'pro')
    settings = dp_global_settings(loaded.user_header, ds_stdlib.default_stdlib_code.splitlines())
    compile_service.compile_all_scripts(loaded.profiles, settings, device_type=device_type)
    profile_store.write_profile_tree(loaded.profiles, settings, SaveTarget(str(folder), device_type), SaveHooks())
    return snapshot(folder)


def test_clear_key_removes_the_key_files_and_its_config_lines(ws: Workspace) -> None:
    folder = _work(ws)
    others = {p: v for p, v in snapshot(folder).items() if not p.startswith('key1')}
    result = tree_tools.clear_key(ws, 'Work', 1, PRO)
    assert result == {
        'deleted': [f'pad/profile_Work/key1{part}' for part in ('.txt', '.dsb', '-release.txt', '-release.dsb')],
        'written': ['pad/profile_Work/config.txt'],
    }
    after = snapshot(folder)
    assert {p: v for p, v in after.items() if p != 'config.txt'} == {
        p: v for p, v in others.items() if p != 'config.txt'
    }
    config = after['config.txt'] or b''
    lines = config.decode('utf-8').split('\n')
    assert not [line for line in lines if line.split()[:1] in (['z1'], ['x1'], ['SWCOLOR_1'])]
    assert {'z2 Paste', 'dr 2', 'z21 Up'} <= set(lines)
    assert [k['number'] for k in tree_tools.read_profile(ws, 'Work', PRO)['keys']] == [2, 21]


@pytest.mark.parametrize(('target', 'device_type'), [(PRO, DP_MODEL_DUCKYPAD_PRO), (DP20, DP_MODEL_OG_DUCKYPAD)])
def test_the_cleared_tree_is_what_save_writes(ws: Workspace, tmp_path: Path, target: Target, device_type: int) -> None:
    _work(ws, target)
    tree_tools.clear_key(ws, 'Work', 2, target)
    assert snapshot(ws.root / 'pad') == _save(ws, tmp_path / 'saved', target, device_type)


def test_clear_key_follows_the_2020_numbering(ws: Workspace) -> None:
    """Key 4 of a 2020 is in Pro slot 5: the files and the config line use the 2020 number."""
    tree_tools.create_profile(ws, 'Work', DP20)
    tree_tools.write_key(ws, 'Work', 4, KeyEdit('ENTER', name='Four'), DP20)
    tree_tools.write_key(ws, 'Work', 5, KeyEdit('ENTER', name='Five'), DP20)
    assert tree_tools.clear_key(ws, 'Work', 4, DP20)['deleted'] == [
        'pad/profile_Work/key4.txt',
        'pad/profile_Work/key4.dsb',
    ]
    assert (ws.root / 'pad/profile_Work/config.txt').read_text(encoding='utf-8') == 'z5 Five\nBG_COLOR 84 22 180\n'


def test_clear_key_of_an_encoder_key(ws: Workspace) -> None:
    _work(ws)
    tree_tools.clear_key(ws, 'Work', 21, PRO)
    assert [k['number'] for k in tree_tools.read_profile(ws, 'Work', PRO)['keys']] == [1, 2]


def test_an_empty_key_is_refused(ws: Workspace) -> None:
    _work(ws)
    before = snapshot(ws.root)
    with pytest.raises(RefusedError, match=r"Key 9 of profile 'Work' is empty; there is nothing to clear"):
        tree_tools.clear_key(ws, 'Work', 9, PRO)
    with pytest.raises(RefusedError, match='there is no key 30'):
        tree_tools.clear_key(ws, 'Work', 30, PRO)
    assert snapshot(ws.root) == before


@pytest.mark.parametrize('orphan', ['key9.txt', 'key9.dsb', 'key9-release.txt'])
def test_files_the_load_left_out_are_never_deleted(ws: Workspace, orphan: str) -> None:
    """B4: a key file with no key in config.txt is not the model's; clear_key leaves it and says so."""
    folder = _work(ws)
    write_files(folder, {orphan: 'old'})
    before = snapshot(ws.root)
    with pytest.raises(
        RefusedError, match=f'{orphan} of profile .Work. is in its folder, but its config.txt has no key 9'
    ):
        tree_tools.clear_key(ws, 'Work', 9, PRO)
    assert snapshot(ws.root) == before


def test_a_config_txt_with_lines_the_app_does_not_read_is_refused(ws: Workspace) -> None:
    folder = _work(ws)
    with (folder / 'config.txt').open('a', encoding='utf-8', newline='\n') as f:
        f.write('MYSTERY 1\n')
    before = snapshot(ws.root)
    with pytest.raises(RefusedError, match="'MYSTERY 1'"):
        tree_tools.clear_key(ws, 'Work', 1, PRO)
    assert snapshot(ws.root) == before


def test_a_pro_tree_cleared_as_a_2020_is_refused(ws: Workspace) -> None:
    """The model check of every config.txt rewrite: as a 2020, keys 16 to 20 of a Pro tree would be lost."""
    _work(ws)
    tree_tools.write_key(ws, 'Work', 20, KeyEdit('ENTER', name='k'), PRO)
    with pytest.raises(RefusedError, match='for a duckyPad Pro, not a duckyPad 2020'):
        tree_tools.clear_key(ws, 'Work', 1, DP20)


def test_a_key_file_that_is_a_folder_stops_before_any_change(ws: Workspace) -> None:
    folder = _work(ws)
    (folder / 'key2-release.dsb').mkdir()
    before = snapshot(ws.root)
    with pytest.raises(RefusedError, match=r"key2-release\.dsb in 'pad/profile_Work' is a folder"):
        tree_tools.clear_key(ws, 'Work', 2, PRO)
    assert snapshot(ws.root) == before


def test_a_link_inside_the_root_is_removed_not_its_target(ws: Workspace) -> None:
    folder = _work(ws)
    shared = ws.root / 'shared.txt'
    shared.write_text('CTRL v', encoding='utf-8')
    (folder / 'key2.txt').unlink()
    try:
        (folder / 'key2.txt').symlink_to(shared)
    except OSError:
        pytest.skip('this account cannot make symlinks')
    tree_tools.clear_key(ws, 'Work', 2, PRO)
    assert not (folder / 'key2.txt').is_symlink()
    assert shared.read_text(encoding='utf-8') == 'CTRL v'


def test_a_link_out_of_the_root_is_refused(ws: Workspace, tmp_path: Path) -> None:
    folder = _work(ws)
    outside = tmp_path / 'outside.txt'
    outside.write_text('mine', encoding='utf-8')
    (folder / 'key2.txt').unlink()
    try:
        (folder / 'key2.txt').symlink_to(outside)
    except OSError:
        pytest.skip('this account cannot make symlinks')
    with pytest.raises(RefusedError, match='lead outside the root'):
        tree_tools.clear_key(ws, 'Work', 2, PRO)
    assert outside.read_text(encoding='utf-8') == 'mine'
    assert (folder / 'key2.dsb').exists()
