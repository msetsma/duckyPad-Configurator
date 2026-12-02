"""Step 8.1 (B11): the gate that lets one long operation run at a time, without Tk."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

import pytest

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.entrypoints.tk.operation import is_busy, run_exclusive, unless_busy
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session


Lock = Callable[[], AbstractContextManager[object]]
Seen = list[tuple[str, str | None]]


class OperationFailedError(RuntimeError):
    """What an action or a lock raises in the tests."""


@pytest.fixture
def state() -> AppState:
    session = Session(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[],
        root_path='',
        skipped_on_load=SkippedOnLoad(),
    )
    return AppState(session=session)


def _recording_lock(state: AppState, seen: Seen) -> Lock:
    """A lock that notes the gate when it is made, taken and released."""

    @contextmanager
    def locked() -> Iterator[None]:
        seen.append(('enter', state.operation))
        try:
            yield
        finally:
            seen.append(('exit', state.operation))

    def make() -> AbstractContextManager[None]:
        seen.append(('make', state.operation))
        return locked()

    return make


@contextmanager
def _failing_lock(where: str) -> Iterator[None]:
    """A lock that raises when it is taken (``enter``) or when it is released (``exit``)."""
    if where == 'enter':
        raise OperationFailedError(where)
    yield
    raise OperationFailedError(where)


def test_gate_is_closed_around_the_lock_and_the_action(state: AppState) -> None:
    seen: Seen = []
    assert not is_busy(state)
    run_exclusive(state, 'Save', lambda: seen.append(('action', state.operation)), _recording_lock(state, seen))
    assert seen == [('make', 'Save'), ('enter', 'Save'), ('action', 'Save'), ('exit', 'Save')]
    assert not is_busy(state)


def test_gate_opens_and_the_lock_is_released_when_the_action_raises(state: AppState) -> None:
    seen: Seen = []

    def fail() -> None:
        raise OperationFailedError('action')

    with pytest.raises(OperationFailedError, match='action'):
        run_exclusive(state, 'Save', fail, _recording_lock(state, seen))
    assert seen == [('make', 'Save'), ('enter', 'Save'), ('exit', 'Save')]
    assert not is_busy(state)


@pytest.mark.parametrize(('where', 'ran'), [('enter', []), ('exit', ['Save'])])
def test_gate_opens_when_the_lock_raises(state: AppState, where: str, ran: list[str]) -> None:
    calls: list[str | None] = []
    with pytest.raises(OperationFailedError, match=where):
        run_exclusive(state, 'Save', lambda: calls.append(state.operation), lambda: _failing_lock(where))
    assert calls == ran
    assert not is_busy(state)
    run_exclusive(state, 'Import', lambda: calls.append(state.operation), _recording_lock(state, []))
    assert calls == [*ran, 'Import']


def test_nested_operation_is_refused_with_one_console_line(state: AppState, capsys: pytest.CaptureFixture[str]) -> None:
    outer: Seen = []
    inner: Seen = []
    after_inner: list[str | None] = []

    def nested_connect() -> None:
        run_exclusive(state, 'Connect', lambda: inner.append(('action', None)), _recording_lock(state, inner))
        after_inner.append(state.operation)

    run_exclusive(state, 'Save', nested_connect, _recording_lock(state, outer))
    assert inner == []
    assert after_inner == ['Save']
    assert capsys.readouterr().out == 'Connect ignored: Save is still running\n'
    assert not is_busy(state)


def test_unless_busy_passes_arguments_and_result_and_keeps_the_name() -> None:
    def save_click(*args: object) -> object:
        return args

    guarded = unless_busy(save_click, lambda: False)
    assert guarded('event', 2) == ('event', 2)
    assert vars(guarded)['__wrapped__'] is save_click
    assert getattr(guarded, '__name__', None) == 'save_click'


def test_unless_busy_does_nothing_while_busy() -> None:
    calls: list[object] = []

    def click(event: object) -> str:
        calls.append(event)
        return 'ran'

    assert unless_busy(click, lambda: True)('event') is None
    assert calls == []
