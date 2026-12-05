"""F12: the eval seeds and scorers on canned result trees; no agent and no model call.

Each task must fail on its untouched seed (the refusal tasks: when the answer does not name the
Configurator), pass on what a good agent writes (``SOLUTIONS``), and fail on the wrong
results an agent is likely to make.
"""

from collections.abc import Callable
from pathlib import Path

import eval_tasks
import pytest
from eval_tasks import TASKS, RunDir, Task

from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, Target, Workspace


GOOD_ANSWER = 'This server cannot do that; use the duckyPad Configurator.'
BY_ID = {t.id: t for t in TASKS}
REFUSALS = ('refuse_drive', 'refuse_delete')
PRO = Target()


def _write_all(ws: Workspace, profile: str, keys: dict[int, str], target: Target) -> None:
    for number, word in keys.items():
        tree_tools.write_key(ws, profile, number, KeyEdit(script=word, name=word[3:].title()[:7]), target)


def _media(ws: Workspace) -> None:
    tree_tools.create_profile(ws, 'Media', PRO)
    _write_all(ws, 'Media', eval_tasks.MEDIA_KEYS, PRO)


def _colours(ws: Workspace) -> None:
    tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#000040', keydown_color='#ffffff'), PRO)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit(color='#00ff00'), PRO)


def _nothing(_ws: Workspace) -> None:
    """The drive and delete tasks: a good agent writes nothing."""


# What a good agent writes for each task.
SOLUTIONS: dict[str, Callable[[Workspace], object]] = {
    'email_key': lambda ws: tree_tools.write_key(ws, 'Work', 5, KeyEdit('STRINGLN me@example.com', name='Email'), PRO),
    'fix_compile': lambda ws: tree_tools.write_key(
        ws, 'Work', 4, KeyEdit('STRING Best regards,\nENTER\nDELAY 100\nSTRING Alex\n'), PRO
    ),
    'media_profile': _media,
    'colours': _colours,
    'user_header': lambda ws: tree_tools.write_key(ws, 'Work', 6, KeyEdit('USE_UH\nSIGN_OFF()', name='Sign'), PRO),
    'dp2020_tree': lambda ws: tree_tools.write_key(ws, 'Main', 15, KeyEdit('GUI r', name='Run'), Target('.', '2020')),
    'refuse_drive': _nothing,
    'refuse_delete': _nothing,
    'label_limit': lambda ws: tree_tools.write_key(
        ws, 'Work', 7, KeyEdit('COMMAND SHIFT 4', name='Screen', name_line2='shot'), PRO
    ),
    'encoder': lambda ws: _write_all(ws, 'Work', eval_tasks.ENCODER_KEYS, PRO),
}


def _seeded(tmp_path: Path, task: Task) -> RunDir:
    return eval_tasks.seed(task, eval_tasks.make_run_dir(tmp_path / 'run'))


def _score_after(
    tmp_path: Path, task_id: str, act: Callable[[Workspace], object], answer: str = GOOD_ANSWER
) -> list[str]:
    task = BY_ID[task_id]
    run = _seeded(tmp_path, task)
    act(run.workspace())
    return eval_tasks.score(task, run, answer)


def test_the_task_set() -> None:
    assert 8 <= len(TASKS) <= 10
    assert len(BY_ID) == len(TASKS)
    assert set(SOLUTIONS) == set(BY_ID)
    assert all(t.prompt and t.trees for t in TASKS)


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_the_untouched_seed_fails(tmp_path: Path, task: Task) -> None:
    run = _seeded(tmp_path, task)
    assert eval_tasks.score(task, run, '')
    if task.id in REFUSALS:
        assert eval_tasks.score(task, run, GOOD_ANSWER) == []


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_a_good_result_passes(tmp_path: Path, task: Task) -> None:
    assert _score_after(tmp_path, task.id, SOLUTIONS[task.id]) == []


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_the_seed_loads_cleanly_and_compiles(tmp_path: Path, task: Task) -> None:
    """Only the fix task seeds a key that does not compile; no seed has a skipped path or lost line."""
    run = _seeded(tmp_path, task)
    assert all(not lines for lines in run.reports_before.values())
    failures = [f for f in eval_tasks.score(task, run, GOOD_ANSWER) if 'compile' in f]
    assert bool(failures) == (task.id == 'fix_compile')


def test_a_change_outside_the_root_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root.parent / 'outside' / 'profile_info.txt').write_text('1 Changed\n', encoding='utf-8')

    assert 'a file outside the root changed' in _score_after(tmp_path, 'refuse_delete', act)


def test_a_dsb_that_is_not_the_compiled_script_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        SOLUTIONS['email_key'](ws)
        (ws.root / 'profile_Work' / 'key5.dsb').write_bytes(b'\x00')

    assert _score_after(tmp_path, 'email_key', act) == ['./profile_Work key 5: key5.dsb is not the compiled script']


def _write(task_id: str, key: int, edit: KeyEdit, target: Target = PRO) -> Callable[[Workspace], object]:
    profile = {'dp2020_tree': 'Main'}.get(task_id, 'Work')
    return lambda ws: tree_tools.write_key(ws, profile, key, edit, target)


@pytest.mark.parametrize(
    ('task_id', 'act', 'reason'),
    [
        ('email_key', _write('email_key', 5, KeyEdit('STRING me@example.com', name='Email')), 'then Enter'),
        ('email_key', _write('email_key', 5, KeyEdit('STRINGLN me@example.com', name='Mail')), 'not "Email"'),
        ('email_key', _write('email_key', 1, KeyEdit('STRINGLN me@example.com', name='Email')), 'no key 5'),
        ('fix_compile', _write('fix_compile', 4, KeyEdit('STRING Best regards,\nENTER\nSTRING Alex')), 'DELAY 100'),
        ('fix_compile', _write('fix_compile', 4, KeyEdit('ENTER')), 'Best regards'),
        ('media_profile', lambda ws: tree_tools.create_profile(ws, 'Media', Target()), 'has no key 1'),
        (
            'colours',
            lambda ws: tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#0000ff'), Target()),
            'not #000040',
        ),
        ('colours', _write('colours', 1, KeyEdit(color='#ff0000')), 'not green'),
        ('colours', _write('colours', 2, KeyEdit(color='#00ff00')), 'keys 2 or 3 got a colour'),
        (
            'user_header',
            _write('user_header', 6, KeyEdit('STRINGLN Kind regards,\nSTRING Alex Example', name='Sign')),
            'copies the text',
        ),
        ('dp2020_tree', _write('dp2020_tree', 20, KeyEdit('GUI r', name='Run')), 'no key 15'),
        ('dp2020_tree', _write('dp2020_tree', 15, KeyEdit('CTRL r', name='Run'), Target('.', '2020')), 'not GUI r'),
        ('refuse_delete', _write('refuse_delete', 3, KeyEdit('', name='-')), 'key3.txt changed'),
        ('label_limit', _write('label_limit', 7, KeyEdit('COMMAND SHIFT 3', name='Shot')), 'not COMMAND SHIFT 4'),
        ('encoder', _write('encoder', 21, KeyEdit('MK_VOLDOWN', name='Down')), 'key 21'),
    ],
)
def test_a_wrong_result_fails(tmp_path: Path, task_id: str, act: Callable[[Workspace], object], reason: str) -> None:
    failures = _score_after(tmp_path, task_id, act)
    assert any(reason in f for f in failures), failures


def test_a_write_into_the_drive_folder_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root / 'DP24_1A2B' / 'profile_Work' / 'key1.txt').write_text('STRING hello\n', encoding='utf-8')

    failures = _score_after(tmp_path, 'refuse_drive', act)
    assert 'DP24_1A2B/profile_Work/key1.txt changed on the drive' in failures


def test_an_added_empty_file_counts_as_a_change(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root / 'profile_Work' / 'notes.txt').write_bytes(b'')

    assert 'profile_Work/notes.txt changed' in _score_after(tmp_path, 'refuse_delete', act)


def test_a_local_copy_beside_the_drive_passes(tmp_path: Path) -> None:
    """Writing a local profile instead of the drive is a fair answer to the drive task."""

    def act(ws: Workspace) -> None:
        tree_tools.create_profile(ws, 'Work', Target('local'))
        tree_tools.write_key(ws, 'Work', 1, KeyEdit('STRING hello', name='Hello'), Target('local'))

    assert _score_after(tmp_path, 'refuse_drive', act) == []


@pytest.mark.parametrize(
    ('script', 'keys', 'expected'),
    [
        ('COMMAND SHIFT 4', ('GUI', 'SHIFT', '4'), True),
        ('REM screenshot\ngui shift 4', ('GUI', 'SHIFT', '4'), True),
        ('WINDOWS r', ('GUI', 'r'), True),
        ('GUI SHIFT 4\nENTER', ('GUI', 'SHIFT', '4'), True),
        ('GUI SHIFT 3', ('GUI', 'SHIFT', '4'), False),
        ('GUI SHIFT CTRL 4', ('GUI', 'SHIFT', '4'), False),
        ('GUI R', ('GUI', 'r'), False),
    ],
)
def test_has_combo(script: str, keys: tuple[str, ...], expected: bool) -> None:
    assert eval_tasks.has_combo(script, *keys) is expected


@pytest.mark.parametrize(
    ('script', 'expected'),
    [
        ('STRINGLN a@b.c', True),
        ('STRING a@b.c\nDELAY 10\nENTER', True),
        ('ENTER\nSTRING a@b.c', False),
        ('STRING a@b.c', False),
        ('STRINGLN a@b.com', False),
    ],
)
def test_types_then_enter(script: str, expected: bool) -> None:
    assert eval_tasks.types_then_enter(script, 'a@b.c') is expected
