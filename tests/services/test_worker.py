"""Step 8.3 (B11): one job at a time on a worker thread while the caller pumps, without Tk."""

import gc
import threading
import weakref
from collections.abc import Callable
from concurrent.futures import Future

import pytest

from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.service_layer import worker
from dpconfig.service_layer.worker import JobRunner, JobRunningError


JOB_WAIT_S = 10


class JobFailedError(OSError):
    """What a job raises in the tests."""


class PumpFailedError(RuntimeError):
    """What a pump or a ``show`` raises in the tests."""


class Cycle:
    """An object only the cyclic collector can free."""

    def __init__(self) -> None:
        self.me = self


def _no_pump() -> None:
    return


def _until(event: threading.Event) -> None:
    assert event.wait(JOB_WAIT_S), 'the other thread never got there'


def test_job_runs_on_another_thread_and_returns_its_result() -> None:
    threads: list[threading.Thread] = []

    def job(report: ProgressCallback) -> str:
        del report
        threads.append(threading.current_thread())
        return 'result'

    assert JobRunner().run(job, _no_pump) == 'result'
    assert threads[0] is not threading.current_thread()
    assert not threads[0].is_alive()
    assert not threads[0].daemon


def test_the_jobs_own_exception_object_is_raised() -> None:
    error = JobFailedError('disk')

    def job(report: ProgressCallback) -> None:
        del report
        raise error

    runner = JobRunner()
    with pytest.raises(JobFailedError) as caught:
        runner.run(job, _no_pump)
    assert caught.value is error
    assert not runner.is_running


def test_a_timeout_error_of_the_job_is_not_taken_for_a_running_job() -> None:
    def job(report: ProgressCallback) -> None:
        del report
        raise TimeoutError

    with pytest.raises(TimeoutError):
        JobRunner().run(job, _no_pump)


def test_pump_runs_on_the_callers_thread_while_the_job_runs() -> None:
    runner = JobRunner()
    pumped = threading.Event()
    seen: list[tuple[bool, bool]] = []

    def pump() -> None:
        seen.append((threading.current_thread() is threading.main_thread(), runner.is_running))
        pumped.set()

    runner.run(lambda _report: _until(pumped), pump)
    assert set(seen) == {(True, True)}
    assert not runner.is_running


def test_progress_is_shown_in_order_on_the_callers_thread_before_run_returns() -> None:
    shown: list[tuple[str, bool]] = []
    first_shown = threading.Event()

    def show(text: str) -> None:
        shown.append((text, threading.current_thread() is threading.main_thread()))
        first_shown.set()

    def job(report: ProgressCallback) -> None:
        report('during')
        _until(first_shown)
        for number in range(3):
            report(f'late {number}')

    JobRunner().run(job, _no_pump, show)
    assert shown == [(text, True) for text in ('during', 'late 0', 'late 1', 'late 2')]


def test_progress_reported_before_a_failure_is_shown_too() -> None:
    shown: list[str] = []

    def job(report: ProgressCallback) -> None:
        report('last file')
        raise JobFailedError

    with pytest.raises(JobFailedError):
        JobRunner().run(job, _no_pump, shown.append)
    assert shown == ['last file']


def test_progress_without_a_show_is_dropped() -> None:
    JobRunner().run(lambda report: report('text'), _no_pump)


def _raise_from_pump(release: threading.Event) -> tuple[Callable[[], None], Callable[[str], None]]:
    def pump() -> None:
        release.set()
        raise PumpFailedError

    return pump, lambda _text: None


def _raise_from_show(release: threading.Event) -> tuple[Callable[[], None], Callable[[str], None]]:
    def show(text: str) -> None:
        release.set()
        raise PumpFailedError(text)

    return _no_pump, show


@pytest.mark.parametrize('make', [_raise_from_pump, _raise_from_show])
def test_a_failing_pump_or_show_still_waits_for_the_job(
    make: Callable[[threading.Event], tuple[Callable[[], None], Callable[[str], None]]],
) -> None:
    release = threading.Event()
    finished: list[bool] = []
    pump, show = make(release)

    def job(report: ProgressCallback) -> None:
        report('text')
        _until(release)
        threading.Event().wait(0.1)
        finished.append(True)

    runner = JobRunner()
    with pytest.raises(PumpFailedError):
        runner.run(job, pump, show)
    assert finished == [True]
    assert not runner.is_running
    assert runner.run(lambda _report: 1, _no_pump) == 1


def test_ctrl_c_twice_still_waits_for_the_job(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The second one comes while the first one waits; a job left behind could overlap the next one."""
    release = threading.Event()
    finished: list[bool] = []
    real_wait = worker.wait

    def wait(futures: list[Future], timeout: float | None = None) -> object:
        if timeout is None and not release.is_set():
            release.set()
            raise KeyboardInterrupt
        return real_wait(futures, timeout)

    def pump() -> None:
        raise KeyboardInterrupt

    def job(report: ProgressCallback) -> None:
        del report
        _until(release)
        threading.Event().wait(0.1)
        finished.append(gc.isenabled())

    monkeypatch.setattr(worker, 'wait', wait)
    with pytest.raises(KeyboardInterrupt):
        JobRunner().run(job, pump)
    assert finished == [False]
    assert capsys.readouterr().out == 'Ctrl-C: still waiting for the running job\n'


def test_a_second_job_is_refused_while_one_runs() -> None:
    runner = JobRunner()
    refused = threading.Event()
    ran: list[bool] = []

    def pump() -> None:
        with pytest.raises(JobRunningError):
            runner.run(lambda _report: ran.append(True), _no_pump)
        assert runner.is_running
        refused.set()

    runner.run(lambda _report: _until(refused), pump)
    assert ran == []


def test_the_worker_never_runs_the_cyclic_collector() -> None:
    """It would finalize closed dialogs' Tk variables, with Tk calls, off the Tk thread."""
    freed: list[threading.Thread] = []
    assert gc.isenabled()

    def job(report: ProgressCallback) -> int:
        del report
        return len([[number] for number in range(200_000)])

    gc.collect()  # before the cycle: it must stay young, or no automatic run looks at it
    cycle = Cycle()
    finalizer = weakref.finalize(cycle, lambda: freed.append(threading.current_thread()))
    del cycle
    JobRunner().run(job, _no_pump)
    assert freed == []
    assert finalizer.alive
    assert gc.isenabled()
    gc.collect()
    assert freed == [threading.current_thread()]


def test_a_collector_that_was_off_stays_off() -> None:
    gc.disable()
    try:
        JobRunner().run(lambda _report: None, _no_pump)
        assert not gc.isenabled()
    finally:
        gc.enable()
