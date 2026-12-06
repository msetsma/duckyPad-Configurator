"""Step 8.5 (B20): calls on daemon threads whose results are applied on the caller's thread, without Tk."""

import gc
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import pytest

from dpconfig.service_layer.background import BackgroundCalls
from dpconfig.service_layer.worker import JobRunner


WAIT_S = 10


class CallFailedError(RuntimeError):
    """What a call raises in the tests."""


@dataclass(frozen=True)
class Gate:
    """A call that ends only when ``open`` is set, whether it has ``started``, and the thread it ran on."""

    open: threading.Event = field(default_factory=threading.Event)
    started: threading.Event = field(default_factory=threading.Event)
    threads: list[threading.Thread] = field(default_factory=list)

    def call(self) -> str:
        self.threads.append(threading.current_thread())
        self.started.set()
        assert self.open.wait(WAIT_S), 'the test never opened the gate'
        return 'result'


@pytest.fixture(autouse=True)
def _collector_on_again() -> Iterator[None]:
    yield
    gc.enable()


def _no_pump() -> None:
    return


def _refused() -> None:
    raise AssertionError('nothing to wait for, so nothing may pump')


def _finish(calls: BackgroundCalls, name: str, pump: Callable[[], object] = _no_pump) -> None:
    calls.finish(name, JobRunner(), pump)


def test_start_returns_at_once_and_the_call_runs_on_a_daemon_thread() -> None:
    gate, calls = Gate(), BackgroundCalls()
    applied: list[object] = []
    calls.start('a', gate.call, applied.append)
    calls.apply_finished()
    assert applied == []
    gate.open.set()
    _finish(calls, 'a')
    assert applied == ['result']
    assert gate.threads[0].daemon
    assert gate.threads[0] is not threading.current_thread()


def test_finish_pumps_while_the_call_runs_and_applies_on_this_thread() -> None:
    gate, calls = Gate(), BackgroundCalls()
    applied: list[tuple[str | None, threading.Thread]] = []
    calls.start('a', gate.call, lambda result: applied.append((result, threading.current_thread())))
    _finish(calls, 'a', gate.open.set)
    assert applied == [('result', threading.current_thread())]


def test_finish_waits_only_for_the_named_call() -> None:
    slow, fast, calls = Gate(), Gate(), BackgroundCalls()
    applied: list[str] = []
    fast.open.set()
    calls.start('slow', slow.call, lambda _result: applied.append('slow'))
    calls.start('fast', fast.call, lambda _result: applied.append('fast'))
    _finish(calls, 'fast')
    assert applied == ['fast']
    slow.open.set()
    _finish(calls, 'slow')
    assert applied == ['fast', 'slow']


def test_a_result_is_applied_once() -> None:
    calls = BackgroundCalls()
    applied: list[object] = []
    calls.start('a', lambda: 1, applied.append)
    _finish(calls, 'a')
    _finish(calls, 'a', _refused)
    calls.apply_finished()
    assert applied == [1]


def test_apply_finished_applies_a_call_that_has_ended() -> None:
    gate, calls = Gate(), BackgroundCalls()
    applied: list[object] = []
    calls.start('a', gate.call, applied.append)
    assert gate.started.wait(WAIT_S)
    assert calls.apply_finished() is False  # still running: nothing applied
    gate.open.set()
    gate.threads[0].join(WAIT_S)
    assert calls.apply_finished() is True
    assert applied == ['result']
    assert calls.apply_finished() is False  # the core sends a new state only when this is True


def test_a_call_that_raises_applies_none(monkeypatch: pytest.MonkeyPatch) -> None:
    raised: list[type[BaseException]] = []
    monkeypatch.setattr(threading, 'excepthook', lambda args: raised.append(args.exc_type))

    def call() -> int:
        raise CallFailedError

    calls = BackgroundCalls()
    applied: list[object] = []
    calls.start('a', call, applied.append)
    _finish(calls, 'a')
    assert applied == [None]
    assert raised == [CallFailedError]


def test_collector_is_off_until_the_last_result_is_applied() -> None:
    calls = BackgroundCalls()
    seen = [gc.isenabled()]
    for name in ('a', 'b'):
        calls.start(name, lambda: 1, lambda _result: None)
        seen.append(gc.isenabled())
    for name in ('a', 'b'):
        _finish(calls, name)
        seen.append(gc.isenabled())
    assert seen == [True, False, False, False, True]


def test_collector_the_app_had_off_stays_off() -> None:
    gc.disable()
    calls = BackgroundCalls()
    calls.start('a', lambda: 1, lambda _result: None)
    _finish(calls, 'a')
    assert not gc.isenabled()
