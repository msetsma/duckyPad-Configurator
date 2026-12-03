"""Flush the duckyPad Pro's drive on macOS and Linux before it is unmounted (B174).

The flush comes first, because the unmount proves little: Linux and macOS (with
``force``) ignore write errors in the final flush of an unmount, and ``umount -l``
succeeds before the flush when another program uses the drive. A flush also needs no
rights beyond reading the drive, so it works where a normal user may not unmount.

Both calls wait for the file data and the file system's own blocks of this one drive:

- Linux: ``syncfs``. It reports write errors since kernel 5.8, also those from before
  the call that no other program has been told about. Not ``os.sync``: that reports none
  and waits for every disk.
- macOS: ``fsync_volume_np``. The kernel ignores the file system's write errors here, so
  only the flush of the drive's own cache can fail. No other call does better on FAT:
  ``sync`` does not wait, and ``F_FULLFSYNC`` covers one file.
"""

import ctypes
import errno
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from threading import Event, Thread


__all__ = ['POSIX_CALLS', 'VolumeCalls', 'flush']

_SYNC_VOLUME_FULLSYNC = 0x01
_SYNC_VOLUME_WAIT = 0x02

# macOS: the volume was synced, but its file system cannot flush the drive's cache (reported for exFAT).
_NO_CACHE_FLUSH = frozenset({errno.ENOTTY, errno.ENOTSUP, errno.EOPNOTSUPP})
# The call was refused, which says nothing about the data. Any other error may mean lost data.
_REFUSED = frozenset({errno.ENOSYS, errno.EINVAL, errno.EPERM, errno.EACCES})

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VolumeCalls:
    """The system calls ``flush`` makes; each raises ``OSError``."""

    open_root: Callable[[str], int]
    is_mounted: Callable[[str], bool]
    is_read_only: Callable[[int], bool]
    sync: Callable[[int], object]
    close: Callable[[int], object]


def _open_root(root: str) -> int:
    return os.open(root, os.O_RDONLY)


def _is_read_only(root_fd: int) -> bool:
    if sys.platform == 'win32':
        return False
    return bool(os.fstatvfs(root_fd).f_flag & os.ST_RDONLY)


def _sync(root_fd: int) -> None:
    """Sync the mounted volume that ``root_fd`` is on."""
    libc = ctypes.CDLL(None, use_errno=True)
    is_mac = 'darwin' in sys.platform
    name = 'fsync_volume_np' if is_mac else 'syncfs'
    function = getattr(libc, name, None)
    if function is None:
        raise OSError(errno.ENOSYS, f'no {name}')
    arguments = [root_fd, _SYNC_VOLUME_FULLSYNC | _SYNC_VOLUME_WAIT] if is_mac else [root_fd]
    result = function(*[ctypes.c_int(argument) for argument in arguments])
    code = ctypes.get_errno() if result == -1 else result  # fsync_volume_np returns the error itself
    if is_mac and code in _NO_CACHE_FLUSH:
        _logger.info('eject: %s without a cache flush (%s)', name, code)
    elif code != 0:
        raise OSError(code, f'{name}: {os.strerror(code)}')


POSIX_CALLS = VolumeCalls(
    open_root=_open_root, is_mounted=os.path.ismount, is_read_only=_is_read_only, sync=_sync, close=os.close
)


def _sync_open_root(root: str, root_fd: int, calls: VolumeCalls) -> None:
    # After the open: a drive unmounted before it leaves an ordinary folder, and the sync would flush another disk.
    if not calls.is_mounted(root):
        raise OSError(errno.ENODEV, 'the drive is not mounted any more')
    calls.sync(root_fd)
    if calls.is_read_only(root_fd):  # Linux does that after a FAT error, and then syncs nothing
        raise OSError(errno.EROFS, 'the drive became read-only')


def _flush(root: str, calls: VolumeCalls) -> bool:
    try:
        root_fd = calls.open_root(root)
        try:
            _sync_open_root(root, root_fd, calls)
        finally:
            calls.close(root_fd)  # an open folder would make the unmount fail
    except OSError as e:
        if e.errno not in _REFUSED:
            raise
        _logger.warning('eject: no flush of %s: %s', root, e)
        return False
    return True


def flush(root: str, timeout_s: float, calls: VolumeCalls = POSIX_CALLS) -> bool:
    """Flush the drive mounted at ``root``; False when the system refuses that.

    ``OSError``: the flush failed or the drive is gone. ``TimeoutError`` (an ``OSError``): not
    done after ``timeout_s``. A call that hangs in the kernel cannot be stopped, so it runs on a
    daemon thread, which is then left behind. ctypes releases the GIL in each call.
    """
    abandoned = Event()
    results: list[bool | OSError] = []

    def run() -> None:
        try:
            results.append(_flush(root, calls))
        except OSError as e:
            results.append(e)
            if abandoned.is_set():
                _logger.warning('eject: the flush of %s failed after the timeout: %s', root, e)

    thread = Thread(target=run, name='duckypad-flush', daemon=True)
    thread.start()
    thread.join(timeout_s)
    if thread.is_alive():
        abandoned.set()
        raise TimeoutError(f'The flush did not end within {timeout_s} seconds.')
    if not results:
        raise OSError('the flush stopped with an unexpected error')
    result = results[0]
    if isinstance(result, OSError):
        raise result
    return result
