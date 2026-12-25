"""Step 7.9e: ``key_grid_flow``, the key grid's logic and the cross-frame refreshes, over fake ports.

These tests pin what each function changes and in which order: a slot's face
(text, colours), the key-name limit, a key click (the On Press tab before the
check, ``last_rgb``), Rotate, a key's move, the expansion pages, the profile
refresh, a profile pick and the reset.
"""

from collections.abc import Callable

import pytest
from app_state_support import make_app_state
from key_grid_fakes import make_key_grid_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.service_layer import key_grid_flow
from dpconfig.service_layer.app_state import INITIAL_LAST_RGB, AppState
from dpconfig.service_layer.key_grid_flow import KeyFace
from dpconfig.service_layer.ui_ports import KeyGridPorts, KeyNameLimit


BG = (10, 20, 30)
BG_HEX = '#0a141e'
RED = (255, 0, 0)
ROTARY_SLOT = 20
CLICK = ['choose_press_tab', 'check_syntax']


def _key(name: str = 'Copy', line2: str = '', color: tuple[int, int, int] | None = None) -> dp_key:
    key = dp_key()
    key.name = name
    key.name_line2 = line2
    key.color = color
    key.script = 'STRING hi\n'
    return key


def _profile(name: str = 'Main', **keys: dp_key) -> dp_profile:
    """A profile with ``bg_color`` BG and the keys given as ``s<slot>=key``."""
    profile = dp_profile()
    profile.name = name
    profile.bg_color = BG
    for slot_name, key in keys.items():
        profile.keylist[int(slot_name[1:])] = key
    return profile


def _state(*profiles: dp_profile, device_type: int | None = None) -> AppState:
    device = DuckyPadDevice()
    if device_type is not None:
        device.device_type = device_type
    return make_app_state(device=device, profiles=list(profiles) or [_profile()])


@pytest.mark.parametrize(
    ('landscape', 'dp20', 'limit'),
    [
        (False, False, KeyNameLimit.PORTRAIT),
        (True, False, KeyNameLimit.LANDSCAPE),
        (False, True, KeyNameLimit.DP20),
        (True, True, KeyNameLimit.DP20),
    ],
)
def test_the_name_limit_follows_the_layout_but_on_a_2020(landscape: bool, dp20: bool, limit: KeyNameLimit) -> None:
    device = DuckyPadDevice()
    state = _state(device_type=device.dp20 if dp20 else device.dp24)
    assert key_grid_flow.key_name_limit(state, landscape=landscape) is limit


def test_a_face_has_the_keys_text_and_its_own_colour_or_the_background() -> None:
    profile = _profile(s0=_key('Ab', 'Cd'), s3=_key('Red', color=RED), s20=_key('RE', 'two'))
    assert key_grid_flow.key_face(profile, 0) == KeyFace('Ab\nCd', BG_HEX, 'white')
    assert key_grid_flow.key_face(profile, 1) is None
    assert key_grid_flow.key_face(profile, 3) == KeyFace('Red', '#ff0000', 'white')
    assert key_grid_flow.key_face(profile, ROTARY_SLOT) == KeyFace('RE', BG_HEX, 'white')


def test_a_rotary_key_without_a_name_has_an_empty_label() -> None:
    """B68: a key loaded without a ``z<N>`` line has name None; its encoder label is '', not None."""
    nameless = _key()
    nameless.name = None
    assert key_grid_flow.key_face(_profile(s20=nameless), ROTARY_SLOT) == KeyFace('', BG_HEX, 'white')


@pytest.mark.parametrize(('color', 'foreground'), [((250, 250, 250), 'black'), ((5, 5, 5), 'white')])
def test_a_faces_text_colour_follows_the_key_colour(color: tuple[int, int, int], foreground: str) -> None:
    face = key_grid_flow.key_face(_profile(s0=_key(color=color)), 0)
    assert face is not None
    assert face.foreground == foreground


def test_renumber_numbers_keys_by_slot() -> None:
    first, second = _key(), _key()
    key_grid_flow.renumber_keys(_state(_profile(s2=first, s40=second)), make_key_grid_run().ports)
    assert (first.index, second.index) == (3, 41)


def test_renumber_without_a_profile_does_nothing() -> None:
    key = _key()
    key_grid_flow.renumber_keys(_state(_profile(s2=key)), make_key_grid_run(selected=()).ports)
    assert key.index is None


def test_click_without_a_profile_does_nothing() -> None:
    state = _state()
    run = make_key_grid_run(selected=())
    key_grid_flow.click_key(state, run.ports, 0)
    assert run.log == []
    assert state.selected_key is None


def test_click_on_an_empty_slot_selects_it_and_checks_nothing() -> None:
    state = _state()
    run = make_key_grid_run()
    key_grid_flow.click_key(state, run.ports, 4)
    assert state.selected_key == 4
    assert run.log == ['choose_press_tab']


def test_click_on_a_key_chooses_on_press_then_checks_the_syntax() -> None:
    state = _state(_profile(s0=_key()))
    run = make_key_grid_run()
    key_grid_flow.click_key(state, run.ports, 0)
    assert (state.selected_key, state.last_rgb) == (0, INITIAL_LAST_RGB)
    assert run.log == CLICK


def test_click_on_a_key_with_a_colour_makes_it_the_last_colour() -> None:
    state = _state(_profile(s0=_key(color=RED)))
    key_grid_flow.click_key(state, make_key_grid_run().ports, 0)
    assert state.last_rgb == RED


def test_rotate_without_a_profile_does_nothing() -> None:
    profile = _profile()
    run = make_key_grid_run(selected=())
    key_grid_flow.rotate(_state(profile), run.ports, landscape=True)
    assert profile.is_landscape is False
    assert run.log == []


def test_rotate_stores_the_layout() -> None:
    profile = _profile()
    run = make_key_grid_run()
    key_grid_flow.rotate(_state(profile), run.ports, landscape=True)
    assert profile.is_landscape is True
    assert run.log == []


def test_rotate_clicks_the_selected_key_again() -> None:
    state = _state(_profile(s3=_key()))
    state.selected_key = 3
    run = make_key_grid_run()
    key_grid_flow.rotate(state, run.ports, landscape=False)
    assert run.log == CLICK


@pytest.mark.parametrize(
    ('selected', 'source', 'destination'), [((), 0, 5), ((0,), 1, 5), ((0,), 0, 0)], ids=['no-profile', 'empty', 'own']
)
def test_move_does_nothing_without_a_profile_a_key_or_another_slot(
    selected: tuple[int, ...], source: int, destination: int
) -> None:
    key = _key()
    state = _state(_profile(s0=key))
    run = make_key_grid_run(selected=selected)
    key_grid_flow.move_key(state, run.ports, source, destination)
    assert run.log == []
    assert state.session.profiles[0].keylist[0] is key
    assert state.selected_key is None


def test_move_swaps_refreshes_renumbers_and_clicks_the_destination() -> None:
    key, other = _key(), _key('Other')
    state = _state(_profile(s0=key, s5=other))
    run = make_key_grid_run()
    key_grid_flow.move_key(state, run.ports, 0, 5)
    keylist = state.session.profiles[0].keylist
    assert (keylist[5], keylist[0]) == (key, other)
    assert (key.index, other.index) == (6, 1)
    assert state.selected_key == 5
    assert run.log == ['clear_status', *CLICK]


@pytest.mark.parametrize(
    ('start', 'step', 'page'),
    [(0, key_grid_flow.next_page, 1), (3, key_grid_flow.next_page, 0), (0, key_grid_flow.previous_page, 3)],
)
def test_page_buttons_wrap_and_refresh(start: int, step: Callable[[AppState, KeyGridPorts], None], page: int) -> None:
    state = _state()
    state.expansion_page = start
    state.selected_key = 4
    run = make_key_grid_run()
    step(state, run.ports)
    assert (state.expansion_page, state.selected_key) == (page, None)
    assert run.log == ['clear_status']


def test_refresh_without_a_selection_does_nothing() -> None:
    state = _state()
    state.selected_key = 3
    run = make_key_grid_run(selected=())
    key_grid_flow.refresh_profile(state, run.ports)
    assert (state.selected_key, run.log) == (3, [])


def test_refresh_clears_the_key_and_the_check() -> None:
    state = _state()
    state.selected_key = 3
    run = make_key_grid_run()
    key_grid_flow.refresh_profile(state, run.ports)
    assert (state.selected_key, run.log) == (None, ['clear_status'])


def test_select_profile_goes_to_module_1_and_refreshes() -> None:
    state = _state()
    state.expansion_page, state.selected_key = 2, 3
    run = make_key_grid_run()
    key_grid_flow.select_profile(state, run.ports)
    assert (state.expansion_page, state.selected_key, run.log) == (0, None, ['clear_status'])


def test_reset_disables_the_controls_and_clears_the_key_and_the_check() -> None:
    state = _state()
    state.selected_key = 4
    run = make_key_grid_run(selected=())
    key_grid_flow.reset_ui(state, run.ports)
    assert state.selected_key is None
    assert run.log == ['disable_controls', 'clear_status']
