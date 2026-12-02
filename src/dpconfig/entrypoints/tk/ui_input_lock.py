"""Keep mouse and keyboard away from the main window while an operation runs (step 8.1, B11).

``input_locked`` puts a 1x1 frame into the root that holds the local grab and
the focus and has no class, toplevel or ``all`` bindings: clicks elsewhere and
typed keys end there, while the window still repaints and message boxes work.
``tk busy`` is not used: it lets keys through and does nothing on macOS. No
widget is disabled, so every look stays as it was.
"""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from tkinter import Frame, TclError, Tk

from dpconfig.adapters.console_log import console


__all__ = ['LOCK_NAME', 'guard_close', 'hold', 'input_locked']

LOCK_NAME = 'input_lock'


def hold(root: Tk) -> None:
    """Take the grab and the focus (again, after a window that had its own grab); nothing when not locked."""
    sink = root.children.get(LOCK_NAME)
    if sink is None:
        return
    try:
        sink.grab_set()
        sink.focus_set()
    except TclError as e:
        # The operation gate still refuses every command, so a missing grab must not stop a Save.
        console.info('input lock: %s', e)


@contextmanager
def input_locked(root: Tk) -> Iterator[None]:
    """Lock the window's input for the block.

    Both ``update`` calls run under the lock, so clicks and keys still queued end
    in the frame: their callbacks are refused, and a moved list row or mark would
    no longer match the model. The first one also delivers the pending
    ``<<Modified>>`` of text already in a box; the last one drops what was clicked
    or typed while a step blocked.
    """
    focused = str(root.tk.call('focus', '-lastfor', str(root)))
    sink = Frame(root, name=LOCK_NAME, takefocus=0)
    try:
        sink.bindtags((str(sink),))
        sink.place(x=0, y=0, width=1, height=1)
        sink.update_idletasks()  # maps the frame: Tk delays the focus of an unmapped one; queued keys would slip past
        hold(root)
        root.update()
        yield
    finally:
        try:
            root.update()
        finally:
            sink.destroy()
        if root.tk.getboolean(root.tk.call('winfo', 'exists', focused)):
            root.tk.call('focus', focused)


def _close(root: Tk, busy: Callable[[], bool]) -> None:
    if busy():
        root.bell()
        console.info('close ignored: an operation is still running')
        return
    root.destroy()


def guard_close(root: Tk, busy: Callable[[], bool], platform: str = sys.platform) -> None:
    """Closing the window (and Quit on macOS) beeps and does nothing while ``busy()``, else closes it as before."""
    close = partial(_close, root, busy)
    root.protocol('WM_DELETE_WINDOW', close)
    if platform == 'darwin':
        root.createcommand('::tk::mac::Quit', close)
