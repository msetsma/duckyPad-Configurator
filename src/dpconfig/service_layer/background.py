"""Calls that run on daemon threads while the app goes on; the flow thread applies their results (step 8.5, B20).

``start`` is for the startup network calls and "Fetch Latest": the window does
not wait for them, closing the app ends them, and they may run next to a ``worker.JobRunner`` job.
A call must not touch widgets, the model, a setting or a HID device. Its result
reaches the app only when the flow thread calls ``apply_finished`` (the core's
idle tick) or ``finish`` (Save and Export). Every method belongs to the flow thread.
"""

import gc
from collections.abc import Callable
from dataclasses import dataclass
from threading import Thread

from dpconfig.service_layer.worker import JobRunner


__all__ = ['BackgroundCalls']


@dataclass(frozen=True)
class _Pending:
    """A started call: its thread, and what applies its result on the flow thread."""

    name: str
    thread: Thread
    apply: Callable[[], object]


class BackgroundCalls:
    """The calls whose results are not applied yet.

    The cyclic garbage collector is off while there are any, for the reason in
    ``worker._collector_paused``: on their threads it could run finalizers of the flow thread's objects.
    ``JobRunner`` leaves it off then, and results are never applied inside a job.
    """

    __slots__ = ('_pending', '_resume_collector')

    def __init__(self) -> None:
        self._pending: tuple[_Pending, ...] = ()
        self._resume_collector = False

    def start[T](self, name: str, call: Callable[[], T], apply: Callable[[T | None], object]) -> None:
        """Run ``call`` on a daemon thread; ``apply`` gets its result later, or None when it raised.

        An exception goes to ``threading.excepthook``, which prints it.
        """
        results: list[T] = []
        thread = Thread(target=lambda: results.append(call()), name=f'duckypad-{name}', daemon=True)
        if not self._pending:
            self._resume_collector = gc.isenabled()
            gc.disable()
        self._pending = (*self._pending, _Pending(name, thread, lambda: apply(results[0] if results else None)))
        thread.start()

    def apply_finished(self) -> bool:
        """Apply the result of every call that has ended, in start order; returns at once, True when it applied any."""
        finished = [pending for pending in self._pending if not pending.thread.is_alive()]
        self._apply(finished)
        return bool(finished)

    def is_running(self, name: str) -> bool:
        """The call ``name`` was started and has not ended."""
        return any(pending.name == name and pending.thread.is_alive() for pending in self._pending)

    def finish(self, name: str, jobs: JobRunner, pump: Callable[[], object]) -> None:
        """Wait for every call ``name`` while ``pump`` runs, then apply their results; nothing when applied before."""
        waiting = [pending for pending in self._pending if pending.name == name]
        for pending in waiting:
            thread = pending.thread
            jobs.run(lambda _report, thread=thread: thread.join(), pump)
        self._apply(waiting)

    def _apply(self, finished: list[_Pending]) -> None:
        if not finished:
            return
        self._pending = tuple(pending for pending in self._pending if pending not in finished)
        if not self._pending and self._resume_collector:
            gc.enable()
        for pending in finished:
            pending.apply()
