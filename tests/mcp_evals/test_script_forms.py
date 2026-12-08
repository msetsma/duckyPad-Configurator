"""F12: the ``item_list`` and ``stdlib_wait`` scorers on correct scripts in the other forms duckyScript allows.

A correct list or guarded lock written with ``IF``, ``LBREAK``, ``CONTINUE`` or a function that calls
another passes. A wrong one fails with its reason, and a line the tracer cannot follow fails with that
line (``script_trace``), never a guess. No model call.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
import scoring
from eval_tasks import TASKS

from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Target, Workspace


BY_ID = {t.id: t for t in TASKS}
ITEM = 'FUN TYPE_ITEM(n)\n    STRINGLN Item $n\nEND_FUN\n'
NEXT = 'FUN NEXT(n)\n    RETURN n + 1\nEND_FUN\n'


def _key(number: int, label: str, script: str) -> Callable[[Workspace], object]:
    return lambda ws: tree_tools.write_key(ws, 'Work', number, KeyEdit(script, name=label), Target())


def _score(tmp_path: Path, task_id: str, act: Callable[[Workspace], object]) -> list[str]:
    run = scoring.seed(BY_ID[task_id], scoring.make_run_dir(tmp_path / 'run'))
    act(run.workspace())
    return scoring.score(BY_ID[task_id], run)


ITEM_LISTS = {
    'lbreak at the end': 'VAR i = 1\nWHILE 1\n    TYPE_ITEM(i)\n    IF i == 5 THEN\n        LBREAK\n    END_IF\n'
    '    i = i + 1\nEND_WHILE',
    'lbreak first, WHILE TRUE': 'VAR i = 0\nWHILE TRUE\n    i += 1\n    IF i > 5\n        LBREAK\n    END_IF\n'
    '    TYPE_ITEM(i)\nEND_WHILE',
    'continue': 'VAR i = 0\nWHILE i < 8\n    i = i + 1\n    IF i > 5 THEN\n        CONTINUE\n    END_IF\n'
    '    TYPE_ITEM(i)\nEND_WHILE',
    'else': 'VAR i = 1\nVAR going = 1\nWHILE going\n    TYPE_ITEM(i)\n    IF i < 5 THEN\n        i += 1\n    ELSE\n'
    '        going = 0\n    END_IF\nEND_WHILE',
    'the loop in a function that calls TYPE_ITEM': 'FUN TYPE_LIST(count)\n    VAR i = 1\n    WHILE i <= count\n'
    '        TYPE_ITEM(i)\n        i = i + 1\n    END_WHILE\nEND_FUN\nTYPE_LIST(5)',
    'comments and a DEFINE': 'REM a list\nDEFINE LAST 5\nVAR $i = 1 // first\nWHILE $i <= LAST\n'
    '    TYPE_ITEM($i) // one line\n    $i += 1\nEND_WHILE',
    'the call in a function the loop calls': 'FUN ONE(k)\n    TYPE_ITEM(k)\nEND_FUN\nVAR i = 1\nWHILE i <= 5\n'
    '    ONE(i)\n    i += 1\nEND_WHILE',
}


@pytest.mark.parametrize('body', ITEM_LISTS.values(), ids=list(ITEM_LISTS))
def test_a_correct_item_list_passes_in_every_form(tmp_path: Path, body: str) -> None:
    assert _score(tmp_path, 'item_list', _key(9, 'List', ITEM + body)) == []


LOOP = 'VAR i = 1\nWHILE i <= 5\n    TYPE_ITEM(i)\n    i = i + 1\nEND_WHILE'
ITEM_FUNCTIONS = {
    'ENTER with a comment': 'FUN TYPE_ITEM(n)\n    STRING Item $n\n    ENTER // new line\nEND_FUN\n',
    'a REM_BLOCK in the body': 'FUN TYPE_ITEM(n)\n    REM_BLOCK\n    one item\n    END_REM\n    STRINGLN Item $n\nEND_FUN\n',
    'a tab after STRINGLN': 'FUN TYPE_ITEM(n)\n    STRINGLN\tItem $n\nEND_FUN\n',
    'a space after the FUN line': 'FUN TYPE_ITEM(n) \n    STRINGLN Item $n\nEND_FUN\n',
}


@pytest.mark.parametrize('function', ITEM_FUNCTIONS.values(), ids=list(ITEM_FUNCTIONS))
def test_a_correct_item_function_passes_as_the_compiler_reads_it(tmp_path: Path, function: str) -> None:
    assert _score(tmp_path, 'item_list', _key(9, 'List', function + LOOP)) == []


WRONG_ITEM_FUNCTIONS = {
    'a DEFINE that renames Item': ('DEFINE Item Thing\n' + ITEM, 'TYPE_ITEM does not take one number'),
    'a space after the item': (ITEM.replace('$n', '$n '), "key 9 types 'Item 1 \\nItem 2 \\n"),
    'a helper whose name starts with REM': (
        'FUN REMARK()\n    STRING x\nEND_FUN\n' + ITEM.replace('$n\n', '$n\n    REMARK()\n'),
        'TYPE_ITEM does not take one number',
    ),
}


@pytest.mark.parametrize(('function', 'reason'), WRONG_ITEM_FUNCTIONS.values(), ids=list(WRONG_ITEM_FUNCTIONS))
def test_a_wrong_item_function_fails_as_the_compiler_reads_it(tmp_path: Path, function: str, reason: str) -> None:
    failures = _score(tmp_path, 'item_list', _key(9, 'List', function + LOOP))
    assert any(reason in f for f in failures), failures


WRONG_ITEM_LISTS = {
    'an LBREAK one item early': (
        ITEM_LISTS['lbreak at the end'].replace('i == 5', 'i == 4'),
        'calls TYPE_ITEM with [1, 2, 3, 4], not 1 to 5',
    ),
    'BREAK, the Pause/Break key, for LBREAK': (
        ITEM_LISTS['lbreak at the end'].replace('LBREAK', 'BREAK'),
        'more than 10000 lines run',
    ),
    'a heading typed outside TYPE_ITEM': (
        'STRINGLN My list\n' + ITEM_LISTS['continue'],
        'does something outside TYPE_ITEM: STRINGLN My list',
    ),
    'the list function called twice': (
        ITEM_LISTS['the loop in a function that calls TYPE_ITEM'] + '\nTYPE_LIST(5)',
        'calls TYPE_ITEM with [1, 2, 3, 4, 5, 1, 2, 3, 4, 5]',
    ),
    'unrolled calls in a function, next to an empty loop': (
        'FUN ALL()\n' + ''.join(f'    TYPE_ITEM({n})\n' for n in range(1, 6)) + 'END_FUN\nALL()\n'
        'VAR i = 0\nWHILE i < 0\nEND_WHILE',
        'no WHILE loop that makes every call',
    ),
    'one call line in a function called five times, next to an empty loop': (
        'FUN ONE(k)\n    TYPE_ITEM(k)\nEND_FUN\n'
        + ''.join(f'ONE({n})\n' for n in range(1, 6))
        + 'VAR i = 0\nWHILE i < 0\nEND_WHILE',
        'no WHILE loop that makes every call',
    ),
    'unrolled calls in a loop that runs once': (
        'VAR i = 0\nWHILE i < 1\n' + ''.join(f'    TYPE_ITEM({n})\n' for n in range(1, 6)) + '    i += 1\nEND_WHILE',
        'calls TYPE_ITEM from 5 lines, not from one line in a loop',
    ),
    'a VAR only in a REM_BLOCK': (
        (
            'FUN LIST(k)\n    WHILE k <= 5\n        TYPE_ITEM(k)\n        k += 1\n    END_WHILE\nEND_FUN\n'
            'REM_BLOCK\nVAR i = 1\nEND_REM\nLIST(1)'
        ),
        'declares no VAR for its loop',
    ),
    'the same call written five times in a loop that runs once': (
        'VAR i = 1\nWHILE i < 2\n' + '    TYPE_ITEM(i)\n    i += 1\n' * 5 + 'END_WHILE',
        'calls TYPE_ITEM from 5 lines, not from one line in a loop',
    ),
    'a condition on a key light': (
        ITEM_LISTS['continue'].replace('IF i > 5 THEN', 'IF _IS_NUMLOCK_ON THEN'),
        'does not follow: line 7, IF _IS_NUMLOCK_ON THEN: ',
    ),
    'a call inside an expression': (
        NEXT + 'VAR i = 1\nWHILE i <= 5\n    TYPE_ITEM(i)\n    i = NEXT(i)\nEND_WHILE',
        'does not follow: line 10, i = NEXT(i): ',
    ),
}


@pytest.mark.parametrize(('body', 'reason'), WRONG_ITEM_LISTS.values(), ids=list(WRONG_ITEM_LISTS))
def test_a_wrong_or_unfollowed_item_list_fails_with_its_reason(tmp_path: Path, body: str, reason: str) -> None:
    failures = _score(tmp_path, 'item_list', _key(9, 'List', ITEM + body))
    assert any(reason in f for f in failures), failures


WAIT_LOCKS = {
    'the lock in a function of the script': 'USE_STDLIB\nFUN LOCK()\n    GUI l\nEND_FUN\nWAITKEY(20)\nLOCK()',
    'the wait in a function of the script': 'USE_STDLIB\nFUN GUARD(key)\n    WAITKEY(key)\nEND_FUN\nGUARD(20)\nWINDOWS l',
    'inside an IF that runs': 'USE_STDLIB\nVAR armed = 1\nIF armed == 1 THEN\n    WAITKEY(20)\n    GUI l\nEND_IF',
    'a DEFINE, comments and a delay': 'USE_STDLIB\nDEFINE GUARD_KEY 20\n// wait first\nWAITKEY(GUARD_KEY)\n'
    'DELAY 50\nGUI l // lock',
    'a comment after USE_STDLIB': 'USE_STDLIB // standard library\nWAITKEY(20)\nGUI l',
}


@pytest.mark.parametrize('script', WAIT_LOCKS.values(), ids=list(WAIT_LOCKS))
def test_a_correct_guarded_lock_passes_in_every_form(tmp_path: Path, script: str) -> None:
    assert _score(tmp_path, 'stdlib_wait', _key(10, 'Lock', script)) == []


WRONG_WAIT_LOCKS = {
    'the wait in an IF that does not run': (
        'USE_STDLIB\nIF 0 THEN\n    WAITKEY(20)\nEND_IF\nGUI l',
        'does not call the standard library function WAITKEY(20) once',
    ),
    'the wait in an ELSE that does not run': (
        'USE_STDLIB\nIF 1 THEN\n    GUI l\nELSE\n    WAITKEY(20)\nEND_IF',
        'does not call the standard library function WAITKEY(20) once',
    ),
    'a lock function nobody calls': (
        'USE_STDLIB\nFUN LOCK()\n    GUI l\nEND_FUN\nWAITKEY(20)',
        'does not press Windows+L after the wait',
    ),
    'more than the lock in the lock function': (
        'USE_STDLIB\nFUN LOCK()\n    STRING bye\n    GUI l\nEND_FUN\nWAITKEY(20)\nLOCK()',
        'does more than wait for key 20 and press Windows+L: STRING bye',
    ),
    'a wait of its own on a key read': (
        'USE_STDLIB\nWHILE _READKEY != 20\n    DELAY 10\nEND_WHILE\nGUI l',
        'does not follow: line 2, WHILE _READKEY != 20: ',
    ),
}


@pytest.mark.parametrize(('script', 'reason'), WRONG_WAIT_LOCKS.values(), ids=list(WRONG_WAIT_LOCKS))
def test_a_wrong_or_unfollowed_guarded_lock_fails_with_its_reason(tmp_path: Path, script: str, reason: str) -> None:
    failures = _score(tmp_path, 'stdlib_wait', _key(10, 'Lock', script))
    assert any(reason in f for f in failures), failures
