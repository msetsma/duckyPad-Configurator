"""The key grid's logic and the refreshes that span the frames, Tk-free (step 7.9e).

Moved from ``duckypad_config.py`` with its behaviour unchanged: drawing the key
slots, a key click, Rotate, dragging a key, the expansion pages, the profile
refresh, a profile pick and the reset after Connect. Each function takes the
session state (``app_state.AppState``) and one ``ui_ports.KeyGridPorts``
record; the GUI builds that record on every call
(``duckypad_config.key_grid_ports``) and tests pass fakes.

Slots are numbered in ``ui_layout.SLOT_ORDER`` (0-19 onboard, 20-25 rotary
encoder, 26-35 spare, 36-67 expansion), the order of the GUI's
``key_button_list``. The flow changes the selected profile's ``keylist`` and its
``dp_key`` objects in place (``AppState`` is the mutable session model, as in
``profile_list_flow``). B13 is fixed (step 7.11): on a duckyPad 2020 the
onboard slots it does not have (Pro column 4) are taken out of the grid and a
drag cannot drop on them; which slots show is ``ui_layout.visible_slots``. The
tagged bugs stay: B37 (in ``dp_constants.is_expansion_button``), B42 (in
``ui_layout``) and B67 (a refresh leaves the Scripts frame shown).
"""

from collections.abc import Container, Iterable
from typing import cast

from app_config import scale_px
from app_state import AppState, DragState, has_selected_key
from dp_constants import (
    CHANNELS_PER_EXPANSION_MODULE,
    EXP_BUTTON_START,
    MAX_EXPANSION_MODULE_COUNT,
    MECH_OBSW_COUNT,
    is_expansion_button,
    is_rotary_encoder_button,
)
from duck_objs import dp_key, dp_profile
from ui_layout import SLOT_ORDER, visible_slots
from ui_ports import KeyGridPorts, KeyNameLimit, ProfileLook, SlotBox
from ui_text import adapt_color, key_button_text, key_name_text, rgb_to_hex, script_text_for


__all__ = [
    'clear_keys',
    'click_key',
    'find_slot',
    'next_page',
    'previous_page',
    'redraw_keys',
    'refresh_profile',
    'release_drag',
    'renumber_keys',
    'reset_ui',
    'rotate',
    'select_profile',
    'show_model',
    'show_page',
    'start_drag',
]

# A clicked key's border: onboard keys get the wide one, encoder and expansion slots the narrow one (scaled).
PRESSED_BORDER = 7
PRESSED_BORDER_NARROW = 5
# A dragged key's border: not scaled, as before.
DRAGGED_BORDER = 7


def _profile(state: AppState, profile_index: int) -> dp_profile:
    return state.profiles[profile_index]


def _key_at(state: AppState, profile_index: int, slot: int) -> dp_key | None:
    """The key in ``slot`` of profile ``profile_index``; None for an empty slot."""
    return cast('dp_key | None', _profile(state, profile_index).keylist[slot])


def _is_narrow_slot(slot: int) -> bool:
    """A rotary encoder or expansion slot (the narrow border, the short drop text)."""
    return bool(is_rotary_encoder_button(slot) or is_expansion_button(slot))


# ---------------------------------------------------------------- drawing


def _visible(state: AppState) -> frozenset[int]:
    """The slots the grid shows for the target model (B13)."""
    return visible_slots(state.device.device_type)


def _place_keys(state: AppState, ports: KeyGridPorts, *, landscape: bool) -> None:
    """The key-name limit for the layout (always the 2020 one on a 2020), then the onboard slots.

    B13 (fixed in step 7.11): the onboard slots the model does not have are
    taken out again (only a 2020 has any). The layout is remembered, so
    ``show_model`` can place the slots again when the model changes.
    """
    if state.device.device_type == state.device.dp20:
        limit = KeyNameLimit.DP20
    else:
        limit = KeyNameLimit.LANDSCAPE if landscape else KeyNameLimit.PORTRAIT
    ports.keys.show_name_limit(limit)
    ports.grid.place_keys(landscape=landscape)
    state.keys_landscape = landscape
    visible = _visible(state)
    hidden = tuple(slot for slot in SLOT_ORDER.grid if slot not in visible)
    if hidden:
        ports.grid.hide_keys(hidden)


def show_model(state: AppState, ports: KeyGridPorts) -> None:
    """The target model changed: place the onboard slots again for it, in the layout they had (B13).

    Nothing happens before the slots were first placed (at startup no profile
    is shown). Connect's B6 path relies on this: a failed Connect puts the old
    model back and shows or hides the panels, which calls this.
    """
    if state.keys_landscape is None:
        return
    _place_keys(state, ports, landscape=state.keys_landscape)


def redraw_keys(state: AppState, ports: KeyGridPorts, profile_index: int | None) -> None:
    """Draw every slot of profile ``profile_index``; None blanks the 20 onboard slots in portrait."""
    if profile_index is None:
        _place_keys(state, ports, landscape=False)
        for slot in range(MECH_OBSW_COUNT):
            ports.grid.draw(slot, text='', background=ports.default_color)
        return
    profile = _profile(state, profile_index)
    _place_keys(state, ports, landscape=bool(profile.is_landscape))
    # Every slot is drawn, also one a 2020 does not show (B13: _place_keys takes those out of the grid).
    for slot, item in enumerate(profile.keylist):
        key = cast('dp_key | None', item)
        if key is not None:
            color = key.color if key.color is not None else profile.bg_color
            background = rgb_to_hex(color)
            text = key_button_text(key.name, key.name_line2)
            if is_rotary_encoder_button(slot):
                text = key_name_text(key.name)  # B68: '' for no name, not a kept old label
            ports.grid.draw(slot, text=text, background=background, foreground=adapt_color(color))
        elif profile.dim_unused is False:
            ports.grid.draw(slot, text='', background=rgb_to_hex(profile.bg_color))
        elif profile.dim_unused:
            ports.grid.draw(slot, text='', background=ports.default_color)


def clear_keys(state: AppState, ports: KeyGridPorts) -> None:
    """Blank the key grid and give it the plain look (``profile_list_flow``'s ``clear_keys``)."""
    redraw_keys(state, ports, None)
    ports.grid.reset_relief()


def renumber_keys(state: AppState, ports: KeyGridPorts) -> None:
    """Number the selected profile's keys by slot (``index`` = slot + 1)."""
    if len(ports.profiles.selection()) <= 0:
        return
    profile_index = ports.profiles.selection()[0]
    for slot, item in enumerate(_profile(state, profile_index).keylist):
        if item is not None:
            cast('dp_key', item).index = slot + 1


# ---------------------------------------------------------------- a key click


def click_key(state: AppState, ports: KeyGridPorts, slot: int) -> None:
    """A click on key slot ``slot``: select it, then show its name, script and options (or the empty slot)."""
    if len(ports.profiles.selection()) <= 0:
        return
    ports.keys.enable_name()
    profile_index = ports.profiles.selection()[0]
    state.selected_key = slot
    ports.grid.reset_relief()
    border = scale_px(PRESSED_BORDER_NARROW if _is_narrow_slot(slot) else PRESSED_BORDER, ports.scale)
    ports.grid.press(slot, border)
    ports.keys.clear_name()
    ports.scripts.choose_press_tab()
    key = _key_at(state, profile_index, slot)
    if key is None:
        _show_empty_slot(ports)
        return
    _show_key(state, ports, key)
    ports.check_syntax()


def _show_empty_slot(ports: KeyGridPorts) -> None:
    """An empty slot: the hint instead of the Scripts frame, no colour, the key options off, an empty box."""
    ports.scripts.hide_scripts()
    ports.keys.show_key_color(ports.default_color)
    ports.keys.clear_options()
    ports.scripts.clear_text()


def _show_key(state: AppState, ports: KeyGridPorts, key: dp_key) -> None:
    """A key: its name, its script (the On Press one), the On Release colour and its options.

    A key with its own colour makes that colour the last colour (``state.last_rgb``).
    """
    ports.scripts.show_scripts()
    ports.keys.show_name(key_button_text(key.name, key.name_line2))
    ports.scripts.show_text(script_text_for(key, on_release=ports.scripts.on_release()))
    ports.scripts.mark_release_tab(has_script=len(key.script_on_release) > 1)
    ports.keys.enable_options()
    if key.color is None:
        color = ports.default_color
    else:
        state.last_rgb = key.color
        color = rgb_to_hex(key.color)
    ports.keys.show_options(
        custom_color=key.color is not None,
        color=color,
        allow_abort=bool(key.allow_abort),
        dont_repeat=bool(key.dont_repeat),
    )


def rotate(state: AppState, ports: KeyGridPorts) -> None:
    """The Rotate box: store the layout on the selected profile, redraw, then click the selected key again."""
    selection = ports.profiles.selection()
    if len(selection) <= 0:
        return
    _profile(state, selection[0]).is_landscape = ports.grid.landscape_checked()
    redraw_keys(state, ports, selection[0])
    slot = state.selected_key
    if has_selected_key(state, ports.profiles.selection()) and slot is not None:
        click_key(state, ports, slot)


# ---------------------------------------------------------------- drag and drop


def find_slot(boxes: Iterable[SlotBox], x_root: int, y_root: int, visible: Container[int]) -> int | None:
    """The first ``visible`` slot whose area holds the point strictly inside it; None when no slot does.

    B13 (fixed in step 7.11): a slot the grid does not show keeps its last area
    in Tk, so only the ``visible`` slots count.
    """
    for slot, box in enumerate(boxes):
        if slot in visible and box.left < x_root < box.right and box.top < y_root < box.bottom:
            return slot
    return None


def start_drag(state: AppState, ports: KeyGridPorts, slot: int, x_root: int, y_root: int) -> None:
    """The pointer moved with the button down on ``slot``: remember the drag and mark the slot under the pointer.

    An empty slot, or the pointer still over its own slot, forgets the drag.
    """
    if len(ports.profiles.selection()) <= 0:
        return
    profile_index = ports.profiles.selection()[0]
    if _key_at(state, profile_index, slot) is None:
        state.drag = DragState()
        return
    # B13 (fixed in step 7.11): a slot the model does not show is no drop target.
    destination = find_slot(ports.grid.slot_boxes(), x_root, y_root, _visible(state))
    if slot == destination:
        state.drag = DragState()
        return
    state.drag = DragState(source=slot, destination=destination)
    ports.grid.reset_relief()
    ports.grid.press(slot, DRAGGED_BORDER)
    if destination is not None:
        ports.grid.mark_target(destination, 'move' if _is_narrow_slot(destination) else 'move\nhere')
    else:
        redraw_keys(state, ports, profile_index)


def release_drag(state: AppState, ports: KeyGridPorts) -> None:
    """The button came up: swap the two slots of a drag onto a slot, then click the slot the key is now in."""
    if len(ports.profiles.selection()) <= 0:
        return
    # The functions called below never change state.drag, so one read is enough.
    drag = state.drag
    if drag.source == drag.destination:
        return
    profile_index = ports.profiles.selection()[0]
    redraw_keys(state, ports, profile_index)
    ports.grid.reset_relief()
    if drag.source is not None and drag.destination is not None:
        keylist = _profile(state, profile_index).keylist
        keylist[drag.destination], keylist[drag.source] = keylist[drag.source], keylist[drag.destination]
        refresh_profile(state, ports)
        renumber_keys(state, ports)
    if drag.source is not None and drag.destination is None:
        click_key(state, ports, drag.source)
    if drag.destination is not None:
        click_key(state, ports, drag.destination)
    state.drag = DragState()


# ---------------------------------------------------------------- expansion pages


def show_page(state: AppState, ports: KeyGridPorts) -> None:
    """Show expansion module ``state.expansion_page``: park every expansion slot, place this page's 8, then refresh.

    The UI is pumped after each parked slot and at the end, as before.
    """
    ports.grid.show_module(f'Module {state.expansion_page + 1}')
    for slot in range(SLOT_ORDER.expansion.stop):
        if is_expansion_button(slot):
            ports.grid.park(slot)
            ports.pump()
    # On a 2020 the channels are placed in the hidden expansion frame (B13: hide_relf shows the stand-in).
    ports.grid.place_channels(EXP_BUTTON_START + state.expansion_page * CHANNELS_PER_EXPANSION_MODULE)
    ports.scripts.hide_scripts()
    ports.keys.clear_name()
    ports.keys.disable_name()
    ports.keys.clear_options()
    refresh_profile(state, ports)
    ports.pump()


def next_page(state: AppState, ports: KeyGridPorts) -> None:
    """The + button: the next expansion module (after the last comes the first)."""
    state.expansion_page = (state.expansion_page + 1) % MAX_EXPANSION_MODULE_COUNT
    show_page(state, ports)


def previous_page(state: AppState, ports: KeyGridPorts) -> None:
    """The - button: the previous expansion module (before the first comes the last)."""
    state.expansion_page = (state.expansion_page - 1) % MAX_EXPANSION_MODULE_COUNT
    show_page(state, ports)


# ---------------------------------------------------------------- refreshes that span the frames


def refresh_profile(state: AppState, ports: KeyGridPorts) -> None:
    """Show the profile names, then the selected profile's settings and keys; clear the key selection.

    B67 kept: the Scripts frame stays as it was.
    """
    ports.profiles.show_names([' ' + cast('str', profile.name) for profile in state.profiles])
    if len(ports.profiles.selection()) <= 0:
        return
    index = ports.profiles.selection()[0]
    profile = _profile(state, index)
    kd_color = ports.default_color if profile.kd_color is None else rgb_to_hex(profile.kd_color)
    look = ProfileLook(
        bg_color=rgb_to_hex(profile.bg_color),
        kd_checked=profile.kd_color is not None,
        kd_color=kd_color,
        dim_unused=bool(profile.dim_unused),
    )
    ports.profiles.show_profile(look)
    ports.grid.show_landscape(checked=bool(profile.is_landscape))
    ports.profiles.show_halfsteps(upper=bool(profile.is_upper_re_halfstep), lower=bool(profile.is_lower_re_halfstep))
    redraw_keys(state, ports, index)
    ports.grid.reset_relief()
    ports.keys.clear_name()
    state.selected_key = None  # B67: the Scripts frame is not hidden here
    ports.keys.show_key_color(ports.default_color)
    ports.keys.clear_options()
    ports.scripts.clear_text()
    ports.scripts.clear_status()


def select_profile(state: AppState, ports: KeyGridPorts) -> None:
    """A pick in the profile list: back to expansion module 1, hide the Scripts frame, refresh."""
    state.expansion_page = 0
    show_page(state, ports)
    ports.scripts.hide_scripts()
    ports.keys.clear_name()
    ports.keys.disable_name()
    refresh_profile(state, ports)


def reset_ui(state: AppState, ports: KeyGridPorts) -> None:
    """Before a load: disable the edit controls, blank the keys and the key panels, hide the profile list.

    The key name box is disabled before it is cleared, so it keeps its text, as before.
    """
    ports.session.disable_controls()
    ports.grid.reset_relief()
    redraw_keys(state, ports, None)
    ports.keys.clear_name()
    state.selected_key = None
    ports.keys.show_key_color(ports.default_color)
    ports.profiles.paint_swatches(ports.default_color)
    ports.keys.clear_options()
    ports.scripts.clear_text()
    ports.profiles.hide_list()
    ports.scripts.clear_status()
    ports.session.disable_transfer()
    ports.pump()
