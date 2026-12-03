"""Step 7.9e: ``ui_key_grid``, the key grid's frames and the Tk adapters ``key_grid_flow`` talks through.

The widgets used to be built call by call in ``duckypad_config.py``. These tests
build them on the session's withdrawn Tk root and pin what the UI snapshots
also record: widget order, texts, places at scale 1 and 1.5 (copied from
``tests/ui/golden/win32/startup*.txt``, ``dp20_loaded.txt`` and
``pro_loaded_scale_1_5.txt``, with a Profiles-sized frame on the left), the slot
look, the slot order, which callback each widget and binding calls, the
``root.update()`` points; plus every adapter method.
"""

import gc
import inspect
import re
import sys
import tkinter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.entrypoints.tk import ui_dashboard, ui_key_config, ui_profiles, ui_script_editor
from dpconfig.entrypoints.tk.ui_key_grid import (
    KeyGrid,
    KeyGridCallbacks,
    Onboard,
    SlotCountError,
    TkGridView,
    TkKeyGridView,
    TkKeyPanel,
    TkProfilePanel,
    TkScriptPanel,
    TkSession,
    build_expansion,
    build_key_hint,
    build_onboard,
    check_slot_count,
    hide_encoders,
    hide_expansion,
    join_key_grid,
    key_slot_font,
    show_encoders,
    show_expansion,
)
from dpconfig.entrypoints.tk.ui_layout import expansion_placements, landscape_placements, portrait_placements
from dpconfig.entrypoints.tk.ui_theme import Theme
from dpconfig.service_layer.ui_ports import KeyNameLimit, ProfileLook, SlotBox


pytestmark = pytest.mark.gui

THEME = Theme.detect(is_dark=False, platform=sys.platform)
CALLBACK_NAMES = ('rotate', 'click', 'drag_start', 'drag_release', 'page_minus', 'page_plus', 'open_dpp')
SLOT_SEQUENCES = ('<B1-Motion>', '<Button-1>', '<ButtonRelease-1>')
Spot = tuple[str, str, str, str]
LEFT = {1.0: (10, 50, 260, 473), 1.5: (15, 75, 390, 709)}
FRAMES = {
    1.0: {'encoders': (('590', '50'), ('150', '205')), 'switches': (('280', '50'), ('300', '330'))},
    1.5: {'encoders': (('885', '75'), ('225', '307')), 'switches': (('420', '75'), ('450', '495'))},
}
ROTARY_CAPTIONS = ['RE1 -->', 'RE1 <--', 'RE1   ↓', 'RE2 -->', 'RE2 <--', 'RE2   ↓']
ROTARY = {
    1.0: [(('60', str(5 + 30 * row), '80', '25'), ('5', str(7 + 30 * row))) for row in range(6)],
    1.5: [(('90', str(7 + 45 * row), '120', '37'), ('7', str(10 + 45 * row))) for row in range(6)],
}
TEASE = {1.0: [('2', '60'), ('5', '80')], 1.5: [('3', '90'), ('7', '120')]}
SWITCH_TOP = {1.0: [('10', '0'), ('100', '0')], 1.5: [('15', '0'), ('150', '0')]}
HINT = {1.0: ('800', '200'), 1.5: ('1200', '300')}
EXPANSION = {
    1.0: {
        'frame': (('590', '260'), ('150', '263')),
        'buttons': [('10', '0', '25', '22'), ('110', '0', '25', '22')],
        'module': ('45', '0'),
        'captions': [('5', y) for y in ('30', '57', '84', '111', '138', '165', '192', '219')],
    },
    1.5: {
        'frame': (('885', '390'), ('225', '394')),
        'buttons': [('15', '0', '37', '33'), ('165', '0', '37', '33')],
        'module': ('67', '0'),
        'captions': [('7', y) for y in ('45', '85', '126', '166', '207', '247', '288', '328')],
    },
}


@dataclass(frozen=True)
class Calls:
    """Names of the callbacks called, in order."""

    names: list[str] = field(default_factory=list)

    def recorder(self, name: str) -> Callable[..., None]:
        def record(*args: object) -> None:
            del args
            self.names.append(name)

        record.__name__ = f'record_{name}'
        return record


def _callbacks(calls: Calls) -> KeyGridCallbacks:
    return KeyGridCallbacks(**{name: calls.recorder(name) for name in CALLBACK_NAMES})


def _left(root: tkinter.Tk, scale: float) -> tkinter.LabelFrame:
    """A frame where the Profiles frame sits, measured by ``build_onboard``."""
    x, y, width, height = LEFT[scale]
    frame = tkinter.LabelFrame(root, text='Profiles', width=width, height=height)
    frame.place(x=x, y=y)
    root.update()
    return frame


def _onboard(root: tkinter.Tk, scale: float = 1.0, calls: Calls | None = None) -> Onboard:
    return build_onboard(root, scale, THEME, _left(root, scale), _callbacks(calls or Calls()))


def _grid(root: tkinter.Tk, scale: float = 1.0, calls: Calls | None = None) -> KeyGrid:
    callbacks = _callbacks(calls or Calls())
    onboard = build_onboard(root, scale, THEME, _left(root, scale), callbacks)
    hint = build_key_hint(root, scale)
    return join_key_grid(onboard, hint, build_expansion(root, scale, THEME, callbacks))


def _spot(widget: tkinter.Misc) -> Spot:
    assert isinstance(widget, tkinter.Place)
    info = widget.place_info()
    return (info['x'], info['y'], info['width'], info['height'])


def _frame_spot(frame: tkinter.LabelFrame) -> tuple[tuple[str, str], tuple[str, str]]:
    return _spot(frame)[:2], (str(frame.cget('width')), str(frame.cget('height')))


def _bound_name(widget: tkinter.Misc, sequence: str) -> str:
    """The callback ``__name__`` of the registered command ``<digits><name>`` a binding runs (see test_ui_profiles)."""
    match = re.search(r'\[(\d+)(\w+) ', widget.bind(sequence))
    assert match is not None, sequence
    assert widget.tk.call('info', 'commands', match.group(1) + match.group(2))
    return match.group(2)


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_encoder_frames_in_order_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    onboard = _onboard(tk_root, scale)
    assert _frame_spot(onboard.encoders) == FRAMES[scale]['encoders']
    assert str(onboard.encoders.cget('text')) == 'Rotary Encoders'
    assert onboard.encoders_tease.winfo_manager() == ''
    assert (str(onboard.encoders_tease.cget('width')), str(onboard.encoders_tease.cget('height'))) == FRAMES[scale][
        'encoders'
    ][1]
    children = onboard.encoders.winfo_children()
    got = [
        (_spot(slot), _spot(caption)[:2], str(caption.cget('text')))
        for slot, caption in zip(children[::2], children[1::2], strict=True)
    ]
    assert got == [(slot, caption, text) for (slot, caption), text in zip(ROTARY[scale], ROTARY_CAPTIONS, strict=True)]
    tease = onboard.encoders_tease.winfo_children()
    assert [(str(label.cget('text')), _spot(label)[:2]) for label in tease] == list(
        zip(['None on this duckyPad :(', 'Check out duckyPad Pro'], TEASE[scale], strict=True)
    )
    assert (str(tease[1].cget('fg')), str(tease[1].cget('cursor'))) == (THEME.link, 'hand2')


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_switches_frame_in_order_at_its_place(tk_root: tkinter.Tk, scale: float) -> None:
    onboard = _onboard(tk_root, scale)
    assert _frame_spot(onboard.frame) == FRAMES[scale]['switches']
    assert str(onboard.frame.cget('text')) == 'Onboard Switches'
    children = onboard.frame.winfo_children()
    assert [child.winfo_class() for child in children] == ['Checkbutton'] + ['Label'] * 31
    assert [(str(child.cget('text')), _spot(child)[:2]) for child in children[:2]] == list(
        zip(['Rotate', 'Click to edit, drag to rearrange'], SWITCH_TOP[scale], strict=True)
    )
    assert [child.winfo_manager() for child in children[2:]] == [''] * 30


def test_root_children_in_creation_order(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    children = tk_root.winfo_children()[1:]
    onboard = grid.onboard
    expansion = grid.expansion
    assert children == [
        onboard.encoders,
        onboard.encoders_tease,
        onboard.frame,
        grid.hint,
        expansion.frame,
        expansion.tease,
    ]


def test_onboard_slots_are_grid_then_encoders_then_spares(tk_root: tkinter.Tk) -> None:
    onboard = _onboard(tk_root)
    switches = onboard.frame.winfo_children()
    encoders = onboard.encoders.winfo_children()
    assert list(onboard.slots) == [*switches[2:22], *encoders[::2], *switches[22:]]
    assert len(onboard.slots) == SLOT_ORDER.spare.stop


def test_key_slots_have_the_key_look_and_spares_none(tk_root: tkinter.Tk) -> None:
    onboard = _onboard(tk_root)
    assert key_slot_font(1.0) == '-size 13'
    for slot in onboard.slots[: SLOT_ORDER.rotary.stop]:
        look = (int(slot.cget('borderwidth')), str(slot.cget('relief')), str(slot.cget('font')), str(slot.cget('bg')))
        assert look == (1, 'solid', key_slot_font(1.0), THEME.default_button_color)
    plain = tkinter.Label(tk_root)
    for spare in onboard.slots[SLOT_ORDER.spare.start :]:
        assert [str(spare.cget(name)) for name in ('relief', 'font', 'bg')] == [
            str(plain.cget(name)) for name in ('relief', 'font', 'bg')
        ]
        assert spare.bind() == ()


def test_the_key_font_looks_like_the_old_spec(tk_root: tkinter.Tk) -> None:
    """B81 (fixed): ``None 13`` named an unknown family; the new spec ends at the same font on every OS."""
    old, new = (tk_root.tk.call('font', 'actual', spec) for spec in ('None 13', key_slot_font(1.0)))
    assert new == old


def test_the_key_font_follows_the_scale(tk_root: tkinter.Tk) -> None:
    """B52 (fixed): onboard and encoder slots stayed at size 13."""
    onboard = _onboard(tk_root, 1.5)
    assert {str(slot.cget('font')) for slot in onboard.slots[: SLOT_ORDER.rotary.stop]} == {'-size 19'}


def test_slots_and_the_link_reach_their_callbacks_by_name(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    expected = {
        '<Button-1>': 'record_click',
        '<B1-Motion>': 'record_drag_start',
        '<ButtonRelease-1>': 'record_drag_release',
    }
    for slot in (grid.slots[0], grid.slots[19], grid.slots[20], grid.slots[25], grid.slots[36], grid.slots[67]):
        assert sorted(slot.bind()) == sorted(SLOT_SEQUENCES)
        assert {sequence: _bound_name(slot, sequence) for sequence in SLOT_SEQUENCES} == expected
    for tease in (grid.onboard.encoders_tease, grid.expansion.tease):
        link = tease.winfo_children()[1]
        assert link.bind() == ('<Button-1>',)
        assert _bound_name(link, '<Button-1>') == 'record_open_dpp'


def test_rotate_is_disabled_and_calls_rotate(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    onboard = _onboard(tk_root, calls=calls)
    box = onboard.rotate.box
    assert str(box.cget('state')) == tkinter.DISABLED
    assert str(box.cget('variable')) == str(onboard.rotate.var)
    box.config(state=tkinter.NORMAL)
    box.invoke()
    assert calls.names == ['rotate']
    assert onboard.rotate.var.get() == 1


def test_rotate_variable_lives_while_the_record_is_held(tk_root: tkinter.Tk) -> None:
    onboard = _onboard(tk_root)
    gc.collect()
    assert tk_root.tk.call('info', 'exists', str(onboard.rotate.var)) == 1


def test_root_updates_in_build_onboard(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """After the encoder frame is shown, after Onboard Switches is placed (empty), after Rotate and the instruction."""
    left = _left(tk_root, 1.0)
    seen: list[tuple[int, list[str]]] = []

    def update() -> None:
        frames = [child for child in tk_root.winfo_children() if child is not left]
        seen.append((len(frames), [child.winfo_manager() for child in frames[-1].winfo_children()]))

    monkeypatch.setattr(tk_root, 'update', update)
    build_onboard(tk_root, 1.0, THEME, left, _callbacks(Calls()))
    assert seen == [(2, ['place', 'place']), (3, []), (3, ['place', 'place'])]


def test_check_slot_count_raises_on_a_short_list(tk_root: tkinter.Tk) -> None:
    slots = [tkinter.Label(tk_root) for _ in SLOT_ORDER.grid]
    check_slot_count(slots, SLOT_ORDER.grid)
    with pytest.raises(SlotCountError, match='has 19 slots, expected 20'):
        check_slot_count(slots[1:], SLOT_ORDER.grid)


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_hint_is_placed_then_updated(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch, scale: float) -> None:
    seen: list[str] = []
    monkeypatch.setattr(tk_root, 'update', lambda: seen.append(tk_root.winfo_children()[-1].winfo_manager()))
    hint = build_key_hint(tk_root, scale)
    assert (str(hint.cget('text')), _spot(hint)[:2]) == ('<-- Select a key', HINT[scale])
    assert seen == ['place']


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_expansion_frame_in_order_at_its_places(tk_root: tkinter.Tk, scale: float) -> None:
    expansion = build_expansion(tk_root, scale, THEME, _callbacks(Calls()))
    want = EXPANSION[scale]
    assert _frame_spot(expansion.frame) == want['frame']
    assert str(expansion.frame.cget('text')) == 'Expansion Modules'
    children = expansion.frame.winfo_children()
    assert children[:3] == [expansion.minus_button, expansion.plus_button, expansion.module_label]
    assert [(str(button.cget('text')), _spot(button)) for button in children[:2]] == list(
        zip(['-', '+'], want['buttons'], strict=True)
    )
    assert (str(expansion.module_label.cget('text')), _spot(expansion.module_label)[:2]) == ('', want['module'])
    captions = children[3:11]
    assert [(str(label.cget('text')), _spot(label)[:2]) for label in captions] == [
        (f'CH{channel + 1}', spot) for channel, spot in enumerate(want['captions'])
    ]
    assert list(expansion.slots) == children[11:]
    assert len(expansion.slots) == len(SLOT_ORDER.expansion)


def test_expansion_slots_are_plain_slot_labels(tk_root: tkinter.Tk) -> None:
    expansion = build_expansion(tk_root, 1.0, THEME, _callbacks(Calls()))
    plain = tkinter.Label(tk_root)
    for slot in expansion.slots:
        assert (str(slot.cget('relief')), slot.winfo_manager()) == ('solid', '')
        assert [str(slot.cget(name)) for name in ('font', 'bg', 'borderwidth')] == [
            str(plain.cget(name)) for name in ('font', 'bg', 'borderwidth')
        ]


def test_page_buttons_call_their_callbacks(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    expansion = build_expansion(tk_root, 1.0, THEME, _callbacks(calls))
    assert [str(button.cget('state')) for button in (expansion.minus_button, expansion.plus_button)] == ['normal'] * 2
    expansion.minus_button.invoke()
    expansion.plus_button.invoke()
    assert calls.names == ['page_minus', 'page_plus']


def test_root_updates_in_build_expansion(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """After the frame is placed (empty), after the buttons and the module name (no captions yet)."""
    seen: list[tuple[str, int]] = []

    def update() -> None:
        frame = tk_root.winfo_children()[-1]
        seen.append((frame.winfo_manager(), len(frame.winfo_children())))

    monkeypatch.setattr(tk_root, 'update', update)
    build_expansion(tk_root, 1.0, THEME, _callbacks(Calls()))
    assert seen == [('place', 0), ('place', 3)]


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_join_puts_the_slots_in_slot_order_with_the_places(tk_root: tkinter.Tk, scale: float) -> None:
    grid = _grid(tk_root, scale)
    assert grid.slots == (*grid.onboard.slots, *grid.expansion.slots)
    assert len(grid.slots) == SLOT_ORDER.expansion.stop
    assert (grid.portrait, grid.landscape, grid.channels) == (
        portrait_placements(scale),
        landscape_placements(scale),
        expansion_placements(scale),
    )


def test_join_refuses_a_short_expansion(tk_root: tkinter.Tk) -> None:
    onboard = _onboard(tk_root)
    expansion = build_expansion(tk_root, 1.0, THEME, _callbacks(Calls()))
    short = replace(expansion, slots=expansion.slots[1:])
    with pytest.raises(SlotCountError):
        join_key_grid(onboard, build_key_hint(tk_root, 1.0), short)


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_show_and_hide_encoders(tk_root: tkinter.Tk, scale: float) -> None:
    onboard = _onboard(tk_root, scale)
    hide_encoders(onboard)
    assert (onboard.encoders.winfo_manager(), _spot(onboard.encoders_tease)[:2]) == ('', FRAMES[scale]['encoders'][0])
    show_encoders(onboard)
    assert (_spot(onboard.encoders)[:2], onboard.encoders_tease.winfo_manager()) == (FRAMES[scale]['encoders'][0], '')


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_expansion_tease_is_built_unplaced_like_the_encoder_one(tk_root: tkinter.Tk, scale: float) -> None:
    """B13 (step 7.11): the expansion frame's 2020 stand-in: its size, unplaced, the encoder stand-in's text."""
    grid = _grid(tk_root, scale)
    tease = grid.expansion.tease
    assert (str(tease.cget('text')), tease.winfo_manager()) == ('Expansion Modules', '')
    assert (str(tease.cget('width')), str(tease.cget('height'))) == EXPANSION[scale]['frame'][1]
    texts = [
        [str(label.cget('text')) for label in frame.winfo_children()] for frame in (tease, grid.onboard.encoders_tease)
    ]
    assert texts[0] == texts[1] == ['None on this duckyPad :(', 'Check out duckyPad Pro']
    spots = [[_spot(label)[:2] for label in frame.winfo_children()] for frame in (tease, grid.onboard.encoders_tease)]
    assert spots[0] == spots[1]
    assert str(tease.winfo_children()[1].cget('fg')) == THEME.link


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_show_and_hide_expansion(tk_root: tkinter.Tk, scale: float) -> None:
    """B13 (step 7.11): a 2020 shows the stand-in where the expansion frame was, and back."""
    expansion = _grid(tk_root, scale).expansion
    place = EXPANSION[scale]['frame'][0]
    hide_expansion(expansion)
    assert (expansion.frame.winfo_manager(), _frame_spot(expansion.tease)[0]) == ('', place)
    show_expansion(expansion)
    assert (_frame_spot(expansion.frame)[0], expansion.tease.winfo_manager()) == (place, '')


def test_view_press_and_reset_relief(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    view = TkKeyGridView(grid)
    view.press(3, 7)
    assert (int(grid.slots[3].cget('borderwidth')), str(grid.slots[3].cget('relief'))) == (7, 'sunken')
    view.reset_relief()
    assert {(int(slot.cget('borderwidth')), str(slot.cget('relief'))) for slot in grid.slots} == {(1, 'solid')}


def test_view_places_portrait_and_landscape(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    view = TkKeyGridView(grid)
    view.place_keys(landscape=False)
    assert (_spot(grid.slots[0]), _spot(grid.slots[19])) == (('12', '26', '60', '50'), ('228', '250', '60', '50'))
    assert all(slot.winfo_manager() == 'place' for slot in grid.slots[:20])
    assert grid.slots[20].winfo_manager() == 'place'
    assert grid.slots[26].winfo_manager() == ''


@pytest.mark.parametrize('landscape', [False, True])
def test_view_hides_keys_until_they_are_placed_again(tk_root: tkinter.Tk, landscape: bool) -> None:
    """B13 (step 7.11): ``hide_keys`` takes the slots out of the grid; ``place_keys`` puts every one back."""
    grid = _grid(tk_root)
    view = TkKeyGridView(grid)
    view.place_keys(landscape=landscape)
    view.hide_keys((3, 7, 11, 15, 19))
    managers = [slot.winfo_manager() for slot in grid.slots[:20]]
    assert [slot for slot, manager in enumerate(managers) if manager == ''] == [3, 7, 11, 15, 19]
    view.place_keys(landscape=landscape)
    assert all(slot.winfo_manager() == 'place' for slot in grid.slots[:20])


def test_view_places_landscape_with_scaled_keys(tk_root: tkinter.Tk) -> None:
    """B42 (fixed): at 1.5 the landscape key size stayed 53."""
    grid = _grid(tk_root, 1.5)
    TkKeyGridView(grid).place_keys(landscape=True)
    assert (_spot(grid.slots[0]), _spot(grid.slots[19])) == (('7', '328', '79', '79'), ('355', '67', '79', '79'))


def test_view_draws_and_marks(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    view = TkKeyGridView(grid)
    slot = grid.slots[2]
    slot.config(foreground='green')
    view.draw(2, text='', background='#010203')
    assert [str(slot.cget(name)) for name in ('text', 'bg', 'fg')] == ['', '#010203', 'green']
    view.draw(2, text='A\nB', background='#040506', foreground='white')
    assert [str(slot.cget(name)) for name in ('text', 'bg', 'fg')] == ['A\nB', '#040506', 'white']
    view.mark_target(2, 'move\nhere')
    marked = [str(slot.cget(name)) for name in ('text', 'bg', 'fg', 'borderwidth')]
    assert marked == ['move\nhere', 'white', 'black', '4']


def test_view_measures_slots_lazily(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    TkKeyGridView(grid).place_keys(landscape=False)
    tk_root.update()
    boxes = TkKeyGridView(grid).slot_boxes()
    first = next(boxes)
    slot = grid.slots[0]
    left, top = slot.winfo_rootx(), slot.winfo_rooty()
    assert first == SlotBox(left=left, right=left + slot.winfo_width(), top=top, bottom=top + slot.winfo_height())
    assert len(list(boxes)) == len(grid.slots) - 1


def test_view_rotate_and_module_name(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    view = TkKeyGridView(grid)
    assert view.landscape_checked() is False
    view.show_landscape(checked=True)
    assert (grid.onboard.rotate.var.get(), view.landscape_checked()) == (1, True)
    view.show_landscape(checked=False)
    assert view.landscape_checked() is False
    view.show_module('Module 3')
    assert str(grid.expansion.module_label.cget('text')) == 'Module 3'


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_view_hides_and_places_channels(tk_root: tkinter.Tk, scale: float) -> None:
    """B82 (fixed): the channels of the other modules are taken out of the frame."""
    grid = _grid(tk_root, scale)
    view = TkKeyGridView(grid)
    grid.slots[40].config(relief='sunken', borderwidth=5)
    view.place_channels(36)
    view.hide_channels()
    assert (str(grid.slots[40].cget('relief')), int(grid.slots[40].cget('borderwidth'))) == ('solid', 1)
    assert all(grid.slots[slot].winfo_manager() == '' for slot in SLOT_ORDER.expansion)
    view.place_channels(44)
    assert [slot for slot in SLOT_ORDER.expansion if grid.slots[slot].winfo_manager()] == list(range(44, 52))
    assert [_spot(grid.slots[44 + channel]) for channel in range(8)] == [
        (str(spot.x), str(spot.y), str(spot.width), str(spot.height)) for spot in expansion_placements(scale)
    ]


def test_view_places_channel_anchors_from_the_goldens(tk_root: tkinter.Tk) -> None:
    grid = _grid(tk_root)
    TkKeyGridView(grid).place_channels(36)
    assert (_spot(grid.slots[36]), _spot(grid.slots[43])) == (('45', '28', '85', '25'), ('45', '217', '85', '25'))


@dataclass(frozen=True)
class Frames:
    """The Dashboard, Profiles (with Import and Export), Key Config and Scripts frames, and the key grid."""

    dashboard: ui_dashboard.Dashboard
    profiles: ui_profiles.Profiles
    transfer: ui_profiles.TransferButtons
    key_config: ui_key_config.KeyConfig
    editor: ui_script_editor.ScriptEditor
    grid: KeyGrid


def _noop(*args: object) -> None:
    del args


def _record_of(record_type: type, **extra: object) -> Any:
    """A callbacks record whose every other field is a no-op."""
    names = [name for name in inspect.signature(record_type).parameters if name not in extra]
    return record_type(**dict.fromkeys(names, _noop), **extra)


def _frames(root: tkinter.Tk) -> Frames:
    dashboard = ui_dashboard.build_dashboard(root, 1.0, THEME, _record_of(ui_dashboard.DashboardCallbacks), '')
    profiles = ui_profiles.build_profiles(root, 1.0, _record_of(ui_profiles.ProfilesCallbacks))
    grid_callbacks = _callbacks(Calls())
    onboard = build_onboard(root, 1.0, THEME, profiles.frame, grid_callbacks)
    key_config = ui_key_config.build_key_config(root, 1.0, profiles.frame, _record_of(ui_key_config.KeyConfigCallbacks))
    editor = ui_script_editor.build_script_editor(root, 1.0, THEME, _record_of(ui_script_editor.ScriptEditorCallbacks))
    transfer = ui_profiles.build_transfer_buttons(profiles, _record_of(ui_profiles.TransferCallbacks))
    grid = join_key_grid(onboard, build_key_hint(root, 1.0), build_expansion(root, 1.0, THEME, grid_callbacks))
    return Frames(dashboard, profiles, transfer, key_config, editor, grid)


def _checked(box: tkinter.Checkbutton) -> int:
    return int(box.getvar(str(box.cget('variable'))))


def test_profile_panel(tk_root: tkinter.Tk) -> None:
    frames = _frames(tk_root)
    profiles = frames.profiles
    panel = TkProfilePanel(profiles)
    panel.show_names([' A', ' B c'])
    assert list(profiles.listbox.get(0, 'end')) == [' A', ' B c']
    assert panel.selection() == ()
    profiles.listbox.selection_set(1)
    assert panel.selection() == (1,)
    panel.hide_list()
    assert profiles.listbox.winfo_manager() == ''
    options = profiles.options
    panel.show_profile(ProfileLook(bg_color='#010203', kd_checked=True, kd_color='#040506', dim_unused=False))
    assert _spot(profiles.listbox) == ('32', '5', '182', '270')
    assert [str(options.bg_color_swatch.cget('bg')), str(options.kd_color_swatch.cget('bg'))] == ['#010203', '#040506']
    assert (_checked(options.keydown_color.box), _checked(options.dim_unused.box)) == (1, 0)
    panel.show_profile(ProfileLook(bg_color='#010203', kd_checked=False, kd_color='#070809', dim_unused=True))
    assert (_checked(options.keydown_color.box), _checked(options.dim_unused.box)) == (0, 1)
    panel.show_halfsteps(upper=True, lower=False)
    assert (_checked(options.upper_halfstep.box), _checked(options.lower_halfstep.box)) == (1, 0)
    panel.show_halfsteps(upper=False, lower=True)
    assert (_checked(options.upper_halfstep.box), _checked(options.lower_halfstep.box)) == (0, 1)
    panel.paint_swatches('#0a0b0c')
    assert {str(options.bg_color_swatch.cget('bg')), str(options.kd_color_swatch.cget('bg'))} == {'#0a0b0c'}


def test_key_panel(tk_root: tkinter.Tk) -> None:
    key_config = _frames(tk_root).key_config
    panel = TkKeyPanel(key_config)
    box = key_config.name_box
    panel.enable_name()
    panel.show_name('Ab')
    assert (str(box.cget('state')), box.get('1.0', 'end-1c')) == ('normal', 'Ab')
    panel.disable_name()
    panel.clear_name()
    assert (str(box.cget('state')), box.get('1.0', 'end-1c')) == ('disabled', 'Ab')
    panel.enable_name()
    panel.clear_name()
    assert box.get('1.0', 'end-1c') == ''
    texts = {
        limit: (panel.show_name_limit(limit), str(key_config.limit_label.cget('text')))[1] for limit in KeyNameLimit
    }
    assert texts == {
        KeyNameLimit.PORTRAIT: ui_key_config.KEY_NAME_LIMIT_PORTRAIT,
        KeyNameLimit.LANDSCAPE: ui_key_config.KEY_NAME_LIMIT_LANDSCAPE,
        KeyNameLimit.DP20: ui_key_config.KEY_NAME_LIMIT_DP20,
    }
    panel.show_key_color('#123456')
    assert str(key_config.color_swatch.cget('bg')) == '#123456'


def test_key_panel_options(tk_root: tkinter.Tk) -> None:
    key_config = _frames(tk_root).key_config
    panel = TkKeyPanel(key_config)
    boxes = [key_config.custom_color.box, key_config.allow_abort.box, key_config.dont_repeat.box]
    panel.enable_options()
    assert [str(box.cget('state')) for box in boxes] == ['normal'] * 3
    panel.show_options(custom_color=True, color='#0000ff', allow_abort=False, dont_repeat=True)
    assert ([_checked(box) for box in boxes], str(key_config.color_swatch.cget('bg'))) == ([1, 0, 1], '#0000ff')
    panel.show_options(custom_color=False, color='#00ff00', allow_abort=True, dont_repeat=False)
    assert ([_checked(box) for box in boxes], str(key_config.color_swatch.cget('bg'))) == ([0, 1, 0], '#00ff00')
    key_config.custom_color.box.select()
    panel.clear_options()
    assert [str(box.cget('state')) for box in boxes] == ['disabled'] * 3
    assert [_checked(box) for box in boxes] == [0, 1, 0]


def test_script_panel(tk_root: tkinter.Tk) -> None:
    frames = _frames(tk_root)
    editor = frames.editor
    hint = frames.grid.hint
    panel = TkScriptPanel(ui_script_editor.TkScriptEditorView(editor, THEME), hint, 1.0)
    editor.tab.set(1)
    assert panel.on_release() is True
    panel.choose_press_tab()
    assert (editor.tab.get(), panel.on_release()) == (0, False)
    panel.show_scripts()
    assert (_spot(editor.frame)[:2], hint.winfo_manager()) == (('750', '50'), '')
    panel.hide_scripts()
    assert (editor.frame.winfo_manager(), _spot(hint)[:2]) == ('', ('800', '200'))
    panel.show_text('STRING a')
    panel.show_text('STRING b')
    assert editor.textbox.get('1.0', 'end-1c') == 'STRING b'
    panel.clear_text()
    assert editor.textbox.get('1.0', 'end-1c') == ''
    panel.mark_release_tab(has_script=True)
    assert str(editor.release_tab.cget('fg')) == THEME.ok
    panel.mark_release_tab(has_script=False)
    assert str(editor.release_tab.cget('fg')) == THEME.text
    editor.status.config(text='error', fg='red')
    panel.clear_status()
    assert (str(editor.status.cget('text')), str(editor.status.cget('fg'))) == ('', THEME.ok)


def _states(widgets: Sequence[tkinter.Misc]) -> list[str]:
    return [str(widget.cget('state')) for widget in widgets]


def test_session_keeps_the_asymmetry(tk_root: tkinter.Tk) -> None:
    frames = _frames(tk_root)
    buttons = frames.profiles.buttons
    options = frames.profiles.options
    session = TkSession(
        frames.dashboard, frames.profiles, frames.transfer, frames.key_config, frames.grid.onboard.rotate
    )
    controls = [
        buttons.add,
        buttons.remove,
        buttons.rename,
        buttons.up,
        buttons.down,
        buttons.duplicate,
        frames.dashboard.save_button,
        options.keydown_color.box,
        options.dim_unused.box,
        options.upper_halfstep.box,
        options.lower_halfstep.box,
        frames.grid.onboard.rotate.box,
        frames.key_config.remove_button,
    ]
    transfer = [frames.transfer.import_button, frames.transfer.export_button]
    name_box = frames.key_config.name_box
    backup, header = frames.dashboard.backup_button, frames.dashboard.edit_header_button
    session.enable_controls()
    assert _states([*controls, *transfer, backup, header]) == ['normal'] * 17
    assert str(name_box.cget('state')) == 'disabled'
    name_box.config(state='normal')
    session.disable_controls()
    assert _states([*controls, name_box]) == ['disabled'] * 14
    assert _states([*transfer, backup, header]) == ['normal'] * 4
    session.disable_transfer()
    assert _states(transfer) == ['disabled'] * 2


def test_grid_view_delegates(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    listbox = tkinter.Listbox(tk_root)
    listbox.insert('end', 'a', 'b')
    view = TkGridView(
        reset=calls.recorder('reset'),
        refresh=calls.recorder('refresh'),
        enable=calls.recorder('enable'),
        show_encoders=calls.recorder('show'),
        hide_encoders=calls.recorder('hide'),
        listbox=listbox,
    )
    view.ui_reset()
    view.update_profile_display()
    view.enable_buttons()
    view.show_relf()
    view.hide_relf()
    view.select_first_profile()
    assert calls.names == ['reset', 'refresh', 'enable', 'show', 'hide']
    assert listbox.curselection() == (0,)
