"""The Key Config frame's logic, Tk-free (step 7.9d): rename, remove, the key colour and the two key options.

Moved from the Key Config handlers in ``duckypad_config.py`` with their
behaviour unchanged. Each function takes the GUI state
(``app_state.AppState``) and one ``ui_ports.KeyConfigPorts`` record; the GUI
builds that record on every call (``tk_gui.key_config_ports``) and
tests pass fakes.

Every handler starts with the GUI's "is a key selected" guard
(``app_state.has_selected_key``), then reads the profile selection again for
the profile index, as before. The flow changes the selected profile's
``keylist`` and its ``dp_key`` objects in place (``Session`` is the mutable
session model, as in ``profile_list_flow``); a picked key colour also becomes
``state.last_rgb``, which "Custom Key Color" applies later.

B50 (fixed): on a duckyPad 2020 the name box holds only label line 1. A second
line typed there is ignored, and a key keeps the line 2 it has.
"""

from typing import cast

from dpconfig.adapters.console_log import console
from dpconfig.domain.duck_objs import dp_key
from dpconfig.entrypoints.tk.app_state import AppState, has_one_line_labels, has_selected_key
from dpconfig.entrypoints.tk.ui_text import clean_key_name_2lines, key_name_text
from dpconfig.service_layer.ui_ports import KeyConfigPorts


__all__ = ['pick_key_color', 'remove_key', 'rename_key', 'set_allow_abort', 'set_custom_color', 'set_dont_repeat']


def _selected_slot(state: AppState, ports: KeyConfigPorts) -> tuple[int, int] | None:
    """The guard, then the selected profile index and key slot; None when no key is selected."""
    if not has_selected_key(state, ports.profiles.selection()):
        return None
    profile_index = ports.profiles.selection()[0]
    slot = state.selected_key
    if slot is None:
        return None
    return profile_index, slot


def _key_at(state: AppState, profile_index: int, slot: int) -> dp_key | None:
    """The key in ``slot`` of profile ``profile_index``; None for an empty slot."""
    return cast('dp_key | None', state.session.profiles[profile_index].keylist[slot])


def rename_key(state: AppState, ports: KeyConfigPorts) -> None:
    """The key name box changed: name the selected key, or create a key in an empty slot; then redraw."""
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    profile_index, slot = selected
    line1, line2 = clean_key_name_2lines(ports.view.name_text())
    if len(line1) == 0:
        return
    key = _key_at(state, profile_index, slot)
    if has_one_line_labels(state):
        line2 = '' if key is None else key.name_line2
    if key is not None:
        key.name = line1
        key.name_line2 = line2
    else:
        new_key = dp_key()
        new_key.name = line1
        new_key.name_line2 = line2
        state.session.profiles[profile_index].keylist[slot] = new_key
        ports.renumber_keys()
        ports.reselect_key()
    ports.redraw_keys(profile_index)


def remove_key(state: AppState, ports: KeyConfigPorts) -> None:
    """The "Remove Key" button: empty the selected slot, redraw, then click the slot again."""
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    profile_index, slot = selected
    state.session.profiles[profile_index].keylist[slot] = None
    ports.redraw_keys(profile_index)
    ports.reselect_key()


def pick_key_color(state: AppState, ports: KeyConfigPorts) -> None:
    """A click on the key colour swatch: pick the selected key's colour; it becomes the last colour.

    The picker opens on the key's colour, or on the profile's background colour
    when the key has none. An empty slot opens no picker but is still redrawn
    and clicked again; a cancelled pick changes and redraws nothing.
    """
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    profile_index, slot = selected
    key = _key_at(state, profile_index, slot)
    if key is not None:
        profile = state.session.profiles[profile_index]
        initial = key.color if key.color is not None else profile.bg_color
        result = ports.dialogs.pick_color(initial, 'Key color for ' + key_name_text(key.name))
        if result is None:
            return
        state.last_rgb = result
        key.color = result
    ports.redraw_keys(profile_index)
    ports.reselect_key()


def set_custom_color(state: AppState, ports: KeyConfigPorts) -> None:
    """The "Custom Key Color" box: the last colour when checked, no colour (the background) if not."""
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    profile_index, slot = selected
    key = _key_at(state, profile_index, slot)
    if key is None:
        return
    if ports.view.custom_color_checked():
        key.color = state.last_rgb
    else:
        key.color = None
    ports.redraw_keys(profile_index)
    ports.reselect_key()


def set_allow_abort(state: AppState, ports: KeyConfigPorts) -> None:
    """The "Press Any Key to Abort" box: store its value on the selected key and print it."""
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    key = _key_at(state, *selected)
    if key is None:
        return
    key.allow_abort = bool(ports.view.allow_abort_value())
    console.info('%s', key.allow_abort)


def set_dont_repeat(state: AppState, ports: KeyConfigPorts) -> None:
    """The "Disable Auto-Repeat" box: store its value on the selected key and print it."""
    selected = _selected_slot(state, ports)
    if selected is None:
        return
    key = _key_at(state, *selected)
    if key is None:
        return
    key.dont_repeat = bool(ports.view.dont_repeat_value())
    console.info('%s', key.dont_repeat)
