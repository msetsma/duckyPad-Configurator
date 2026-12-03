"""Flush, lock and dismount a drive on Windows before the duckyPad Pro reboots (B76, B19).

What needs admin rights. Microsoft's general pages ask for them to open a volume
(``\\\\.\\X:``) and to flush one. The exception is a drive of removable media,
which is the only kind ``hid_op.get_duckypad_drive_windows`` finds: there the
user at the computer has full access without elevation, but not in a remote
session or under a policy that forbids it. Lock and dismount need a handle with
that access and nothing more.

So the first step works without it: on FAT, a flush of the root folder's handle
flushes the whole volume (Microsoft's ``fastfat`` sample, ``FatCommonFlushBuffers``;
for exFAT that is an inference). It also comes first because opening, locking and
dismounting a volume flush too, but hide the write errors.

A volume that was flushed but cannot be locked stays mounted, and the eject still
counts as done: this app has closed its files, and Explorer, a virus scanner or the
indexer may hold the drive at every Save. It is never dismounted by force, which
would break the other program's open files.
"""

import logging
import re
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PureWindowsPath
from threading import Event, Thread

from dpconfig.domain.domain_errors import DuckypadError


if 'win32' in sys.platform:
    import win32api
    import win32file

__all__ = ['LOCK_RETRY_S', 'LOCK_TIMEOUT_S', 'WIN32_CALLS', 'VolumeCalls', 'VolumeError', 'eject', 'volume_path']

LOCK_TIMEOUT_S = 5
LOCK_RETRY_S = 0.25

_FSCTL_LOCK_VOLUME = 0x90018
_FSCTL_DISMOUNT_VOLUME = 0x90020

_ERROR_ACCESS_DENIED = 5  # also FSCTL_LOCK_VOLUME's answer while a file on the volume is open
# Invalid function, access denied, sharing violation, not supported, invalid parameter:
# the call was refused and wrote nothing. Any other code may mean lost data.
_REFUSED = frozenset({1, _ERROR_ACCESS_DENIED, 32, 50, 87})

_logger = logging.getLogger(__name__)


class VolumeError(DuckypadError):
    """A Win32 call on the drive failed; ``winerror`` is its code."""

    def __init__(self, winerror: int, problem: str) -> None:
        super().__init__(f'{problem} ({winerror})')
        self.winerror = winerror


@dataclass(frozen=True)
class VolumeCalls:
    """The Win32 calls ``eject`` makes; each raises ``VolumeError``."""

    open_root: Callable[[str], object]
    open_volume: Callable[[str], object]
    flush: Callable[[object], object]
    lock: Callable[[object], object]
    dismount: Callable[[object], object]
    close: Callable[[object], object]


@contextmanager
def _volume_errors() -> Iterator[None]:
    try:
        yield
    except win32file.error as e:
        raise VolumeError(e.winerror, f'{e.funcname}: {e.strerror}') from e


def _open_root(path: str) -> object:
    share = win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE | win32file.FILE_SHARE_DELETE
    flags = win32file.FILE_FLAG_BACKUP_SEMANTICS  # what CreateFile wants for a folder
    with _volume_errors():
        return win32file.CreateFileW(path, win32file.GENERIC_WRITE, share, None, win32file.OPEN_EXISTING, flags, None)


def _open_volume(path: str) -> object:
    access = win32file.GENERIC_READ | win32file.GENERIC_WRITE
    share = win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE
    with _volume_errors():
        return win32file.CreateFileW(path, access, share, None, win32file.OPEN_EXISTING, 0, None)


def _flush(handle: object) -> None:
    with _volume_errors():
        win32file.FlushFileBuffers(handle)


def _control(code: int) -> Callable[[object], None]:
    def call(handle: object) -> None:
        with _volume_errors():
            win32file.DeviceIoControl(handle, code, None, 0)

    return call


def _close(handle: object) -> None:
    with _volume_errors():
        win32api.CloseHandle(handle)


WIN32_CALLS = VolumeCalls(
    open_root=_open_root,
    open_volume=_open_volume,
    flush=_flush,
    lock=_control(_FSCTL_LOCK_VOLUME),
    dismount=_control(_FSCTL_DISMOUNT_VOLUME),
    close=_close,
)


def volume_path(root: str) -> str | None:
    r"""The volume ``\\.\X:`` of the drive ``X:\``; None for any other path, such as a drive mounted in a folder."""
    path = PureWindowsPath(root)
    is_drive = re.fullmatch('[A-Za-z]:', path.drive) and path == PureWindowsPath(path.anchor)
    return f'\\\\.\\{path.drive}' if is_drive else None


def _flush_root(root: str, calls: VolumeCalls) -> bool:
    """Flush the drive through its root folder; False when Windows refuses that."""
    try:
        handle = calls.open_root(root)
        try:
            calls.flush(handle)
        finally:
            calls.close(handle)
    except VolumeError as e:
        if e.winerror not in _REFUSED:
            raise
        _logger.warning('eject: no flush of %s: %s', root, e)
        return False
    return True


def _lock(handle: object, calls: VolumeCalls, abandoned: Event) -> bool:
    """Lock the volume, with retries while files on it are open; False when that fails."""
    deadline = time.monotonic() + LOCK_TIMEOUT_S
    while not abandoned.is_set():
        try:
            calls.lock(handle)
        except VolumeError as e:
            if e.winerror != _ERROR_ACCESS_DENIED or time.monotonic() >= deadline:
                _logger.warning('eject: no lock: %s', e)
                return False
        else:
            return True
        abandoned.wait(LOCK_RETRY_S)
    return False


def _dismount(handle: object, calls: VolumeCalls) -> bool:
    try:
        calls.dismount(handle)
    except VolumeError as e:
        _logger.warning('eject: no dismount: %s', e)
        return False
    return True


def _flush_and_dismount(handle: object, calls: VolumeCalls, abandoned: Event, *, is_flushed: bool) -> bool:
    """Lock, flush and dismount the open volume; False when it stays mounted.

    The flush comes last before the dismount, so it covers what other programs wrote meanwhile.
    """
    is_locked = _lock(handle, calls, abandoned)
    try:
        calls.flush(handle)
    except VolumeError as e:
        if not is_flushed or e.winerror not in _REFUSED:
            raise
    return is_locked and not abandoned.is_set() and _dismount(handle, calls)


def _eject(root: str, calls: VolumeCalls, abandoned: Event) -> None:
    is_flushed = _flush_root(root, calls)
    is_dismounted = False
    path = volume_path(root)
    if path is None and not is_flushed:
        raise VolumeError(0, f'{root} is no drive that can be flushed')
    if path is not None:
        try:
            handle = calls.open_volume(path)
        except VolumeError as e:
            if not is_flushed or e.winerror not in _REFUSED:
                raise
            _logger.warning('eject: no access to %s: %s', path, e)
        else:
            try:
                is_dismounted = _flush_and_dismount(handle, calls, abandoned, is_flushed=is_flushed)
            finally:
                calls.close(handle)
    if not is_dismounted:
        _logger.warning('eject: %s is flushed but not dismounted', root)


def eject(root: str, timeout_s: float, calls: VolumeCalls = WIN32_CALLS) -> None:
    """Flush the drive ``root`` and dismount it if no other program uses it.

    ``VolumeError``: no flush succeeded, or one failed. ``TimeoutError``: not done after
    ``timeout_s``. A Win32 call that hangs cannot be stopped, so the calls run on a daemon
    thread, which is then left behind: it neither blocks the app's exit nor starts a lock or
    a dismount any more. pywin32 releases the GIL in each call.
    """
    abandoned = Event()
    results: list[VolumeError | None] = []

    def run() -> None:
        try:
            _eject(root, calls, abandoned)
        except VolumeError as e:
            results.append(e)
            if abandoned.is_set():
                _logger.warning('eject: %s failed after the timeout: %s', root, e)
        else:
            results.append(None)

    thread = Thread(target=run, name='duckypad-eject', daemon=True)
    thread.start()
    thread.join(timeout_s)
    if thread.is_alive():
        abandoned.set()
        raise TimeoutError(f'The eject did not end within {timeout_s} seconds.')
    if not results:
        raise VolumeError(0, 'the eject stopped with an unexpected error')
    if results[0] is not None:
        raise results[0]
