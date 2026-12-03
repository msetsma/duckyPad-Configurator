"""Run one blocking file or device call on a worker thread while the caller pumps the UI (step 8.3, B11).

``JobRunner.run`` looks like a plain call: it returns the job's result or raises
the very exception the job raised, so the flows and their ``except`` clauses
stay linear and on the caller's (Tk) thread. Meanwhile it pumps and shows the
progress texts the job queued. A job must not touch widgets, dialogs or the
live profiles and settings.
"""

import gc
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from queue import SimpleQueue
from typing import Protocol

from dpconfig.adapters.console_log import console
from dpconfig.adapters.progress_report import ProgressCallback, report_progress


__all__ = ['POLL_S', 'FileJob', 'JobRunner', 'JobRunningError', 'run_here']

POLL_S = 0.05


class FileJob(Protocol):
    """Runs a check of files that can stall on a slow or gone drive; its result or its own exception comes back.

    The rules for a job hold for what it gets: no widget, dialog, live profile or setting, and no state write.
    """

    def __call__[T](self, job: Callable[[], T], /) -> T:
        """The result of ``job()``."""
        ...


def run_here[T](job: Callable[[], T], /) -> T:
    """The plain ``FileJob``: ``job()`` on the caller's thread; ``offload`` puts it on the worker."""
    return job()


class JobRunningError(RuntimeError):
    """A second job was started while one runs; HID calls must never overlap."""


@contextmanager
def _collector_paused() -> Iterator[None]:
    """No automatic cyclic garbage collection in the block.

    The collector runs on whichever thread allocates. On the worker it could
    finalize a closed dialog's Tk variables, and Tk calls belong to the Tk thread.
    """
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


def _show_queued(texts: SimpleQueue[str], show: ProgressCallback | None) -> None:
    while not texts.empty():
        report_progress(show, texts.get())


def _wait_through_ctrl_c(future: Future) -> None:
    try:
        wait([future])
    except KeyboardInterrupt:
        console.info('Ctrl-C: still waiting for the running job')


def _wait_until_done(future: Future) -> None:
    """Wait for the job, however often Ctrl-C comes: a job left behind could overlap the next one on the device."""
    while not future.done():
        _wait_through_ctrl_c(future)


def _run_on_worker[T](
    job: Callable[[ProgressCallback], T], pump: Callable[[], object], show: ProgressCallback | None
) -> T:
    texts: SimpleQueue[str] = SimpleQueue()
    with _collector_paused(), ThreadPoolExecutor(max_workers=1, thread_name_prefix='duckypad-job') as executor:
        future = executor.submit(job, texts.put)
        try:
            while wait([future], POLL_S).not_done:
                _show_queued(texts, show)
                pump()
        finally:
            _wait_until_done(future)
        _show_queued(texts, show)
        return future.result()


class JobRunner:
    """Runs one job at a time, each on its own thread."""

    __slots__ = ('_is_running',)

    def __init__(self) -> None:
        self._is_running = False

    @property
    def is_running(self) -> bool:
        """A job was started and its ``run`` has not ended."""
        return self._is_running

    def run[T](
        self, job: Callable[[ProgressCallback], T], pump: Callable[[], object], show: ProgressCallback | None = None
    ) -> T:
        """The result of ``job(report)``, which runs on a worker thread; ``pump`` and ``show`` run on this one.

        Every text the job reports is shown, in order, before this returns. It never
        returns while the job still runs: when ``pump`` or ``show`` raises, it waits
        for the job, then lets that exception through.
        """
        if self._is_running:
            raise JobRunningError
        self._is_running = True
        try:
            return _run_on_worker(job, pump, show)
        finally:
            self._is_running = False
