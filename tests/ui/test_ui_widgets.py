"""Step 7.8: ``ui_widgets``, the right-click menu and the key-slot helpers, on a real (withdrawn) Tk root.

The menu used to be built call by call in ``duckypad_config.add_right_click_menu``;
these tests pin its entries in order, which entries a missing selection or an
empty clipboard disables (the two blind excepts became ``except TclError``), and
what its commands do. The clipboard is never touched: a ``Text`` subclass fakes it.
"""

import tkinter
from collections.abc import Iterator
from tkinter import font

import pytest

from dpconfig.entrypoints.tk.ui_layout import Placement
from dpconfig.entrypoints.tk.ui_widgets import (
    RIGHT_CLICK_SEQUENCES,
    add_right_click_menu,
    make_slot_label,
    place_at,
    scale_tk_fonts,
    update_menu_states,
)


pytestmark = pytest.mark.gui

SEPARATOR = '---'
MENU = ['Cut', 'Copy', 'Paste', 'Delete', SEPARATOR, 'Undo', 'Redo', SEPARATOR, 'Select All']
SELECTION_ENTRIES = ('Cut', 'Copy', 'Delete')


class FakeClipboardText(tkinter.Text):
    """A text box whose clipboard is a field, so no test reads or clears the real clipboard."""

    clipboard: str | None = None

    def clipboard_get(self, **kw: object) -> str:
        del kw
        if self.clipboard is None:
            raise tkinter.TclError('CLIPBOARD selection doesn\'t exist or form "STRING" not defined')
        return self.clipboard


def _menu_of(widget: tkinter.Text) -> tkinter.Menu:
    return next(child for child in widget.winfo_children() if isinstance(child, tkinter.Menu))


def _entries(menu: tkinter.Menu) -> list[str]:
    last = menu.index('end')
    assert last is not None
    return [
        SEPARATOR if menu.type(index) == 'separator' else str(menu.entrycget(index, 'label'))
        for index in range(last + 1)
    ]


def _states(menu: tkinter.Menu) -> dict[str, str]:
    return {label: str(menu.entrycget(label, 'state')) for label in MENU if label != SEPARATOR}


def _font_sizes(root: tkinter.Tk) -> dict[str, int]:
    names = [name for name in font.names(root) if name.startswith('Tk')]
    return {name: int(font.nametofont(name, root=root).cget('size')) for name in names}


@pytest.fixture
def font_root(tk_root: tkinter.Tk) -> Iterator[tkinter.Tk]:
    """The session root, given back with its own font sizes."""
    sizes = _font_sizes(tk_root)
    yield tk_root
    for name, size in sizes.items():
        font.nametofont(name, root=tk_root).configure(size=size)


@pytest.mark.parametrize('scale', [0.75, 1, 1.5, 2])
def test_tk_fonts_follow_the_scale(font_root: tkinter.Tk, scale: float) -> None:
    """B52 (fixed): captions, buttons and lists kept Tk's size at every scale."""
    before = _font_sizes(font_root)
    scale_tk_fonts(font_root, scale)
    assert {'TkDefaultFont', 'TkTextFont', 'TkFixedFont', 'TkMenuFont'} <= before.keys()
    assert _font_sizes(font_root) == {name: int(size * scale) for name, size in before.items()}


def test_tk_fonts_are_not_configured_at_scale_1(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows keeps fractional system font sizes (10.5 pt); Tk reports them as integers, so a write shrinks the text."""
    configured: list[object] = []
    monkeypatch.setattr(font.Font, 'configure', lambda _self, **options: configured.append(options))
    scale_tk_fonts(tk_root, 1.0)
    assert configured == []


@pytest.fixture
def text_box(tk_root: tkinter.Tk) -> FakeClipboardText:
    box = FakeClipboardText(tk_root, undo=True)
    add_right_click_menu(box)
    return box


def test_menu_entries_in_order(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    assert _entries(menu) == MENU
    assert str(menu.cget('tearoff')) == '0'


def test_menu_opens_on_every_right_click_sequence(text_box: FakeClipboardText) -> None:
    assert RIGHT_CLICK_SEQUENCES == ('<Button-3>', '<Button-2>', '<Control-Button-1>')
    for sequence in RIGHT_CLICK_SEQUENCES:
        assert text_box.bind(sequence)


def test_no_selection_and_empty_clipboard_disable_their_entries(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    text_box.insert('1.0', 'hello')
    update_menu_states(menu, text_box)
    states = _states(menu)
    assert {label: states[label] for label in (*SELECTION_ENTRIES, 'Paste')} == dict.fromkeys(
        (*SELECTION_ENTRIES, 'Paste'), 'disabled'
    )
    assert {states[label] for label in ('Undo', 'Redo', 'Select All')} == {'normal'}


def test_selection_and_clipboard_enable_their_entries(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    text_box.insert('1.0', 'hello')
    text_box.tag_add('sel', '1.0', '1.3')
    text_box.clipboard = 'x'
    update_menu_states(menu, text_box)
    assert set(_states(menu).values()) == {'normal'}


def test_states_follow_the_text_box_each_time(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    text_box.insert('1.0', 'hello')
    text_box.tag_add('sel', '1.0', '1.3')
    update_menu_states(menu, text_box)
    assert [_states(menu)[label] for label in (*SELECTION_ENTRIES, 'Paste')] == ['normal'] * 3 + ['disabled']
    text_box.tag_remove('sel', '1.0', 'end')
    text_box.clipboard = 'x'
    update_menu_states(menu, text_box)
    assert [_states(menu)[label] for label in (*SELECTION_ENTRIES, 'Paste')] == ['disabled'] * 3 + ['normal']


def test_select_all_then_delete_empties_the_box(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    text_box.insert('1.0', 'one\ntwo')
    menu.invoke('Select All')
    assert text_box.get('sel.first', 'sel.last') == 'one\ntwo\n'
    menu.invoke('Delete')
    assert text_box.get('1.0', 'end-1c') == ''


def test_undo_and_redo_go_to_the_text_box(text_box: FakeClipboardText) -> None:
    menu = _menu_of(text_box)
    text_box.insert('1.0', 'typed')
    text_box.edit_separator()
    menu.invoke('Undo')
    assert text_box.get('1.0', 'end-1c') == ''
    menu.invoke('Redo')
    assert text_box.get('1.0', 'end-1c') == 'typed'


@pytest.mark.parametrize(
    ('spot', 'expected'),
    [
        (Placement(x=3, y=4), {'x': '3', 'y': '4', 'width': '', 'height': ''}),
        (Placement(x=3, y=4, width=50), {'x': '3', 'y': '4', 'width': '50', 'height': ''}),
        (Placement(x=3, y=4, width=50, height=20), {'x': '3', 'y': '4', 'width': '50', 'height': '20'}),
    ],
    ids=['xy', 'width', 'width_height'],
)
def test_place_at_sets_only_the_given_options(tk_root: tkinter.Tk, spot: Placement, expected: dict[str, str]) -> None:
    label = tkinter.Label(tk_root)
    place_at(label, spot)
    info: dict[str, object] = dict(label.place_info())
    assert {key: str(info[key]) for key in expected} == expected


def test_make_slot_label_is_solid_and_bound(tk_root: tkinter.Tk) -> None:
    calls: list[str] = []
    handlers = (
        ('<Button-1>', lambda event: calls.append('click')),
        ('<B1-Motion>', lambda event: calls.append('drag')),
    )
    slot = make_slot_label(tk_root, handlers)
    assert str(slot.cget('relief')) == 'solid'
    assert all(slot.bind(sequence) for sequence, _ in handlers)
