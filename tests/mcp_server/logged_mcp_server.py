"""A test launcher: the MCP server's ``main`` with its log (F16) and app data in argv[2], and a thread that logs.

Run as a script with ``src`` on the path; argv[1] is the ``--root`` folder. The thread logs through
``console_log`` and a module logger while the server answers: no line may reach stdout, the protocol's.
A second thread logs one line during each tool call that reads the stdlib cache.
"""

import logging
import sys
import threading
import time
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common import log_setup
from dpconfig.entrypoints.mcp_server import mcp_app


LINES = 50
data = Path(sys.argv[2])
log_setup.LOG_DIR = data / 'logs'
mcp_app.app_save_path = str(data / 'appdata')
mcp_app.ext_lib_path = str(data / 'no_stdlib_cache')


def _noise() -> None:
    """Once ``main`` has run ``log_setup.configure`` (the console then propagates), log every way."""
    while not console.propagate:
        time.sleep(0.01)
    for i in range(LINES):
        console.info('console_log line %d', i)
        logging.getLogger('dpconfig.noise').warning('warning line %d', i)


class _DuringCall(logging.Handler):
    """A tool's stdlib warning is logged inside its call: another thread logs one line before that call goes on."""

    def emit(self, record: logging.LogRecord) -> None:
        other = threading.Thread(
            target=logging.getLogger('dpconfig.noise').warning, args=('during %s', record.funcName)
        )
        other.start()
        other.join()


logging.getLogger('dpconfig.adapters.ds_stdlib').addHandler(_DuringCall())
threading.Thread(target=_noise, daemon=True).start()
mcp_app.main(['--root', sys.argv[1]])
