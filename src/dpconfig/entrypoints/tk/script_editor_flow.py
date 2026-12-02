"""The Scripts frame's logic, Tk-free (step 7.9c): store an edit, the On Press / On Release tabs, the live check.

Moved from the script-box and radio handlers and ``check_syntax`` in
``duckypad_config.py`` with their behaviour unchanged. Each function takes the
GUI state (``app_state.AppState``) and one ``ui_ports.ScriptEditorPorts``
record; the GUI builds that record on every call
(``tk_gui.script_editor_ports``) and tests pass fakes.

The flow changes the selected ``dp_key`` in place (``Session`` is the mutable
session model, as in ``profile_list_flow``). The ``EditorState`` and
``Notices`` records are replaced, not changed.

Every handler does nothing while no key is selected.
"""

from dataclasses import replace
from typing import cast

from dpconfig.domain.duck_objs import dp_key
from dpconfig.domain.script_text import is_blank_script
from dpconfig.entrypoints.tk.app_state import AppState, has_selected_key
from dpconfig.entrypoints.tk.ui_text import edit_header_button_name, script_text_for
from dpconfig.service_layer import compile_service, syntax_check
from dpconfig.service_layer.ui_ports import ScriptEditorPorts


__all__ = ['check_syntax', 'show_press_script', 'show_release_script', 'store_edit']

_ONRELEASE_NOTICE = ('howdy!', 'For advanced users only!\n\nLeave blank if unsure\n\nRead guide for more info')


def _is_key_selected(state: AppState, ports: ScriptEditorPorts) -> bool:
    """The GUI's ``is_key_selected`` rule (``app_state.has_selected_key``) over the profile list port."""
    return has_selected_key(state, ports.profiles.selection())


def _selected_key(state: AppState, ports: ScriptEditorPorts) -> dp_key | None:
    """The key in the selected slot of the selected profile; None for an empty slot or when nothing is selected."""
    selection = ports.profiles.selection()
    slot = state.selected_key
    if not selection or slot is None:
        return None
    return cast('dp_key | None', state.session.profiles[selection[0]].keylist[slot])


def store_edit(state: AppState, ports: ScriptEditorPorts) -> None:
    """The script box changed: note the time, store the box in the shown script, recolour On Release."""
    if not _is_key_selected(state, ports):
        return
    state.editor = replace(state.editor, last_edit=ports.clock())
    key = _selected_key(state, ports)
    if key is None:
        return
    current_text = ports.view.text().lstrip(' \t')
    if ports.view.on_release():
        key.script_on_release = '' if is_blank_script(current_text) else current_text
    else:
        key.script = current_text
    ports.view.mark_release_tab(has_script=not is_blank_script(key.script_on_release))


def show_press_script(state: AppState, ports: ScriptEditorPorts) -> None:
    """The On Press tab: show the key's press script (no notice, no syntax check)."""
    key = _selected_key(state, ports)
    if key is None:
        return
    ports.view.show_text(script_text_for(key, on_release=False))


def show_release_script(state: AppState, ports: ScriptEditorPorts) -> None:
    """The On Release tab: the one-time notice, then show the key's release script."""
    key = _selected_key(state, ports)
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
    import_dict = compile_service.build_import_dict(state.session.settings)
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
