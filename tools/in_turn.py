"""Run a command when no other worktree of this clone runs one this way: ``in_turn.py COMMAND [ARG...]``.

Two full test suites at once each take several times as long, and Windows can then fail to start their processes.
The operating system frees the lock when this process ends, however it ends, so no lock is ever left behind.
"""

import contextlib
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path


if sys.platform == 'win32':
    import msvcrt
else:
    import fcntl


MAX_WAIT_S = 20 * 60  # then the command runs anyway: a queue must never block a push for good
POLL_S = 0.5
IN_TURN = 'DUCKYPAD_IN_TURN'  # set for the command, which can use this script again without waiting for itself


def _try_lock(fd: int) -> bool:
    try:
        if sys.platform == 'win32':
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _say(text: str) -> None:
    sys.stderr.write(f'in-turn: {text}\n')
    sys.stderr.flush()


@contextlib.contextmanager
def turn(lock: Path, max_wait_s: float = MAX_WAIT_S) -> Iterator[None]:
    """Hold ``lock``; after ``max_wait_s`` go on without it."""
    fd = os.open(lock, os.O_RDWR | os.O_CREAT)  # Python gives no child process a copy of it
    try:
        start = time.monotonic()
        waited = False
        while not (free := _try_lock(fd)) and time.monotonic() - start < max_wait_s:
            if not waited:
                _say('another check of this clone is running; waiting for it to end')
                waited = True
            time.sleep(POLL_S)
        if waited or not free:
            _say(f'{"starting" if free else "still not free, starting anyway"} after {time.monotonic() - start:.0f} s')
        yield
    finally:
        os.close(fd)


def main(command: list[str]) -> int:
    program = shutil.which(command[0])  # on Windows this finds pnpm.cmd, and the bash of PATH before the one of WSL
    if program is None:
        _say(f'{command[0]} is not installed')
        return 127
    if IN_TURN in os.environ:
        return subprocess.run([program, *command[1:]], check=False).returncode
    git_dir = ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir']
    common = subprocess.run(git_dir, cwd=Path(__file__).parent, capture_output=True, text=True, check=True)
    with turn(Path(common.stdout.strip(), 'duckypad-in-turn.lock')):
        return subprocess.run([program, *command[1:]], env={**os.environ, IN_TURN: '1'}, check=False).returncode


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
