"""F2 phase 6.1: the lock that keeps one core per app-data folder (``session_lock``).

The real lock of this OS is tested for real: a second open of the file in this
process, and another process that holds it until it ends or is killed. The other
OS's branch runs over a fake ``fcntl`` or ``msvcrt`` module put in ``sys.modules``,
so Windows checks the POSIX calls and the POSIX runners check the Windows calls.
"""

import errno
import logging
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from src_paths import SRC

from dpconfig.adapters import session_lock
from dpconfig.adapters.session_lock import LockCalls, SessionLock


TIMEOUT_S = 30
HOLDER = Path(__file__).with_name('lock_holder.py')
LOCK_EX, LOCK_NB, LOCK_UN = 2, 4, 8
LK_UNLCK, LK_NBLCK = 0, 2


@pytest.fixture
def lock_path(tmp_path: Path) -> Path:
    return tmp_path / session_lock.LOCK_NAME


@pytest.fixture
def holder(lock_path: Path) -> Iterator[subprocess.Popen[bytes]]:
    """Another process that holds the lock on ``lock_path`` until end of file on its stdin."""
    proc = subprocess.Popen(
        [sys.executable, str(HOLDER), str(lock_path)],
        cwd=SRC,
        env={**os.environ, 'PYTHONPATH': str(SRC)},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert proc.stdout is not None
    assert proc.stdout.readline().strip() == b'held'
    yield proc
    if proc.poll() is None:
        proc.kill()
    proc.wait(TIMEOUT_S)


def _taken_within(lock: SessionLock, seconds: float) -> bool:
    """Try ``lock`` until it is taken; the OS may drop a dead process's lock a moment after it ended."""
    deadline = time.monotonic() + seconds
    while not lock.try_acquire():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def test_a_second_open_of_the_file_is_busy_until_the_first_lock_is_released(lock_path: Path) -> None:
    first, second = SessionLock(lock_path), SessionLock(lock_path)
    assert first.try_acquire()
    assert not second.try_acquire()
    assert not second.try_acquire()  # a retry on the same file stays busy
    first.release()
    assert second.try_acquire()
    second.release()
    assert lock_path.exists()  # the file stays: deleting it would let two cores lock two files


def test_the_context_manager_releases_the_lock(lock_path: Path) -> None:
    with SessionLock(lock_path) as lock:
        assert lock.try_acquire()
        assert lock.try_acquire()  # held already: still True
    with SessionLock(lock_path) as again:
        assert again.try_acquire()


def test_another_process_holds_the_lock_until_it_ends(lock_path: Path, holder: subprocess.Popen[bytes]) -> None:
    with SessionLock(lock_path) as lock:
        assert not lock.try_acquire()
        assert holder.stdin is not None
        holder.stdin.close()
        assert holder.wait(TIMEOUT_S) == 0
        assert _taken_within(lock, TIMEOUT_S)


def test_a_killed_process_leaves_no_stale_lock(lock_path: Path, holder: subprocess.Popen[bytes]) -> None:
    with SessionLock(lock_path) as lock:
        assert not lock.try_acquire()
        holder.kill()
        holder.wait(TIMEOUT_S)
        assert _taken_within(lock, TIMEOUT_S)


def test_a_process_started_while_the_lock_is_held_finds_it_busy(lock_path: Path) -> None:
    with SessionLock(lock_path) as lock:
        assert lock.try_acquire()
        done = subprocess.run(
            [sys.executable, str(HOLDER), str(lock_path)],
            cwd=SRC,
            env={**os.environ, 'PYTHONPATH': str(SRC)},
            input=b'',
            capture_output=True,
            timeout=TIMEOUT_S,
            check=True,
        )
    assert done.stdout.strip() == b'busy'


class _FakeFcntl(SimpleNamespace):
    """``fcntl`` as the POSIX branch calls it: records each ``flock``; busy while ``busy`` is set."""

    def __init__(self) -> None:
        super().__init__(LOCK_EX=LOCK_EX, LOCK_NB=LOCK_NB, LOCK_UN=LOCK_UN)
        self.calls: list[int] = []
        self.busy = False

    def flock(self, fd: int, operation: int) -> None:
        assert isinstance(fd, int)
        self.calls.append(operation)
        if operation & LOCK_EX and self.busy:
            raise BlockingIOError(errno.EWOULDBLOCK, 'Resource temporarily unavailable')


class _FakeMsvcrt(SimpleNamespace):
    """``msvcrt`` as the Windows branch calls it: records each ``locking`` with the file position."""

    def __init__(self) -> None:
        super().__init__(LK_NBLCK=LK_NBLCK, LK_UNLCK=LK_UNLCK)
        self.calls: list[tuple[int, int, int]] = []
        self.busy = False

    def locking(self, fd: int, mode: int, nbytes: int) -> None:
        self.calls.append((mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)))
        if mode == LK_NBLCK and self.busy:
            raise PermissionError(errno.EACCES, 'Permission denied')


def test_the_posix_branch_locks_the_whole_file_with_flock_and_never_waits(
    lock_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeFcntl()
    monkeypatch.setitem(sys.modules, 'fcntl', fake)
    lock = SessionLock(lock_path, session_lock.platform_calls('linux'))
    fake.busy = True
    assert not lock.try_acquire()
    fake.busy = False
    assert lock.try_acquire()
    lock.release()
    assert fake.calls == [LOCK_EX | LOCK_NB, LOCK_EX | LOCK_NB, LOCK_UN]


def test_macos_takes_the_posix_branch(lock_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeFcntl()
    monkeypatch.setitem(sys.modules, 'fcntl', fake)
    with SessionLock(lock_path, session_lock.platform_calls('darwin')) as lock:
        assert lock.try_acquire()
    assert fake.calls == [LOCK_EX | LOCK_NB, LOCK_UN]


def test_the_windows_branch_locks_the_first_byte_with_msvcrt_and_never_waits(
    lock_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeMsvcrt()
    monkeypatch.setitem(sys.modules, 'msvcrt', fake)
    lock = SessionLock(lock_path, session_lock.platform_calls('win32'))
    fake.busy = True
    assert not lock.try_acquire()
    fake.busy = False
    assert lock.try_acquire()
    lock.release()
    assert fake.calls == [(LK_NBLCK, 1, 0), (LK_NBLCK, 1, 0), (LK_UNLCK, 1, 0)]


@pytest.mark.parametrize('code', [errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES, errno.EDEADLK])
def test_each_busy_errno_means_another_core(lock_path: Path, code: int) -> None:
    def lock(fd: int) -> None:
        del fd
        raise OSError(code, os.strerror(code))

    assert not SessionLock(lock_path, LockCalls(lock=lock, unlock=lambda fd: None)).try_acquire()


def test_a_lock_that_cannot_work_runs_unlocked_and_warns(lock_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    unlocks: list[int] = []

    def lock(fd: int) -> None:
        del fd
        raise OSError(errno.ENOLCK, 'No locks available')

    with caplog.at_level(logging.WARNING, logger=session_lock.__name__):
        broken = SessionLock(lock_path, LockCalls(lock=lock, unlock=unlocks.append))
        assert broken.try_acquire()
        assert broken.try_acquire()  # no second try, no second warning
    broken.release()
    assert unlocks == []  # nothing was locked
    assert len(caplog.records) == 1
    assert 'without the one-core lock' in caplog.text
    with SessionLock(lock_path) as real:  # the broken lock's file is closed: the real lock is free
        assert real.try_acquire()


def test_a_lock_file_that_cannot_be_opened_runs_unlocked_and_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=session_lock.__name__):
        assert SessionLock(tmp_path / 'missing' / session_lock.LOCK_NAME).try_acquire()
    assert 'without the one-core lock' in caplog.text


def test_a_lock_file_refused_with_permission_denied_is_not_another_core(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A folder in the lock file's place: Windows refuses the open with EACCES, which the lock call uses for busy."""
    path = tmp_path / session_lock.LOCK_NAME
    path.mkdir()
    with caplog.at_level(logging.WARNING, logger=session_lock.__name__):
        assert SessionLock(path).try_acquire()
    assert 'without the one-core lock' in caplog.text


def test_a_failed_unlock_still_closes_the_file(lock_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    def unlock(fd: int) -> None:
        del fd
        raise OSError(errno.EBADF, 'Bad file descriptor')

    calls = session_lock.platform_calls()
    lock = SessionLock(lock_path, LockCalls(lock=calls.lock, unlock=unlock))
    assert lock.try_acquire()
    with caplog.at_level(logging.WARNING, logger=session_lock.__name__):
        lock.release()
    assert 'could not unlock' in caplog.text
    with SessionLock(lock_path) as again:  # closing the file dropped the lock
        assert again.try_acquire()


def test_release_without_a_lock_does_nothing(lock_path: Path) -> None:
    lock = SessionLock(lock_path)
    lock.release()
    assert not lock_path.exists()
