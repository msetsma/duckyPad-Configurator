"""One long operation at a time: the gate around Connect, Save, Import and Export (step 8.1, B11).

These four pump Tk (``root.update()``) or open dialogs while they work, so a
click could start another one or edit the model halfway. ``AppState.operation``
holds the running one's name: ``run_exclusive`` refuses a second one, and the
widget callbacks go through ``unless_busy``. Tk-free; the input lock comes in
as a context manager.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from functools import wraps

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.tk.app_state import AppState


__all__ = ['is_busy', 'run_exclusive', 'unless_busy']


def is_busy(state: AppState) -> bool:
    """A Connect, Save, Import or Export is running."""
    return state.operation is not None


def run_exclusive(
    state: AppState, name: str, action: Callable[[], object], lock: Callable[[], AbstractContextManager[object]]
) -> None:
    """Run ``action`` under ``lock``, or do nothing (one console line) while another operation runs.

    The gate closes before the lock is taken and opens after it is released, also on an exception.
    """
    if state.operation is not None:
        console.info('%s ignored: %s is still running', name, state.operation)
        return
    state.operation = name
    try:
        with lock():
            action()
    finally:
        state.operation = None


def unless_busy(callback: Callable[..., object], busy: Callable[[], bool]) -> Callable[..., object]:
    """``callback`` that does nothing while ``busy()``; it keeps its name, which the widget snapshots record."""

    @wraps(callback)
    def guarded(*args: object) -> object:
        return None if busy() else callback(*args)

    return guarded
