"""The key grid's logic and the refreshes that span the frames (step 7.9e).

A key click, Rotate, dragging a key, the expansion pages, the profile refresh,
a profile pick and the reset after Connect, and what the state shows of the grid
(``key_face``, ``shown_slots``, ``key_name_limit``). Each function takes the GUI
state (``app_state.AppState``) and one ``ui_ports.KeyGridPorts`` record; the core
process builds that record on every call (``editor.Editor.grid_ports``) and tests
pass fakes.

Slots are numbered in ``key_slots.SLOT_ORDER`` (0-19 onboard, 20-25 rotary
encoder, 26-35 spare, 36-67 expansion). The flow changes the selected profile's
``keylist`` and its ``dp_key`` objects in place (``Session`` is the mutable session
model, as in ``profile_list_flow``). B13 is fixed (step 7.11): a duckyPad 2020 does
not show the onboard slots it lacks (Pro column 4); see ``key_slots.visible_slots``.
"""

from dataclasses import dataclass
from typing import cast

from dpconfig.domain.dp_constants import MAX_EXPANSION_MODULE_COUNT, is_rotary_encoder_button
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_slots import SLOT_ORDER, page_slots, visible_slots
from dpconfig.service_layer.app_state import AppState, has_one_line_labels
from dpconfig.service_layer.ui_ports import KeyGridPorts, KeyNameLimit
from dpconfig.service_layer.ui_text import adapt_color, key_button_text, key_name_text, rgb_to_hex


__all__ = [
    'KeyFace',
    'click_key',
    'key_face',
    'key_name_limit',
    'move_key',
    'next_page',
    'previous_page',
    'refresh_profile',
    'renumber_keys',
    'reset_ui',
    'rotate',
    'select_profile',
    'shown_slots',
]


def _profile(state: AppState, profile_index: int) -> dp_profile:
    return state.session.profiles[profile_index]


@dataclass(frozen=True)
class KeyFace:
    """How the grid draws a slot that holds a key: its text, background and text colour (``#rrggbb``, a colour name)."""

    text: str
    background: str
    foreground: str


def shown_slots(state: AppState) -> frozenset[int]:
    """The slots the grid shows for the target model (B13), with the shown expansion module's only (B82)."""
    other_pages = frozenset(SLOT_ORDER.expansion) - frozenset(page_slots(state.expansion_page))
    return visible_slots(state.session.device.device_type) - other_pages


def key_name_limit(state: AppState, *, landscape: bool) -> KeyNameLimit:
    """The key-name limit the Key Config label shows for the layout; always the 2020 one on a 2020."""
    if has_one_line_labels(state):
        return KeyNameLimit.DP20
    return KeyNameLimit.LANDSCAPE if landscape else KeyNameLimit.PORTRAIT


def key_face(profile: dp_profile, slot: int) -> KeyFace | None:
    """The face of ``slot`` of ``profile``; None for an empty slot.

    The key's colour, else the profile's background; the label colour follows it
    (``ui_text.adapt_color``). An encoder slot shows label line 1 only, raw.
    """
    key = cast('dp_key | None', profile.keylist[slot])
    if key is None:
        return None
    color = key.color if key.color is not None else profile.bg_color
    text = key_name_text(key.name) if is_rotary_encoder_button(slot) else key_button_text(key.name, key.name_line2)
    return KeyFace(text=text, background=rgb_to_hex(color), foreground=adapt_color(color))


def renumber_keys(state: AppState, ports: KeyGridPorts) -> None:
    """Number the selected profile's keys by slot (``index`` = slot + 1)."""
    selection = ports.view.selection()
    if len(selection) <= 0:
        return
    for slot, item in enumerate(_profile(state, selection[0]).keylist):
        if item is not None:
            cast('dp_key', item).index = slot + 1


def click_key(state: AppState, ports: KeyGridPorts, slot: int) -> None:
    """A click on key slot ``slot``: select it with its On Press script; a key's script is checked.

    A key with its own colour makes that colour the last colour (``state.last_rgb``).
    """
    selection = ports.view.selection()
    if len(selection) <= 0:
        return
    state.selected_key = slot
    ports.view.choose_press_tab()
    key = cast('dp_key | None', _profile(state, selection[0]).keylist[slot])
    if key is None:
        return
    if key.color is not None:
        state.last_rgb = key.color
    ports.check_syntax()


def rotate(state: AppState, ports: KeyGridPorts, *, landscape: bool) -> None:
    """The Rotate box: store the layout on the selected profile, then click the selected key again."""
    selection = ports.view.selection()
    if len(selection) <= 0:
        return
    _profile(state, selection[0]).is_landscape = landscape
    if state.selected_key is not None:
        click_key(state, ports, state.selected_key)


def move_key(state: AppState, ports: KeyGridPorts, source: int, destination: int) -> None:
    """A drag: swap two slots, then click the slot the key is now in; nothing for an empty ``source`` or its own slot."""
    selection = ports.view.selection()
    if len(selection) <= 0 or source == destination:
        return
    keylist = _profile(state, selection[0]).keylist
    if keylist[source] is None:
        return
    keylist[destination], keylist[source] = keylist[source], keylist[destination]
    refresh_profile(state, ports)
    renumber_keys(state, ports)
    click_key(state, ports, destination)


def next_page(state: AppState, ports: KeyGridPorts) -> None:
    """The + button: the next expansion module (after the last comes the first)."""
    state.expansion_page = (state.expansion_page + 1) % MAX_EXPANSION_MODULE_COUNT
    refresh_profile(state, ports)


def previous_page(state: AppState, ports: KeyGridPorts) -> None:
    """The - button: the previous expansion module (before the first comes the last)."""
    state.expansion_page = (state.expansion_page - 1) % MAX_EXPANSION_MODULE_COUNT
    refresh_profile(state, ports)


def refresh_profile(state: AppState, ports: KeyGridPorts) -> None:
    """The selected profile is shown anew: no key is selected and no check is shown."""
    if len(ports.view.selection()) <= 0:
        return
    state.selected_key = None
    ports.view.clear_status()


def select_profile(state: AppState, ports: KeyGridPorts) -> None:
    """A pick in the profile list: back to expansion module 1, then refresh."""
    state.expansion_page = 0
    refresh_profile(state, ports)


def reset_ui(state: AppState, ports: KeyGridPorts) -> None:
    """Before a load: disable the edit controls, clear the key selection and the shown check."""
    ports.view.disable_controls()
    state.selected_key = None
    ports.view.clear_status()
