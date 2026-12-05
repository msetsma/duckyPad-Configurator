"""F12: the duckyScript names for agents: ``keywords.list_keywords`` and the ``hint`` a compile error gets."""

from pathlib import Path

import pytest

from dpconfig.entrypoints.mcp_server import keywords, tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Workspace
from mcp_server.mcp_support import make_workspace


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
    groups = keywords.list_keywords()
    assert {'MK_PP', 'MK_NEXT', 'MK_PREV', 'MK_MUTE'} <= set(groups['media_keys'])
    assert {'CTRL', 'SHIFT', 'GUI', 'COMMAND'} <= set(groups['modifiers'])
    assert {'ENTER', 'F12', 'SPACE'} <= set(groups['keys'])
    assert {'DELAY', 'STRING'} <= set(groups['functions'])
    assert {'REPEAT', 'FUN', 'VAR'} <= set(groups['commands'])
    assert 'LMOUSE' in groups['mouse_buttons']
    assert '_TIME_MS' in groups['variables']
    assert groups['directives'] == ['USE_STDLIB', 'USE_UH']
    names = [n for key, group in groups.items() if key != 'usage' for n in group]
    assert len(names) == len(set(names))
