"""Write a line to the GUI's status label and pump Tk, without importing Tk.

Moved from ``dpconfig.adapters.progress_report`` in step L5a.
"""

from typing import Protocol


__all__ = ['StatusVar', 'UiPump', 'ui_print']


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
