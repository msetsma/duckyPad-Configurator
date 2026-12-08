"""F12: the duckyScript names for agents: ``keywords.list_keywords`` and the ``hint`` a compile error gets.

P10: the standard library's functions are listed, and a call of one without ``USE_STDLIB`` gets a hint.
"""

from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib
from dpconfig.entrypoints.mcp_server import keywords, tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Target, Workspace
from mcp_server.mcp_support import make_workspace, write_files


BUILT_IN_STDLIB = ds_stdlib.default_stdlib_code.splitlines()


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path)


def test_an_unknown_name_gets_the_closest_compiler_names(ws: Workspace) -> None:
    """F12: agents guessed MEDIA_NEXT and the like many times before finding MK_NEXT."""
    (error,) = tree_tools.check_script(ws, KeyEdit('MEDIA_NEXT'))['errors']
    assert error['message'] == 'Unknown symbol "MEDIA_NEXT"'
    assert error['hint'].startswith("Names the compiler knows that look like 'MEDIA_NEXT': MK_NEXT")
    assert error['hint'].endswith('list_keywords lists every name the compiler knows.')


def test_an_unknown_command_gets_the_closest_compiler_names(ws: Workspace) -> None:
    (error,) = tree_tools.check_script(ws, KeyEdit('STRING a\nENTRE'))['errors']
    assert 'ENTER' in error['hint']


@pytest.mark.parametrize('script', ['IF 1 = THEN\nEND_IF', 'DELAY = 3', '$_TIME_MS = = 1'])
def test_a_known_name_in_a_bad_line_gets_no_hint(ws: Workspace, script: str) -> None:
    """The first word is a compiler name, so the syntax is wrong, not the name: no 'looks like IF: IF'."""
    (error,) = tree_tools.check_script(ws, KeyEdit(script))['errors']
    assert error['message'] == 'Unknown command or invalid syntax'
    assert 'hint' not in error


@pytest.mark.parametrize(
    ('script', 'name'), [('STRING a\nenter', 'ENTER'), ('string hi', 'STRING'), ('mk_next', 'MK_NEXT')]
)
def test_a_wrong_case_name_gets_the_right_case(ws: Workspace, script: str, name: str) -> None:
    """The compiler is case-sensitive, so a lower-case keyword is an unknown name and gets its spelling."""
    (error,) = tree_tools.check_script(ws, KeyEdit(script))['errors']
    assert name in error['hint']


def test_list_keywords_groups_the_compiler_names() -> None:
    groups = keywords.list_keywords(BUILT_IN_STDLIB)
    assert {'MK_PP', 'MK_NEXT', 'MK_PREV', 'MK_MUTE'} <= set(groups['media_keys'])
    assert {'CTRL', 'SHIFT', 'GUI', 'COMMAND'} <= set(groups['modifiers'])
    assert {'ENTER', 'F12', 'SPACE'} <= set(groups['keys'])
    assert {'DELAY', 'STRING'} <= set(groups['functions'])
    assert {'REPEAT', 'FUN', 'VAR'} <= set(groups['commands'])
    assert 'LMOUSE' in groups['mouse_buttons']
    assert '_TIME_MS' in groups['variables']
    assert groups['directives'] == ['USE_STDLIB', 'USE_UH']
    names = [n for key, group in groups.items() if key not in ('usage', 'stdlib_functions') for n in group]
    assert len(names) == len(set(names))


def test_list_keywords_lists_the_stdlib_functions_with_their_arguments() -> None:
    """P10: no tool named the standard library's functions, so an agent could only guess WAITKEY."""
    listed = keywords.list_keywords(BUILT_IN_STDLIB)
    assert listed['stdlib_functions'] == [
        'ABS(n)',
        'MAX(a, b)',
        'MEMSET(addr, value, length)',
        'MIN(a, b)',
        'WAITKEY(key_id)',
    ]
    assert 'USE_STDLIB' in listed['usage']


def test_defined_functions_reads_fun_and_function_lines() -> None:
    lines = ['FUN A()', '    STRING x', 'END_FUN', 'FUNCTION B( x ,y )', 'END_FUNCTION', 'REM FUN C()']
    assert keywords.defined_functions(lines) == {'A': 'A()', 'B': 'B(x, y)'}


def test_a_stdlib_function_called_without_use_stdlib_gets_a_hint(ws: Workspace) -> None:
    """P10: the compiler says only that the function is not found."""
    (error,) = tree_tools.check_script(ws, KeyEdit('WAITKEY(20)\nGUI l'))['errors']
    assert error['message'] == 'Function WAITKEY() not found'
    assert error['hint'] == (
        'WAITKEY() is defined in the duckyScript standard library: add a USE_STDLIB line before the call.'
    )
    assert tree_tools.check_script(ws, KeyEdit('USE_STDLIB\nWAITKEY(20)\nGUI l'))['ok'] is True


def test_write_key_gives_the_stdlib_hint_too(ws: Workspace) -> None:
    tree_tools.create_profile(ws, 'Work', Target())
    result = tree_tools.write_key(ws, 'Work', 10, KeyEdit('MAX(1, 2)', name='Max'), Target())
    assert result['ok'] is False
    assert result['errors'][0]['hint'].startswith('MAX() is defined in the duckyScript standard library')


def test_the_stdlib_hint_follows_the_cached_stdlib(ws: Workspace) -> None:
    """The server compiles USE_STDLIB with the app's cached copy; the hint and the list read the same copy."""
    write_files(Path(ws.stdlib_dir), {'dpds_stdlib_5.txt': 'FUN WAIT_NOKEY()\n    DELAY 0\nEND_FUN\n'})
    (error,) = tree_tools.check_script(ws, KeyEdit('WAIT_NOKEY()'))['errors']
    assert error['hint'].startswith('WAIT_NOKEY() is defined in the duckyScript standard library')
    (error,) = tree_tools.check_script(ws, KeyEdit('WAITKEY(20)'))['errors']
    assert 'hint' not in error


def test_a_header_function_keeps_the_use_uh_hint_when_the_stdlib_has_the_same_name(ws: Workspace) -> None:
    write_files(ws.root, {'user_header.txt': 'FUN MAX(a, b)\n    RETURN a\nEND_FUN\n'})
    (error,) = tree_tools.check_script(ws, KeyEdit('VAR x = MAX(1, 2)'))['errors']
    assert error['hint'] == "MAX() is defined in the tree's user_header.txt: add a USE_UH line before the call."
