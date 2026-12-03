"""F2 preparation slice 3: the close decision over a window of records (the Tk side is ``ui/test_close_guard.py``)."""

from collections.abc import Callable

import pytest

from dpconfig.service_layer.close_flow import CLOSE_TITLE, UNSAVED_TITLE, CloseGuard, CloseWindow, close_handler


def _record(calls: list[str], name: str) -> Callable[[], None]:
    return lambda: calls.append(name)


def _handler(calls: list[str], running: set[str], *, answer: bool) -> Callable[[], None]:
    def ask(title: str, text: str) -> bool:
        del text
        calls.append(title)
        return answer

    window = CloseWindow(destroy=_record(calls, 'destroy'), bell=_record(calls, 'bell'), hold=_record(calls, 'hold'))
    guard = CloseGuard(
        is_busy=lambda: 'operation' in running,
        is_job_running=lambda: 'job' in running,
        has_unsaved_changes=lambda: 'unsaved' in running,
        ask=ask,
        end_process=_record(calls, 'end'),
    )
    return close_handler(window, guard)


@pytest.mark.parametrize(
    ('running', 'answer', 'expected'),
    [
        (set(), False, ['destroy']),
        ({'unsaved'}, False, [UNSAVED_TITLE]),
        ({'unsaved'}, True, [UNSAVED_TITLE, 'destroy']),
        ({'operation', 'unsaved'}, True, ['bell']),
        ({'operation', 'job'}, False, [CLOSE_TITLE, 'hold']),
        ({'operation', 'job'}, True, [CLOSE_TITLE, 'end', 'hold']),
    ],
)
def test_close_decision(running: set[str], answer: bool, expected: list[str]) -> None:
    calls: list[str] = []
    _handler(calls, running, answer=answer)()
    assert calls == expected
