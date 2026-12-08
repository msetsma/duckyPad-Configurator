"""A test launcher: takes the core lock on the file named by ``argv[1]``, writes ``held`` or ``busy``, then waits.

Run as a script with ``src`` on the path. It holds the lock until end of file on
stdin, or until the test kills it.
"""

import sys
from pathlib import Path

from dpconfig.adapters.session_lock import SessionLock


with SessionLock(Path(sys.argv[1])) as lock:
    sys.stdout.write('held\n' if lock.try_acquire() else 'busy\n')
    sys.stdout.flush()
    sys.stdin.read()
