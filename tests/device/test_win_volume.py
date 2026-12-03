"""win_volume: the Pro's drive flush, lock and dismount on Windows (B76, B19).

Fakes stand in for the Win32 calls, so this runs on every OS. The two Windows-only
tests use a temp file and the ``NUL`` device: no test opens, flushes, locks or
dismounts a volume.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from dpconfig.adapters import win_volume
from dpconfig.adapters.win_volume import VolumeCalls, VolumeError


ROOT = 'E:\\'
VOLUME = '\\\\.\\E:'
BUSY = 5
NO_RIGHTS = 87
IO_ERROR = 1117
WAIT_S = 20
FULL_EJECT = [
    f'open_root {ROOT}',
    f'flush {ROOT}',
    f'close {ROOT}',
    f'open_volume {VOLUME}',
    f'lock {VOLUME}',
    f'flush {VOLUME}',
    f'dismount {VOLUME}',
    f'close {VOLUME}',
]


@dataclass(frozen=True)
class FakeVolume:
    """Records each call; ``errors`` maps a recorded call to the Win32 codes it fails with, one per call."""

    errors: dict[str, list[int]] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)

    def _call(self, name: str, target: object) -> None:
        call = f'{name} {target}'
        self.log.append(call)
        codes = self.errors.get(call, [])
        if codes:
            raise VolumeError(codes.pop(0), name)

    def _opener(self, name: str) -> Callable[[str], str]:
        def call(path: str) -> str:
            self._call(name, path)
            return path

        return call

    def _step(self, name: str) -> Callable[[object], None]:
        return lambda handle: self._call(name, handle)

    def calls(self) -> VolumeCalls:
        return VolumeCalls(
            open_root=self._opener('open_root'),
            open_volume=self._opener('open_volume'),
            flush=self._step('flush'),
            lock=self._step('lock'),
            dismount=self._step('dismount'),
            close=self._step('close'),
        )


@pytest.fixture(autouse=True)
def fast_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(win_volume, 'LOCK_TIMEOUT_S', 0.05)
    monkeypatch.setattr(win_volume, 'LOCK_RETRY_S', 0.001)


def test_flushes_then_locks_and_dismounts() -> None:
    volume = FakeVolume()
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log == FULL_EJECT


def test_a_refused_lock_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(win_volume, 'LOCK_TIMEOUT_S', WAIT_S)
    volume = FakeVolume({f'lock {VOLUME}': [BUSY, BUSY]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log.count(f'lock {VOLUME}') == 3
    assert volume.log[-2:] == FULL_EJECT[-2:]


def test_a_volume_in_use_is_flushed_again_and_left_mounted(caplog: pytest.LogCaptureFixture) -> None:
    """Explorer or a virus scanner may hold the drive; that must not fail every Save."""
    volume = FakeVolume({f'lock {VOLUME}': [BUSY] * 10_000})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log.count(f'lock {VOLUME}') > 1
    assert volume.log[-2:] == [f'flush {VOLUME}', f'close {VOLUME}']
    assert 'flushed but not dismounted' in caplog.text


def test_a_lock_without_the_rights_is_not_retried() -> None:
    volume = FakeVolume({f'lock {VOLUME}': [NO_RIGHTS]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log.count(f'lock {VOLUME}') == 1
    assert f'dismount {VOLUME}' not in volume.log


def test_a_failed_dismount_is_only_logged(caplog: pytest.LogCaptureFixture) -> None:
    volume = FakeVolume({f'dismount {VOLUME}': [NO_RIGHTS]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log == FULL_EJECT
    assert 'flushed but not dismounted' in caplog.text


def test_without_access_to_the_volume_the_root_folder_flush_is_enough(caplog: pytest.LogCaptureFixture) -> None:
    """A normal user may be refused the volume itself (a remote session, a policy)."""
    volume = FakeVolume({f'open_volume {VOLUME}': [BUSY]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log == FULL_EJECT[:4]
    assert 'flushed but not dismounted' in caplog.text


@pytest.mark.parametrize('call', [f'open_root {ROOT}', f'flush {ROOT}'])
def test_a_refused_root_folder_flush_leaves_it_to_the_volume(call: str) -> None:
    volume = FakeVolume({call: [BUSY]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log[-5:] == FULL_EJECT[-5:]


def test_a_refused_volume_flush_after_a_root_folder_flush_is_enough() -> None:
    volume = FakeVolume({f'flush {VOLUME}': [BUSY]})
    win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert volume.log == FULL_EJECT


@pytest.mark.parametrize('call', [f'open_volume {VOLUME}', f'flush {VOLUME}'])
def test_no_flush_at_all_is_an_error(call: str) -> None:
    volume = FakeVolume({f'open_root {ROOT}': [BUSY], call: [BUSY]})
    with pytest.raises(VolumeError):
        win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert f'dismount {VOLUME}' not in volume.log


@pytest.mark.parametrize('call', [f'open_root {ROOT}', f'flush {ROOT}', f'open_volume {VOLUME}', f'flush {VOLUME}'])
def test_an_io_error_is_never_hidden_by_another_flush(call: str) -> None:
    """Windows drops data it could not write, so a later flush can succeed."""
    volume = FakeVolume({call: [IO_ERROR]})
    with pytest.raises(VolumeError) as caught:
        win_volume.eject(ROOT, WAIT_S, volume.calls())
    assert caught.value.winerror == IO_ERROR
    assert f'dismount {VOLUME}' not in volume.log
    opened = [entry.partition(' ')[2] for entry in volume.log if entry.startswith('open') and entry != call]
    assert [entry.partition(' ')[2] for entry in volume.log if entry.startswith('close')] == opened


def test_a_hung_call_ends_in_time_and_nothing_is_dismounted_later() -> None:
    """The abandoned thread must not take the drive away under a later Save."""
    volume = FakeVolume()
    go, closed = Event(), Event()

    def hung_flush(handle: object) -> None:
        go.wait(WAIT_S)
        volume.log.append(f'flush {handle}')

    def close(handle: object) -> None:
        volume.log.append(f'close {handle}')
        if handle == VOLUME:
            closed.set()

    calls = replace(volume.calls(), flush=hung_flush, close=close)
    with pytest.raises(TimeoutError, match='did not end within'):
        win_volume.eject(ROOT, 0.5, calls)
    assert volume.log == [f'open_root {ROOT}']
    go.set()
    assert closed.wait(WAIT_S)
    assert not any(entry.startswith(('lock', 'dismount')) for entry in volume.log)


@pytest.mark.filterwarnings('ignore::pytest.PytestUnhandledThreadExceptionWarning')
def test_a_crash_in_the_thread_is_no_success() -> None:
    def crash(path: str) -> object:
        raise RuntimeError(path)

    with pytest.raises(VolumeError):
        win_volume.eject(ROOT, WAIT_S, replace(FakeVolume().calls(), open_root=crash))


@pytest.mark.parametrize(
    ('root', 'expected'),
    [
        ('E:\\', VOLUME),
        ('e:/', '\\\\.\\e:'),
        ('E:', VOLUME),
        ('C:\\mnt\\pad\\', None),
        ('\\\\host\\share\\', None),
        ('', None),
    ],
)
def test_only_a_drive_letter_names_a_volume(root: str, expected: str | None) -> None:
    """A drive mounted in a folder of C: must never lock C: itself."""
    assert win_volume.volume_path(root) == expected


def test_a_drive_mounted_in_a_folder_is_only_flushed() -> None:
    volume = FakeVolume()
    win_volume.eject('C:\\mnt\\pad\\', WAIT_S, volume.calls())
    assert volume.log == ['open_root C:\\mnt\\pad\\', 'flush C:\\mnt\\pad\\', 'close C:\\mnt\\pad\\']


class FakeWin32Error(Exception):
    """Shape of ``pywintypes.error``, which is no ``OSError``."""

    def __init__(self, winerror: int, funcname: str, strerror: str) -> None:
        super().__init__(winerror, funcname, strerror)
        self.winerror = winerror
        self.funcname = funcname
        self.strerror = strerror


def _fake_win32file(log: list[object]) -> SimpleNamespace:
    def create_file(*args: object) -> str:
        log.append(('CreateFileW', args))
        return 'handle'

    return SimpleNamespace(
        error=FakeWin32Error,
        GENERIC_READ=0x80000000,
        GENERIC_WRITE=0x40000000,
        FILE_SHARE_READ=1,
        FILE_SHARE_WRITE=2,
        FILE_SHARE_DELETE=4,
        OPEN_EXISTING=3,
        FILE_FLAG_BACKUP_SEMANTICS=0x02000000,
        CreateFileW=create_file,
        FlushFileBuffers=lambda handle: log.append('FlushFileBuffers'),
        DeviceIoControl=lambda handle, code, data, size: log.append(('DeviceIoControl', code, data, size)),
    )


def test_the_real_calls_pass_what_the_win32_documentation_asks_for(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[object] = []
    monkeypatch.setattr(win_volume, 'win32file', _fake_win32file(log), raising=False)
    closer = SimpleNamespace(CloseHandle=lambda handle: log.append('CloseHandle'))
    monkeypatch.setattr(win_volume, 'win32api', closer, raising=False)
    win_volume.eject(ROOT, WAIT_S)
    assert log == [
        ('CreateFileW', (ROOT, 0x40000000, 7, None, 3, 0x02000000, None)),
        'FlushFileBuffers',
        'CloseHandle',
        ('CreateFileW', (VOLUME, 0xC0000000, 3, None, 3, 0, None)),
        ('DeviceIoControl', 0x90018, None, 0),
        'FlushFileBuffers',
        ('DeviceIoControl', 0x90020, None, 0),
        'CloseHandle',
    ]


def test_a_win32_error_becomes_a_volume_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise FakeWin32Error(IO_ERROR, 'CreateFileW', 'I/O device error')

    fake = _fake_win32file([])
    fake.CreateFileW = fail
    monkeypatch.setattr(win_volume, 'win32file', fake, raising=False)
    with pytest.raises(VolumeError, match=r'CreateFileW: I/O device error \(1117\)'):
        win_volume.eject(ROOT, WAIT_S)


def test_win32file_is_imported_only_on_windows() -> None:
    assert hasattr(win_volume, 'win32file') == ('win32' in sys.platform)


@pytest.mark.skipif('win32' not in sys.platform, reason='needs pywin32')
def test_pywin32_flushes_a_temp_file_and_closes_it(tmp_path: Path) -> None:
    path = tmp_path / 'file.txt'
    path.write_text('x', encoding='utf-8')
    calls = win_volume.WIN32_CALLS
    handle = calls.open_root(str(path))
    calls.flush(handle)
    calls.close(handle)
    path.unlink()


@pytest.mark.skipif('win32' not in sys.platform, reason='needs pywin32')
def test_pywin32_takes_the_control_code_arguments() -> None:
    """``NUL`` knows no volume control code: the call reaches Windows, which refuses it."""
    calls = win_volume.WIN32_CALLS
    handle = calls.open_volume('NUL')
    try:
        with pytest.raises(VolumeError) as caught:
            calls.lock(handle)
    finally:
        calls.close(handle)
    assert caught.value.winerror == 1
