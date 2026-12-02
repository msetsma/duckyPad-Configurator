"""Open every Tk window a test makes at ``DUCKYPAD_TEST_WINDOW_POS``.

Set it to a Tk position such as ``+-1400+-300`` to open the test windows
there, e.g. on a second monitor, instead of where the window manager puts
them. It covers the GUI's root window and every ``Toplevel`` (the device and
export pickers, the header editor), in the pytest process
(``tests/ui/conftest.py``) and in the runner subprocesses. The position is
not recorded, so snapshots and other results are the same with or without it.
"""

import os
import tkinter
from collections.abc import Callable, Mapping
from typing import Any


__all__ = ['WINDOW_POSITION_ENV', 'place_new_windows']

WINDOW_POSITION_ENV = 'DUCKYPAD_TEST_WINDOW_POS'

_PLACED_MARK = '_duckypad_test_placed'
# The constructor's name, set with setattr: Tk's typed __init__ does not take a plain function.
_INIT = '__init__'


def place_new_windows(environ: Mapping[str, str] = os.environ) -> None:
    """Make each later ``Tk`` and ``Toplevel`` open at the position in ``environ``; no-op when unset.

    The constructors are wrapped in place, so modules that imported the
    classes before this call are covered too. ``wm_geometry`` sets the
    position only, so the size a window asks for with ``geometry`` stays its
    own. Calling it again does not wrap twice.
    """
    position = environ.get(WINDOW_POSITION_ENV)
    if not position:
        return
    for window_class in (tkinter.Tk, tkinter.Toplevel):
        if not getattr(window_class.__init__, _PLACED_MARK, False):
            setattr(window_class, _INIT, _placing_init(window_class.__init__, position))


def _placing_init(original: Callable[..., None], position: str) -> Callable[..., None]:
    def init(window: tkinter.Wm, *args: Any, **kwargs: Any) -> None:
        original(window, *args, **kwargs)
        window.wm_geometry(position)

    setattr(init, _PLACED_MARK, True)
    return init
