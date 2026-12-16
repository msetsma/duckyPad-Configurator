"""The Profiles frame's edits (step 7.9b): New, Duplicate, Rename, Remove, Up, Down, colours, options.

Each function takes the GUI state (``app_state.AppState``) and one
``ui_ports.ProfileListPorts`` record; the core process builds that record on
every call (``editor.Editor.profile_ports``) and tests pass fakes.

The flow changes ``state.session.profiles`` and its ``dp_profile`` objects in place:
``Session`` is the mutable session model, as in ``connect_flow`` and
``save_flow``. The ``Notices`` record is replaced, not changed.

B12 (fixed in step 7.12): New, Duplicate and Rename refuse a name that clashes
with another profile ignoring case and trailing dots or spaces
(``profile_names.is_name_taken``), without a dialog, as Rename did; New and
Duplicate do nothing when the target model's profile limit is reached
(``max_profile_count``: 31 on a 2020, B103, else 63, B106).

B40 (fixed): Remove asks first; there is no undo.
"""

import copy
from dataclasses import replace
from typing import cast

from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.profile_names import is_name_taken
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import Buttons, ProfileListPorts


__all__ = [
    'add_profile',
    'duplicate_selected',
    'pick_bg_color',
    'pick_kd_color',
    'remove_selected',
    'rename_selected',
    'set_dim_unused',
    'set_halfstep',
    'set_kd_color_enabled',
    'shift_down',
    'shift_up',
]

_REMOVE_TITLE = 'Remove profile'
_REMOVE_TEXT = 'Remove profile "{name}" and all its keys?\n\nUndo (Ctrl+Z) brings it back.'
_REMOVE_BUTTONS = Buttons(yes='Remove profile', no='Cancel', danger=True)
_HALFSTEP_NOTICE = (
    'howdy!',
    "This doubles the rotary encoder's sensitivity.\n\nOnly for SMOOTH encoders!\n\nLeave unchecked if unsure.",
)


def _names(state: AppState) -> list[str]:
    """Every profile's name, as the clash checks read them."""
    return [str(profile.name) for profile in state.session.profiles]


def _is_full(state: AppState) -> bool:
    """True when the target model holds no more profiles."""
    return len(state.session.profiles) >= max_profile_count(state.session.device.device_type)


def _reselect(state: AppState, ports: ProfileListPorts, index: int) -> None:
    """Redraw, select row ``index`` only, redraw again (the old order after every move or insert)."""
    ports.refresh()
    ports.view.reselect(index, len(state.session.profiles))
    ports.refresh()


def _move(state: AppState, ports: ProfileListPorts, source: int, destination: int) -> None:
    """Swap two profiles and select the moved one at ``destination``."""
    profiles = state.session.profiles
    profiles[destination], profiles[source] = profiles[source], profiles[destination]
    _reselect(state, ports, destination)


def shift_up(state: AppState, ports: ProfileListPorts) -> None:
    """The ↑ button: move the selected profile up one row."""
    selection = ports.view.selection()
    if not selection or selection[0] == 0:
        return
    _move(state, ports, selection[0], selection[0] - 1)


def shift_down(state: AppState, ports: ProfileListPorts) -> None:
    """The ↓ button: move the selected profile down one row."""
    selection = ports.view.selection()
    if not selection or selection[0] == len(state.session.profiles) - 1:
        return
    _move(state, ports, selection[0], selection[0] + 1)


def add_profile(state: AppState, ports: ProfileListPorts) -> None:
    """The New button: ask a name, insert an empty profile after the selection (or at the end)."""
    if _is_full(state):
        return
    answer = ports.dialogs.askstring('Input', 'New profile name?')
    if answer is None:
        return
    selection = ports.view.selection()
    insert_point = selection[0] + 1 if selection else len(state.session.profiles)
    name = clean_input(answer, MAX_PROFILE_NAME_LEN)
    if not name or is_name_taken(name, _names(state)):
        return
    new_profile = dp_profile()
    new_profile.name = name
    state.session.profiles.insert(insert_point, new_profile)
    _reselect(state, ports, insert_point)


def remove_selected(state: AppState, ports: ProfileListPorts) -> None:
    """The X button: ask, remove the selected profile, select the row that took its place; No changes nothing."""
    selection = ports.view.selection()
    if not selection:
        return
    name = state.session.profiles[selection[0]].name
    if not ports.dialogs.askyesno_warning(_REMOVE_TITLE, _REMOVE_TEXT.format(name=name), buttons=_REMOVE_BUTTONS):
        return
    state.session.profiles.pop(selection[0])
    _reselect(state, ports, selection[0])
    # Selecting past the end (last row removed) leaves nothing selected.
    if not state.session.profiles or not ports.view.selection():
        ports.clear_keys()


def duplicate_selected(state: AppState, ports: ProfileListPorts) -> None:
    """The Duplicate button: copy the selected profile under a new name, right after it."""
    selection = ports.view.selection()
    if not selection or _is_full(state):
        return
    source = state.session.profiles[selection[0]]
    answer = ports.dialogs.askstring('Input', 'New name?', initial=cast('str', source.name))
    if answer is None:
        return
    name = clean_input(answer, MAX_PROFILE_NAME_LEN)
    if not name or is_name_taken(name, _names(state)):
        return
    new_profile = copy.deepcopy(source)
    new_profile.name = name
    state.session.profiles.insert(selection[0] + 1, new_profile)
    _reselect(state, ports, selection[0] + 1)


def rename_selected(state: AppState, ports: ProfileListPorts) -> None:
    """The Rename button: rename the selected profile unless the new name clashes with another one."""
    selection = ports.view.selection()
    if not selection:
        return
    profile = state.session.profiles[selection[0]]
    answer = ports.dialogs.askstring('Input', 'New name?', initial=cast('str', profile.name))
    if answer is None:
        return
    name = clean_input(answer, MAX_PROFILE_NAME_LEN)
    if not name or is_name_taken(name, _names(state), skip_index=selection[0]):
        return
    profile.name = name
    ports.refresh()


def pick_bg_color(state: AppState, ports: ProfileListPorts) -> None:
    """A click on the background swatch: pick the selected profile's colour; it becomes the last colour."""
    selection = ports.view.selection()
    if not selection:
        return
    profile = state.session.profiles[selection[0]]
    title = 'Background color for ' + cast('str', profile.name) + ' profile'
    result = ports.dialogs.pick_color(profile.bg_color, title)
    if result is None:
        return
    state.last_rgb = result
    profile.bg_color = result
    ports.refresh()


def pick_kd_color(state: AppState, ports: ProfileListPorts) -> None:
    """A click on the key-down swatch (when its box is checked): pick the colour; the last colour stays."""
    selection = ports.view.selection()
    if not selection or not ports.view.kd_checked():
        return
    profile = state.session.profiles[selection[0]]
    title = 'Activation color for ' + cast('str', profile.name) + ' profile'
    result = ports.dialogs.pick_color(profile.kd_color, title)
    if result is None:
        return
    profile.kd_color = result
    ports.refresh()


def set_dim_unused(state: AppState, ports: ProfileListPorts) -> None:
    """The "Dim Unused Keys" box: store it on the selected profile."""
    selection = ports.view.selection()
    if not selection:
        return
    state.session.profiles[selection[0]].dim_unused = ports.view.dim_unused()
    ports.refresh()


def set_halfstep(state: AppState, ports: ProfileListPorts) -> None:
    """Either half-step box: the one-time notice, then both boxes onto the selected profile (no redraw)."""
    if state.notices.halfstep_shown is False:
        ports.dialogs.showinfo(*_HALFSTEP_NOTICE)
        state.notices = replace(state.notices, halfstep_shown=True)
    selection = ports.view.selection()
    if not selection:
        return
    profile = state.session.profiles[selection[0]]
    profile.is_upper_re_halfstep, profile.is_lower_re_halfstep = ports.view.halfstep()


def set_kd_color_enabled(state: AppState, ports: ProfileListPorts) -> None:
    """The "Custom Key-down Color" box: the last colour when checked, None when not."""
    selection = ports.view.selection()
    if not selection:
        return
    state.session.profiles[selection[0]].kd_color = state.last_rgb if ports.view.kd_checked() else None
    ports.refresh()
