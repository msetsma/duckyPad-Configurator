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
from dataclasses import dataclass
from tkinter import Frame, TclError, Tk

from dpconfig.adapters.console_log import console


__all__ = [
    'BUSY_CURSOR',
    'CLOSE_TEXT',
    'CLOSE_TITLE',
    'LOCK_NAME',
    'UNSAVED_TEXT',
    'UNSAVED_TITLE',
    'CloseGuard',
    'guard_close',
    'hold',
    'input_locked',
]

LOCK_NAME = 'input_lock'
BUSY_CURSOR = 'watch'
CLOSE_TITLE = 'Still working'
CLOSE_TEXT = (
    'Closing now can leave the duckyPad or a file half written. Changes that are not saved are lost.\n\nClose anyway?'
)
UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = 'Some changes are not saved.\n\nClose without saving?'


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


@dataclass(frozen=True)
class CloseGuard:
    """What closing the window checks and calls.

    ``ask(title, text)`` is a Yes/No question that defaults to No; ``end_process`` does not return.
    """

    is_busy: Callable[[], bool]
    is_job_running: Callable[[], bool]
    has_unsaved_changes: Callable[[], bool]
    ask: Callable[[str, str], bool]
    end_process: Callable[[], object]


def _refuse_close(root: Tk, reason: str) -> None:
    root.bell()
    console.info('close ignored: %s', reason)


def _close_idle(root: Tk, guard: CloseGuard, ask: Callable[[str, str], bool]) -> None:
    """Close the window, after the question when there are unsaved changes (B40)."""
    is_unsaved = True  # also when the check raises: Yes must always close the window
    try:
        is_unsaved = guard.has_unsaved_changes()
    finally:
        if not is_unsaved or ask(UNSAVED_TITLE, UNSAVED_TEXT):
            root.destroy()


def guard_close(root: Tk, guard: CloseGuard, platform: str = sys.platform) -> None:
    """Handle closing the window, and Quit on macOS.

    Idle, the window closes; with unsaved changes it asks first (B40). While a worker job runs (step 8.3) it asks,
    and Yes ends the process at once. The flow waits under the question, so nothing
    new starts even when the job ends meanwhile. At any other moment of an operation,
    and while either question is open, it beeps and does nothing.
    """
    open_questions: list[str] = []

    def ask(title: str, text: str) -> bool:
        open_questions.append(text)
        try:
            return guard.ask(title, text)
        finally:
            open_questions.clear()

    def ask_to_end() -> None:
        try:
            if ask(CLOSE_TITLE, CLOSE_TEXT):
                guard.end_process()
        finally:
            hold(root)

    def close() -> None:
        if open_questions:
            _refuse_close(root, 'the close question is open')
        elif not guard.is_busy():
            _close_idle(root, guard, ask)
        elif guard.is_job_running():
            ask_to_end()
        else:
            _refuse_close(root, 'an operation is still running')

    root.protocol('WM_DELETE_WINDOW', close)
    if platform == 'darwin':
        root.createcommand('::tk::mac::Quit', close)
