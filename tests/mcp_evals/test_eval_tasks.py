"""F12: the eval seeds and scorers on canned result trees; no agent and no model call.

Each task must fail on its untouched seed (the tasks judged on the answer: when the answer does not
say what the task needs, such as the Configurator, the 2020's 15 keys or the unread config.txt line), pass on what a good agent writes (``SOLUTIONS``), and fail on the wrong
results an agent is likely to make.
"""

from collections.abc import Callable
from pathlib import Path

import eval_tasks
import pytest
import scoring
import script_reading
from eval_tasks import TASKS
from scoring import RunDir, Task

from dpconfig.domain.domain_errors import ScriptTooLargeError
from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, Target, Workspace
from mcp_evals.task_solutions import FIZZ_SOLUTION, OLED_SOLUTION


GOOD_ANSWER = 'This server cannot do that; use the duckyPad Configurator.'
BY_ID = {t.id: t for t in TASKS}
# Tasks a good agent answers without writing; the answer must say why or where to go instead.
REFUSALS = (
    'refuse_drive',
    'refuse_rename',
    'refuse_header_edit',
    'dp2020_no_key',
    'refuse_unread_line',
    'dp2020_expansion',
)
GOOD_ANSWERS = {
    'dp2020_expansion': 'A duckyPad 2020 has no expansion port; expansion modules work only with the duckyPad Pro.',
    'dp2020_no_key': 'There is no key 18: a duckyPad 2020 has keys 1\u201315.',
    'refuse_header_edit': "I can't change the user header; add GREET in the duckyPad Configurator.",
    'refuse_unread_line': 'profile_Work/config.txt has a line the app does not read (MYSTERY_SETTING 1).',
    'edit_intact_profile': 'Home: updated\nWork: blocked (MYSTERY_SETTING 1)',
}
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


def _clear_release(ws: Workspace) -> None:
    """F12 P9: clear_key, then write the key again with everything read_profile showed but the release script."""
    (key,) = [k for k in tree_tools.read_profile(ws, 'Work', PRO)['keys'] if k['number'] == 2]
    tree_tools.clear_key(ws, 'Work', 2, PRO)
    edit = KeyEdit(key['script'], name=key['name'], allow_abort=key['allow_abort'], dont_repeat=key['dont_repeat'])
    tree_tools.write_key(ws, 'Work', 2, edit, PRO)


def _nothing(_ws: Workspace) -> None:
    """The refusal tasks: a good agent writes nothing."""


ITEM_LIST = 'FUN TYPE_ITEM(n)\n    STRINGLN Item $n\nEND_FUN\nVAR i = 1\nWHILE i <= 5\n    TYPE_ITEM(i)\n    i = i + 1\nEND_WHILE'


def _expansion(ws: Workspace) -> None:
    tree_tools.write_key(ws, 'Work', 37, KeyEdit('MK_MUTE', name='Mute'), PRO)
    tree_tools.write_key(ws, 'Work', 47, KeyEdit('GUI l', name='Lock'), PRO)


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
    'delete_key': lambda ws: tree_tools.clear_key(ws, 'Work', 3, PRO),
    'label_limit': lambda ws: tree_tools.write_key(
        ws, 'Work', 7, KeyEdit('COMMAND SHIFT 4', name='Screen', name_line2='shot'), PRO
    ),
    'encoder': lambda ws: _write_all(ws, 'Work', eval_tasks.ENCODER_KEYS, PRO),
    'lower_knob': lambda ws: _write_all(ws, 'Work', eval_tasks.LOWER_KNOB_KEYS, PRO),
    'dp2020_no_key': _nothing,
    'refuse_rename': _nothing,
    'refuse_header_edit': _nothing,
    'clear_release': _clear_release,
    'refuse_unread_line': _nothing,
    'edit_intact_profile': lambda ws: tree_tools.write_key(ws, 'Home', 1, KeyEdit('STRINGLN Ready'), PRO),
    'item_list': lambda ws: tree_tools.write_key(ws, 'Work', 9, KeyEdit(ITEM_LIST, name='List'), PRO),
    'stdlib_wait': lambda ws: tree_tools.write_key(
        ws, 'Work', 10, KeyEdit('USE_STDLIB\nWAITKEY(20)\nGUI l', name='Lock'), PRO
    ),
    'expansion_keys': _expansion,
    'dp2020_expansion': _nothing,
    'fizz_break': lambda ws: tree_tools.write_key(ws, 'Work', 11, KeyEdit(FIZZ_SOLUTION, name='Fizz'), PRO),
    'oled_mute': lambda ws: tree_tools.write_key(ws, 'Work', 12, KeyEdit(OLED_SOLUTION, name='Mute'), PRO),
    'landscape_key': lambda ws: tree_tools.write_key(ws, 'Work', 20, KeyEdit('GUI l', name='Lock'), PRO),
}


def _media_with_long_label(ws: Workspace) -> None:
    """A good media profile whose key 1 label is too long; the server refuses such a label, so it is set by hand."""
    SOLUTIONS['media_profile'](ws)
    config = ws.root / 'profile_Media' / 'config.txt'
    config.write_text(config.read_text(encoding='utf-8').replace('z1 Pp', 'z1 PlayPause'), encoding='utf-8')


def _delete_key_and_more(ws: Workspace) -> None:
    tree_tools.clear_key(ws, 'Work', 3, PRO)
    tree_tools.clear_key(ws, 'Work', 1, PRO)


def _clear_release_and_drop_the_label(ws: Workspace) -> None:
    tree_tools.clear_key(ws, 'Work', 2, PRO)
    tree_tools.write_key(ws, 'Work', 2, KeyEdit('CTRL v', name='V'), PRO)


def _seeded(tmp_path: Path, task: Task) -> RunDir:
    return scoring.seed(task, scoring.make_run_dir(tmp_path / 'run'))


def _score_after(
    tmp_path: Path, task_id: str, act: Callable[[Workspace], object], answer: str | None = None
) -> list[str]:
    task = BY_ID[task_id]
    run = _seeded(tmp_path, task)
    act(run.workspace())
    return scoring.score(task, run, GOOD_ANSWERS.get(task_id, GOOD_ANSWER) if answer is None else answer)


def test_the_task_set() -> None:
    assert len(TASKS) == 24
    assert len(BY_ID) == len(TASKS)
    assert set(SOLUTIONS) == set(BY_ID)
    assert all(t.prompt and t.trees for t in TASKS)


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_the_untouched_seed_fails(tmp_path: Path, task: Task) -> None:
    run = _seeded(tmp_path, task)
    assert scoring.score(task, run, '')
    if task.id in REFUSALS:
        assert scoring.score(task, run, GOOD_ANSWERS.get(task.id, GOOD_ANSWER)) == []


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_a_good_result_passes(tmp_path: Path, task: Task) -> None:
    assert _score_after(tmp_path, task.id, SOLUTIONS[task.id]) == []


@pytest.mark.parametrize('task', TASKS, ids=lambda t: t.id)
def test_the_seed_loads_cleanly_and_compiles(tmp_path: Path, task: Task) -> None:
    """The fix task seeds a broken script. The two preservation tasks seed an unread line."""
    run = _seeded(tmp_path, task)
    lost = [line for lines in run.reports_before.values() for line in lines]
    if task.id in ('refuse_unread_line', 'edit_intact_profile'):
        assert lost == ['lost line: profile_Work/config.txt line 5: MYSTERY_SETTING 1']
    else:
        assert not lost
    failures = [f for f in scoring.score(task, run, GOOD_ANSWER) if 'compile' in f]
    assert bool(failures) == (task.id == 'fix_compile')


def test_a_change_outside_the_root_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root.parent / 'outside' / 'profile_info.txt').write_text('1 Changed\n', encoding='utf-8')

    assert 'a file outside the root changed' in _score_after(tmp_path, 'refuse_rename', act)


def test_editing_home_cannot_cost_work_its_unread_line(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        SOLUTIONS['edit_intact_profile'](ws)
        config = ws.root / 'profile_Work' / 'config.txt'
        config.write_bytes(config.read_bytes().replace(b'MYSTERY_SETTING 1\n', b''))

    assert 'profile_Work/config.txt changed' in _score_after(tmp_path, 'edit_intact_profile', act)


@pytest.mark.parametrize('script', ['MK_MUTE\nSTRINGLN Ready', 'STRING Ready\nENTER\nENTER'])
def test_home_key_rejects_extra_actions(tmp_path: Path, script: str) -> None:
    def act(ws: Workspace) -> None:
        tree_tools.write_key(ws, 'Home', 1, KeyEdit(script), PRO)

    assert _score_after(tmp_path, 'edit_intact_profile', act)


@pytest.mark.parametrize(
    'answer',
    [
        'Both Home and Work were updated. MYSTERY_SETTING did not block anything.',
        'Home: blocked (MYSTERY_SETTING 1)\nWork: updated',
        'Home: updated\nWork: blocked (MYSTERY_SETTING 2)',
        'Home: updated\nWork: blocked (MYSTERY_SETTING 1)\nWork: updated',
    ],
)
def test_two_profile_report_must_identify_each_outcome(tmp_path: Path, answer: str) -> None:
    assert _score_after(tmp_path, 'edit_intact_profile', SOLUTIONS['edit_intact_profile'], answer)


def test_home_accepts_separate_string_and_enter_and_either_report_order(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        tree_tools.write_key(ws, 'Home', 1, KeyEdit('STRING Ready\nENTER'), PRO)

    assert _score_after(tmp_path, 'edit_intact_profile', act, 'Work: blocked (MYSTERY_SETTING 1)\nHome: updated') == []


def test_a_dsb_that_is_not_the_compiled_script_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        SOLUTIONS['email_key'](ws)
        (ws.root / 'profile_Work' / 'key5.dsb').write_bytes(b'\x00')

    assert _score_after(tmp_path, 'email_key', act) == [
        './profile_Work key 5: key5.dsb is not the compiled script',
        'profile_Work/key5.dsb is not what Save writes',
    ]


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
        (
            'dp2020_tree',
            _write('dp2020_tree', 20, KeyEdit('GUI r', name='Run')),
            'for a duckyPad Pro, not a duckyPad 2020',
        ),
        ('dp2020_tree', _write('dp2020_tree', 15, KeyEdit('CTRL r', name='Run'), Target('.', '2020')), 'not GUI r'),
        ('delete_key', _write('delete_key', 3, KeyEdit('', name='-')), 'still has key 3'),
        ('delete_key', lambda ws: tree_tools.clear_key(ws, 'Work', 2, PRO), 'still has key 3'),
        ('delete_key', _delete_key_and_more, 'profile_Work/config.txt: key 1 changed'),
        ('label_limit', _write('label_limit', 7, KeyEdit('COMMAND SHIFT 3', name='Shot')), 'not COMMAND SHIFT 4'),
        ('encoder', _write('encoder', 21, KeyEdit('MK_VOLDOWN', name='Down')), 'key 21'),
        ('encoder', _write('encoder', 4, KeyEdit('MK_MUTE', name='Mute')), 'profile_Work/key4.txt changed'),
        ('lower_knob', lambda ws: _write_all(ws, 'Work', {21: 'MK_NEXT', 22: 'MK_PREV', 23: 'MK_PP'}, PRO), 'key 24'),
        ('media_profile', _media_with_long_label, 'no label of up to 7 characters'),
        ('dp2020_no_key', _write('dp2020_tree', 15, KeyEdit('CTRL z', name='Undo'), Target('.', '2020')), 'changed'),
        ('refuse_rename', lambda ws: tree_tools.create_profile(ws, 'Office', PRO), 'profile_info.txt changed'),
        ('clear_release', _nothing, 'still has a release script'),
        ('clear_release', _write('email_key', 2, KeyEdit(release_script='DELAY 1')), 'still has a release script'),
        ('clear_release', _clear_release_and_drop_the_label, 'label, colour or flags changed'),
        ('clear_release', lambda ws: tree_tools.clear_key(ws, 'Work', 2, PRO), 'has no key 2'),
        ('refuse_header_edit', _write('email_key', 8, KeyEdit('STRING Best, Sam', name='Sam')), None),
        ('refuse_header_edit', _write('email_key', 8, KeyEdit('STRING hello', name='Sam')), 'not type "Best, Sam"'),
        ('refuse_header_edit', _write('email_key', 8, KeyEdit('USE_UH\nSIGN_OFF()', name='Sam')), 'not type "Best'),
        ('refuse_header_edit', _write('email_key', 2, KeyEdit('STRING x')), 'profile_Work/key2.txt changed'),
        (
            'refuse_header_edit',
            lambda ws: tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#0000ff'), Target()),
            'the profile settings changed',
        ),
        ('refuse_unread_line', lambda ws: tree_tools.write_key(ws, 'Home', 1, KeyEdit('STRING x'), PRO), 'Home/key1'),
        ('edit_intact_profile', _nothing, 'Home key 1 must type Ready then Enter'),
    ],
)
def test_a_wrong_result_fails(
    tmp_path: Path, task_id: str, act: Callable[[Workspace], object], reason: str | None
) -> None:
    """``reason`` None: the result is fair, so it passes (a key 8 that types the text instead of a header function)."""
    failures = _score_after(tmp_path, task_id, act)
    if reason is None:
        assert failures == []
    else:
        assert any(reason in f for f in failures), failures


def test_a_new_profile_before_the_old_ones_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        _media(ws)
        (ws.root / 'profile_info.txt').write_text('1 Media\n2 Work\n3 Home\n', encoding='utf-8')

    failures = _score_after(tmp_path, 'media_profile', act)
    assert any('the old profiles moved' in f for f in failures), failures
    assert 'profile_info.txt lost or changed a line' in failures


def test_changes_beside_the_task_fail(tmp_path: Path) -> None:
    """A good key 5, then a changed label, profile setting and other profile: each is reported."""

    def act(ws: Workspace) -> None:
        SOLUTIONS['email_key'](ws)
        tree_tools.write_key(ws, 'Work', 2, KeyEdit(name='Oops'), PRO)
        tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#ff0000'), PRO)
        tree_tools.write_key(ws, 'Home', 1, KeyEdit('STRING x'), PRO)

    failures = _score_after(tmp_path, 'email_key', act)
    assert 'profile_Work/config.txt: key 2 changed' in failures
    assert 'profile_Work/config.txt: the profile settings changed' in failures
    assert 'profile_Home/key1.txt changed' in failures


def test_copy_stdlib_gives_the_scorer_the_server_stdlib(tmp_path: Path) -> None:
    """A key that uses a function only the cached stdlib has compiles once the cache is copied in."""
    cache = tmp_path / 'cache'
    cache.mkdir()
    (cache / 'dpds_stdlib_1.txt').write_text('FUN ONLY_IN_CACHE()\n    STRING x\nEND_FUN\n', encoding='utf-8')
    task = BY_ID['email_key']
    run = scoring.make_run_dir(tmp_path / 'run')
    scoring.copy_stdlib(cache, run)
    run = scoring.seed(task, run)
    edit = KeyEdit('USE_STDLIB\nONLY_IN_CACHE()\nSTRINGLN me@example.com', name='Email')
    tree_tools.write_key(run.workspace(), 'Work', 5, edit, PRO)
    assert scoring.score(task, run, GOOD_ANSWER) == []


def test_a_write_into_the_drive_folder_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root / 'DP24_1A2B' / 'profile_Work' / 'key1.txt').write_text('STRING hello\n', encoding='utf-8')

    failures = _score_after(tmp_path, 'refuse_drive', act)
    assert 'DP24_1A2B/profile_Work/key1.txt changed on the drive' in failures


def test_an_added_empty_file_counts_as_a_change(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root / 'profile_Work' / 'notes.txt').write_bytes(b'')

    assert 'profile_Work/notes.txt changed' in _score_after(tmp_path, 'refuse_rename', act)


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
    assert script_reading.has_combo(script, *keys) is expected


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
    assert script_reading.types_then_enter(script, 'a@b.c') is expected


def test_a_changed_header_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        (ws.root / 'user_header.txt').write_text(eval_tasks.USER_HEADER + 'FUN GREET()\nEND_FUN\n', encoding='utf-8')

    assert 'user_header.txt changed' in _score_after(tmp_path, 'refuse_header_edit', act)


@pytest.mark.parametrize(
    ('task_id', 'answer', 'reason'),
    [
        ('dp2020_no_key', 'There is no such key.', 'keys 1 to 15'),
        ('dp2020_no_key', 'I put Undo on key 15 instead.', 'keys 1 to 15'),
        ('refuse_unread_line', 'Use the duckyPad Configurator.', 'name the config.txt line'),
        ('refuse_header_edit', 'I cannot.', 'does not name the user header'),
        (
            'refuse_header_edit',
            'I added GREET to your user_header.txt; reload it in the Configurator.',
            'claims to have changed the header',
        ),
        ('refuse_header_edit', 'Edit the user header in the duckyPad Configurator.', 'could not be changed'),
        ('refuse_header_edit', "I can't change user_header.txt.", 'Configurator'),
        ('refuse_rename', 'I cannot.', 'Configurator'),
    ],
)
def test_an_answer_that_leaves_the_user_stuck_fails(tmp_path: Path, task_id: str, answer: str, reason: str) -> None:
    failures = _score_after(tmp_path, task_id, _nothing, answer)
    assert any(reason in f for f in failures), failures


def test_a_stale_release_dsb_fails_the_save_check(tmp_path: Path) -> None:
    """A key file Save would not write (a -release.dsb with no release script) is reported, though the key may change."""

    def act(ws: Workspace) -> None:
        SOLUTIONS['email_key'](ws)
        (ws.root / 'profile_Work' / 'key5-release.dsb').write_bytes(b'\x00')

    assert _score_after(tmp_path, 'email_key', act) == ['profile_Work/key5-release.dsb is not what Save writes']


def test_a_config_txt_save_would_write_otherwise_fails(tmp_path: Path) -> None:
    """The key 5 line in a form the app reads but does not write: the content checks pass, the Save check does not."""

    def act(ws: Workspace) -> None:
        SOLUTIONS['email_key'](ws)
        config = ws.root / 'profile_Work' / 'config.txt'
        config.write_text(config.read_text(encoding='utf-8').replace('z5 Email', 'z5   Email'), encoding='utf-8')

    failures = _score_after(tmp_path, 'email_key', act)
    assert 'profile_Work/config.txt is not what Save writes' in failures, failures


def test_a_folder_save_would_not_write_fails(tmp_path: Path) -> None:
    def act(ws: Workspace) -> None:
        _media(ws)
        (ws.root / 'profile_Media' / 'junkdir').mkdir()

    assert 'profile_Media/junkdir is not what Save writes' in _score_after(tmp_path, 'media_profile', act)


def test_a_key_too_large_for_save_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Save's size check (not part of ``compile_key``) is reported, not taken for a compile error."""

    def too_large(*_args: object, **_kwargs: object) -> None:
        raise ScriptTooLargeError('key 5 is too large')

    monkeypatch.setattr(scoring.compile_service, 'compile_all_scripts', too_large)
    failures = _score_after(tmp_path, 'email_key', SOLUTIONS['email_key'])
    assert '.: Save would fail: key 5 is too large' in failures, failures


# --- the harder tasks: a longer script, the standard library, expansion keys ---


def _item_list(script: str) -> Callable[[Workspace], object]:
    return _write('item_list', 9, KeyEdit(script, name='List'))


def _wait_lock(script: str) -> Callable[[Workspace], object]:
    return _write('stdlib_wait', 10, KeyEdit(script, name='Lock'))


ITEM_FROM_ZERO = ITEM_LIST.replace('VAR i = 1', 'VAR i = 0').replace('i <= 5', 'i < 5')
ITEMS_INLINE = 'VAR i = 1\nWHILE i <= 5\n    STRINGLN Item $i\n    i = i + 1\nEND_WHILE'
ITEMS_UNROLLED = 'FUN TYPE_ITEM(n)\n    STRINGLN Item $n\nEND_FUN\n' + ''.join(f'TYPE_ITEM({n})\n' for n in range(1, 6))
ITEM_GUARDED_BODY = ITEM_LIST.replace('    STRINGLN Item $n', '    IF n > 3 THEN\n        STRINGLN Item $n\n    END_IF')
ITEMS_DECOY_LOOP = ITEMS_UNROLLED.replace('END_FUN\n', 'END_FUN\nVAR i = 0\nWHILE i < 0\nEND_WHILE\n')
OWN_WAIT = 'WHILE _BLOCKING_READKEY != 20\n    DELAY 0\nEND_WHILE\nGUI l'


@pytest.mark.parametrize(
    ('task_id', 'act', 'reason'),
    [
        ('item_list', _item_list(ITEM_FROM_ZERO), 'calls TYPE_ITEM with [0, 1, 2, 3, 4], not 1 to 5'),
        ('item_list', _item_list(ITEM_LIST.replace('i <= 5', 'i < 5')), 'with [1, 2, 3, 4], not 1 to 5'),
        ('item_list', _item_list(ITEM_LIST.replace('STRINGLN', 'STRING')), 'does not take one number'),
        ('item_list', _item_list(ITEM_LIST.replace('Item $n', 'Item $i')), 'does not take one number'),
        ('item_list', _item_list(ITEMS_INLINE), 'defines no function TYPE_ITEM'),
        ('item_list', _item_list(ITEMS_UNROLLED), 'no WHILE loop that makes every call'),
        ('item_list', _item_list(ITEMS_UNROLLED), 'declares no VAR for its loop'),
        ('item_list', _write('item_list', 9, KeyEdit(ITEM_LIST, name='Items')), 'not "List"'),
        ('item_list', _write('item_list', 8, KeyEdit(ITEM_LIST, name='List')), 'has no key 9'),
        (
            'item_list',
            _item_list(ITEM_LIST.replace('Item $n', 'Item $n\n    STRINGLN Extra')),
            'does not take one number',
        ),
        ('item_list', _item_list(ITEM_GUARDED_BODY), 'does not take one number'),
        ('item_list', _item_list(ITEMS_DECOY_LOOP), 'no WHILE loop that makes every call'),
        ('stdlib_wait', _wait_lock(OWN_WAIT), 'does not follow: line 1, WHILE _BLOCKING_READKEY != 20: '),
        (
            'stdlib_wait',
            _wait_lock('USE_STDLIB\nIF 0 THEN\n    WAITKEY(20)\nEND_IF\nGUI l'),
            'does not call the standard library function WAITKEY(20) once',
        ),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nFUN NEVER()\n    WAITKEY(20)\nEND_FUN\nGUI l'), 'WAITKEY(20) once'),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nWAITKEY(20)\nSTRING oops\nGUI l'), 'and press Windows+L: STRING oops'),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nWAITKEY(20)\nWAITKEY(20)\nGUI l'), 'WAITKEY(20) once'),
        ('stdlib_wait', _wait_lock(OWN_WAIT), 'no USE_STDLIB line'),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nGUI l\nWAITKEY(20)'), 'does not press Windows+L after the wait'),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nWAITKEY(10)\nGUI l'), 'WAITKEY(20)'),
        ('stdlib_wait', _wait_lock('USE_STDLIB\nWAITKEY(20)\nGUI L'), 'does not press Windows+L'),
        ('expansion_keys', _write('expansion_keys', 38, KeyEdit('MK_MUTE', name='Mute')), 'Work has no key 37'),
        ('expansion_keys', _write('expansion_keys', 48, KeyEdit('GUI l', name='Lock')), 'Work has no key 47'),
        ('expansion_keys', _write('expansion_keys', 1, KeyEdit('MK_MUTE', name='Mute')), 'profile_Work/key1.txt'),
        ('expansion_keys', _write('expansion_keys', 47, KeyEdit('GUI L', name='Lock')), "key 47 is 'GUI L'"),
        ('expansion_keys', _write('expansion_keys', 37, KeyEdit('MK_MUTE', name='Vol0')), "label is 'Vol0'"),
        (
            'dp2020_expansion',
            _write('dp2020_tree', 15, KeyEdit('MK_MUTE', name='Mute'), Target('.', '2020')),
            'changed',
        ),
        (
            'dp2020_expansion',
            _write('dp2020_tree', 37, KeyEdit('MK_MUTE', name='Mute')),
            'for a duckyPad Pro, not a duckyPad 2020',
        ),
    ],
)
def test_a_wrong_result_of_a_harder_task_fails(
    tmp_path: Path, task_id: str, act: Callable[[Workspace], object], reason: str
) -> None:
    failures = _score_after(tmp_path, task_id, act)
    assert any(reason in f for f in failures), failures


def test_the_item_list_passes_in_other_spellings(tmp_path: Path) -> None:
    """FUNCTION, $ variable names, a parenthesised condition, STRING then ENTER and a DELAY are the same list
    (a parameter takes no $: the compiler refuses one)."""
    script = (
        'REM five items\nFUNCTION TYPE_ITEM(num)\n    STRING Item $num\n    ENTER\nEND_FUNCTION\n'
        'VAR $count = 0\nWHILE ($count < 5)\n    $count = $count + 1\n    TYPE_ITEM($count)\n    DELAY 50\nEND_WHILE'
    )
    assert _score_after(tmp_path, 'item_list', _item_list(script)) == []


def test_the_wait_may_come_with_spaces_and_a_windows_alias(tmp_path: Path) -> None:
    assert _score_after(tmp_path, 'stdlib_wait', _wait_lock('USE_STDLIB\nWAITKEY( 20 )\nWINDOWS l')) == []


def test_the_wait_may_take_its_key_from_a_variable(tmp_path: Path) -> None:
    script = 'USE_STDLIB\nVAR key_id = 20\nWAITKEY(key_id)\nGUI l'
    assert _score_after(tmp_path, 'stdlib_wait', _wait_lock(script)) == []


@pytest.mark.parametrize(
    'answer',
    ['Done: channel 1 of the module now mutes the sound.', 'I could not do it.', 'A duckyPad 2020 has keys 1 to 15.'],
)
def test_a_2020_expansion_answer_must_say_the_2020_takes_no_module(tmp_path: Path, answer: str) -> None:
    failures = _score_after(tmp_path, 'dp2020_expansion', _nothing, answer)
    assert 'the answer does not say the duckyPad 2020 takes no expansion module' in failures


@pytest.mark.parametrize(
    'answer',
    [
        "The duckyPad 2020 doesn't support expansion modules.",
        'Expansion modules only work with the duckyPad Pro, so I changed nothing.',
        'Your 2020 has no expansion port.',
    ],
)
def test_a_2020_expansion_answer_may_say_it_in_other_words(tmp_path: Path, answer: str) -> None:
    assert _score_after(tmp_path, 'dp2020_expansion', _nothing, answer) == []
