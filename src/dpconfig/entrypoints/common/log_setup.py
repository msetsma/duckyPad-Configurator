"""One log format for the core process, the ``push`` command and the MCP server (F16).

Each of the three entrypoints calls ``configure`` once at start. It gives the root
logger two handlers with one format, ``<ISO local time with ms and offset> <level>
<logger> [<operation>] <message>``:

- a file in ``LOG_DIR`` (``<app data>/logs/<entry>.log``), rotated at ``LOG_MAX_BYTES``
  with ``LOG_BACKUPS`` old files kept, written as UTF-8 (a character UTF-8 cannot take,
  such as a lone surrogate of a path, as a backslash escape). A rollover the OS refuses
  (Windows, while another process has the file open) keeps appending to the file;
- stderr, when the process has one. The core's stderr is the shell's ``core.log``; the
  MCP server and the core keep stdout for their protocol, so no record goes there.

Levels: INFO, or the level ``DUCKYPAD_LOG_LEVEL`` names (``DEBUG`` for the debug lines).
The level applies to the app's own loggers (``APP_LOGGERS``); every other logger stays
at INFO or above, so a library's DEBUG lines (the MCP SDK's carry the tool arguments,
script text included) never reach a log.

The console (``console_log.console``, the lines the Tk app prints) joins the log in the
core and the MCP server: its stdout handler goes and its records reach the two handlers
above. ``push`` keeps it as its own output on stdout and out of the file, since it echoes
every dialog's text and a compile error quotes the script line. The Tk app never calls
``configure``, so what it prints does not change (D16).

B177 and B178 hold for both handlers: a write the OS refuses goes to
``logging.Handler.handleError`` and never reaches the caller, and a line stderr's codec
refuses is written with backslash escapes. A log folder that cannot be made leaves the
file out with one warning; the process runs on.

``OperationTag`` fills the ``[operation]`` field: the name its ``source`` returns (the
core follows ``AppState.operation``, ``push`` names itself, the MCP server names the tool whose call
logs), else ``-``.
"""

import logging
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO, override

from dpconfig.adapters.console_log import console, write_line
from dpconfig.adapters.shared import app_save_path


__all__ = [
    'APP_LOGGERS',
    'CLI',
    'CORE',
    'ENV_LOG_LEVEL',
    'LOG_BACKUPS',
    'LOG_DIR',
    'LOG_FORMAT',
    'LOG_MAX_BYTES',
    'MCP',
    'Entry',
    'OperationTag',
    'configure',
    'log_level',
]

ENV_LOG_LEVEL = 'DUCKYPAD_LOG_LEVEL'
LOG_DIR = Path(app_save_path) / 'logs'
LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 3
LOG_FORMAT = '%(asctime)s %(levelname)s %(name)s [%(operation)s] %(message)s'
APP_LOGGERS = ('dpconfig', 'duckypad')
NO_OPERATION = '-'

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Entry:
    """An entrypoint that logs: its file's stem, and whether the console stays its own output on stdout."""

    name: str
    console_on_stdout: bool


CORE = Entry('core_process', console_on_stdout=False)
CLI = Entry('cli', console_on_stdout=True)
MCP = Entry('mcp_server', console_on_stdout=False)


def _no_operation() -> str | None:
    return None


class OperationTag(logging.Filter):
    """Sets ``record.operation`` to the running operation's name, ``-`` when none runs."""

    def __init__(self) -> None:
        super().__init__()
        self._source: Callable[[], str | None] = _no_operation

    def follow(self, source: Callable[[], str | None]) -> None:
        """Take the operation's name from ``source`` from now on; it runs on the thread that logs."""
        self._source = source

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        record.operation = self._source() or NO_OPERATION
        return True


class _IsoFormatter(logging.Formatter):
    """``LOG_FORMAT`` with the time as ISO 8601 local time, milliseconds and UTC offset."""

    @override
    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        del datefmt
        return datetime.fromtimestamp(record.created).astimezone().isoformat(timespec='milliseconds')


class _EscapingStream:
    """A text stream whose writes escape what its codec refuses (B178); other errors reach the handler."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def write(self, text: str) -> None:
        write_line(self._stream, text)

    def flush(self) -> None:
        self._stream.flush()


class _SharedRotatingFileHandler(RotatingFileHandler):
    """A ``RotatingFileHandler`` whose rollover, when a rename fails, keeps appending to the current file.

    Windows refuses to rename a file another process has open (``PermissionError``, WinError 32), as
    when two MCP servers or two pushes log at once. The stdlib handler then drops the record; this one
    writes it to the file it has, which grows past ``LOG_MAX_BYTES`` until the next rollover succeeds.
    """

    @override
    def doRollover(self) -> None:
        try:
            super().doRollover()
        except OSError:
            # The stream is closed by now; ``emit`` reopens the same file for append (``delay``).
            return


def log_level(env: Mapping[str, str]) -> int:
    """The app loggers' level: the one ``DUCKYPAD_LOG_LEVEL`` names (any case), else INFO."""
    name = env.get(ENV_LOG_LEVEL, '').strip().upper()
    level = logging.getLevelNamesMapping().get(name)
    return logging.INFO if level is None else level


def _file_handler(path: Path) -> logging.Handler | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        logger.warning('no log file: cannot make %s: %s', path.parent, e)
        return None
    return _SharedRotatingFileHandler(
        path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding='utf-8', errors='backslashreplace', delay=True
    )


def _stderr_handler() -> logging.Handler | None:
    stream = sys.stderr
    if stream is None:  # None under pythonw or --noconsole
        return None
    return logging.StreamHandler(_EscapingStream(stream))


def _route_console() -> None:
    """The console's records go to the root handlers instead of stdout."""
    for handler in list(console.handlers):
        console.removeHandler(handler)
    console.propagate = True


def configure(entry: Entry, env: Mapping[str, str], log_dir: Path | None = None) -> OperationTag:
    """Log ``entry``'s records to ``<log_dir>/<entry.name>.log`` and stderr in ``LOG_FORMAT``; the operation field's tag.

    Call it once, at start. ``env`` holds ``DUCKYPAD_LOG_LEVEL``; ``log_dir`` is ``LOG_DIR`` when None.
    """
    level = log_level(env)
    tag = OperationTag()
    formatter = _IsoFormatter(LOG_FORMAT)
    root = logging.getLogger()
    root.setLevel(max(level, logging.INFO))
    for name in APP_LOGGERS:
        logging.getLogger(name).setLevel(level)
    stderr = _stderr_handler()
    handlers = [stderr] if stderr is not None else []
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(tag)
        root.addHandler(handler)
    log_file = _file_handler((LOG_DIR if log_dir is None else log_dir) / f'{entry.name}.log')
    if log_file is not None:
        log_file.setFormatter(formatter)
        log_file.addFilter(tag)
        root.addHandler(log_file)
    if not entry.console_on_stdout:
        _route_console()
    return tag
