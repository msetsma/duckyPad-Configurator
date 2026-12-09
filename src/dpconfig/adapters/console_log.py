"""The GUI's debug console: the text it used to ``print`` (B46, GUI part).

Both PyInstaller builds keep a console window, and the GUI prints debug lines
to it. ``console`` writes each record's message alone to ``sys.stdout``, as
``print`` did, without configuring the root logger, so the INFO records of
other modules stay hidden as before.

B177: a write the OS refuses (``OSError``: a pipe whose reader is gone, such as
a dead parent process) goes to ``logging.Handler.handleError`` like the stdlib
stream handler, so a log line never stops a Save in the middle of its writes.

B178: a line the stream's codec cannot encode (a cp1252 pipe on Windows, as
when the F2 shell runs the core as a child) is written again with those
characters as backslash escapes (``\\u2603``); if that write fails too, it goes
to ``handleError`` as in B177.
"""

import logging
import sys
from typing import TextIO


__all__ = ['console', 'write_line']


class _PrintHandler(logging.Handler):
    """Writes each message and a newline to the current ``sys.stdout``, looked up per record like ``print``."""

    def emit(self, record: logging.LogRecord) -> None:
        stream = sys.stdout
        if stream is None:  # None under pythonw or --noconsole
            return
        try:
            write_line(stream, self.format(record) + '\n')
        # B177: a dead pipe (its reader is gone) must not raise into the caller, as in StreamHandler.
        # B178: nor may the escaped second write of a line the codec refused.
        except (OSError, UnicodeEncodeError):
            self.handleError(record)


def write_line(stream: TextIO, line: str) -> None:
    """Write ``line``; if the stream's codec refuses it, write it again with backslash escapes (B178)."""
    try:
        stream.write(line)
    except UnicodeEncodeError:  # B178: a cp1252 pipe on Windows refuses a profile name such as 'profile ☃'
        encoding = getattr(stream, 'encoding', None) or 'ascii'
        stream.write(line.encode(encoding, 'backslashreplace').decode(encoding))


def _make_console() -> logging.Logger:
    logger = logging.getLogger('duckypad.console')
    if not logger.handlers:
        handler = _PrintHandler()
        handler.setFormatter(logging.Formatter('%(message)s'))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


console = _make_console()
