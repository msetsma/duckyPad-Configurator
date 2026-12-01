"""Step 7.9e: ``key_grid_flow``, the key grid's logic and the cross-frame refreshes, over fake ports (no Tk).

The bodies were moved 1:1 from ``duckypad_config.py``; these tests pin what
each function reads and draws and in which order across the frames (one shared
log): the key-name limit before the slots are placed, the slot looks (colour,
text, dimmed, the ``dim_unused is False`` quirk), a key click (the border, the
On Press tab before the script is read, ``last_rgb``), Rotate, the drag's hit
test and drop, the expansion pages (a pump after each parked slot), the
profile refresh, a profile pick and the reset (the name box disabled before
it is cleared). ``handler_runner`` runs the same functions in the real GUI.
"""

import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest
from app_state_support import make_app_state
from key_grid_fakes import DEFAULT, make_key_grid_run

import key_grid_flow
from app_state import AppState, DragState
from duck_objs import dp_key, dp_profile
from hid_common import dp_type
from ui_ports import ProfileLook, SlotBox


SRC_DIR = Path(__file__).resolve().parents[2] / 'src'
BG = (10, 20, 30)
BG_HEX = '#0a141e'
RED = (255, 0, 0)
ONBOARD_SLOTS = 20
SLOT_COUNT = 68
ROTARY_SLOT = 20
EXPANSION_SLOT = 36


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
    device = dp_type()
    if device_type is not None:
        device.device_type = device_type
    return make_app_state(device=device, profiles=list(profiles) or [_profile()])


def _draws(log: list[str]) -> list[str]:
    return [entry for entry in log if entry.startswith('grid.draw(')]


# ---------------------------------------------------------------- drawing


def test_redraw_without_a_profile_blanks_the_onboard_slots_in_portrait() -> None:
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(), run.ports, None)
    blanks = [f"grid.draw({slot}, '', 'DEFAULT', None)" for slot in range(ONBOARD_SLOTS)]
    assert run.log == ['keys.show_name_limit(PORTRAIT)', 'grid.place_keys(landscape=False)', *blanks]


@pytest.mark.parametrize(
    ('landscape', 'dp20', 'limit'),
    [(False, False, 'PORTRAIT'), (True, False, 'LANDSCAPE'), (False, True, 'DP20'), (True, True, 'DP20')],
)
def test_redraw_shows_the_name_limit_then_places_the_keys(landscape: bool, dp20: bool, limit: str) -> None:
    profile = _profile()
    profile.is_landscape = landscape
    device = dp_type()
    state = _state(profile, device_type=device.dp20 if dp20 else device.dp24)
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(state, run.ports, 0)
    assert run.log[:2] == [f'keys.show_name_limit({limit})', f'grid.place_keys(landscape={landscape})']


def test_redraw_draws_every_slot_of_the_profile() -> None:
    profile = _profile(s0=_key('Ab', 'Cd'), s3=_key('Red', color=RED), s20=_key('RE', 'two'))
    profile.dim_unused = False
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(profile), run.ports, 0)
    draws = _draws(run.log)
    assert len(draws) == SLOT_COUNT
    assert draws[0] == f"grid.draw(0, 'Ab\\nCd', '{BG_HEX}', 'white')"
    assert draws[1] == f"grid.draw(1, '', '{BG_HEX}', None)"
    assert draws[3] == "grid.draw(3, 'Red', '#ff0000', 'white')"
    # A rotary encoder slot shows its name only.
    assert draws[ROTARY_SLOT] == f"grid.draw(20, 'RE', '{BG_HEX}', 'white')"


def test_redraw_gives_a_rotary_key_without_a_name_an_empty_label() -> None:
    """B68: a key loaded without a ``z<N>`` line has name None; its encoder label is '', not None."""
    nameless = _key()
    nameless.name = None
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(_profile(s20=nameless)), run.ports, 0)
    assert _draws(run.log)[ROTARY_SLOT] == f"grid.draw(20, '', '{BG_HEX}', 'white')"


def test_redraw_dims_empty_slots_with_the_default_colour() -> None:
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(_profile()), run.ports, 0)
    assert set(_draws(run.log)) == {f"grid.draw({slot}, '', 'DEFAULT', None)" for slot in range(SLOT_COUNT)}


def test_redraw_skips_empty_slots_when_dim_is_neither_false_nor_true() -> None:
    """Quirk kept: ``dim_unused is False`` and a truthy test, so 0 draws no empty slot."""
    profile = _profile(s0=_key())
    profile.dim_unused = cast('bool', 0)  # an int, as a hand-edited config could give; typed bool
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(profile), run.ports, 0)
    assert [entry.split(',')[0] for entry in _draws(run.log)] == ['grid.draw(0']


def test_redraw_text_colour_follows_the_key_colour() -> None:
    profile = _profile(s0=_key(color=(250, 250, 250)), s1=_key(color=(5, 5, 5)))
    run = make_key_grid_run()
    key_grid_flow.redraw_keys(_state(profile), run.ports, 0)
    draws = _draws(run.log)
    assert draws[0].endswith("'black')")
    assert draws[1].endswith("'white')")


def test_clear_keys_blanks_then_resets_the_relief() -> None:
    run = make_key_grid_run()
    key_grid_flow.clear_keys(_state(), run.ports)
    assert run.log[0] == 'keys.show_name_limit(PORTRAIT)'
    assert run.log[-1] == 'grid.reset_relief()'
    assert len(_draws(run.log)) == ONBOARD_SLOTS


def test_renumber_numbers_keys_by_slot() -> None:
    first, second = _key(), _key()
    state = _state(_profile(s2=first, s40=second))
    run = make_key_grid_run()
    key_grid_flow.renumber_keys(state, run.ports)
    assert (first.index, second.index) == (3, 41)
    assert run.log == ['profiles.selection()', 'profiles.selection()']


def test_renumber_without_a_profile_does_nothing() -> None:
    key = _key()
    run = make_key_grid_run(selected=())
    key_grid_flow.renumber_keys(_state(_profile(s2=key)), run.ports)
    assert key.index is None
    assert run.log == ['profiles.selection()']


# ---------------------------------------------------------------- a key click


def test_click_without_a_profile_does_nothing() -> None:
    state = _state()
    run = make_key_grid_run(selected=())
    key_grid_flow.click_key(state, run.ports, 0)
    assert run.log == ['profiles.selection()']
    assert state.selected_key is None


def test_click_on_an_empty_slot() -> None:
    state = _state()
    run = make_key_grid_run()
    key_grid_flow.click_key(state, run.ports, 4)
    assert state.selected_key == 4
    assert run.log == [
        'profiles.selection()',
        'keys.enable_name()',
        'profiles.selection()',
        'grid.reset_relief()',
        'grid.press(4, 7)',
        'keys.clear_name()',
        'scripts.choose_press_tab()',
        'scripts.hide_scripts()',
        "keys.show_key_color('DEFAULT')",
        'keys.clear_options()',
        'scripts.clear_text()',
    ]


def test_click_on_a_key_shows_it_and_checks_the_syntax() -> None:
    key = _key('Ab', 'Cd')
    key.script_on_release = 'STRING up\n'
    key.allow_abort = cast('bool', 1)  # the box stores its int (key_config_flow)
    state = _state(_profile(s0=key))
    run = make_key_grid_run()
    key_grid_flow.click_key(state, run.ports, 0)
    assert run.log[7:] == [
        'scripts.show_scripts()',
        "keys.show_name('Ab\\nCd')",
        'scripts.on_release()',
        "scripts.show_text('STRING hi')",
        'scripts.mark_release_tab(has_script=True)',
        'keys.enable_options()',
        "keys.show_options(custom_color=False, color='DEFAULT', allow_abort=True, dont_repeat=False)",
        'check_syntax()',
    ]


def test_click_reads_the_tab_after_choosing_on_press() -> None:
    """The tab is set to On Press first, so the shown script is the On Press one (the fake answers On Release)."""
    key = _key()
    key.script_on_release = 'STRING up'
    run = make_key_grid_run(release_tab=True)
    key_grid_flow.click_key(_state(_profile(s0=key)), run.ports, 0)
    assert run.log.index('scripts.choose_press_tab()') < run.log.index('scripts.on_release()')
    assert "scripts.show_text('STRING up')" in run.log


def test_click_on_a_key_with_a_colour_makes_it_the_last_colour() -> None:
    state = _state(_profile(s0=_key(color=RED)))
    run = make_key_grid_run()
    key_grid_flow.click_key(state, run.ports, 0)
    assert state.last_rgb == RED
    assert "keys.show_options(custom_color=True, color='#ff0000', allow_abort=False, dont_repeat=False)" in run.log


def test_a_one_character_release_script_does_not_mark_the_tab() -> None:
    key = _key()
    key.script_on_release = '\n'
    run = make_key_grid_run()
    key_grid_flow.click_key(_state(_profile(s0=key)), run.ports, 0)
    assert 'scripts.mark_release_tab(has_script=False)' in run.log


@pytest.mark.parametrize(
    ('slot', 'scale', 'border'),
    [(0, 1.0, 7), (19, 1.5, 10), (ROTARY_SLOT, 1.0, 5), (25, 1.5, 7), (EXPANSION_SLOT, 1.0, 5), (67, 1.5, 7)],
)
def test_click_border_is_narrow_for_encoder_and_expansion_slots(slot: int, scale: float, border: int) -> None:
    run = make_key_grid_run(scale=scale)
    key_grid_flow.click_key(_state(), run.ports, slot)
    assert f'grid.press({slot}, {border})' in run.log


# ---------------------------------------------------------------- Rotate


def test_rotate_without_a_profile_does_nothing() -> None:
    profile = _profile()
    run = make_key_grid_run(selected=(), landscape=True)
    key_grid_flow.rotate(_state(profile), run.ports)
    assert profile.is_landscape is False
    assert run.log == ['profiles.selection()']


def test_rotate_stores_the_layout_and_redraws() -> None:
    profile = _profile()
    run = make_key_grid_run(landscape=True)
    key_grid_flow.rotate(_state(profile), run.ports)
    assert profile.is_landscape is True
    assert run.log[:4] == [
        'profiles.selection()',
        'grid.landscape_checked()',
        'keys.show_name_limit(LANDSCAPE)',
        'grid.place_keys(landscape=True)',
    ]
    # No key is selected: no click after the redraw.
    assert run.log[-1] == 'profiles.selection()'
    assert 'keys.enable_name()' not in run.log


def test_rotate_clicks_the_selected_key_again() -> None:
    state = _state(_profile(s3=_key()))
    state.selected_key = 3
    run = make_key_grid_run()
    key_grid_flow.rotate(state, run.ports)
    assert 'grid.press(3, 7)' in run.log
    assert run.log[-1] == 'check_syntax()'


# ---------------------------------------------------------------- drag and drop


def _box(left: int) -> SlotBox:
    return SlotBox(left=left, right=left + 10, top=0, bottom=10)


def test_find_slot_needs_the_point_strictly_inside() -> None:
    boxes = [_box(0), _box(20)]
    assert key_grid_flow.find_slot(boxes, 5, 5) == 0
    assert key_grid_flow.find_slot(boxes, 25, 5) == 1
    assert key_grid_flow.find_slot(boxes, 20, 5) is None
    assert key_grid_flow.find_slot(boxes, 15, 5) is None
    assert key_grid_flow.find_slot(boxes, 5, 10) is None
    assert key_grid_flow.find_slot([], 5, 5) is None


def test_find_slot_takes_the_first_match_and_stops_measuring() -> None:
    run = make_key_grid_run(boxes=[_box(0), _box(0), _box(0)])
    assert key_grid_flow.find_slot(run.ports.grid.slot_boxes(), 5, 5) == 0
    assert run.log == ['grid.measure(0)']


def test_drag_without_a_profile_does_nothing() -> None:
    state = _state(_profile(s0=_key()))
    run = make_key_grid_run(selected=())
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    key_grid_flow.release_drag(state, run.ports)
    assert run.log == ['profiles.selection()', 'profiles.selection()']
    assert state.drag == DragState()


def test_drag_from_an_empty_slot_forgets_the_drag() -> None:
    state = _state()
    state.drag = DragState(source=1, destination=2)
    run = make_key_grid_run(boxes=[_box(0)])
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    assert state.drag == DragState()
    assert run.log == ['profiles.selection()', 'profiles.selection()']


def test_drag_over_its_own_slot_forgets_the_drag() -> None:
    state = _state(_profile(s0=_key()))
    state.drag = DragState(source=1, destination=2)
    run = make_key_grid_run(boxes=[_box(0)])
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    assert state.drag == DragState()
    assert run.log[-1] == 'grid.measure(0)'


@pytest.mark.parametrize(('target', 'text'), [(1, 'move\nhere'), (ROTARY_SLOT, 'move'), (EXPANSION_SLOT, 'move')])
def test_drag_onto_a_slot_marks_it(target: int, text: str) -> None:
    boxes = [SlotBox(0, 0, 0, 0)] * target + [_box(0)]
    state = _state(_profile(s0=_key()))
    run = make_key_grid_run(boxes=boxes)
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    assert state.drag == DragState(source=0, destination=target)
    assert run.log[-3:] == ['grid.reset_relief()', 'grid.press(0, 7)', f'grid.mark_target({target}, {text!r})']


def test_drag_border_is_not_scaled() -> None:
    state = _state(_profile(s0=_key()))
    run = make_key_grid_run(boxes=[SlotBox(0, 0, 0, 0), _box(0)], scale=1.5)
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    assert 'grid.press(0, 7)' in run.log


def test_drag_off_the_slots_redraws_the_profile() -> None:
    state = _state(_profile(s0=_key()))
    run = make_key_grid_run(boxes=[SlotBox(0, 0, 0, 0)])
    key_grid_flow.start_drag(state, run.ports, 0, 5, 5)
    assert state.drag == DragState(source=0, destination=None)
    tail = run.log[run.log.index('grid.press(0, 7)') + 1 :]
    assert tail[:2] == ['keys.show_name_limit(PORTRAIT)', 'grid.place_keys(landscape=False)']
    assert len(_draws(tail)) == SLOT_COUNT


def test_release_without_a_drag_does_nothing() -> None:
    run = make_key_grid_run()
    key_grid_flow.release_drag(_state(), run.ports)
    assert run.log == ['profiles.selection()']


def test_release_onto_a_slot_swaps_refreshes_renumbers_and_clicks_it() -> None:
    key = _key()
    state = _state(_profile(s0=key))
    state.drag = DragState(source=0, destination=5)
    run = make_key_grid_run()
    key_grid_flow.release_drag(state, run.ports)
    assert state.profiles[0].keylist[5] is key
    assert state.profiles[0].keylist[0] is None
    assert key.index == 6
    assert state.drag == DragState()
    assert state.selected_key == 5
    log = run.log
    refresh = log.index("profiles.show_names([' Main'])")
    assert log.index('grid.reset_relief()') < refresh
    assert log.index('grid.press(5, 7)') > refresh
    assert log[-1] == 'check_syntax()'


def test_release_off_the_slots_clicks_the_source_again() -> None:
    state = _state(_profile(s0=_key()))
    state.drag = DragState(source=0, destination=None)
    run = make_key_grid_run()
    key_grid_flow.release_drag(state, run.ports)
    assert state.profiles[0].keylist[0] is not None
    assert "profiles.show_names([' Main'])" not in run.log
    assert state.selected_key == 0
    assert state.drag == DragState()


# ---------------------------------------------------------------- expansion pages


def test_show_page_parks_every_expansion_slot_then_places_the_page() -> None:
    state = _state()
    state.expansion_page = 2
    run = make_key_grid_run()
    key_grid_flow.show_page(state, run.ports)
    parked = [entry for slot in range(EXPANSION_SLOT, SLOT_COUNT) for entry in (f'grid.park({slot})', 'pump()')]
    assert run.log[0] == "grid.show_module('Module 3')"
    assert run.log[1 : 1 + len(parked)] == parked
    rest = run.log[1 + len(parked) :]
    assert rest[:6] == [
        'grid.place_channels(52)',
        'scripts.hide_scripts()',
        'keys.clear_name()',
        'keys.disable_name()',
        'keys.clear_options()',
        "profiles.show_names([' Main'])",
    ]
    assert rest[-1] == 'pump()'


@pytest.mark.parametrize(
    ('start', 'step', 'page'),
    [(0, key_grid_flow.next_page, 1), (3, key_grid_flow.next_page, 0), (0, key_grid_flow.previous_page, 3)],
)
def test_page_buttons_wrap(start: int, step: object, page: int) -> None:
    state = _state()
    state.expansion_page = start
    run = make_key_grid_run()
    assert callable(step)
    step(state, run.ports)
    assert state.expansion_page == page
    assert run.log[0] == f"grid.show_module('Module {page + 1}')"


# ---------------------------------------------------------------- refreshes that span the frames


def test_refresh_without_a_selection_shows_the_names_only() -> None:
    run = make_key_grid_run(selected=())
    key_grid_flow.refresh_profile(_state(_profile('A'), _profile('B')), run.ports)
    assert run.log == ["profiles.show_names([' A', ' B'])", 'profiles.selection()']


def test_refresh_shows_the_selected_profile_and_clears_the_key() -> None:
    profile = _profile()
    profile.kd_color = RED
    profile.dim_unused = False
    profile.is_landscape = True
    profile.is_lower_re_halfstep = True
    state = _state(_profile('Other'), profile)
    state.selected_key = 3
    run = make_key_grid_run(selected=(1,))
    key_grid_flow.refresh_profile(state, run.ports)
    look = ProfileLook(bg_color=BG_HEX, kd_checked=True, kd_color='#ff0000', dim_unused=False)
    assert state.selected_key is None
    assert run.log[:6] == [
        "profiles.show_names([' Other', ' Main'])",
        'profiles.selection()',
        'profiles.selection()',
        f'profiles.show_profile({look!r})',
        'grid.show_landscape(checked=True)',
        'profiles.show_halfsteps(upper=False, lower=True)',
    ]
    assert run.log[6] == 'keys.show_name_limit(LANDSCAPE)'
    # The slots are drawn (68), then the key panels cleared.
    assert len(_draws(run.log)) == SLOT_COUNT
    assert run.log[-6:] == [
        'grid.reset_relief()',
        'keys.clear_name()',
        "keys.show_key_color('DEFAULT')",
        'keys.clear_options()',
        'scripts.clear_text()',
        'scripts.clear_status()',
    ]


def test_refresh_without_a_keydown_colour_uses_the_default() -> None:
    run = make_key_grid_run()
    key_grid_flow.refresh_profile(_state(_profile()), run.ports)
    look = ProfileLook(bg_color=BG_HEX, kd_checked=False, kd_color=DEFAULT, dim_unused=True)
    assert f'profiles.show_profile({look!r})' in run.log


def test_refresh_keeps_the_scripts_frame() -> None:
    """B67 kept: a refresh clears the key selection but does not hide the Scripts frame."""
    run = make_key_grid_run()
    key_grid_flow.refresh_profile(_state(), run.ports)
    assert 'scripts.hide_scripts()' not in run.log


def test_select_profile_goes_to_module_1_hides_the_scripts_and_refreshes() -> None:
    state = _state()
    state.expansion_page = 2
    run = make_key_grid_run()
    key_grid_flow.select_profile(state, run.ports)
    assert state.expansion_page == 0
    assert run.log[0] == "grid.show_module('Module 1')"
    pumped = len(run.log) - run.log[::-1].index('pump()')
    assert run.log[pumped : pumped + 4] == [
        'scripts.hide_scripts()',
        'keys.clear_name()',
        'keys.disable_name()',
        "profiles.show_names([' Main'])",
    ]
    # show_page refreshes once, the pick once more.
    assert run.log.count("profiles.show_names([' Main'])") == 2


def test_reset_disables_before_it_clears_and_pumps_last() -> None:
    state = _state()
    state.selected_key = 4
    run = make_key_grid_run()
    key_grid_flow.reset_ui(state, run.ports)
    assert state.selected_key is None
    blanks = [f"grid.draw({slot}, '', 'DEFAULT', None)" for slot in range(ONBOARD_SLOTS)]
    assert run.log == [
        'session.disable_controls()',
        'grid.reset_relief()',
        'keys.show_name_limit(PORTRAIT)',
        'grid.place_keys(landscape=False)',
        *blanks,
        'keys.clear_name()',
        "keys.show_key_color('DEFAULT')",
        "profiles.paint_swatches('DEFAULT')",
        'keys.clear_options()',
        'scripts.clear_text()',
        'profiles.hide_list()',
        'scripts.clear_status()',
        'session.disable_transfer()',
        'pump()',
    ]


# ---------------------------------------------------------------- Tk-free


def test_key_grid_flow_does_not_load_tk() -> None:
    result = subprocess.run(
        [sys.executable, '-c', "import sys, key_grid_flow; sys.exit('tkinter' in sys.modules)"],
        cwd=SRC_DIR,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
