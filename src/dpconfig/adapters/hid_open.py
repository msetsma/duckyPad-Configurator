"""Open a HID path; on macOS without seizing the device, so a normal user can open it (F6).

hidapi's macOS backend opens a device exclusively by default, and the exclusive open
fails without root (F2 phase 5.1, ``docs/f2-new-ui/05-non-root-and-platforms.md``). The
non-exclusive open works as a normal user once the app has the Input Monitoring
permission, and as root too. The ``hid`` package has no call for it, so this module
calls ``hid_darwin_set_open_exclusive(0)`` of hidapi (``hidapi_darwin.h``) through
``ctypes``, on the shared object of the ``hid`` module, which links hidapi statically.
hidapi keeps one global mode and sets it to exclusive on its first ``hid_init()`` (when
``hid`` is imported); the mode is still set before every open, to be safe, and read
back. When the symbol is missing the open falls back to hidapi's default, as before.
Other platforms open as before.
"""

import ctypes
import functools
import logging
import sys
from collections.abc import Callable

import hid


__all__ = ['open_path']

_logger = logging.getLogger(__name__)


@functools.cache
def _non_exclusive_setter() -> Callable[[], bool] | None:
    """A call that sets the non-exclusive mode and says whether hidapi took it; None (logged once) without the symbol."""
    try:
        lib = ctypes.CDLL(hid.__file__)
        set_mode = lib.hid_darwin_set_open_exclusive
        get_mode = lib.hid_darwin_get_open_exclusive
    except (OSError, AttributeError) as e:
        _logger.warning('hidapi has no non-exclusive open (%s); opening exclusively, which needs root', e)
        return None
    set_mode.argtypes = [ctypes.c_int]
    set_mode.restype = None
    get_mode.argtypes = []
    get_mode.restype = ctypes.c_int

    def set_non_exclusive() -> bool:
        set_mode(0)
        return get_mode() == 0

    return set_non_exclusive


def open_path(handle: hid.device, path: bytes) -> None:
    """``handle.open_path(path)``; on macOS non-exclusive when hidapi offers it. Raises what ``open_path`` raises."""
    if sys.platform == 'darwin':
        setter = _non_exclusive_setter()
        if setter is not None and not setter():
            _logger.warning('hidapi did not take the non-exclusive open mode; opening %r exclusively', path)
    handle.open_path(path)
