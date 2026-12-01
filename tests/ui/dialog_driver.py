"""Drive a modal window from the Tk event loop while the code under test blocks in ``wait_window``.

Used by the step 7.8 ``gui`` tests of ``ui_dialogs`` and ``ui_header_editor``.
``driving(root, act)`` queues ``act`` with ``after``; it runs on the newest
Toplevel once the window's ``wait_window`` loop is running. Whatever ``act``
does, every Toplevel still open afterwards is destroyed, so the blocked call
always returns: a broken window (a widget ``act`` cannot find, an assertion)
fails the test instead of hanging it. Tk only prints an exception raised in a
callback, so the root's ``report_callback_exception`` records it while the
block runs, and ``driving`` raises ``DialogActError`` from the first one when
the block ends.
"""

import tkinter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import TracebackType


__all__ = ['DialogActError', 'driving']

DRIVER_DELAY_MS = 50


class DialogActError(AssertionError):
    """``act``, or a callback it set off, raised inside the Tk event loop."""


def _newest_toplevel(root: tkinter.Misc) -> tkinter.Toplevel:
    """The most recently created Toplevel child of ``root``."""
    return next(child for child in reversed(root.winfo_children()) if isinstance(child, tkinter.Toplevel))


def _close_toplevels(root: tkinter.Misc) -> None:
    for child in root.winfo_children():
        if isinstance(child, tkinter.Toplevel) and child.winfo_exists():
            child.destroy()


@dataclass(frozen=True)
class _Errors:
    """Exceptions Tk reported from callbacks while the block ran."""

    raised: list[BaseException] = field(default_factory=list)

    def report(self, exc: type[BaseException], value: BaseException, tb: TracebackType | None) -> None:
        del exc, tb
        self.raised.append(value)


@contextmanager
def driving(root: tkinter.Tk, act: Callable[[tkinter.Toplevel], None]) -> Iterator[None]:
    """Run ``act`` on the dialog the block opens, close every Toplevel after it, fail on what it raised."""
    errors = _Errors()

    def driver() -> None:
        try:
            act(_newest_toplevel(root))
        finally:
            _close_toplevels(root)

    vars(root)['report_callback_exception'] = errors.report
    root.after(DRIVER_DELAY_MS, driver)
    try:
        yield
    finally:
        vars(root).pop('report_callback_exception', None)
    if errors.raised:
        raise DialogActError(repr(errors.raised[0])) from errors.raised[0]
