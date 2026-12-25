"""Step 7.9c: ``script_editor_flow``, the Scripts frame's logic over fake ports.

The bodies were moved 1:1 from the original GUI script; these tests pin each
handler's guards, what an edit stores (B48), the order of reads and draws, and
the live check's memo, highlight and label. The syntax check compiles for real.
"""

from collections.abc import Callable

import pytest
from app_state_support import make_app_state
from script_editor_fakes import make_script_editor_run

from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.service_layer import script_editor_flow
from dpconfig.service_layer.app_state import AppState, EditorState
from dpconfig.service_layer.syntax_check import OK_TEXT
from dpconfig.service_layer.ui_ports import ScriptEditorPorts


Flow = Callable[[AppState, ScriptEditorPorts], None]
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


def test_every_public_function_is_tested() -> None:
    covered = {'store_edit', 'check_syntax'}
    assert covered == set(script_editor_flow.__all__)


def test_store_edit_on_an_empty_slot_does_nothing() -> None:
    run = make_script_editor_run(text='typed')
    script_editor_flow.store_edit(_state(None), run.ports)
    assert run.log == ['selection']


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
    run = make_script_editor_run(text=box)
    script_editor_flow.store_edit(state, run.ports)
    assert (key.script, key.script_on_release) == (stored, 'kept')
    assert state.editor == EditorState(last_listing=old_listing)
    assert run.log == ['selection', 'text', 'on_release']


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


def test_check_on_an_empty_slot_does_nothing() -> None:
    state = _state(None)
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log == ['selection']
    assert state.editor == EditorState()


def test_check_ok_shows_the_ok_text_and_remembers_the_listing() -> None:
    state = _state(_key('STRING hi\n', 'BAD LINE'))
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert state.editor == EditorState(last_listing=('STRING hi', ''))
    assert run.log == ['selection', 'on_release', 'clear_error', f'show_status({OK_TEXT!r}, ok=True)']


def test_check_error_marks_the_line_then_shows_red_text() -> None:
    state = _state(_key('STRING hi\nBLAH_BLAH 1'))
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log[2:] == [
        'clear_error',
        'highlight_error(2)',
        "show_status('Unknown command or invalid syntax', ok=False)",
    ]


def test_check_header_error_marks_no_line() -> None:
    settings = dp_global_settings(['DEFINE X 5', 'VAR'], [])
    state = _state(_key('USE_UH\nSTRING a'), settings=settings)
    run = make_script_editor_run()
    script_editor_flow.check_syntax(state, run.ports)
    assert run.log[2:] == ['clear_error', 'show_status(\'Errors in USE_UH\\nClick "Edit Headers" Button.\', ok=False)']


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
    assert run.log == ['selection', 'on_release']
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
