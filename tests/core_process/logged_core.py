"""A test launcher: the core as ``core.main`` starts it, its log (F16) in argv[2], and a thread that logs every way.

Run as a script with ``src`` on the path; argv[1] is the number of lines of each kind. The lines go
through ``console_log`` and module loggers at every level while the core serves: none may reach the
protocol stream, and all reach stderr and the log file in the one format.
"""

import logging
import sys
import threading
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common import log_setup
from dpconfig.entrypoints.core_process import core, transport


LINES = int(sys.argv[1])
noise_logger = logging.getLogger('dpconfig.noise')


def _noise() -> None:
    for i in range(LINES):
        console.info('console_log line %d', i)
        noise_logger.debug('debug line %d', i)
        noise_logger.warning('warning line %d', i)


out = transport.claim_stdout()
log_setup.configure(log_setup.CORE, {'DUCKYPAD_LOG_LEVEL': 'DEBUG'}, Path(sys.argv[2]))
threading.Thread(target=_noise).start()
core.Core(transport.LineWriter(out), core.new_app_state()).serve(transport.read_lines(sys.stdin.buffer))
