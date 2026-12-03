"""Step 7.9d: ``key_config_flow``, the Key Config frame's logic over fake ports (no Tk).

The bodies were moved 1:1 from ``duckypad_config.py``; these tests pin each
handler's guards, the order of selection reads, dialogs and redraws, what a
rename stores (also a new key in an empty slot), the colour picker's initial
colour and title, the ``last_rgb`` coupling, the stored option values and the
console output. ``handler_runner`` runs the same functions in the real GUI.
"""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_app_state
from key_config_fakes import FakeKeyConfigView, make_key_config_run

from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.entrypoints.tk import key_config_flow
from dpconfig.entrypoints.tk.app_state import INITIAL_LAST_RGB, AppState
from dpconfig.entrypoints.tk.ui_text import clean_key_name_2lines
from dpconfig.service_layer.ui_ports import KeyConfigPorts


SRC_DIR = Path(__file__).resolve().parents[2] / 'src'
Flow = Callable[[AppState, KeyConfigPorts], None]
SLOT = 3
BG = (10, 20, 30)
GUARDED: list[Flow] = [
    key_config_flow.rename_key,
    key_config_flow.remove_key,
    key_config_flow.pick_key_color,
    key_config_flow.set_custom_color,
    key_config_flow.set_allow_abort,
    key_config_flow.set_dont_repeat,
]
GUARDED_IDS = ['rename', 'remove', 'pick_color', 'custom_color', 'allow_abort', 'dont_repeat']
KEY_ONLY: list[Flow] = [
    key_config_flow.set_custom_color,
    key_config_flow.set_allow_abort,
    key_config_flow.set_dont_repeat,
]


def _key(name: str | None = 'Copy', color: tuple[int, int, int] | None = None) -> dp_key:
    key = dp_key()
    key.name = name
    key.name_line2 = ''
    key.index = SLOT + 1
    key.color = color
    return key


def _state(key: dp_key | None) -> AppState:
    """One profile whose slot ``SLOT`` holds ``key``; that slot is the selected key."""
    profile = dp_profile()
    profile.name = 'Main'
    profile.bg_color = BG
    profile.keylist[SLOT] = key
    state = make_app_state(profiles=[profile])
    state.selected_key = SLOT
    return state


def _slot(state: AppState) -> dp_key | None:
    return state.session.profiles[0].keylist[SLOT]


@pytest.mark.parametrize('flow', GUARDED, ids=GUARDED_IDS)
def test_handlers_do_nothing_without_a_profile(flow: Flow) -> None:
    key = _key(color=(1, 2, 3))
    state = _state(key)
    run = make_key_config_run(FakeKeyConfigView(name='New', custom_color=1, allow_abort=1), selected=(), colors=[BG])
    flow(state, run.ports)
    assert run.log == ['selection']
    assert _slot(state) is key
    assert (key.name, key.color, key.allow_abort, key.dont_repeat) == ('Copy', (1, 2, 3), False, False)
    assert state.last_rgb == INITIAL_LAST_RGB


@pytest.mark.parametrize('flow', GUARDED, ids=GUARDED_IDS)
def test_handlers_do_nothing_without_a_key(flow: Flow) -> None:
    key = _key()
    state = _state(key)
    state.selected_key = None
    run = make_key_config_run(FakeKeyConfigView(name='New', custom_color=1), colors=[BG])
    flow(state, run.ports)
    assert run.log == ['selection']
    assert _slot(state) is key
    assert key.name == 'Copy'


@pytest.mark.parametrize('flow', KEY_ONLY, ids=['custom_color', 'allow_abort', 'dont_repeat'])
def test_option_handlers_do_nothing_on_an_empty_slot(flow: Flow, capsys: pytest.CaptureFixture[str]) -> None:
    state = _state(None)
    run = make_key_config_run(FakeKeyConfigView(custom_color=1, allow_abort=1, dont_repeat=1))
    flow(state, run.ports)
    assert run.log == ['selection', 'selection']
    assert _slot(state) is None
    assert capsys.readouterr().out == ''


def test_every_public_function_is_tested() -> None:
    covered = {'rename_key', 'remove_key', 'pick_key_color', 'set_custom_color', 'set_allow_abort', 'set_dont_repeat'}
    assert covered == set(key_config_flow.__all__)


def test_rename_names_the_selected_key_then_redraws() -> None:
    key = _key()
    state = _state(key)
    run = make_key_config_run(FakeKeyConfigView(name='Hello'))
    key_config_flow.rename_key(state, run.ports)
    assert (key.name, key.name_line2) == ('Hello', '')
    assert _slot(state) is key
    assert run.log == ['selection', 'selection', 'name_text', 'redraw_keys(0)']


@pytest.mark.parametrize(
    'text', ['Ab\nCd', 'Ab\r\nCd\nEf', 'TooLongName\nSecondLong', ' a b \n'], ids=['two', 'crlf', 'long', 'spaces']
)
def test_rename_stores_the_cleaned_two_lines(text: str) -> None:
    key = _key()
    key_config_flow.rename_key(_state(key), make_key_config_run(FakeKeyConfigView(name=text)).ports)
    assert (key.name, key.name_line2) == clean_key_name_2lines(text + '\n')


@pytest.mark.parametrize('text', ['', '\nSecond'], ids=['empty', 'empty-first-line'])
def test_rename_with_an_empty_first_line_changes_nothing(text: str) -> None:
    key = _key()
    state = _state(key)
    run = make_key_config_run(FakeKeyConfigView(name=text))
    key_config_flow.rename_key(state, run.ports)
    assert (key.name, key.name_line2) == ('Copy', '')
    assert run.log == ['selection', 'selection', 'name_text']


def test_rename_on_an_empty_slot_creates_a_key_renumbers_and_clicks_it() -> None:
    state = _state(None)
    run = make_key_config_run(FakeKeyConfigView(name='New\nKey'))
    key_config_flow.rename_key(state, run.ports)
    new_key = _slot(state)
    assert isinstance(new_key, dp_key)
    assert (new_key.name, new_key.name_line2) == ('New', 'Key')
    assert (new_key.index, new_key.color, new_key.script, new_key.allow_abort) == (None, None, '', False)
    assert run.log == ['selection', 'selection', 'name_text', 'renumber_keys', 'reselect_key', 'redraw_keys(0)']


@pytest.mark.parametrize('line2', ['Keep', 'LongerThan7', '', None])
def test_b50_rename_on_a_2020_keeps_line_2_and_ignores_a_typed_one(line2: str | None) -> None:
    key = _key()
    key.name_line2 = line2
    state = _state(key)
    state.session.device.device_type = state.session.device.dp20
    key_config_flow.rename_key(state, make_key_config_run(FakeKeyConfigView(name='New\nTyped')).ports)
    assert (key.name, key.name_line2) == ('New', line2)


def test_b50_a_new_key_on_a_2020_has_no_line_2() -> None:
    state = _state(None)
    state.session.device.device_type = state.session.device.dp20
    key_config_flow.rename_key(state, make_key_config_run(FakeKeyConfigView(name='New\nTyped')).ports)
    new_key = _slot(state)
    assert isinstance(new_key, dp_key)
    assert (new_key.name, new_key.name_line2) == ('New', '')


def test_rename_uses_the_selected_profile() -> None:
    first, second = _state(_key('One')), _state(_key('Two'))
    state = make_app_state(profiles=[first.session.profiles[0], second.session.profiles[0]])
    state.selected_key = SLOT
    run = make_key_config_run(FakeKeyConfigView(name='Changed'), selected=(1,))
    key_config_flow.rename_key(state, run.ports)
    keys = [profile.keylist[SLOT] for profile in state.session.profiles]
    names = [key.name for key in keys if isinstance(key, dp_key)]
    assert names == ['One', 'Changed']
    assert run.log[-1] == 'redraw_keys(1)'


@pytest.mark.parametrize('key', [_key(), None], ids=['key', 'empty-slot'])
def test_remove_empties_the_slot_redraws_then_clicks_it(key: dp_key | None) -> None:
    state = _state(key)
    run = make_key_config_run()
    key_config_flow.remove_key(state, run.ports)
    assert _slot(state) is None
    assert run.log == ['selection', 'selection', 'redraw_keys(0)', 'reselect_key']


@pytest.mark.parametrize(('color', 'initial'), [((1, 2, 3), (1, 2, 3)), (None, BG)], ids=['own', 'background'])
def test_pick_opens_on_the_key_colour_or_the_background(
    color: tuple[int, int, int] | None, initial: tuple[int, int, int]
) -> None:
    key = _key('Hello', color)
    state = _state(key)
    run = make_key_config_run(colors=[(7, 8, 9)])
    key_config_flow.pick_key_color(state, run.ports)
    assert run.picker.calls == [(initial, 'Key color for Hello')]
    assert key.color == (7, 8, 9)
    assert state.last_rgb == (7, 8, 9)
    assert run.log == ['selection', 'selection', 'pick_color', 'redraw_keys(0)', 'reselect_key']


def test_cancelled_pick_changes_and_redraws_nothing() -> None:
    key = _key(color=(1, 2, 3))
    state = _state(key)
    run = make_key_config_run(colors=[None])
    key_config_flow.pick_key_color(state, run.ports)
    assert (key.color, state.last_rgb) == ((1, 2, 3), INITIAL_LAST_RGB)
    assert run.log == ['selection', 'selection', 'pick_color']


def test_pick_on_an_empty_slot_opens_no_picker_but_redraws_and_clicks() -> None:
    state = _state(None)
    run = make_key_config_run()
    key_config_flow.pick_key_color(state, run.ports)
    assert (_slot(state), state.last_rgb) == (None, INITIAL_LAST_RGB)
    assert run.log == ['selection', 'selection', 'redraw_keys(0)', 'reselect_key']


def test_b68_pick_for_a_key_without_a_name_uses_an_empty_name() -> None:
    """B68 fixed: a key with no ``z<N>`` line (name None) opens the picker titled ``'Key color for '``.

    Before the fix ``'Key color for ' + None`` raised ``TypeError`` and no picker opened.
    """
    key = _key(name=None)
    state = _state(key)
    run = make_key_config_run(colors=[(7, 8, 9)])
    key_config_flow.pick_key_color(state, run.ports)
    assert run.picker.calls == [(BG, 'Key color for ')]
    assert (key.color, state.last_rgb, key.name) == ((7, 8, 9), (7, 8, 9), None)
    assert run.log == ['selection', 'selection', 'pick_color', 'redraw_keys(0)', 'reselect_key']


def test_custom_color_checked_applies_the_last_colour() -> None:
    key = _key()
    state = _state(key)
    state.last_rgb = (4, 5, 6)
    run = make_key_config_run(FakeKeyConfigView(custom_color=1))
    key_config_flow.set_custom_color(state, run.ports)
    assert key.color is state.last_rgb
    assert run.log == ['selection', 'selection', 'custom_color_checked', 'redraw_keys(0)', 'reselect_key']


def test_custom_color_unchecked_clears_the_colour() -> None:
    key = _key(color=(1, 2, 3))
    state = _state(key)
    run = make_key_config_run(FakeKeyConfigView(custom_color=0))
    key_config_flow.set_custom_color(state, run.ports)
    assert key.color is None
    assert state.last_rgb == INITIAL_LAST_RGB
    assert run.log[-2:] == ['redraw_keys(0)', 'reselect_key']


def test_a_picked_colour_is_what_custom_color_applies_later() -> None:
    first, second = _key(), _key()
    state = _state(first)
    key_config_flow.pick_key_color(state, make_key_config_run(colors=[(7, 8, 9)]).ports)
    state.session.profiles[0].keylist[SLOT] = second
    key_config_flow.set_custom_color(state, make_key_config_run(FakeKeyConfigView(custom_color=1)).ports)
    assert second.color == (7, 8, 9)


@pytest.mark.parametrize('value', [1, 0])
def test_allow_abort_stores_the_box_value_and_prints_it(value: int, capsys: pytest.CaptureFixture[str]) -> None:
    key = _key()
    run = make_key_config_run(FakeKeyConfigView(allow_abort=value))
    key_config_flow.set_allow_abort(_state(key), run.ports)
    assert key.allow_abort == value
    assert type(key.allow_abort) is bool
    assert key.dont_repeat is False
    assert capsys.readouterr().out == f'{bool(value)}\n'
    assert run.log == ['selection', 'selection', 'allow_abort_value']


@pytest.mark.parametrize('value', [1, 0])
def test_dont_repeat_stores_the_box_value_and_prints_it(value: int, capsys: pytest.CaptureFixture[str]) -> None:
    key = _key()
    run = make_key_config_run(FakeKeyConfigView(dont_repeat=value))
    key_config_flow.set_dont_repeat(_state(key), run.ports)
    assert key.dont_repeat == value
    assert type(key.dont_repeat) is bool
    assert key.allow_abort is False
    assert capsys.readouterr().out == f'{bool(value)}\n'
    assert run.log == ['selection', 'selection', 'dont_repeat_value']


def test_key_config_flow_does_not_load_tk() -> None:
    result = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys; from dpconfig.entrypoints.tk import key_config_flow; sys.exit('tkinter' in sys.modules)",
        ],
        cwd=SRC_DIR,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
