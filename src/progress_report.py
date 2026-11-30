"""Progress reporting for long device and sync operations, without Tk.

Device code takes an optional ``ProgressCallback``. The GUI passes one that
shows the text in its status line and runs ``root.update()``; tests and scripts
pass a recorder or nothing.
"""

from collections.abc import Callable


__all__ = ['ProgressCallback', 'report_progress']

ProgressCallback = Callable[[str], None]


def report_progress(progress: ProgressCallback | None, text: str) -> None:
    """Send ``text`` to ``progress``; do nothing when there is no callback."""
    if progress is not None:
        progress(text)
