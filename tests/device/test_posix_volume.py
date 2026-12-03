"""posix_volume: the Pro's drive flush on macOS and Linux (B174).

Fakes stand in for the system calls, so this runs on every OS. The tests of the real
calls sync the disk of a temp folder: no test unmounts anything or touches a USB drive.
"""

import errno
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event, Thread, current_thread
from types import SimpleNamespace

import pytest

from dpconfig.adapters import posix_volume
from dpconfig.adapters.posix_volume import POSIX_CALLS, VolumeCalls


ROOT = '/media/me/DP24_1A2B'
ROOT_FD = 7
WAIT_S = 20
FULL_FLUSH = ['open', 'is_mounted', 'sync', 'is_read_only', 'close']
posix_only = pytest.mark.skipif(sys.platform == 'win32', reason='macOS and Linux calls')


@dataclass(frozen=True)
class FakeVolume:
    """Records each call; ``errors`` maps a call to the errno it fails with."""

    errors: dict[str, int] = field(default_factory=dict)
    is_mounted: bool = True
    is_read_only: bool = False
    log: list[str] = field(default_factory=list)

    def _call[T](self, name: str, argument: object, result: T) -> T:
        assert argument == (ROOT if name in {'open', 'is_mounted'} else ROOT_FD)
        self.log.append(name)
        if name in self.errors:
            raise OSError(self.errors[name], name)
        return result

    def calls(self) -> VolumeCalls:
        return VolumeCalls(
            open_root=lambda path: self._call('open', path, ROOT_FD),
            is_mounted=lambda path: self._call('is_mounted', path, self.is_mounted),
            is_read_only=lambda fd: self._call('is_read_only', fd, self.is_read_only),
            sync=lambda fd: self._call('sync', fd, None),
            close=lambda fd: self._call('close', fd, None),
        )


def test_flushes_the_mounted_drive_and_closes_it() -> None:
    volume = FakeVolume()
    assert posix_volume.flush(ROOT, WAIT_S, volume.calls()) is True
    assert volume.log == FULL_FLUSH


@pytest.mark.parametrize('call', ['open', 'sync'])
@pytest.mark.parametrize('code', [errno.ENOSYS, errno.EINVAL, errno.EPERM, errno.EACCES])
def test_a_refused_flush_is_no_failed_one(call: str, code: int) -> None:
    volume = FakeVolume({call: code})
    assert posix_volume.flush(ROOT, WAIT_S, volume.calls()) is False
    assert volume.log[-1] == ('open' if call == 'open' else 'close')


@pytest.mark.parametrize(
    ('call', 'code'), [('open', errno.ENOENT), ('open', errno.EIO), ('sync', errno.EIO), ('sync', errno.ENOSPC)]
)
def test_a_failed_flush_raises(call: str, code: int) -> None:
    volume = FakeVolume({call: code})
    with pytest.raises(OSError, match=call) as caught:
        posix_volume.flush(ROOT, WAIT_S, volume.calls())
    assert caught.value.errno == code
    assert volume.log[-1] == ('open' if call == 'open' else 'close')


def test_a_drive_that_is_not_mounted_any_more_raises_without_a_sync() -> None:
    """Its empty folder is on another disk, whose sync would succeed and prove nothing."""
    volume = FakeVolume(is_mounted=False)
    with pytest.raises(OSError, match='not mounted any more'):
        posix_volume.flush(ROOT, WAIT_S, volume.calls())
    assert volume.log == ['open', 'is_mounted', 'close']


def test_a_drive_that_became_read_only_raises() -> None:
    """Linux remounts FAT read-only after an error, and ``syncfs`` then succeeds without a write."""
    volume = FakeVolume(is_read_only=True)
    with pytest.raises(OSError, match='became read-only'):
        posix_volume.flush(ROOT, WAIT_S, volume.calls())
    assert volume.log == FULL_FLUSH


@pytest.mark.parametrize('late_error', [None, errno.EIO])
def test_a_hung_flush_times_out(late_error: int | None, caplog: pytest.LogCaptureFixture) -> None:
    go = Event()
    threads: list[Thread] = []
    volume = FakeVolume({} if late_error is None else {'sync': late_error})
    calls = volume.calls()

    def hang(root: str) -> int:
        threads.append(current_thread())
        go.wait(WAIT_S)
        return calls.open_root(root)

    try:
        with pytest.raises(TimeoutError, match=r'within 0\.2 seconds'):
            posix_volume.flush(ROOT, 0.2, replace(calls, open_root=hang))
        assert volume.log == []
    finally:
        go.set()
    threads[0].join(WAIT_S)
    assert volume.log[-1] == 'close'
    assert ['after the timeout' in message for message in caplog.messages] == ([] if late_error is None else [True])


@pytest.mark.filterwarnings('ignore::pytest.PytestUnhandledThreadExceptionWarning')
def test_an_unexpected_error_is_no_success() -> None:
    def broken(root_fd: int) -> None:
        raise RuntimeError(str(root_fd))

    with pytest.raises(OSError, match='unexpected error'):
        posix_volume.flush(ROOT, WAIT_S, replace(FakeVolume().calls(), sync=broken))


@dataclass(frozen=True)
class FakeLibc:
    """``ctypes.CDLL(None)`` whose sync functions return ``result`` and set ``code`` as errno."""

    result: int = 0
    code: int = 0
    log: list[tuple[object, ...]] = field(default_factory=list)

    def install(self, monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
        functions = {name: self._function(name) for name in names}
        monkeypatch.setattr(posix_volume.ctypes, 'CDLL', lambda _name, *, use_errno: SimpleNamespace(**functions))
        monkeypatch.setattr(posix_volume.ctypes, 'get_errno', lambda: self.code)

    def _function(self, name: str) -> Callable[..., int]:
        def call(*arguments: 'posix_volume.ctypes.c_int') -> int:
            self.log.append((name, *[argument.value for argument in arguments]))
            return self.result

        return call


@pytest.mark.parametrize(
    ('name', 'expected'), [('linux', ('syncfs', ROOT_FD)), ('darwin', ('fsync_volume_np', ROOT_FD, 3))]
)
def test_the_sync_call_per_platform(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str, expected: tuple[object, ...]
) -> None:
    """On macOS with the flags for "wait" and "flush the drive's cache"."""
    libc = FakeLibc()
    libc.install(monkeypatch, 'syncfs', 'fsync_volume_np')
    platform(name)
    POSIX_CALLS.sync(ROOT_FD)
    assert libc.log == [expected]


@pytest.mark.parametrize(
    ('name', 'libc'),
    [('linux', FakeLibc(-1, errno.EIO)), ('darwin', FakeLibc(errno.EIO)), ('darwin', FakeLibc(-1, errno.EIO))],
)
def test_a_sync_error_is_raised(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str, libc: FakeLibc
) -> None:
    libc.install(monkeypatch, 'syncfs', 'fsync_volume_np')
    platform(name)
    with pytest.raises(OSError, match=r'syncfs: |fsync_volume_np: ') as caught:
        POSIX_CALLS.sync(ROOT_FD)
    assert caught.value.errno == errno.EIO


@pytest.mark.parametrize('code', [errno.ENOTTY, errno.ENOTSUP, errno.EOPNOTSUPP])
def test_only_macos_may_lack_a_cache_flush(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], code: int
) -> None:
    """macOS syncs the volume first, so there the error says nothing about the files; on Linux it is a write error."""
    FakeLibc(code).install(monkeypatch, 'fsync_volume_np')
    platform('darwin')
    POSIX_CALLS.sync(ROOT_FD)
    FakeLibc(-1, code).install(monkeypatch, 'syncfs')
    platform('linux')
    with pytest.raises(OSError, match='syncfs: '):
        POSIX_CALLS.sync(ROOT_FD)


@pytest.mark.parametrize('name', ['linux', 'darwin'])
def test_a_libc_without_the_call_is_a_refusal(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str
) -> None:
    FakeLibc().install(monkeypatch)
    platform(name)
    with pytest.raises(OSError, match=r'no (syncfs|fsync_volume_np)') as caught:
        POSIX_CALLS.sync(ROOT_FD)
    assert caught.value.errno == errno.ENOSYS


@posix_only
def test_the_real_calls_flush_the_disk_of_a_temp_folder(tmp_path: Path) -> None:
    (tmp_path / 'file').write_bytes(b'data')
    calls = replace(POSIX_CALLS, is_mounted=lambda _root: True)
    assert posix_volume.flush(str(tmp_path), WAIT_S, calls) is True


@posix_only
def test_the_real_sync_reports_a_bad_descriptor(tmp_path: Path) -> None:
    root_fd = os.open(tmp_path, os.O_RDONLY)
    os.close(root_fd)
    with pytest.raises(OSError, match=r'syncfs: |fsync_volume_np: ') as caught:
        POSIX_CALLS.sync(root_fd)
    assert caught.value.errno == errno.EBADF


@posix_only
def test_a_real_folder_that_is_no_mount_point_or_is_gone_raises(tmp_path: Path) -> None:
    with pytest.raises(OSError, match='not mounted any more'):
        posix_volume.flush(str(tmp_path), WAIT_S)
    with pytest.raises(FileNotFoundError):
        posix_volume.flush(str(tmp_path / 'gone'), WAIT_S)


@posix_only
def test_the_real_checks_know_a_mount_point_and_a_read_only_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert POSIX_CALLS.is_mounted('/')
    root_fd = os.open(tmp_path, os.O_RDONLY)
    try:
        assert not POSIX_CALLS.is_read_only(root_fd)
        read_only = SimpleNamespace(f_flag=3)  # ST_RDONLY | ST_NOSUID
        monkeypatch.setattr(posix_volume.os, 'fstatvfs', lambda _fd: read_only)
        assert POSIX_CALLS.is_read_only(root_fd)
    finally:
        os.close(root_fd)
