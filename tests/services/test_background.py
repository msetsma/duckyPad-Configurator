"""Step 8.5 (B20): calls on daemon threads whose results are applied on the caller's thread."""

import threading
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


def _finish(calls: BackgroundCalls, name: str) -> None:
    calls.finish(name, JobRunner())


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


def test_finish_waits_for_the_running_call_and_applies_on_this_thread() -> None:
    gate, calls = Gate(), BackgroundCalls()
    applied: list[tuple[str | None, threading.Thread]] = []
    calls.start('a', gate.call, lambda result: applied.append((result, threading.current_thread())))
    assert gate.started.wait(WAIT_S)
    opener = threading.Timer(0.05, gate.open.set)
    opener.start()
    _finish(calls, 'a')
    opener.join(WAIT_S)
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
    _finish(calls, 'a')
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
