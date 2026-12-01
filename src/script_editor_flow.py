"""The Scripts frame's logic, Tk-free (step 7.9c): store an edit, the On Press / On Release tabs, the live check.

Moved from the script-box and radio handlers and ``check_syntax`` in
``duckypad_config.py`` with their behaviour unchanged. Each function takes the
session state (``app_state.AppState``) and one ``ui_ports.ScriptEditorPorts``
record; the GUI builds that record on every call
(``duckypad_config.script_editor_ports``) and tests pass fakes.

The flow changes the selected ``dp_key`` in place (``AppState`` is the mutable
session model, as in ``profile_list_flow``). The ``EditorState`` and
``Notices`` records are replaced, not changed.

The tab handlers have no "is a key selected" guard, as before: without a
selected profile they raise ``IndexError`` and without a selected key
``TypeError``, which Tk prints from the radio's callback. The Scripts frame can
stay on screen with no key selected (``update_profile_display`` clears the key
but does not hide the frame), so a click on a tab then reaches that error
(B67, tagged where it happens).
"""

from dataclasses import replace
from typing import cast

import compile_service
import syntax_check
from app_state import AppState, has_selected_key
from duck_objs import dp_key
from script_text import is_blank_script
from shared import edit_header_button_name
from ui_ports import ScriptEditorPorts
from ui_text import script_text_for


__all__ = ['check_syntax', 'show_press_script', 'show_release_script', 'store_edit']

_ONRELEASE_NOTICE = ('howdy!', 'For advanced users only!\n\nLeave blank if unsure\n\nRead guide for more info')


def _is_key_selected(state: AppState, ports: ScriptEditorPorts) -> bool:
    """The GUI's ``is_key_selected`` rule (``app_state.has_selected_key``) over the profile list port."""
    return has_selected_key(state, ports.profiles.selection())


def _selected_key(state: AppState, ports: ScriptEditorPorts) -> dp_key | None:
    """The key in the selected slot of the selected profile; None for an empty slot.

    B67: without a selected profile ``selection()[0]`` raises ``IndexError``, and
    without a selected slot this raises ``TypeError``, as the old
    ``curselection()[0]`` and ``keylist[None]`` did. Only the tab handlers can get
    here unguarded.
    """
    profile_index = ports.profiles.selection()[0]
    slot = state.selected_key
    if slot is None:
        raise TypeError('no key is selected')
    return cast('dp_key | None', state.profiles[profile_index].keylist[slot])


def store_edit(state: AppState, ports: ScriptEditorPorts) -> None:
    """The script box changed: note the time, recolour On Release, store the box in the shown script."""
    if not _is_key_selected(state, ports):
        return
    state.editor = replace(state.editor, last_edit=ports.clock())
    key = _selected_key(state, ports)
    if key is None:
        return
    # More than one character, from the release script stored before this edit (as before).
    ports.view.mark_release_tab(has_script=len(key.script_on_release) > 1)
    current_text = ports.view.text().lstrip(' \t')
    if ports.view.on_release():
        # B48: a blank release box (Tk always adds a "\n") stores "", not "\n".
        key.script_on_release = '' if is_blank_script(current_text) else current_text
    else:
        key.script = current_text


def show_press_script(state: AppState, ports: ScriptEditorPorts) -> None:
    """The On Press tab: show the key's press script (no notice, no syntax check)."""
    key = _selected_key(state, ports)  # B67: no guard, see the module docstring
    if key is None:
        return
    ports.view.show_text(script_text_for(key, on_release=False))


def show_release_script(state: AppState, ports: ScriptEditorPorts) -> None:
    """The On Release tab: the one-time notice, then show the key's release script."""
    key = _selected_key(state, ports)  # B67: no guard, see the module docstring
    if key is None:
        return
    if state.notices.onrelease_shown is False:
        ports.show_info(*_ONRELEASE_NOTICE)
        state.notices = replace(state.notices, onrelease_shown=True)
    ports.view.show_text(script_text_for(key, on_release=True))


def check_syntax(state: AppState, ports: ScriptEditorPorts, *, force: bool = False) -> None:
    """Compile the shown script and show the result; skipped when the listing is the one checked last (unless forced)."""
    if not _is_key_selected(state, ports):
        return
    key = _selected_key(state, ports)
    if key is None:
        return
    script = key.script_on_release if ports.view.on_release() else key.script
    listing = script.split('\n')
    if force is False and tuple(listing) == state.editor.last_listing:
        return
    import_dict = compile_service.build_import_dict(state.settings)
    state.editor = replace(state.editor, last_listing=tuple(listing))
    result = syntax_check.check_listing(listing, import_dict)
    report = syntax_check.syntax_report(result, edit_header_button_name)
    ports.view.clear_error()
    if report.is_ok:
        ports.view.show_status(report.text, ok=True)
        return
    if report.highlight_line is not None:
        ports.view.highlight_error(report.highlight_line)
    ports.view.show_status(report.text, ok=False)
