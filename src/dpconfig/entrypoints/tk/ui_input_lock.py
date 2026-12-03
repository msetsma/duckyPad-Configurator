"""Keep mouse and keyboard away from the main window while an operation runs (step 8.1, B11).

``input_locked`` puts a 1x1 frame into the root that holds the local grab and
the focus and has no class, toplevel or ``all`` bindings: clicks elsewhere and
typed keys end there, while the window still repaints and message boxes work.
``tk busy`` is not used: it lets keys through and does nothing on macOS. No
widget is disabled, so every look stays as it was.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from tkinter import Frame, TclError, Tk

from dpconfig.adapters.console_log import console
from dpconfig.service_layer import close_flow


__all__ = ['BUSY_CURSOR', 'LOCK_NAME', 'guard_close', 'hold', 'input_locked']

LOCK_NAME = 'input_lock'
BUSY_CURSOR = 'watch'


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

    The pointer is ``BUSY_CURSOR`` for the block (step 8.6). Widgets without a cursor
    of their own take the root's; text boxes and links keep theirs.
    """
    focused = str(root.tk.call('focus', '-lastfor', str(root)))
    cursor = str(root.cget('cursor'))
    sink = Frame(root, name=LOCK_NAME, takefocus=0)
    try:
        root.configure(cursor=BUSY_CURSOR)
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
            root.configure(cursor=cursor)
        if root.tk.getboolean(root.tk.call('winfo', 'exists', focused)):
            root.tk.call('focus', focused)


def guard_close(root: Tk, guard: close_flow.CloseGuard, platform: str = sys.platform) -> None:
    """Handle closing the window, and Quit on macOS, with ``close_flow.close_handler``; ``root``'s methods are looked up at the close."""

    def destroy() -> None:
        root.destroy()

    def bell() -> None:
        root.bell()

    window = close_flow.CloseWindow(destroy=destroy, bell=bell, hold=partial(hold, root))
    close = close_flow.close_handler(window, guard)
    root.protocol('WM_DELETE_WINDOW', close)
    if platform == 'darwin':
        root.createcommand('::tk::mac::Quit', close)
