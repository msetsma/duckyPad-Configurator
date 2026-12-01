"""The duckyPad Standard Library (stdlib) cache: ensure, load and fetch, without Tk.

The cache is ``<lib dir>/dpds_stdlib_<unix time>.txt``. ``fetch_update`` takes the
HTTP GET (``http_fetch.HttpGet``) and the clock as parameters; the defaults are
``http_fetch.requests_get`` and ``time.time``, both looked up on every call.
"""

import logging
import os
import time
from collections.abc import Callable
from enum import IntEnum
from pathlib import Path

import requests

from domain_errors import NetworkError
from http_fetch import HttpGet, requests_get
from shared import open_url_safe
from text_io import write_text


__all__ = [
    'STARTUP_FETCH_TIMEOUT_S',
    'STDLIB_CHECK_INTERVAL_HOURS',
    'STDLIB_FETCH_TIMEOUT_S',
    'Clock',
    'default_stdlib_code',
    'ensure_dpds_stdlib',
    'fetch_update',
    'get_latest_stdlib_lines',
    'open_stdlib_doc_url',
    'std_lib_filename_prefix',
    'stdlib_fetch_result',
    'stdlib_readme_url',
    'stdlib_url',
]

logger = logging.getLogger(__name__)

# Seconds to wait for the stdlib download. The "Fetch Latest" button keeps the long
# timeout; the automatic fetch at startup gives up sooner, because the window is not
# up yet while it waits (B20; the fetch still runs on the Tk thread until step 8).
STDLIB_FETCH_TIMEOUT_S = 30
STARTUP_FETCH_TIMEOUT_S = 5

Clock = Callable[[], float]

# The fallback stdlib, written when the lib folder has none. Every `_NAME` it reads
# must be a reserved variable (`dsvm_common.reserved_variables_dict`); ABS used to
# read an undefined `_UNSIGNED_MATH`, so any script calling it failed (B33, fixed).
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

# What fetch_update reports as NETWORK_ERROR: http_fetch's error, or a requests error
# raised by an injected fetch. RequestException is an OSError, so it is caught first.
_FETCH_NETWORK_ERRORS = (NetworkError, requests.exceptions.RequestException)
# What it reports as OTHER_ERROR: file errors (listing, deleting, writing the cache),
# and encoding or payload errors (ValueError, LookupError, TypeError, AttributeError).
_FETCH_OTHER_ERRORS = (OSError, ValueError, LookupError, TypeError, AttributeError)
# What makes get_latest_stdlib_lines fall back to the embedded code: a missing or
# unreadable folder or file, or a file that is not UTF-8 (UnicodeDecodeError).
_LOAD_ERRORS = (OSError, ValueError)


def _now() -> float:
    return time.time()


def _is_stdlib_file(filename: str) -> bool:
    return filename.startswith(std_lib_filename_prefix) and filename.endswith('.txt')


def ensure_dpds_stdlib(lib_dir_path: str) -> None:
    """Create ``lib_dir_path`` and write the embedded stdlib if no ``dpds_stdlib*.txt`` is there."""
    os.makedirs(lib_dir_path, exist_ok=True)
    if any(_is_stdlib_file(entry.name) for entry in Path(lib_dir_path).iterdir()):
        return
    timestamp = int(time.time())
    new_filename = f'{std_lib_filename_prefix}_{timestamp}.txt'
    file_path = os.path.join(lib_dir_path, new_filename)
    # B54: UTF-8 and LF (was the locale encoding and the platform newline).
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


stdlib_readme_url = 'https://github.com/duckyPad/DPDS-Standard-Library/blob/master/README.md'


def open_stdlib_doc_url():
    open_url_safe(stdlib_readme_url)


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
        # Remove prefix (len + 1 for underscore) and suffix (.txt is 4 chars).
        try:
            ts = int(filename[len(std_lib_filename_prefix) + 1 : -4])
        except ValueError:
            continue
        latest_timestamp = max(latest_timestamp, ts)
    return latest_timestamp


def _is_too_soon(current_time: int, latest_timestamp: int) -> bool:
    if latest_timestamp <= 0:
        return False
    return (current_time - latest_timestamp) / 3600 < STDLIB_CHECK_INTERVAL_HOURS


def _remove_best_effort(file_path: Path) -> None:
    try:
        file_path.unlink()
    except OSError as e:
        # An old copy that cannot be deleted stays; the newest stamp still wins on load.
        logger.debug('fetch_update: could not delete %s: %s', file_path, e)


def _replace_cache(stdlib_path: str, old_files: list[str], current_time: int, text: str) -> None:
    folder = Path(stdlib_path)
    for filename in old_files:
        _remove_best_effort(folder / filename)
    new_file_path = str(folder / f'{std_lib_filename_prefix}_{current_time}.txt')
    # B54: written as received (was the platform newline).
    write_text(new_file_path, text)


def _fetch_and_store(
    stdlib_path: str, force_fetch: bool, timeout_s: float, fetch: HttpGet, clock: Clock
) -> stdlib_fetch_result:
    current_time = int(clock())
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

    Skipped (TOO_SOON) while the newest cached copy is under
    ``STDLIB_CHECK_INTERVAL_HOURS`` old, unless ``force_fetch``. Never raises for a
    network or file error: those return NETWORK_ERROR / OTHER_ERROR and keep the cache.
    """
    try:
        return _fetch_and_store(stdlib_path, force_fetch, timeout_s, fetch, clock)
    except _FETCH_NETWORK_ERRORS as e:
        logger.warning('fetch_update: %s', e)
        return stdlib_fetch_result.NETWORK_ERROR
    except _FETCH_OTHER_ERRORS as e:
        logger.warning('fetch_update: %s', e)
        return stdlib_fetch_result.OTHER_ERROR
