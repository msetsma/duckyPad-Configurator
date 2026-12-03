"""What a request to close the window does, without Tk (from ``ui_input_lock.guard_close``, F2 preparation slice 3)."""

from collections.abc import Callable
from dataclasses import dataclass

from dpconfig.adapters.console_log import console


__all__ = ['CLOSE_TEXT', 'CLOSE_TITLE', 'UNSAVED_TEXT', 'UNSAVED_TITLE', 'CloseGuard', 'CloseWindow', 'close_handler']

CLOSE_TITLE = 'Still working'
CLOSE_TEXT = (
    'Closing now can leave the duckyPad or a file half written. Changes that are not saved are lost.\n\nClose anyway?'
)
UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = 'Some changes are not saved.\n\nClose without saving?'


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


@dataclass(frozen=True)
class CloseWindow:
    """The window's side: ``destroy`` closes it, ``bell`` beeps, ``hold`` takes the input lock back after a question."""

    destroy: Callable[[], object]
    bell: Callable[[], object]
    hold: Callable[[], object]


def _refuse_close(window: CloseWindow, reason: str) -> None:
    window.bell()
    console.info('close ignored: %s', reason)


def _close_idle(window: CloseWindow, guard: CloseGuard, ask: Callable[[str, str], bool]) -> None:
    """Close the window, after the question when there are unsaved changes (B40)."""
    is_unsaved = True  # also when the check raises: Yes must always close the window
    try:
        is_unsaved = guard.has_unsaved_changes()
    finally:
        if not is_unsaved or ask(UNSAVED_TITLE, UNSAVED_TEXT):
            window.destroy()


def close_handler(window: CloseWindow, guard: CloseGuard) -> Callable[[], None]:
    """The handler of every request to close the window.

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
            window.hold()

    def close() -> None:
        if open_questions:
            _refuse_close(window, 'the close question is open')
        elif not guard.is_busy():
            _close_idle(window, guard, ask)
        elif guard.is_job_running():
            ask_to_end()
        else:
            _refuse_close(window, 'an operation is still running')

    return close
