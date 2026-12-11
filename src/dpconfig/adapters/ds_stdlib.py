"""The duckyPad Standard Library (stdlib) cache: ensure, load and fetch.

The cache is ``<lib dir>/dpds_stdlib_<unix time>.txt``. ``fetch_update`` takes the
HTTP GET (``http_fetch.HttpGet``) and the clock as parameters; the defaults are
``http_fetch.requests_get`` and ``time.time``, both looked up on every call.
"""

import logging
import os
import re
import stat
import threading
import time
from collections.abc import Callable
from enum import IntEnum
from pathlib import Path

import requests

from dpconfig.adapters.http_fetch import HttpGet, requests_get
from dpconfig.adapters.text_io import write_text
from dpconfig.domain.domain_errors import NetworkError


__all__ = [
    'STALE_TEMP_HOURS',
    'STARTUP_FETCH_TIMEOUT_S',
    'STDLIB_CHECK_INTERVAL_HOURS',
    'STDLIB_FETCH_TIMEOUT_S',
    'Clock',
    'default_stdlib_code',
    'ensure_dpds_stdlib',
    'fetch_update',
    'get_latest_stdlib_lines',
    'std_lib_filename_prefix',
    'stdlib_fetch_result',
    'stdlib_url',
]

logger = logging.getLogger(__name__)

STDLIB_FETCH_TIMEOUT_S = 30
STARTUP_FETCH_TIMEOUT_S = 5
# A cache write takes far less than a second; a running one never leaves its file unchanged this long.
STALE_TEMP_HOURS = 24

Clock = Callable[[], float]

# One fetch at a time: the startup fetch may still run when "Fetch Latest" starts (B20).
_fetch_lock = threading.Lock()

default_stdlib_code: str = """

FUN WAITKEY(key_id)
    WHILE 1
        VAR pressed = _BLOCKING_READKEY
        IF pressed == key_id
            RETURN 1
        END_IF
    END_WHILE
END_FUN

FUN MEMSET(addr, value, length)
    VAR i = 0
    WHILE i < length
        POKE8(addr + i, value)
        i = i + 1
    END_WHILE
END_FUN

FUN ABS(n)
    IF n < 0
        RETURN n * -1
    END_IF
    
    RETURN n
END_FUN

FUN MIN(a, b)
    IF a < b
        RETURN a
    END_IF
    RETURN b
END_FUN

FUN MAX(a, b)
    IF a > b
        RETURN a
    END_IF
    RETURN b
END_FUN

"""

std_lib_filename_prefix = 'dpds_stdlib'
# The name _write_whole gives its temporary file: <cache file>.<process id>.<thread id>.tmp
_TEMP_NAME = re.compile(rf'{std_lib_filename_prefix}_[0-9]+\.txt\.[0-9]+\.[0-9]+\.tmp')

# requests.RequestException subclasses OSError: catch these before _FETCH_OTHER_ERRORS.
_FETCH_NETWORK_ERRORS = (NetworkError, requests.exceptions.RequestException)
_FETCH_OTHER_ERRORS = (OSError, ValueError, LookupError, TypeError, AttributeError)
_LOAD_ERRORS = (OSError, ValueError)
_EMBEDDED_STAMP = 0


def _now() -> float:
    return time.time()


def _is_stdlib_file(filename: str) -> bool:
    return filename.startswith(std_lib_filename_prefix) and filename.endswith('.txt')


def ensure_dpds_stdlib(lib_dir_path: str) -> None:
    """Create ``lib_dir_path`` and write the embedded stdlib if no ``dpds_stdlib*.txt`` is there.

    It gets the stamp 0, which counts as no cached copy, so the next ``fetch_update`` downloads (B111).
    """
    os.makedirs(lib_dir_path, exist_ok=True)
    if any(_is_stdlib_file(entry.name) for entry in Path(lib_dir_path).iterdir()):
        return
    new_filename = f'{std_lib_filename_prefix}_{_EMBEDDED_STAMP}.txt'
    file_path = os.path.join(lib_dir_path, new_filename)
    write_text(file_path, default_stdlib_code)
    logger.info('Created new stdlib file: %s', file_path)


def _newest_stdlib_file(lib_dir_path: str) -> str | None:
    """Name of the ``dpds_stdlib_<int>.txt`` with the largest stamp, or None."""
    candidates = []
    search_prefix = f'{std_lib_filename_prefix}_'
    for filename in os.listdir(lib_dir_path):
        if filename.startswith(search_prefix) and filename.endswith('.txt'):
            timestamp_str = filename[len(search_prefix) : -4]
            try:
                timestamp = int(timestamp_str)
            except ValueError:
                continue
            candidates.append((timestamp, filename))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def get_latest_stdlib_lines(lib_dir_path: str) -> list[str]:
    """Lines of the newest cached stdlib; the embedded ``default_stdlib_code`` lines on any error."""
    try:
        newest_filename = _newest_stdlib_file(lib_dir_path)
        if newest_filename is None:
            logger.warning('get_latest_stdlib_lines: no matching library files found in %s', lib_dir_path)
            return default_stdlib_code.splitlines()
        full_path = os.path.join(lib_dir_path, newest_filename)
        with open(full_path, encoding='utf-8') as f:
            return f.read().splitlines()
    except _LOAD_ERRORS as e:
        logger.warning('get_latest_stdlib_lines: %s', e)
    return default_stdlib_code.splitlines()


class stdlib_fetch_result(IntEnum):
    SUCCESS = 0
    TOO_SOON = 1
    NETWORK_ERROR = 2
    OTHER_ERROR = 3


stdlib_url = 'https://raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt'
STDLIB_CHECK_INTERVAL_HOURS = 12


def _cached_files(stdlib_path: str) -> list[str]:
    """Every ``dpds_stdlib*.txt`` in ``stdlib_path`` (none if the folder is missing)."""
    folder = Path(stdlib_path)
    if not folder.exists():
        return []
    return [entry.name for entry in folder.iterdir() if _is_stdlib_file(entry.name)]


def _latest_stamp(filenames: list[str]) -> int:
    """Largest positive ``<int>`` in ``dpds_stdlib_<int>.txt``, or 0."""
    latest_timestamp = 0
    for filename in filenames:
        try:
            ts = int(filename[len(std_lib_filename_prefix) + 1 : -4])
        except ValueError:
            continue
        latest_timestamp = max(latest_timestamp, ts)
    return latest_timestamp


def _is_too_soon(current_time: int, latest_timestamp: int) -> bool:
    """True while the newest copy is under ``STDLIB_CHECK_INTERVAL_HOURS`` old.

    A stamp after ``current_time`` was written while the clock was ahead; its age is unknown, so it is not
    too soon (B194).
    """
    if latest_timestamp <= 0 or latest_timestamp > current_time:
        return False
    return (current_time - latest_timestamp) / 3600 < STDLIB_CHECK_INTERVAL_HOURS


def _remove_best_effort(file_path: Path) -> None:
    try:
        file_path.unlink()
    except OSError as e:
        logger.debug('fetch_update: could not delete %s: %s', file_path, e)


def _is_stale_temp(path: Path, current_time: int) -> bool:
    if not _TEMP_NAME.fullmatch(path.name):
        return False
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and current_time - info.st_mtime >= STALE_TEMP_HOURS * 3600


def _remove_if_stale(path: Path, current_time: int) -> None:
    try:
        if _is_stale_temp(path, current_time):
            path.unlink()
    except OSError as e:
        logger.debug('fetch_update: could not delete %s: %s', path, e)


def _remove_stale_temps(stdlib_path: str, current_time: int) -> None:
    """Delete the temporary files of writes that the end of the app cut off; an ``OSError`` only leaves them.

    A younger one may belong to another running instance. Losing a file it still writes would only fail that
    write, which keeps the cache.
    """
    try:
        entries = list(Path(stdlib_path).iterdir())
    except OSError as e:
        logger.debug('fetch_update: could not list %s: %s', stdlib_path, e)
        return
    for entry in entries:
        _remove_if_stale(entry, current_time)


def _write_whole(path: Path, text: str) -> None:
    """Write ``path`` in one step: the startup fetch's thread can end with the app at any point.

    Not ``tempfile.mkstemp``: its file is private (0600), so after a run under sudo the next normal run could
    not read the cache, and before Python 3.13.2 it hangs on Windows in a folder that denies new files.
    """
    temp_path = path.with_name(f'{path.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        write_text(temp_path, text)
        temp_path.replace(path)
    except (OSError, ValueError):
        _remove_best_effort(temp_path)
        raise


def _replace_cache(stdlib_path: str, old_files: list[str], current_time: int, text: str) -> None:
    """Write the new copy, then delete the old ones, so a failed write keeps the cache."""
    folder = Path(stdlib_path)
    new_name = f'{std_lib_filename_prefix}_{current_time}.txt'
    _write_whole(folder / new_name, text)
    for filename in old_files:
        if filename != new_name:
            _remove_best_effort(folder / filename)


def _fetch_and_store(
    stdlib_path: str, force_fetch: bool, timeout_s: float, fetch: HttpGet, clock: Clock
) -> stdlib_fetch_result:
    current_time = int(clock())
    _remove_stale_temps(stdlib_path, current_time)
    existing_files = _cached_files(stdlib_path)
    if not force_fetch and _is_too_soon(current_time, _latest_stamp(existing_files)):
        return stdlib_fetch_result.TOO_SOON
    text = fetch(stdlib_url, timeout_s)
    _replace_cache(stdlib_path, existing_files, current_time, text)
    return stdlib_fetch_result.SUCCESS


def fetch_update(
    stdlib_path: str,
    force_fetch: bool = False,
    *,
    timeout_s: float = STDLIB_FETCH_TIMEOUT_S,
    fetch: HttpGet = requests_get,
    clock: Clock = _now,
) -> stdlib_fetch_result:
    """Download the latest stdlib into ``stdlib_path``, replacing every cached copy.

    First deletes old temporary files that a cut-off write left (``_remove_stale_temps``).
    Skipped (TOO_SOON) while the newest cached copy is under
    ``STDLIB_CHECK_INTERVAL_HOURS`` old, unless ``force_fetch``. Never raises for a
    network or file error: those return NETWORK_ERROR / OTHER_ERROR and keep the cache.
    Waits for a fetch that another thread runs, so call it off the flow thread.
    """
    try:
        with _fetch_lock:
            return _fetch_and_store(stdlib_path, force_fetch, timeout_s, fetch, clock)
    except _FETCH_NETWORK_ERRORS as e:
        logger.warning('fetch_update: %s', e)
        return stdlib_fetch_result.NETWORK_ERROR
    except _FETCH_OTHER_ERRORS as e:
        logger.warning('fetch_update: %s', e)
        return stdlib_fetch_result.OTHER_ERROR
