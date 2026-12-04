"""The GUI's debug console: the text it used to ``print`` (B46, GUI part).

Both PyInstaller builds keep a console window, and the GUI prints debug lines
to it. ``console`` writes each record's message alone to ``sys.stdout``, as
``print`` did, without configuring the root logger, so the INFO records of
other modules stay hidden as before.

B177: a write the OS refuses (``OSError``: a pipe whose reader is gone, such as
a dead parent process) goes to ``logging.Handler.handleError`` like the stdlib
stream handler, so a log line never stops a Save in the middle of its writes.
"""

import logging
import sys


__all__ = ['console']


class _PrintHandler(logging.Handler):
    """Writes each message and a newline to the current ``sys.stdout``, looked up per record like ``print``."""

    def emit(self, record: logging.LogRecord) -> None:
        stream = sys.stdout
        if stream is None:  # None under pythonw or --noconsole
            return
        try:
            stream.write(self.format(record) + '\n')
        except OSError:  # B177: a dead pipe (its reader is gone) must not raise into the caller, as in StreamHandler
            self.handleError(record)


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
