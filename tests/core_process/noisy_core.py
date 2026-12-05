"""A test launcher: the core as ``core.main`` runs it, plus a thread that writes log lines every way the process can.

Run as a script with ``src`` on the path; argv[1] is the number of lines of each kind.
Each line goes out through ``sys.stdout``, ``os.write(1, ...)``, ``console_log`` and
``sys.stderr`` while the core serves the protocol: none may reach the protocol stream (check S10).
"""

import os
import sys
import threading

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.core_process import core, transport


LINES = int(sys.argv[1])


def _noise() -> None:
    for i in range(LINES):
        sys.stdout.write(f'sys.stdout line {i}\n')
        os.write(1, f'raw fd1 line {i}\n'.encode())
        console.info('console_log line %d', i)
        sys.stderr.write(f'stderr line {i}\n')


out = transport.claim_stdout()
threading.Thread(target=_noise).start()
core.Core(transport.LineWriter(out), core.new_app_state()).serve(transport.read_lines(sys.stdin.buffer))
