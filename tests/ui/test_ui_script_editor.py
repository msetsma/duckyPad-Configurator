"""Step 7.9c: ``ui_script_editor``, the Scripts frame and its Tk adapter.

The widgets used to be built call by call in ``duckypad_config.py``. These tests
build them on the session's withdrawn Tk root and pin what the UI snapshots
also record: widget order, names, texts, places at scale 1 and 1.5 (copied from
``tests/ui/golden/win32/startup*.txt``), options, the tabs' variable and which
callback each widget calls; plus the four ``root.update()`` points and the
adapter ``script_editor_flow`` talks through.
"""

import re
import tkinter
from collections.abc import Callable
from dataclasses import dataclass, field
from tkinter import font

import pytest

from ui_script_editor import ScriptEditor, ScriptEditorCallbacks, TkScriptEditorView, build_script_editor
from ui_theme import Theme
from ui_widgets import RIGHT_CLICK_SEQUENCES


pytestmark = pytest.mark.gui

# A theme whose colours differ from Tk's defaults, so each one shows.
THEME = Theme(link='blue', ok='green', text='purple', default_button_color='grey', monospace_font=('Courier', 10))

# (class, name, text, (x, y, width, height)) per child; '' where the place option is not set.
Child = tuple[str, str, str, tuple[str, str, str, str]]
CHILDREN: dict[float, list[Child]] = {
    1.0: [
        ('Label', '!label', 'duckyScript Instructions', ('85', '0', '', '')),
        ('Text', '!text', '', ('10', '50', '285', '360')),
        ('Radiobutton', '!radiobutton', 'On Press', ('50', '20', '', '')),
        ('Radiobutton', '!radiobutton2', 'On Release', ('150', '20', '', '')),
        ('Label', '!label2', '', ('10', '417', '', '')),
    ],
    1.5: [
        ('Label', '!label', 'duckyScript Instructions', ('127', '0', '', '')),
        ('Text', '!text', '', ('15', '75', '427', '540')),
        ('Radiobutton', '!radiobutton', 'On Press', ('75', '30', '', '')),
        ('Radiobutton', '!radiobutton2', 'On Release', ('225', '30', '', '')),
        ('Label', '!label2', '', ('15', '625', '', '')),
    ],
}
FRAME_SIZE = {1.0: ('310', '473'), 1.5: ('465', '709')}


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


def _callbacks(calls: Calls) -> ScriptEditorCallbacks:
    return ScriptEditorCallbacks(
        **{name: calls.recorder(name) for name in ('instructions', 'modified', 'press', 'release')}
    )


def _build(root: tkinter.Tk, scale: float = 1.0, calls: Calls | None = None) -> ScriptEditor:
    record = calls if calls is not None else Calls()
    return build_script_editor(root, scale, THEME, tkinter.IntVar(master=root), _callbacks(record))


def _spot(widget: tkinter.Misc) -> tuple[str, str, str, str]:
    assert isinstance(widget, tkinter.Place)
    info = widget.place_info()
    return (info['x'], info['y'], info['width'], info['height'])


def _text(widget: tkinter.Misc) -> str:
    return '' if widget.winfo_class() == 'Text' else str(widget.cget('text'))


# ---------------------------------------------------------------- order, places, options


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_children_in_creation_order_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    frame = _build(tk_root, scale).frame
    assert str(frame.cget('text')) == 'Scripts'
    assert (str(frame.cget('width')), str(frame.cget('height'))) == FRAME_SIZE[scale]
    got = [(child.winfo_class(), child.winfo_name(), _text(child), _spot(child)) for child in frame.winfo_children()]
    assert got == CHILDREN[scale]


def test_the_frame_is_built_but_not_placed(tk_root: tkinter.Tk) -> None:
    assert _build(tk_root).frame.winfo_manager() == ''


def test_record_holds_the_widgets_in_order(tk_root: tkinter.Tk) -> None:
    editor = _build(tk_root)
    widgets = [editor.instructions, editor.textbox, editor.press_tab, editor.release_tab, editor.status]
    assert editor.frame.winfo_children() == widgets


def test_options(tk_root: tkinter.Tk) -> None:
    editor = _build(tk_root)
    instructions = editor.instructions
    assert (str(instructions.cget('fg')), str(instructions.cget('cursor'))) == (THEME.link, 'hand2')
    box = editor.textbox
    options = {name: str(box.cget(name)) for name in ('relief', 'borderwidth', 'padx', 'pady', 'spacing3', 'wrap')}
    assert options == {'relief': 'solid', 'borderwidth': '1', 'padx': '2', 'pady': '2', 'spacing3': '5', 'wrap': 'word'}
    assert str(box.cget('undo')) == '1'
    assert str(box.cget('font')) == 'Courier 10'
    char_width = font.Font(root=tk_root, font=THEME.monospace_font).measure('0')
    assert [int(str(stop)) for stop in tk_root.tk.splitlist(box.cget('tabs'))] == [char_width * 2]
    assert str(box.tag_cget('error', 'background')) == '#ffff00'
    assert str(editor.status.cget('text')) == ''
    assert str(editor.release_tab.cget('fg')) != THEME.ok


def test_the_box_has_the_right_click_menu(tk_root: tkinter.Tk) -> None:
    box = _build(tk_root).textbox
    assert sorted(box.bind()) == sorted(['<<Modified>>', *RIGHT_CLICK_SEQUENCES])
    [menu] = box.winfo_children()
    assert (menu.winfo_class(), str(menu.cget('tearoff'))) == ('Menu', '0')


def test_root_updates_four_times_in_the_old_places(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """After the label is made (not yet placed), after the box is placed (not yet bound), after the tabs, at the end."""
    seen: list[tuple[int, str, bool]] = []

    def update() -> None:
        [frame] = [child for child in tk_root.winfo_children() if isinstance(child, tkinter.LabelFrame)]
        children = frame.winfo_children()
        boxes = [child for child in children if isinstance(child, tkinter.Text)]
        bound = bool(boxes) and '<<Modified>>' in boxes[0].bind()
        seen.append((len(children), children[0].winfo_manager(), bound))

    monkeypatch.setattr(tk_root, 'update', update)
    _build(tk_root)
    assert seen == [(1, '', False), (2, 'place', False), (4, 'place', True), (5, 'place', True)]


# ---------------------------------------------------------------- the tabs' variable


def test_both_tabs_write_the_variable_passed_in(tk_root: tkinter.Tk) -> None:
    tab = tkinter.IntVar(master=tk_root)
    editor = build_script_editor(tk_root, 1.0, THEME, tab, _callbacks(Calls()))
    assert editor.tab is tab
    for button, value in ((editor.press_tab, '0'), (editor.release_tab, '1')):
        assert (str(button.cget('variable')), str(button.cget('value'))) == (str(tab), value)
    editor.release_tab.invoke()
    assert tab.get() == 1
    editor.press_tab.invoke()
    assert tab.get() == 0


# ---------------------------------------------------------------- callbacks


def test_tabs_call_their_callbacks(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    editor = _build(tk_root, calls=calls)
    editor.press_tab.invoke()
    editor.release_tab.invoke()
    assert calls.names == ['press', 'release']


def test_bindings_reach_their_callbacks(tk_root: tkinter.Tk) -> None:
    """Each binding runs a registered Tcl command named ``<digits><callback __name__>`` (see test_ui_profiles)."""
    callbacks = _callbacks(Calls())
    editor = build_script_editor(tk_root, 1.0, THEME, tkinter.IntVar(master=tk_root), callbacks)
    bound: list[tuple[tkinter.Misc, str, Callable[..., object]]] = [
        (editor.instructions, '<Button-1>', callbacks.instructions),
        (editor.textbox, '<<Modified>>', callbacks.modified),
    ]
    for widget, sequence, callback in bound:
        match = re.search(r'\[(\d+)(\w+) ', widget.bind(sequence))
        assert match is not None, sequence
        assert match.group(2) == getattr(callback, '__name__', '')
        assert tk_root.tk.call('info', 'commands', match.group(1) + match.group(2))


def test_an_edit_fires_modified(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    editor = _build(tk_root, calls=calls)
    editor.textbox.insert('1.0', 'STRING a')
    tk_root.update()
    assert calls.names == ['modified']


# ---------------------------------------------------------------- adapter


def test_view_reads_the_tab(tk_root: tkinter.Tk) -> None:
    editor = _build(tk_root)
    view = TkScriptEditorView(editor, THEME)
    assert view.on_release() is False
    editor.tab.set(1)
    assert view.on_release() is True


def test_view_replaces_and_reads_the_box(tk_root: tkinter.Tk) -> None:
    view = TkScriptEditorView(_build(tk_root), THEME)
    assert view.text() == '\n'
    view.show_text('STRING a\nSTRING b')
    assert view.text() == 'STRING a\nSTRING b\n'
    view.show_text('x')
    assert view.text() == 'x\n'


def test_view_marks_the_release_tab(tk_root: tkinter.Tk) -> None:
    editor = _build(tk_root)
    view = TkScriptEditorView(editor, THEME)
    view.mark_release_tab(has_script=True)
    assert str(editor.release_tab.cget('fg')) == THEME.ok
    view.mark_release_tab(has_script=False)
    assert str(editor.release_tab.cget('fg')) == THEME.text
    assert str(editor.press_tab.cget('fg')) not in {THEME.ok, THEME.text}


def test_view_highlights_and_clears_an_error_line(tk_root: tkinter.Tk) -> None:
    editor = _build(tk_root)
    view = TkScriptEditorView(editor, THEME)
    view.show_text('STRING a\nBAD LINE\nSTRING c')
    view.highlight_error(2)
    assert [str(index) for index in editor.textbox.tag_ranges('error')] == ['2.0', '2.8']
    view.clear_error()
    assert editor.textbox.tag_ranges('error') == ()


@pytest.mark.parametrize(('ok', 'color'), [(True, THEME.ok), (False, 'red')])
def test_view_shows_the_status(tk_root: tkinter.Tk, ok: bool, color: str) -> None:
    editor = _build(tk_root)
    TkScriptEditorView(editor, THEME).show_status('Some text', ok=ok)
    assert (str(editor.status.cget('text')), str(editor.status.cget('fg'))) == ('Some text', color)
