"""Edits the model does not have yet when the window closes (B40) or Connect starts (B142).

A text box's ``<<Modified>>`` is queued, so a close can come before its handler
ran; the header window stores its text only 500 ms after an edit.
"""

from collections.abc import Callable
from tkinter import Misc, Text, Toplevel

from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.service_layer import header_check
from dpconfig.service_layer.ui_text import edit_header_button_name


__all__ = ['store_box_edit', 'store_open_header']


def store_box_edit(box: Text, store: Callable[[None], object]) -> None:
    """Call ``box``'s ``<<Modified>>`` handler now when that event is still queued (the handler clears the flag)."""
    if box.edit_modified():
        store(None)


def _find_text(widget: Misc) -> Text | None:
    """The first ``Text`` under ``widget``."""
    for child in widget.winfo_children():
        found = child if isinstance(child, Text) else _find_text(child)
        if found is not None:
            return found
    return None


def store_open_header(root: Misc, settings: dp_global_settings) -> None:
    """Store the text of an open header window, as its own check does; nothing when none is open."""
    for window in root.winfo_children():
        if not isinstance(window, Toplevel) or window.title() != edit_header_button_name:
            continue
        box = _find_text(window)
        if box is not None:
            header_check.store_header(settings, box.get('1.0', 'end-1c'))
