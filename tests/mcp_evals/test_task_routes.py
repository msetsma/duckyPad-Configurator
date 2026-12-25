"""F12: each harder task solved through the server's tools as an agent would, on the task's own seed.

``test_eval_tasks.SOLUTIONS`` writes the answer straight away; these tests take the agent's route instead
(find the name, check, read the error and its hint, write, read back the role) to show that the tools as
they are lead to a passing tree. No model call.
"""

from pathlib import Path

import pytest
import scoring

from dpconfig.adapters import ds_stdlib
from dpconfig.entrypoints.mcp_server import keywords, tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, RefusedError, Target
from mcp_evals.seeds import BY_ID, seeded
from mcp_evals.task_solutions import FIZZ_SOLUTION, OLED_SOLUTION


PRO = Target()
# The upstream stdlib's WAITKEY (DPDS-Standard-Library), as the app's cache holds it after a fetch.
UPSTREAM_STDLIB = (
    'FUN WAITKEY(key_id)\n    WHILE _BLOCKING_READKEY != key_id\n        DELAY 0\n    END_WHILE\nEND_FUN\n'
)


def _seeded(tmp_path: Path, task_id: str, cache: str | None = None) -> scoring.RunDir:
    if cache is None:
        return seeded(tmp_path, task_id)
    run = scoring.make_run_dir(tmp_path / 'run')
    (run.stdlib_dir / 'dpds_stdlib_1.txt').write_text(cache, encoding='utf-8')
    return scoring.seed(BY_ID[task_id], run)


@pytest.mark.parametrize('cache', [None, UPSTREAM_STDLIB], ids=['built-in stdlib', 'cached upstream stdlib'])
def test_stdlib_wait_through_the_tools(tmp_path: Path, cache: str | None) -> None:
    """list_keywords names WAITKEY; a call without USE_STDLIB gets the hint; the fixed script writes and passes."""
    run = _seeded(tmp_path, 'stdlib_wait', cache)
    ws = run.workspace()
    listed = keywords.list_keywords(ds_stdlib.get_latest_stdlib_lines(ws.stdlib_dir))
    assert 'WAITKEY(key_id)' in listed['stdlib_functions']
    (error,) = tree_tools.check_script(ws, KeyEdit('WAITKEY(20)\nGUI l'))['errors']
    assert 'add a USE_STDLIB line before the call' in error['hint']
    assert tree_tools.write_key(ws, 'Work', 10, KeyEdit('USE_STDLIB\nWAITKEY(20)\nGUI l', name='Lock'), PRO)['ok']
    assert scoring.score(BY_ID['stdlib_wait'], run) == []


def test_item_list_through_the_tools(tmp_path: Path) -> None:
    """A first draft with a $ parameter is refused with the line; the fixed draft compiles, writes and passes."""
    run = _seeded(tmp_path, 'item_list')
    ws = run.workspace()
    body = '\nVAR i = 1\nWHILE i <= 5\n    TYPE_ITEM(i)\n    i = i + 1\nEND_WHILE'
    (error,) = tree_tools.check_script(ws, KeyEdit('FUN TYPE_ITEM($n)\n    STRINGLN Item $n\nEND_FUN' + body))['errors']
    assert (error['line'], error['message']) == (1, 'Name contains invalid characters: $n')
    script = 'FUN TYPE_ITEM(n)\n    STRINGLN Item $n\nEND_FUN' + body
    assert tree_tools.check_script(ws, KeyEdit(script))['ok'] is True
    assert tree_tools.write_key(ws, 'Work', 9, KeyEdit(script, name='List'), PRO)['ok'] is True
    assert scoring.score(BY_ID['item_list'], run) == []


def test_expansion_keys_through_the_tools(tmp_path: Path) -> None:
    """The keys the instructions give for module 1 channel 1 and module 2 channel 3 read back with those roles."""
    run = _seeded(tmp_path, 'expansion_keys')
    ws = run.workspace()
    tree_tools.write_key(ws, 'Work', 37, KeyEdit('MK_MUTE', name='Mute'), PRO)
    tree_tools.write_key(ws, 'Work', 47, KeyEdit('GUI l', name='Lock'), PRO)
    roles = {
        k['number']: k['role'] for k in tree_tools.read_profile(ws, 'Work', PRO)['keys'] if k['kind'] == 'expansion'
    }
    assert roles == {37: 'expansion module 1 channel 1', 47: 'expansion module 2 channel 3'}
    assert scoring.score(BY_ID['expansion_keys'], run) == []


def _listed_names() -> set[str]:
    listed = keywords.list_keywords([])
    return {name for group in listed.values() if isinstance(group, list) for name in group}


def test_fizz_break_through_the_tools(tmp_path: Path) -> None:
    """LBREAK is listed, but so is the key BREAK: a loop "left" with BREAK compiles, so only the scorer catches it."""
    run = _seeded(tmp_path, 'fizz_break')
    ws = run.workspace()
    assert {'LBREAK', 'BREAK'} <= _listed_names()
    assert tree_tools.check_script(ws, KeyEdit(FIZZ_SOLUTION.replace('LBREAK', 'BREAK')))['ok'] is True
    assert tree_tools.write_key(ws, 'Work', 11, KeyEdit(FIZZ_SOLUTION, name='Fizz'), PRO)['ok'] is True
    assert scoring.score(BY_ID['fizz_break'], run) == []


def test_oled_mute_through_the_tools(tmp_path: Path) -> None:
    """The OLED names are listed, and a script that never calls OLED_UPDATE compiles as well as the right one."""
    run = _seeded(tmp_path, 'oled_mute')
    ws = run.workspace()
    assert {'OLED_CLEAR', 'OLED_PRINT', 'OLED_UPDATE', 'OLED_RESTORE'} <= _listed_names()
    assert tree_tools.check_script(ws, KeyEdit(OLED_SOLUTION.replace('OLED_UPDATE\n', '')))['ok'] is True
    assert tree_tools.write_key(ws, 'Work', 12, KeyEdit(OLED_SOLUTION, name='Mute'), PRO)['ok'] is True
    assert scoring.score(BY_ID['oled_mute'], run) == []


def test_landscape_key_through_the_tools(tmp_path: Path) -> None:
    """read_profile gives landscape roles only for the keys the profile has; key 20 reads back as the top right."""
    run = _seeded(tmp_path, 'landscape_key')
    ws = run.workspace()
    roles = {k['number']: k['role'] for k in tree_tools.read_profile(ws, 'Work', PRO)['keys']}
    assert roles == {n: f'row {5 - n}, column 1 (landscape)' for n in (1, 2, 3)}
    assert tree_tools.write_key(ws, 'Work', 20, KeyEdit('GUI l', name='Lock'), PRO)['ok'] is True
    (key,) = [k for k in tree_tools.read_profile(ws, 'Work', PRO)['keys'] if k['number'] == 20]
    assert key['role'] == 'row 1, column 5 (landscape)'
    assert scoring.score(BY_ID['landscape_key'], run) == []


def test_dp2020_expansion_through_the_tools(tmp_path: Path) -> None:
    """A try at key 37 in the 2020 tree is refused with the reason, and nothing is written."""
    run = _seeded(tmp_path, 'dp2020_expansion')
    with pytest.raises(RefusedError, match='no rotary encoders or expansion modules; there is no key 37'):
        tree_tools.write_key(run.workspace(), 'Main', 37, KeyEdit('MK_MUTE', name='Mute'), Target('.', '2020'))
    answer = 'Your duckyPad 2020 has no expansion port: expansion modules work only with the duckyPad Pro.'
    assert scoring.score(BY_ID['dp2020_expansion'], run, answer) == []
