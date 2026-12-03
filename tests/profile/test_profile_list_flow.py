"""Step 7.9b: ``profile_list_flow``, the Profiles frame's edits over fake ports (no Tk).

The bodies were moved 1:1 from ``duckypad_config.py``; these tests pin each
edit's guard, its dialog text, the order of redraws and reselection, and what
it leaves in ``AppState``. ``handler_runner`` runs the same functions in the
real GUI. The ``# B12`` tests pin the step 7.12 fix: New and Duplicate refuse
a clashing name like Rename, and Duplicate respects ``max_profile_count``.
"""

import subprocess
import sys
from collections.abc import Callable, Set
from pathlib import Path

import pytest
from app_state_support import make_app_state
from profile_list_fakes import FakeProfileDialogs, FakeProfileView, make_profile_list_ports

from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT_PRO, MAX_PROFILE_NAME_LEN
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_codec import Rgb
from dpconfig.entrypoints.tk import profile_list_flow
from dpconfig.entrypoints.tk.app_state import AppState, Notices
from dpconfig.service_layer.ui_ports import ProfileListPorts


SRC_DIR = Path(__file__).resolve().parents[2] / 'src'
Flow = Callable[[AppState, ProfileListPorts], None]
HALFSTEP_TEXT = (
    "This doubles the rotary encoder's sensitivity.\n\nOnly for SMOOTH encoders!\n\nLeave unchecked if unsure."
)
NAMES = ['Coding', 'Media', 'Gaming']


def _profile(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


def _state(names: list[str] | None = None) -> AppState:
    return make_app_state(profiles=[_profile(name) for name in (NAMES if names is None else names)])


def _names(state: AppState) -> list[str]:
    return [str(profile.name) for profile in state.session.profiles]


def _ports(
    state: AppState, selected: list[int], dialogs: FakeProfileDialogs | None = None, checked: Set[str] = frozenset()
) -> tuple[ProfileListPorts, list[str], FakeProfileView, FakeProfileDialogs]:
    """Ports over a fake view with rows ``selected`` and the boxes named in ``checked`` (dim, upper, lower, kd)."""
    view = FakeProfileView(
        state,
        list(selected),
        dim='dim' in checked,
        upper='upper' in checked,
        lower='lower' in checked,
        kd='kd' in checked,
    )
    fake_dialogs = dialogs if dialogs is not None else FakeProfileDialogs()
    ports, log = make_profile_list_ports(view, fake_dialogs)
    return ports, log, view, fake_dialogs


@pytest.mark.parametrize(
    'flow',
    [
        profile_list_flow.shift_up,
        profile_list_flow.shift_down,
        profile_list_flow.remove_selected,
        profile_list_flow.duplicate_selected,
        profile_list_flow.rename_selected,
        profile_list_flow.pick_bg_color,
        profile_list_flow.pick_kd_color,
        profile_list_flow.set_dim_unused,
        profile_list_flow.set_kd_color_enabled,
    ],
)
def test_no_selection_does_nothing(flow: Flow) -> None:
    state = _state()
    ports, log, _, dialogs = _ports(state, [], checked={'kd', 'dim'})
    flow(state, ports)
    assert log == ['selection']
    assert dialogs.calls == []
    assert _names(state) == NAMES


def test_every_public_function_is_tested_for_no_selection() -> None:
    covered = {'shift_up', 'shift_down', 'remove_selected', 'duplicate_selected', 'rename_selected'}
    covered |= {'pick_bg_color', 'pick_kd_color', 'set_dim_unused', 'set_kd_color_enabled'}
    covered |= {'add_profile', 'set_halfstep'}
    assert covered == set(profile_list_flow.__all__)


def test_shift_up_swaps_and_reselects() -> None:
    state = _state()
    ports, log, view, _ = _ports(state, [1])
    profile_list_flow.shift_up(state, ports)
    assert _names(state) == ['Media', 'Coding', 'Gaming']
    assert log == ['selection', 'refresh', 'reselect(0, 3)', 'refresh']
    assert view.selected == [0]


def test_shift_down_swaps_and_reselects() -> None:
    state = _state()
    ports, log, view, _ = _ports(state, [1])
    profile_list_flow.shift_down(state, ports)
    assert _names(state) == ['Coding', 'Gaming', 'Media']
    assert log == ['selection', 'refresh', 'reselect(2, 3)', 'refresh']
    assert view.selected == [2]


@pytest.mark.parametrize(
    ('flow', 'row'), [(profile_list_flow.shift_up, 0), (profile_list_flow.shift_down, 2)], ids=['up', 'down']
)
def test_shift_at_the_edge_does_nothing(flow: Flow, row: int) -> None:
    state = _state()
    ports, log, _, _ = _ports(state, [row])
    flow(state, ports)
    assert _names(state) == NAMES
    assert log == ['selection']


def test_add_inserts_after_the_selection_read_after_the_dialog() -> None:
    state = _state()
    ports, log, view, dialogs = _ports(state, [0], FakeProfileDialogs(strings=['New']))
    profile_list_flow.add_profile(state, ports)
    assert _names(state) == ['Coding', 'New', 'Media', 'Gaming']
    assert log == ['askstring', 'selection', 'refresh', 'reselect(1, 4)', 'refresh']
    assert view.selected == [1]
    assert dialogs.calls == [('askstring', ('Input', 'New profile name?'), {'initial': None})]


def test_add_without_a_selection_appends() -> None:
    state = _state()
    ports, log, view, _ = _ports(state, [], FakeProfileDialogs(strings=['New']))
    profile_list_flow.add_profile(state, ports)
    assert _names(state) == [*NAMES, 'New']
    assert log == ['askstring', 'selection', 'refresh', 'reselect(3, 4)', 'refresh']
    assert view.selected == [3]


def test_add_makes_an_empty_profile() -> None:
    state = _state([])
    ports, _, _, _ = _ports(state, [], FakeProfileDialogs(strings=['New']))
    profile_list_flow.add_profile(state, ports)
    [added] = state.session.profiles
    fresh = dp_profile()
    assert (added.keylist, added.bg_color, added.kd_color) == (fresh.keylist, fresh.bg_color, fresh.kd_color)


@pytest.mark.parametrize(
    ('flow', 'index'),
    [
        (profile_list_flow.add_profile, 1),
        (profile_list_flow.duplicate_selected, 1),
        (profile_list_flow.rename_selected, 0),
    ],
    ids=['add', 'duplicate', 'rename'],
)
def test_the_name_is_cleaned_and_cut(flow: Flow, index: int) -> None:
    state = _state()
    ports, _, _, _ = _ports(state, [0], FakeProfileDialogs(strings=['  a/b:c   ' + 'x' * 40]))
    flow(state, ports)
    name = _names(state)[index]
    assert name == 'abc xxxxxxxxxx'
    assert len(name) == MAX_PROFILE_NAME_LEN - 1


@pytest.mark.parametrize('answer', [None, '', '   ', '///'], ids=['cancel', 'empty', 'blank', 'only-invalid'])
def test_add_cancel_or_blank_adds_nothing(answer: str | None) -> None:
    state = _state()
    ports, log, _, _ = _ports(state, [0], FakeProfileDialogs(strings=[answer]))
    profile_list_flow.add_profile(state, ports)
    assert _names(state) == NAMES
    assert 'refresh' not in log


def test_add_at_the_profile_limit_asks_nothing() -> None:
    state = _state([f'P{index}' for index in range(MAX_PROFILE_COUNT_PRO)])
    ports, log, _, dialogs = _ports(state, [0])
    profile_list_flow.add_profile(state, ports)
    assert len(state.session.profiles) == MAX_PROFILE_COUNT_PRO
    assert (log, dialogs.calls) == ([], [])


def test_b40_remove_asks_with_the_profile_name_and_no_changes_nothing() -> None:
    state = _state()
    before = list(state.session.profiles)
    ports, log, view, dialogs = _ports(state, [1], FakeProfileDialogs(yes_no=[False]))
    profile_list_flow.remove_selected(state, ports)
    text = 'Remove profile "Media" and all its keys?\n\nThis cannot be undone.'
    assert dialogs.calls == [('askyesno_warning', ('Remove profile', text), {})]
    assert state.session.profiles == before
    assert log == ['selection', 'askyesno_warning']
    assert view.selected == [1]


def test_remove_a_middle_row_selects_the_next() -> None:
    state = _state()
    ports, log, view, _ = _ports(state, [1], FakeProfileDialogs(yes_no=[True]))
    profile_list_flow.remove_selected(state, ports)
    assert _names(state) == ['Coding', 'Gaming']
    assert log == ['selection', 'askyesno_warning', 'refresh', 'reselect(1, 2)', 'refresh', 'selection']
    assert view.selected == [1]


def test_remove_the_last_row_clears_the_keys() -> None:
    state = _state()
    ports, log, view, _ = _ports(state, [2], FakeProfileDialogs(yes_no=[True]))
    profile_list_flow.remove_selected(state, ports)
    assert _names(state) == ['Coding', 'Media']
    assert log[:2] == ['selection', 'askyesno_warning']
    assert log[2:] == ['refresh', 'reselect(2, 2)', 'refresh', 'selection', 'clear_keys']
    assert view.selected == []


def test_remove_the_only_profile_clears_the_keys() -> None:
    state = _state(['Only'])
    ports, log, _, _ = _ports(state, [0], FakeProfileDialogs(yes_no=[True]))
    profile_list_flow.remove_selected(state, ports)
    assert state.session.profiles == []
    assert log[-1] == 'clear_keys'


def test_duplicate_inserts_a_deep_copy_after_the_selection() -> None:
    state = _state()
    state.session.profiles[0].bg_color = (1, 2, 3)
    ports, log, view, dialogs = _ports(state, [0], FakeProfileDialogs(strings=['Copy']))
    profile_list_flow.duplicate_selected(state, ports)
    assert _names(state) == ['Coding', 'Copy', 'Media', 'Gaming']
    source, copy = state.session.profiles[0], state.session.profiles[1]
    assert copy is not source
    assert copy.keylist is not source.keylist
    assert copy.bg_color == (1, 2, 3)
    assert log == ['selection', 'askstring', 'refresh', 'reselect(1, 4)', 'refresh']
    assert view.selected == [1]
    assert dialogs.calls == [('askstring', ('Input', 'New name?'), {'initial': 'Coding'})]


@pytest.mark.parametrize('answer', [None, '  '], ids=['cancel', 'blank'])
def test_duplicate_cancel_or_blank_adds_nothing(answer: str | None) -> None:
    state = _state()
    ports, log, _, _ = _ports(state, [0], FakeProfileDialogs(strings=[answer]))
    profile_list_flow.duplicate_selected(state, ports)
    assert _names(state) == NAMES
    assert log == ['selection', 'askstring']


@pytest.mark.parametrize(
    ('answer', 'expected'),
    [
        ('Ren', ['Ren', 'Media', 'Gaming']),
        ('MEDIA', NAMES),
        ('gaming.', NAMES),
        ('cODING', ['cODING', 'Media', 'Gaming']),
        ('  ', NAMES),
        (None, NAMES),
    ],
    ids=['plain', 'case-clash', 'dot-clash', 'own-case', 'blank', 'cancel'],
)
def test_rename(answer: str | None, expected: list[str]) -> None:
    state = _state()
    ports, log, _, dialogs = _ports(state, [0], FakeProfileDialogs(strings=[answer]))
    profile_list_flow.rename_selected(state, ports)
    assert _names(state) == expected
    assert dialogs.calls == [('askstring', ('Input', 'New name?'), {'initial': 'Coding'})]
    renamed = expected != NAMES
    assert log == ['selection', 'askstring', *(['refresh'] if renamed else [])]


def test_bg_pick_sets_the_colour_and_the_last_colour() -> None:
    state = _state()
    ports, log, _, dialogs = _ports(state, [1], FakeProfileDialogs(colors=[(1, 2, 3)]))
    old = state.session.profiles[1].bg_color
    profile_list_flow.pick_bg_color(state, ports)
    assert state.session.profiles[1].bg_color == (1, 2, 3)
    assert state.last_rgb == (1, 2, 3)
    assert dialogs.calls == [('pick_color', (old, 'Background color for Media profile'), {})]
    assert log == ['selection', 'pick_color', 'refresh']


def test_kd_pick_runs_only_when_checked_and_keeps_the_last_colour() -> None:
    state = _state()
    last = state.last_rgb
    ports, log, _, dialogs = _ports(state, [0], FakeProfileDialogs(colors=[(4, 5, 6)]))
    profile_list_flow.pick_kd_color(state, ports)
    assert (log, dialogs.calls, state.session.profiles[0].kd_color) == (['selection'], [], None)
    ports, log, _, dialogs = _ports(state, [0], dialogs, checked={'kd'})
    profile_list_flow.pick_kd_color(state, ports)
    assert state.session.profiles[0].kd_color == (4, 5, 6)
    assert state.last_rgb is last
    assert dialogs.calls == [('pick_color', (None, 'Activation color for Coding profile'), {})]
    assert log == ['selection', 'pick_color', 'refresh']


@pytest.mark.parametrize('flow', [profile_list_flow.pick_bg_color, profile_list_flow.pick_kd_color])
def test_a_cancelled_pick_changes_nothing(flow: Flow) -> None:
    state = _state()
    state.session.profiles[0].kd_color = (7, 7, 7)
    before: tuple[Rgb, Rgb | None, Rgb] = (
        state.session.profiles[0].bg_color,
        state.session.profiles[0].kd_color,
        state.last_rgb,
    )
    ports, log, _, _ = _ports(state, [0], FakeProfileDialogs(colors=[None]), checked={'kd'})
    flow(state, ports)
    assert (state.session.profiles[0].bg_color, state.session.profiles[0].kd_color, state.last_rgb) == before
    assert 'refresh' not in log


@pytest.mark.parametrize(('checked', 'expected'), [(True, (9, 9, 9)), (False, None)])
def test_kd_checkbox_uses_the_last_colour(checked: bool, expected: Rgb | None) -> None:
    state = _state()
    state.last_rgb = (9, 9, 9)
    state.session.profiles[0].kd_color = (1, 1, 1)
    ports, log, _, _ = _ports(state, [0], checked={'kd'} if checked else set())
    profile_list_flow.set_kd_color_enabled(state, ports)
    assert state.session.profiles[0].kd_color == expected
    assert log == ['selection', 'refresh']


@pytest.mark.parametrize('checked', [True, False])
def test_dim_sets_the_flag_and_refreshes(checked: bool) -> None:
    state = _state()
    state.session.profiles[2].dim_unused = not checked
    ports, log, _, _ = _ports(state, [2], checked={'dim'} if checked else set())
    profile_list_flow.set_dim_unused(state, ports)
    assert state.session.profiles[2].dim_unused is checked
    assert log == ['selection', 'refresh']


def test_halfstep_shows_the_notice_once_and_sets_both_flags_without_a_refresh() -> None:
    state = _state()
    old_notices = state.notices
    ports, log, _, dialogs = _ports(state, [1], checked={'upper'})
    profile_list_flow.set_halfstep(state, ports)
    assert dialogs.calls == [('showinfo', ('howdy!', HALFSTEP_TEXT), {})]
    assert state.notices == Notices(halfstep_shown=True)
    assert state.notices is not old_notices
    assert old_notices.halfstep_shown is False
    profile = state.session.profiles[1]
    assert (profile.is_upper_re_halfstep, profile.is_lower_re_halfstep) == (True, False)
    assert log == ['showinfo', 'selection']
    ports, log, _, dialogs = _ports(state, [1], dialogs, checked={'lower'})
    profile_list_flow.set_halfstep(state, ports)
    assert len(dialogs.calls) == 1
    assert (profile.is_upper_re_halfstep, profile.is_lower_re_halfstep) == (False, True)
    assert log == ['selection']


def test_halfstep_notice_shows_even_without_a_selection() -> None:
    state = _state()
    ports, log, _, dialogs = _ports(state, [], checked={'upper'})
    profile_list_flow.set_halfstep(state, ports)
    assert [call[0] for call in dialogs.calls] == ['showinfo']
    assert state.notices.halfstep_shown is True
    assert log == ['showinfo', 'selection']
    assert all(not profile.is_upper_re_halfstep for profile in state.session.profiles)


@pytest.mark.parametrize('flow', [profile_list_flow.add_profile, profile_list_flow.duplicate_selected])
@pytest.mark.parametrize('answer', ['media', 'MEDIA', 'Media', 'gaming.', 'Coding ', 'Coding'])
def test_b12_new_and_duplicate_refuse_a_clashing_name(flow: Flow, answer: str) -> None:
    state = _state()
    ports, log, _, dialogs = _ports(state, [0], FakeProfileDialogs(strings=[answer]))
    flow(state, ports)
    assert _names(state) == NAMES
    assert [call[0] for call in dialogs.calls] == ['askstring']
    assert 'refresh' not in log


@pytest.mark.parametrize('flow', [profile_list_flow.add_profile, profile_list_flow.duplicate_selected])
def test_b12_new_and_duplicate_accept_a_free_name(flow: Flow) -> None:
    state = _state()
    ports, _, _, _ = _ports(state, [0], FakeProfileDialogs(strings=['Music']))
    flow(state, ports)
    assert _names(state) == ['Coding', 'Music', 'Media', 'Gaming']


def test_b12_duplicate_respects_the_profile_limit() -> None:
    state = _state([f'P{index}' for index in range(MAX_PROFILE_COUNT_PRO)])
    ports, log, _, dialogs = _ports(state, [0], FakeProfileDialogs(strings=['Extra']))
    profile_list_flow.duplicate_selected(state, ports)
    assert len(state.session.profiles) == MAX_PROFILE_COUNT_PRO
    assert (dialogs.calls, log) == ([], ['selection'])


def test_b12_duplicate_below_the_limit_still_copies() -> None:
    state = _state([f'P{index}' for index in range(MAX_PROFILE_COUNT_PRO - 1)])
    ports, _, _, _ = _ports(state, [0], FakeProfileDialogs(strings=['Extra']))
    profile_list_flow.duplicate_selected(state, ports)
    assert len(state.session.profiles) == MAX_PROFILE_COUNT_PRO


def test_profile_list_flow_does_not_load_tk() -> None:
    result = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys; from dpconfig.entrypoints.tk import profile_list_flow; sys.exit('tkinter' in sys.modules)",
        ],
        cwd=SRC_DIR,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
