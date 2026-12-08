"""F12 P6 to P8: what the tools tell the agent: each key's role, the user-header errors, and paths under the root.

P6 (owner decision 2026-12-05): ``read_profile`` gives each key's place on the pad; encoder 1 is the upper knob
(upstream duckyPad-Pro ``doc/duckyscript_info.md``, Key ID, and firmware ``input_task.h``). P7: ``check_script``
reads the root's ``user_header.txt`` by default and explains the header errors. P8: refusals name paths under the
root only.
"""

from pathlib import Path

import pytest

from dpconfig.entrypoints.mcp_server import paths, tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, RefusedError, Target, Workspace
from mcp_server.mcp_support import make_workspace, write_files


HEADER = 'FUN SIGN_OFF()\n    STRING bye\nEND_FUN\n'


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path)


# --- P6: roles ---


PRO_ROLES = {
    1: 'row 1, column 1 (portrait)',
    4: 'row 1, column 4 (portrait)',
    5: 'row 2, column 1 (portrait)',
    20: 'row 5, column 4 (portrait)',
    21: 'encoder 1 (upper knob) clockwise',
    22: 'encoder 1 (upper knob) counter-clockwise',
    23: 'encoder 1 (upper knob) push',
    24: 'encoder 2 (lower knob) clockwise',
    25: 'encoder 2 (lower knob) counter-clockwise',
    26: 'encoder 2 (lower knob) push',
    37: 'expansion module 1 channel 1',
    44: 'expansion module 1 channel 8',
    45: 'expansion module 2 channel 1',
    68: 'expansion module 4 channel 8',
}
DP20_ROLES = {
    1: 'row 1, column 1 (portrait)',
    3: 'row 1, column 3 (portrait)',
    4: 'row 2, column 1 (portrait)',
    15: 'row 5, column 3 (portrait)',
}


@pytest.mark.parametrize(('target', 'roles'), [(Target(), PRO_ROLES), (Target('.', '2020'), DP20_ROLES)])
def test_read_profile_gives_each_key_its_role(ws: Workspace, target: Target, roles: dict[int, str]) -> None:
    tree_tools.create_profile(ws, 'Work', target)
    for number in roles:
        tree_tools.write_key(ws, 'Work', number, KeyEdit('ENTER', name='k'), target)
    keys = tree_tools.read_profile(ws, 'Work', target)['keys']
    assert {k['number']: k['role'] for k in keys} == roles
    assert {k['number']: k['kind'] for k in keys if k['kind'] != 'key'} == {
        n: 'encoder' if 21 <= n <= 26 else 'expansion' for n in roles if n > 20
    }


@pytest.mark.parametrize('key', [16, 21, 37, 68])
def test_a_2020_tree_says_it_has_no_encoders_or_expansion_modules(ws: Workspace, key: int) -> None:
    """P10: an expansion or encoder key asked for in a 2020 tree is refused with the reason the user needs."""
    tree_tools.create_profile(ws, 'Main', Target('.', '2020'))
    with pytest.raises(RefusedError) as refused:
        tree_tools.write_key(ws, 'Main', key, KeyEdit('MK_MUTE', name='Mute'), Target('.', '2020'))
    assert str(refused.value) == (
        f'A duckyPad 2020 has keys 1 to 15 and no rotary encoders or expansion modules; there is no key {key}.'
    )


# --- P7: check_script and the user header ---


def test_a_landscape_pro_profile_turns_the_grid_roles(ws: Workspace) -> None:
    """As ``ui_layout.landscape_placements`` draws it: key 1 bottom left, key 4 top left, key 17 bottom right."""
    tree_tools.create_profile(ws, 'Work', Target())
    tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=True), Target())
    for number in (1, 4, 17, 20, 21):
        tree_tools.write_key(ws, 'Work', number, KeyEdit('ENTER', name='k'), Target())
    roles = {k['number']: k['role'] for k in tree_tools.read_profile(ws, 'Work', Target())['keys']}
    assert roles == {
        1: 'row 4, column 1 (landscape)',
        4: 'row 1, column 1 (landscape)',
        17: 'row 4, column 5 (landscape)',
        20: 'row 1, column 5 (landscape)',
        21: 'encoder 1 (upper knob) clockwise',
    }


def test_check_script_reads_the_root_header_by_default(ws: Workspace) -> None:
    write_files(ws.root, {'user_header.txt': HEADER})
    assert tree_tools.check_script(ws, KeyEdit('USE_UH\nSIGN_OFF()'))['ok'] is True


def test_use_uh_with_no_header_says_so(ws: Workspace) -> None:
    (error,) = tree_tools.check_script(ws, KeyEdit('USE_UH\nENTER'))['errors']
    assert (
        error['message']
        == "USE_UH needs the tree's user_header.txt; there is none in '.' (the root folder), or it is empty."
    )
    assert 'hint' not in error
    write_files(ws.root, {'pad/user_header.txt': '\n'})
    (error,) = tree_tools.check_script(ws, KeyEdit('USE_UH'), 'pad')['errors']
    assert error['message'] == "USE_UH needs the tree's user_header.txt; there is none in 'pad', or it is empty."


def test_write_key_says_the_same_about_use_uh(ws: Workspace) -> None:
    tree_tools.create_profile(ws, 'Work', Target())
    result = tree_tools.write_key(ws, 'Work', 1, KeyEdit('USE_UH\nENTER', name='k'), Target())
    assert result['ok'] is False
    assert result['errors'][0]['message'].startswith("USE_UH needs the tree's user_header.txt")


def test_a_header_function_called_without_use_uh_gets_a_hint(ws: Workspace) -> None:
    write_files(ws.root, {'user_header.txt': HEADER})
    (error,) = tree_tools.check_script(ws, KeyEdit('SIGN_OFF()'))['errors']
    assert error['message'] == 'Function SIGN_OFF() not found'
    assert error['hint'] == "SIGN_OFF() is defined in the tree's user_header.txt: add a USE_UH line before the call."


def test_a_header_function_declared_with_function_gets_the_hint_too(ws: Workspace) -> None:
    write_files(ws.root, {'user_header.txt': 'FUNCTION SIGN_OFF()\n    STRING bye\nEND_FUNCTION\n'})
    (error,) = tree_tools.check_script(ws, KeyEdit('SIGN_OFF()'))['errors']
    assert error['hint'].startswith('SIGN_OFF() is defined')
    assert tree_tools.check_script(ws, KeyEdit('USE_UH\nSIGN_OFF()'))['ok'] is True


def test_check_script_names_the_root_plainly(ws: Workspace) -> None:
    (ws.root / 'user_header.txt').mkdir()
    with pytest.raises(RefusedError, match=r"^user_header\.txt in '\.' \(the root folder\) cannot be read"):
        tree_tools.check_script(ws, KeyEdit('ENTER'))


def test_a_function_the_header_does_not_define_gets_no_header_hint(ws: Workspace) -> None:
    write_files(ws.root, {'user_header.txt': HEADER})
    (error,) = tree_tools.check_script(ws, KeyEdit('USE_UH\nGREET()'))['errors']
    assert error['message'] == 'Function GREET() not found'
    assert 'user_header' not in error.get('hint', '')


# --- P8: paths under the root ---


def test_shown_names_the_root_itself_plainly(ws: Workspace) -> None:
    assert paths.shown(ws, ws.root) == "'.' (the root folder)"
    assert paths.shown(ws, ws.root / 'pad' / 'profile_Work') == "'pad/profile_Work'"


def test_shorten_takes_the_root_out_of_passed_on_messages(ws: Workspace) -> None:
    root = str(ws.root.resolve())
    assert paths.shorten(ws, f"[Errno 13] Permission denied: '{root}/pad/key1.txt'") == (
        "[Errno 13] Permission denied: 'pad/key1.txt'"
    )
    assert paths.shorten(ws, f'The tree {root} is odd; {root}x stays') == f'The tree . is odd; {root}x stays'
    windows = Workspace(Path('C:\\Users\\me\\pads'), ws.app_data, ws.stdlib_dir, ws.label_of)
    quoted = "[WinError 5] Access is denied: 'C:\\\\Users\\\\me\\\\pads\\\\pad\\\\key1.txt'"
    assert paths.shorten(windows, quoted) == "[WinError 5] Access is denied: 'pad\\\\key1.txt'"


def test_refusals_name_no_absolute_path(ws: Workspace) -> None:
    write_files(ws.root, {'DP24_1A2B/profile_info.txt': '1 Work\n', 'DP24_1A2B/profile_Work/config.txt': ''})
    texts = []
    for call in (
        lambda: tree_tools.create_profile(ws, 'Work', Target('DP24_1A2B')),
        lambda: tree_tools.list_profiles(ws, Target('missing')),
        lambda: tree_tools.write_key(ws, 'Work', 1, KeyEdit('ENTER', name='k'), Target('missing')),
        lambda: tree_tools.list_profiles(ws, Target('..')),
    ):
        with pytest.raises(RefusedError) as e:
            call()
        texts.append(str(e.value))
    assert texts[0].startswith("'DP24_1A2B' looks like a mounted duckyPad drive ('DP24_1A2B').")
    assert texts[1].startswith("There is no folder 'missing'.")
    assert texts[2].startswith("There is no folder 'missing'.")
    assert texts[3].startswith("'..' is outside the root folder.")
    assert not [t for t in texts if str(ws.root) in t or str(ws.root.resolve()) in t]


def test_a_root_that_is_a_drive_is_named_as_the_root(tmp_path: Path) -> None:
    ws = make_workspace(tmp_path, label='DP24_9C41')
    with pytest.raises(
        RefusedError, match=r"^'\.' \(the root folder\) looks like a mounted duckyPad drive \('DP24_9C41'\)"
    ):
        tree_tools.create_profile(ws, 'Work', Target())


def test_list_profiles_names_the_tree_under_the_root(ws: Workspace) -> None:
    tree_tools.create_profile(ws, 'Work', Target('pad'))
    assert tree_tools.list_profiles(ws, Target('pad'))['tree'] == 'pad'
    tree_tools.create_profile(ws, 'Work', Target())
    assert tree_tools.list_profiles(ws, Target())['tree'] == '.'
