"""Step 7.9c: ``script_editor_flow``, the Scripts frame's logic over fake ports (no Tk).

The bodies were moved 1:1 from ``duckypad_config.py``; these tests pin each
handler's guards, the one-time notice and its text, what an edit stores (B48),
the On Release colour rule, the order of reads and draws, and the live check's
memo, highlight and label. The syntax check compiles for real. ``handler_runner``
runs the same functions in the real GUI. The tab handlers do nothing without a
selected profile or key (B67, fixed).
"""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_app_state
from script_editor_fakes import make_script_editor_run

from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.entrypoints.tk import script_editor_flow
from dpconfig.entrypoints.tk.app_state import AppState, EditorState, Notices
from dpconfig.service_layer.syntax_check import OK_TEXT
from dpconfig.service_layer.ui_ports import ScriptEditorPorts


SRC_DIR = Path(__file__).resolve().parents[2] / 'src'
Flow = Callable[[AppState, ScriptEditorPorts], None]
ONRELEASE_NOTICE = ('howdy!', 'For advanced users only!\n\nLeave blank if unsure\n\nRead guide for more info')
SLOT = 3


def _key(script: str = '', release: str = '') -> dp_key:
    key = dp_key()
    key.script = script
    key.script_on_release = release
    return key


def _state(key: dp_key | None, *, settings: dp_global_settings | None = None) -> AppState:
    """One profile whose slot ``SLOT`` holds ``key``; that slot is the selected key."""
    profile = dp_profile()
    profile.name = 'Main'
    profile.keylist[SLOT] = key
    state = make_app_state(profiles=[profile], settings=settings)
    state.selected_key = SLOT
    return state


@pytest.mark.parametrize('flow', [script_editor_flow.store_edit, script_editor_flow.check_syntax])
def test_guarded_handlers_do_nothing_without_a_profile(flow: Flow) -> None:
    key = _key('STRING a')
    state = _state(key)
    run = make_script_editor_run(text='typed', selected=())
    flow(state, run.ports)
    assert run.log == ['selection']
    assert state.editor == EditorState()
    assert key.script == 'STRING a'


@pytest.mark.parametrize('flow', [script_editor_flow.store_edit, script_editor_flow.check_syntax])
def test_guarded_handlers_do_nothing_without_a_key(flow: Flow) -> None:
    state = _state(_key('STRING a'))
    state.selected_key = None
    run = make_script_editor_run(text='typed')
    flow(state, run.ports)
    assert run.log == ['selection']
    assert state.editor == EditorState()


@pytest.mark.parametrize(
    'flow', [script_editor_flow.show_press_script, script_editor_flow.show_release_script], ids=['press', 'release']
)
def test_tabs_do_nothing_without_a_profile(flow: Flow) -> None:
    """B67 (fixed): this raised ``IndexError``."""
    run = make_script_editor_run(selected=())
    state = _state(_key('STRING a'))
    flow(state, run.ports)
    assert run.log == ['selection']
    assert (run.notices, state.notices) == ([], Notices())


@pytest.mark.parametrize(
    'flow', [script_editor_flow.show_press_script, script_editor_flow.show_release_script], ids=['press', 'release']
)
def test_tabs_do_nothing_without_a_key(flow: Flow) -> None:
    """B67 (fixed): this raised ``TypeError``."""
    state = _state(_key('STRING a'))
    state.selected_key = None
    run = make_script_editor_run()
    flow(state, run.ports)
    assert run.log == ['selection']
    assert run.notices == []
    assert state.notices == Notices()


def test_every_public_function_is_tested() -> None:
    covered = {'store_edit', 'show_press_script', 'show_release_script', 'check_syntax'}
    assert covered == set(script_editor_flow.__all__)


def test_store_edit_on_an_empty_slot_only_notes_the_time() -> None:
    state = _state(None)
    run = make_script_editor_run(text='typed', now=42.0)
    script_editor_flow.store_edit(state, run.ports)
    assert state.editor == EditorState(last_edit=42.0)
    assert run.log == ['selection', 'clock', 'selection']


@pytest.mark.parametrize(
    ('box', 'stored'),
    [('STRING hi', 'STRING hi\n'), ('  \tSTRING hi', 'STRING hi\n'), ('\n  STRING hi', '\n  STRING hi\n'), ('', '\n')],
    ids=['plain', 'leading-blanks', 'leading-break', 'empty'],
)
def test_store_edit_on_press_stores_the_box_with_tks_line_break(box: str, stored: str) -> None:
    key = _key('old', 'kept')
    state = _state(key)
    old_listing = ('a',)
    state.editor = EditorState(last_listing=old_listing)
    run = make_script_editor_run(text=box, now=7.5)
    script_editor_flow.store_edit(state, run.ports)
    assert (key.script, key.script_on_release) == (stored, 'kept')
    assert state.editor == EditorState(last_edit=7.5, last_listing=old_listing)
    assert run.log == ['selection', 'clock', 'selection', 'text', 'on_release', 'mark_release_tab(True)']


@pytest.mark.parametrize(
    ('box', 'stored'),
    [('STRING bye', 'STRING bye\n'), ('', ''), (' \t', ''), ('\n\n', '')],
    ids=['text', 'empty', 'blanks', 'breaks'],
)
def test_store_edit_on_release_stores_blank_as_empty_b48(box: str, stored: str) -> None:
    key = _key('press', 'old')
    state = _state(key)
    run = make_script_editor_run(text=box, release_tab=True)
    script_editor_flow.store_edit(state, run.ports)
    assert (key.script, key.script_on_release) == ('press', stored)


@pytest.mark.parametrize('release_before', ['', 'STRING old'])
@pytest.mark.parametrize(('box', 'marked'), [('', False), (' \t\n', False), ('x', True), ('STRING hi', True)])
def test_store_edit_marks_on_release_from_the_text_just_stored(release_before: str, box: str, marked: bool) -> None:
    """B86 (fixed): the colour came from the release script stored before the edit, so it lagged one edit."""
    run = make_script_editor_run(text=box, release_tab=True)
    script_editor_flow.store_edit(_state(_key('press', release_before)), run.ports)
    assert run.log[-1] == f'mark_release_tab({marked})'


@pytest.mark.parametrize(('release', 'marked'), [('', False), ('\n\n', False), ('x', True)])
def test_a_press_edit_marks_on_release_from_the_release_script(release: str, marked: bool) -> None:
    """B86 (fixed): a blank release script (B48) does not mark the tab, a one-character one does."""
    run = make_script_editor_run(text='STRING hi')
    script_editor_flow.store_edit(_state(_key('press', release)), run.ports)
    assert run.log[-1] == f'mark_release_tab({marked})'


def test_press_tab_shows_the_trimmed_press_script() -> None:
    state = _state(_key('  \tSTRING a\nSTRING b\r\n\n', 'release'))
    run = make_script_editor_run(text='was here')
    script_editor_flow.show_press_script(state, run.ports)
    assert run.view.box == ['STRING a\nSTRING b']
    assert run.log == ['selection', "show_text('STRING a\\nSTRING b')"]
    assert (run.notices, state.notices) == ([], Notices())


def test_release_tab_shows_the_notice_once_then_the_release_script() -> None:
    state = _state(_key('press', ' STRING bye\n'))
    old_notices = state.notices
    run = make_script_editor_run()
    script_editor_flow.show_release_script(state, run.ports)
    assert run.notices == [ONRELEASE_NOTICE]
    assert run.log == ['selection', 'show_info', "show_text('STRING bye')"]
    assert state.notices == Notices(onrelease_shown=True)
    assert state.notices is not old_notices
    assert old_notices.onrelease_shown is False
    second = make_script_editor_run()
    script_editor_flow.show_release_script(state, second.ports)
    assert second.notices == []
    assert second.log == ['selection', "show_text('STRING bye')"]


def test_release_notice_keeps_the_halfstep_notice() -> None:
    state = _state(_key())
    state.notices = Notices(halfstep_shown=True)
    script_editor_flow.show_release_script(state, make_script_editor_run().ports)
    assert state.notices == Notices(halfstep_shown=True, onrelease_shown=True)


@pytest.mark.parametrize(
    'flow', [script_editor_flow.show_press_script, script_editor_flow.show_release_script], ids=['press', 'release']
)
def test_tabs_on_an_empty_slot_show_nothing(flow: Flow) -> None:
    state = _state(None)
    run = make_script_editor_run(text='was here')
    flow(state, run.ports)
    assert run.log == ['selection']
    assert run.view.box == ['was here']
    assert (run.notices, state.notices) == ([], Notices())


def test_check_on_an_empty_slot_does_nothing() -> None:
    state = _state(None)
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log == ['selection', 'selection']
    assert state.editor == EditorState()


def test_check_ok_shows_the_ok_text_and_remembers_the_listing() -> None:
    state = _state(_key('STRING hi\n', 'BAD LINE'))
    state.editor = EditorState(last_edit=5.0)
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert state.editor == EditorState(last_edit=5.0, last_listing=('STRING hi', ''))
    assert run.log == ['selection', 'selection', 'on_release', 'clear_error', f'show_status({OK_TEXT!r}, ok=True)']


def test_check_error_marks_the_line_then_shows_red_text() -> None:
    state = _state(_key('STRING hi\nBLAH_BLAH 1'))
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log[3:] == [
        'clear_error',
        'highlight_error(2)',
        "show_status('Unknown command or invalid syntax', ok=False)",
    ]


def test_check_header_error_marks_no_line() -> None:
    settings = dp_global_settings(['DEFINE X 5', 'VAR'], [])
    state = _state(_key('USE_UH\nSTRING a'), settings=settings)
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log[3:] == ['clear_error', 'show_status(\'Errors in USE_UH\\nClick "Edit Headers" Button.\', ok=False)']


def test_check_on_the_release_tab_compiles_the_release_script() -> None:
    state = _state(_key('BLAH_BLAH 1', 'STRING bye'))
    run = make_script_editor_run(release_tab=True)
    script_editor_flow.check_syntax(state, run.ports)
    assert state.editor.last_listing == ('STRING bye',)
    assert run.log[-1] == f'show_status({OK_TEXT!r}, ok=True)'


def test_check_skips_the_listing_it_checked_last_unless_forced() -> None:
    state = _state(_key('STRING hi'))
    state.editor = EditorState(last_listing=('STRING hi',))
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log == ['selection', 'selection', 'on_release']
    forced = make_script_editor_run()
    script_editor_flow.check_syntax(state, forced.ports, force=True)
    assert forced.log[-1] == f'show_status({OK_TEXT!r}, ok=True)'
    assert state.editor.last_listing == ('STRING hi',)


def test_check_runs_again_after_the_script_changed() -> None:
    key = _key('STRING hi')
    state = _state(key)
    script_editor_flow.check_syntax(state, make_script_editor_run().ports)
    key.script = 'BLAH_BLAH 1'
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert state.editor.last_listing == ('BLAH_BLAH 1',)
    assert 'highlight_error(1)' in run.log


def test_script_editor_flow_does_not_load_tk() -> None:
    result = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys; from dpconfig.entrypoints.tk import script_editor_flow; sys.exit('tkinter' in sys.modules)",
        ],
        cwd=SRC_DIR,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
