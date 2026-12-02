"""Step 8.1 (B11): the input lock and the close guard, on a real Tk root."""

import sys
import tkinter
from collections.abc import Iterator

import pytest

from dpconfig.entrypoints.tk import ui_dialogs, ui_input_lock


pytestmark = pytest.mark.gui


@pytest.fixture
def shown_root(tk_root: tkinter.Tk) -> Iterator[tkinter.Tk]:
    """The session root, mapped: Tk delays the focus of a widget in a withdrawn window."""
    tk_root.deiconify()
    tk_root.update()
    yield tk_root
    tk_root.withdraw()


class BlockFailedError(RuntimeError):
    """What the locked block raises in the tests."""


def test_lock_holds_grab_and_focus_then_gives_the_focus_back(shown_root: tkinter.Tk) -> None:
    box = tkinter.Text(shown_root)
    box.pack()
    shown_root.update()
    box.focus_set()
    with ui_input_lock.input_locked(shown_root):
        assert str(shown_root.grab_current()) == '.input_lock'
        assert str(shown_root.tk.call('focus', '-lastfor', '.')) == '.input_lock'
    assert shown_root.grab_current() is None
    assert str(shown_root.tk.call('focus', '-lastfor', '.')) == str(box)
    assert ui_input_lock.LOCK_NAME not in shown_root.children


@pytest.mark.parametrize('at', ['before', 'during'])
def test_queued_key_never_reaches_the_box(shown_root: tkinter.Tk, at: str) -> None:
    box = tkinter.Text(shown_root)
    box.pack()
    shown_root.update()
    box.focus_force()
    shown_root.update()
    if at == 'before':
        shown_root.event_generate('<KeyPress-x>', when='tail')
    with ui_input_lock.input_locked(shown_root):
        if at == 'during':
            shown_root.event_generate('<KeyPress-x>', when='tail')
    shown_root.update()
    assert box.get('1.0', 'end-1c') == ''


def test_text_typed_before_the_lock_fires_modified_before_the_block(shown_root: tkinter.Tk) -> None:
    box = tkinter.Text(shown_root)
    box.pack()
    shown_root.update()
    stored: list[str] = []
    box.bind('<<Modified>>', lambda _event: stored.append(box.get('1.0', 'end-1c')))
    box.insert('1.0', 'typed')
    with ui_input_lock.input_locked(shown_root):
        assert stored == ['typed']


def test_clicks_queued_before_the_lock_change_no_widget(shown_root: tkinter.Tk) -> None:
    """The callbacks are refused by then, so a moved selection or mark would no longer match the model."""
    listbox = tkinter.Listbox(shown_root, exportselection=False)
    listbox.insert('end', 'a', 'b')
    listbox.selection_set(0)
    mark, tab = tkinter.IntVar(shown_root, 0), tkinter.IntVar(shown_root, 0)
    check = tkinter.Checkbutton(shown_root, variable=mark)
    radio = tkinter.Radiobutton(shown_root, variable=tab, value=1)
    for widget in (listbox, check, radio):
        widget.pack()
    shown_root.update()
    x, y, _width, height = listbox.bbox(1) or (0, 0, 0, 0)
    for widget, at_x, at_y in ((listbox, x + 1, y + height // 2), (check, 5, 5), (radio, 5, 5)):
        for event in ('<Enter>', '<Button-1>', '<ButtonRelease-1>'):
            widget.event_generate(event, x=at_x, y=at_y, when='tail')
    with ui_input_lock.input_locked(shown_root):
        pass
    shown_root.update()
    assert (listbox.curselection(), mark.get(), tab.get()) == ((0,), 0, 0)


def test_lock_frame_has_no_class_toplevel_or_all_bindings(tk_root: tkinter.Tk) -> None:
    with ui_input_lock.input_locked(tk_root):
        assert tk_root.children[ui_input_lock.LOCK_NAME].bindtags() == ('.input_lock',)


def test_lock_is_released_when_the_block_raises(tk_root: tkinter.Tk) -> None:
    with pytest.raises(BlockFailedError), ui_input_lock.input_locked(tk_root):
        raise BlockFailedError
    assert tk_root.grab_current() is None
    assert ui_input_lock.LOCK_NAME not in tk_root.children


def test_lock_is_released_when_taking_it_raises(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    real_hold = ui_input_lock.hold

    def hold_then_raise(root: tkinter.Tk) -> None:
        real_hold(root)
        raise BlockFailedError

    monkeypatch.setattr(ui_input_lock, 'hold', hold_then_raise)
    with pytest.raises(BlockFailedError), ui_input_lock.input_locked(tk_root):
        pass
    assert tk_root.grab_current() is None
    assert ui_input_lock.LOCK_NAME not in tk_root.children


def test_failed_grab_is_logged_and_the_block_still_runs(
    tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The operation gate still refuses every command, so a missing grab must not stop a Save."""

    def refuse(_sink: tkinter.Frame) -> None:
        raise tkinter.TclError('grab failed: another application has grab')

    monkeypatch.setattr(tkinter.Frame, 'grab_set', refuse)
    ran: list[bool] = []
    with ui_input_lock.input_locked(tk_root):
        ran.append(True)
    assert ran == [True]
    assert capsys.readouterr().out == 'input lock: grab failed: another application has grab\n'
    assert ui_input_lock.LOCK_NAME not in tk_root.children


def test_lock_survives_a_focused_widget_that_is_gone(shown_root: tkinter.Tk) -> None:
    box = tkinter.Text(shown_root)
    box.pack()
    shown_root.update()
    box.focus_set()
    assert str(shown_root.tk.call('focus', '-lastfor', '.')) == str(box)
    with ui_input_lock.input_locked(shown_root):
        box.destroy()
    assert shown_root.grab_current() is None


def test_hold_takes_the_grab_back_after_the_device_picker(tk_root: tkinter.Tk) -> None:
    def close_picker() -> None:
        tk_root.winfo_children()[-1].destroy()

    with ui_input_lock.input_locked(tk_root):
        tk_root.after(50, close_picker)
        assert ui_dialogs.pick_duckypad(tk_root, ['a', 'b'], 1.0) == -1
        assert tk_root.grab_current() is None
        ui_input_lock.hold(tk_root)
        assert str(tk_root.grab_current()) == '.input_lock'


def test_hold_does_nothing_without_a_lock(tk_root: tkinter.Tk) -> None:
    ui_input_lock.hold(tk_root)
    assert tk_root.grab_current() is None


def test_close_is_refused_while_busy(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(tk_root, 'destroy', lambda: calls.append('destroy'))
    monkeypatch.setattr(tk_root, 'bell', lambda: calls.append('bell'))
    busy = [True]
    ui_input_lock.guard_close(tk_root, lambda: busy[0], platform='win32')
    try:
        tk_root.tk.eval(tk_root.protocol('WM_DELETE_WINDOW'))
        busy[0] = False
        tk_root.tk.eval(tk_root.protocol('WM_DELETE_WINDOW'))
    finally:
        tk_root.protocol('WM_DELETE_WINDOW', '')
    assert calls == ['bell', 'destroy']


@pytest.mark.skipif(sys.platform != 'darwin', reason='only Tk Aqua has ::tk::mac::Quit')
def test_mac_quit_is_refused_while_busy(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cmd-Q calls ``::tk::mac::Quit``; without it Tk would call ``exit``, also in the middle of a Save."""
    calls: list[str] = []
    monkeypatch.setattr(tk_root, 'destroy', lambda: calls.append('destroy'))
    monkeypatch.setattr(tk_root, 'bell', lambda: calls.append('bell'))
    busy = [True]
    ui_input_lock.guard_close(tk_root, lambda: busy[0])
    try:
        assert str(tk_root.tk.eval('info commands ::tk::mac::Quit')) == '::tk::mac::Quit'
        tk_root.tk.eval('::tk::mac::Quit')
        busy[0] = False
        tk_root.tk.eval('::tk::mac::Quit')
    finally:
        tk_root.tk.deletecommand('::tk::mac::Quit')
        tk_root.protocol('WM_DELETE_WINDOW', '')
    assert calls == ['bell', 'destroy']
