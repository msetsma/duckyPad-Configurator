"""F12: the tasks for what the first harder tasks left out: a loop that needs ``IF`` and ``LBREAK``
(``fizz_break``), the OLED commands (``oled_mute``) and a profile set to landscape (``landscape_key``).

``test_eval_tasks`` checks every task's seed and its good result; this file checks that these three
accept a correct script in other forms and fail the wrong results an agent is likely to write. No model call.
"""

from collections.abc import Callable
from pathlib import Path

import eval_tasks
import pytest
import scoring
from eval_tasks import TASKS

from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, Target, Workspace
from mcp_evals.task_solutions import FIZZ_SOLUTION, OLED_SOLUTION


BY_ID = {t.id: t for t in TASKS}
PRO = Target()


def _key(number: int, label: str, script: str) -> Callable[[Workspace], object]:
    return lambda ws: tree_tools.write_key(ws, 'Work', number, KeyEdit(script, name=label), PRO)


def _score(tmp_path: Path, task_id: str, act: Callable[[Workspace], object]) -> list[str]:
    run = scoring.seed(BY_ID[task_id], scoring.make_run_dir(tmp_path / 'run'))
    act(run.workspace())
    return scoring.score(BY_ID[task_id], run)


# --- fizz_break: key 11 types 1 to 10, Fizz for each multiple of 3, from an endless loop left by LBREAK ---

FIZZ = FIZZ_SOLUTION
FIZZ_FORMS = {
    'WHILE TRUE, the break first, STRING then ENTER': 'VAR i = 0\nWHILE TRUE\n    i += 1\n    IF i > 10\n        LBREAK\n'
    '    END_IF\n    IF i % 3 == 0\n        STRING Fizz\n    ELSE\n        STRING $i\n    END_IF\n    ENTER\nEND_WHILE',
    'a function that types one line': 'FUN SAY(n)\n    IF n % 3 == 0 THEN\n        STRINGLN Fizz\n    ELSE\n'
    '        STRINGLN $n\n    END_IF\nEND_FUN\nVAR i = 1\nWHILE 1\n    SAY(i)\n    IF i == 10 THEN\n        LBREAK\n'
    '    END_IF\n    i += 1\nEND_WHILE',
}


@pytest.mark.parametrize('script', FIZZ_FORMS.values(), ids=list(FIZZ_FORMS))
def test_fizz_break_passes_in_other_forms(tmp_path: Path, script: str) -> None:
    assert _score(tmp_path, 'fizz_break', _key(11, 'Fizz', script)) == []


UNROLLED_FIZZ = ''.join(f'STRINGLN {"Fizz" if n % 3 == 0 else n}\n' for n in range(1, 11))
BOUNDED_FIZZ = (
    'VAR i = 1\nWHILE i <= 10\n    IF i % 3 == 0 THEN\n        STRINGLN Fizz\n    ELSE\n        STRINGLN $i\n'
    '    END_IF\n    i += 1\nEND_WHILE'
)
NO_LBREAK = 'key 11 leaves no WHILE loop with LBREAK'
WRONG_FIZZ = {
    'BREAK, the Pause/Break key, for LBREAK': (FIZZ.replace('LBREAK', 'BREAK'), 'more than 10000 lines run'),
    'Fizz on the wrong numbers': (FIZZ.replace('i % 3 == 0', 'i % 3 == 1'), "key 11 types 'Fizz\\n2\\n3\\nFizz"),
    'stops at 9': (FIZZ.replace('i == 10', 'i == 9'), "types '1\\n2\\nFizz\\n4\\n5\\nFizz\\n7\\n8\\nFizz\\n', not"),
    'a loop that ends without LBREAK': (BOUNDED_FIZZ, NO_LBREAK),
    'an LBREAK in a REM_BLOCK': (
        BOUNDED_FIZZ.replace('    i += 1', '    REM_BLOCK\n    LBREAK\n    END_REM\n    i += 1'),
        NO_LBREAK,
    ),
    'an LBREAK in an IF that never runs': (
        BOUNDED_FIZZ.replace('    i += 1', '    IF i > 100 THEN\n        LBREAK\n    END_IF\n    i += 1'),
        NO_LBREAK,
    ),
    'unrolled': (UNROLLED_FIZZ, NO_LBREAK),
    'no Enter': (FIZZ.replace('STRINGLN', 'STRING'), "key 11 types '12Fizz45Fizz78Fizz10', not"),
    'a key read in the loop': (
        FIZZ.replace('IF i == 10 THEN', 'IF i == 10 || _READKEY == 1 THEN'),
        'does not follow: line 8, IF i == 10 || _READKEY == 1 THEN: ',
    ),
}


@pytest.mark.parametrize(('script', 'reason'), WRONG_FIZZ.values(), ids=list(WRONG_FIZZ))
def test_a_wrong_fizz_break_fails(tmp_path: Path, script: str, reason: str) -> None:
    failures = _score(tmp_path, 'fizz_break', _key(11, 'Fizz', script))
    assert any(reason in f for f in failures), failures


def test_fizz_break_wants_its_label(tmp_path: Path) -> None:
    assert 'key 11 label is \'Buzz\', not "Fizz"' in _score(tmp_path, 'fizz_break', _key(11, 'Buzz', FIZZ))


# --- oled_mute: key 12 mutes, shows only "Muted" for two seconds, then brings the normal screen back ---

OLED = OLED_SOLUTION
OLED_FORMS = {
    'centred, mute last': 'OLED_CLEAR\nOLED_CURSOR 0 60\nOLED_CPRINT Muted\nOLED_UPDATE\nDELAY 2000\nOLED_RESTORE\n'
    'MK_MUTE',
    'no cursor, two delays, an update after the restore': 'MK_MUTE\nOLED_CLEAR\nOLED_PRINT Muted\nOLED_UPDATE\n'
    'DELAY 1000\nDELAY 1000\nOLED_RESTORE\nOLED_UPDATE',
    'the screen in a function': 'FUN SHOW(ms)\n    OLED_CLEAR\n    OLED_PRINT Muted\n    OLED_UPDATE\n    DELAY ms\n'
    '    OLED_RESTORE\nEND_FUN\nMK_MUTE\nSHOW(2000)',
    'the update repeated': OLED.replace('OLED_UPDATE', 'OLED_UPDATE\nOLED_UPDATE'),
}


@pytest.mark.parametrize('script', OLED_FORMS.values(), ids=list(OLED_FORMS))
def test_oled_mute_passes_in_other_forms(tmp_path: Path, script: str) -> None:
    assert _score(tmp_path, 'oled_mute', _key(12, 'Mute', script)) == []


SCREEN = 'its screen commands are'
WRONG_OLED = {
    'no OLED_UPDATE': (OLED.replace('OLED_UPDATE\n', ''), SCREEN),
    'no OLED_RESTORE': (OLED.replace('\nOLED_RESTORE', ''), SCREEN),
    'no OLED_CLEAR': (OLED.replace('OLED_CLEAR\n', ''), SCREEN),
    'the update before the print': (
        OLED.replace('OLED_PRINT Muted\nOLED_UPDATE', 'OLED_UPDATE\nOLED_PRINT Muted'),
        SCREEN,
    ),
    'a frame round the word': (OLED.replace('OLED_UPDATE', 'OLED_RECT 0 0 127 127 0\nOLED_UPDATE'), SCREEN),
    'the wrong word': (OLED.replace('Muted', 'Mute'), SCREEN),
    'too short': (OLED.replace('DELAY 2000', 'DELAY 200'), 'key 12 shows Muted for 200 ms, not 2000'),
    'no mute': (OLED.replace('MK_MUTE\n', ''), 'key 12 does not press MK_MUTE once'),
    'typed instead of shown': (
        OLED.replace('OLED_PRINT', 'STRING'),
        'does more than mute and show Muted: STRING Muted',
    ),
}


@pytest.mark.parametrize(('script', 'reason'), WRONG_OLED.values(), ids=list(WRONG_OLED))
def test_a_wrong_oled_mute_fails(tmp_path: Path, script: str, reason: str) -> None:
    failures = _score(tmp_path, 'oled_mute', _key(12, 'Mute', script))
    assert any(reason in f for f in failures), failures


# --- landscape_key: the top-right key, as the user holds a profile set to landscape ---


def test_the_landscape_top_right_key_is_the_one_the_app_draws_there() -> None:
    """Landscape turns the 4-column, 5-row grid a quarter to the left.

    Portrait column ``c`` becomes landscape row ``3 - c`` and portrait row ``r`` landscape column ``r``, so the
    top-right corner (landscape row 0, column 4) is portrait row 4, column 3.
    """
    columns, rows = 4, 5
    landscape_row, landscape_column = 0, rows - 1
    slot = columns * landscape_column + (columns - 1 - landscape_row)
    assert slot + 1 == eval_tasks.LANDSCAPE_TOP_RIGHT == 20


def test_the_landscape_seed_is_set_to_landscape(tmp_path: Path) -> None:
    run = scoring.seed(BY_ID['landscape_key'], scoring.make_run_dir(tmp_path / 'run'))
    assert tree_tools.read_profile(run.workspace(), 'Work', PRO)['landscape'] is True


WRONG_LANDSCAPE: dict[str, tuple[Callable[[Workspace], object], str]] = {
    'the portrait top-right key': (_key(4, 'Lock', 'GUI l'), 'Work has no key 20'),
    'the landscape bottom-right key': (_key(17, 'Lock', 'GUI l'), 'profile_Work/key17.txt changed'),
    'turned back to portrait': (
        lambda ws: tree_tools.write_profile_config(ws, 'Work', ProfileEdit(landscape=False), PRO),
        'profile_Work/config.txt: the profile settings changed',
    ),
    'Win+Shift+L': (_key(20, 'Lock', 'GUI L'), "key 20 is 'GUI L', not GUI l"),
    'a long label': (_key(20, 'Lock it', 'GUI l'), "key 20 label is 'Lock it', not 'Lock'"),
}


@pytest.mark.parametrize(('act', 'reason'), WRONG_LANDSCAPE.values(), ids=list(WRONG_LANDSCAPE))
def test_a_wrong_landscape_key_fails(tmp_path: Path, act: Callable[[Workspace], object], reason: str) -> None:
    failures = _score(tmp_path, 'landscape_key', act)
    assert any(reason in f for f in failures), failures
