"""Small Tk widget helpers the GUI builds from (step 7.8).

Moved from ``duckypad_config.py`` with their behaviour unchanged: the
right-click menu of the script and header text boxes (now built from the
``RIGHT_CLICK_MENU`` table), and the key-slot label and placement helpers of
step 7.4. Nothing here builds a widget at import time.

The app-update and firmware labels already share one renderer,
``fw_gate.show_update_label`` (step 7.7), which is Tk-free, so it stays there.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import partial
from tkinter import DISABLED, NORMAL, Event, Label, Menu, Misc, TclError, Text, Widget, font

from dpconfig.entrypoints.tk.app_config import scale_font_size
from dpconfig.entrypoints.tk.ui_layout import Placement


__all__ = [
    'RIGHT_CLICK_MENU',
    'RIGHT_CLICK_SEQUENCES',
    'MenuEntry',
    'Needs',
    'add_right_click_menu',
    'make_slot_label',
    'place_at',
    'scale_tk_fonts',
    'update_menu_states',
]


class Needs(Enum):
    """What a menu entry needs to be enabled when the menu opens."""

    NOTHING = 'nothing'
    SELECTION = 'selection'
    CLIPBOARD = 'clipboard'


@dataclass(frozen=True)
class MenuEntry:
    """One command of the right-click menu: its label, what it does to the text box, and when it is enabled."""

    label: str
    action: Callable[[Text], object]
    needs: Needs = Needs.NOTHING


def _send(event: str) -> Callable[[Text], object]:
    def send(widget: Text) -> object:
        return widget.event_generate(event)

    return send


def _delete_selection(widget: Text) -> None:
    widget.delete('sel.first', 'sel.last')


RIGHT_CLICK_MENU: tuple[MenuEntry | None, ...] = (
    MenuEntry('Cut', _send('<<Cut>>'), Needs.SELECTION),
    MenuEntry('Copy', _send('<<Copy>>'), Needs.SELECTION),
    MenuEntry('Paste', _send('<<Paste>>'), Needs.CLIPBOARD),
    MenuEntry('Delete', _delete_selection, Needs.SELECTION),
    None,
    MenuEntry('Undo', _send('<<Undo>>')),
    MenuEntry('Redo', _send('<<Redo>>')),
    None,
    MenuEntry('Select All', _send('<<SelectAll>>')),
)

# Right click on Windows and Linux, <Button-2> as often on macOS, and Control-click.
RIGHT_CLICK_SEQUENCES = ('<Button-3>', '<Button-2>', '<Control-Button-1>')


def _state_after(probe: Callable[[], object]) -> str:
    """``NORMAL`` when ``probe`` works, ``DISABLED`` when Tk raises (no selection, empty clipboard)."""
    try:
        probe()
    except TclError:
        return DISABLED
    return NORMAL


def update_menu_states(menu: Menu, text_widget: Text) -> None:
    """Enable Cut, Copy and Delete only with a selection, and Paste only with something on the clipboard."""
    states = {
        Needs.SELECTION: _state_after(partial(text_widget.get, 'sel.first', 'sel.last')),
        Needs.CLIPBOARD: _state_after(text_widget.clipboard_get),
    }
    for entry in RIGHT_CLICK_MENU:
        if entry is not None and entry.needs is not Needs.NOTHING:
            menu.entryconfig(entry.label, state=states[entry.needs])


def add_right_click_menu(text_widget: Text) -> None:
    """Give ``text_widget`` the Cut/Copy/Paste/Delete, Undo/Redo, Select All menu on right click."""
    menu = Menu(text_widget, tearoff=0)
    for entry in RIGHT_CLICK_MENU:
        if entry is None:
            menu.add_separator()
        else:
            menu.add_command(label=entry.label, command=partial(entry.action, text_widget))

    def show_menu(event: 'Event[Misc]') -> None:
        update_menu_states(menu, text_widget)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    for sequence in RIGHT_CLICK_SEQUENCES:
        text_widget.bind(sequence, show_menu)


def scale_tk_fonts(root: Misc, scale: float) -> None:
    """Scale Tk's own named fonts (``TkDefaultFont``, ``TkFixedFont``, ...), so every plain widget's text follows (B52).

    Call it once per root, before a widget is made. The sizes are per Tcl interpreter.
    At scale 1 nothing is written: Windows keeps fractional sizes (10.5 pt) that Tk reports as integers, so writing
    one back would shrink the text.
    """
    if scale == 1:
        return
    for name in font.names(root):
        if name.startswith('Tk'):
            named = font.nametofont(name, root=root)
            named.configure(size=scale_font_size(named.cget('size'), scale))


def place_at(widget: Widget, spot: Placement) -> None:
    """Place ``widget`` with the options ``spot`` sets."""
    if spot.width is None:
        widget.place(x=spot.x, y=spot.y)
    elif spot.height is None:
        widget.place(x=spot.x, y=spot.y, width=spot.width)
    else:
        widget.place(x=spot.x, y=spot.y, width=spot.width, height=spot.height)


def make_slot_label(parent: Misc, handlers: Sequence[tuple[str, Callable[[object], object]]]) -> Label:
    """A key slot: a solid-bordered label bound to the click and drag handlers."""
    slot_label = Label(master=parent, relief='solid')
    for sequence, handler in handlers:
        slot_label.bind(sequence, handler)
    return slot_label
