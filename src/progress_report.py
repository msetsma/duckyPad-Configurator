"""Progress reporting for long device and sync operations, without Tk.

Device code takes an optional ``ProgressCallback``. The GUI passes one that
shows the text in its status line and runs ``root.update()``; tests and scripts
pass a recorder or nothing.
"""

from collections.abc import Callable
from typing import Protocol


__all__ = ['ProgressCallback', 'StatusVar', 'UiPump', 'report_progress', 'ui_print']

ProgressCallback = Callable[[str], None]


def report_progress(progress: ProgressCallback | None, text: str) -> None:
    """Send ``text`` to ``progress``; do nothing when there is no callback."""
    if progress is not None:
        progress(text)


class StatusVar(Protocol):
    """The status ``StringVar`` ``ui_print`` writes to."""

    def set(self, value: str, /) -> None: ...


class UiPump(Protocol):
    """The Tk root ``ui_print`` pumps after each write."""

    def update(self) -> None: ...


def ui_print(text: object, tk_root_obj: UiPump | None, ui_text_obj: StatusVar | None) -> None:
    """Show ``str(text)`` in the status line and pump Tk; do nothing when either is None."""
    if tk_root_obj is None or ui_text_obj is None:
        return
    ui_text_obj.set(str(text))
    tk_root_obj.update()
