"""One core per app-data folder (F2 phase 6.1): an exclusive lock on a file, held for the core's whole life.

A core whose shell crashed or was killed finishes its Save (rule 4 of
docs/f2-new-ui/README.md). A relaunch must not start a second core that writes the
same duckyPad meanwhile, so each core holds an exclusive lock on ``LOCK_NAME`` in the
app-data folder until it ends. The OS drops the lock when the process ends, also
when it crashes or is killed, so no stale lock is ever left behind.

- macOS and Linux: ``fcntl.flock`` with ``LOCK_EX | LOCK_NB`` on the whole file.
- Windows: ``msvcrt.locking`` with ``LK_NBLCK`` on the file's first byte.

Both locks belong to one open of the file: a second open, also in the same process,
cannot take it. The file is never deleted, since a deleted lock file would let two
processes lock two different files of the same name. Python opens it as not
inheritable (PEP 446), so a child process never keeps the lock.

``try_acquire`` never waits. When locking cannot work at all (a file system without
locks, a folder that cannot be written), the core runs without the lock, as before
the lock existed, and logs a warning: a lock that cannot work must not keep the app
from starting.
"""

import errno
import importlib
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, TracebackType


__all__ = ['LOCK_NAME', 'LockCalls', 'SessionLock', 'platform_calls']

LOCK_NAME = 'core.lock'

# The lock is held by another open of the file: flock's EWOULDBLOCK (EAGAIN), msvcrt's EACCES or EDEADLOCK.
_BUSY = frozenset({errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES, errno.EDEADLK})

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LockCalls:
    """The calls on the open lock file; each raises ``OSError``, with an errno in ``_BUSY`` when another holds it."""

    lock: Callable[[int], object]
    unlock: Callable[[int], object]


def _flock_calls(flock: Callable[[int, int], object], exclusive: int, unlock: int) -> LockCalls:
    return LockCalls(lock=lambda fd: flock(fd, exclusive), unlock=lambda fd: flock(fd, unlock))


def _locking_calls(locking: Callable[[int, int, int], object], lock: int, unlock: int) -> LockCalls:
    """``msvcrt.locking`` locks from the file position: always the first byte."""

    def first_byte(fd: int, mode: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        locking(fd, mode, 1)

    return LockCalls(lock=lambda fd: first_byte(fd, lock), unlock=lambda fd: first_byte(fd, unlock))


def _msvcrt() -> ModuleType:
    """``msvcrt``, imported when used: it exists only on Windows."""
    return importlib.import_module('msvcrt')


def _fcntl() -> ModuleType:
    """``fcntl``, imported when used: it exists only on macOS and Linux."""
    return importlib.import_module('fcntl')


def platform_calls(platform: str = sys.platform) -> LockCalls:
    """The lock calls of ``platform``: ``msvcrt.locking`` on Windows, else ``fcntl.flock``."""
    if platform == 'win32':
        msvcrt = _msvcrt()
        return _locking_calls(msvcrt.locking, msvcrt.LK_NBLCK, msvcrt.LK_UNLCK)
    fcntl = _fcntl()
    return _flock_calls(fcntl.flock, fcntl.LOCK_EX | fcntl.LOCK_NB, fcntl.LOCK_UN)


class SessionLock:
    """The exclusive lock on the file ``path``. Leaving it as a context manager releases the lock.

    ``calls`` default to this OS's (``platform_calls``).
    """

    def __init__(self, path: Path, calls: LockCalls | None = None) -> None:
        self._path = path
        self._calls = calls or platform_calls()
        self._fd: int | None = None
        self._held = False
        self._unlocked = False  # locking cannot work here: the core runs without the lock

    def try_acquire(self) -> bool:
        """Take the lock without waiting. True when this process holds it (or runs without it); False while another holds it."""
        if self._held or self._unlocked:
            return True
        fd = self._open()
        if fd is None:
            return True
        try:
            self._calls.lock(fd)
        except OSError as e:
            if e.errno in _BUSY:
                return False
            self._run_unlocked(e)
            return True
        self._held = True
        return True

    def _open(self) -> int | None:
        """The open lock file, or None when it cannot be opened: then the core runs without the lock.

        An open that fails is never "another core holds the lock", whatever its errno (``EACCES`` for a read-only
        file is also in ``_BUSY``): only the lock call says that.
        """
        if self._fd is None:
            try:
                self._fd = os.open(self._path, os.O_RDWR | os.O_CREAT, 0o644)
            except OSError as e:
                self._run_unlocked(e)
        return self._fd

    def _run_unlocked(self, error: OSError) -> None:
        _logger.warning('running without the one-core lock (%s): %s', self._path, error)
        self._unlocked = True
        self._close()

    def release(self) -> None:
        """Drop the lock and close the file; nothing when this process holds no lock."""
        if self._held and self._fd is not None:
            try:
                self._calls.unlock(self._fd)
            except OSError as e:
                _logger.warning('could not unlock %s, closing it instead: %s', self._path, e)
        self._held = False
        self._close()

    def _close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def __enter__(self) -> 'SessionLock':
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self.release()
