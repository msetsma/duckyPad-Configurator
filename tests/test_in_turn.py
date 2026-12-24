"""``tools/in_turn.py`` runs one heavy check at a time, and never leaves a lock behind."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest


TOOL = Path(__file__).parents[1] / 'tools' / 'in_turn.py'
HOLD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import in_turn
with in_turn.turn(Path(sys.argv[2]), float(sys.argv[3])):
    print('in', flush=True)
    sys.stdin.read()
"""


def _start(lock: Path, max_wait_s: float = 60) -> subprocess.Popen[str]:
    command = [sys.executable, '-c', HOLD, str(TOOL.parent), str(lock), str(max_wait_s)]
    pipe = subprocess.PIPE
    return subprocess.Popen(command, stdin=pipe, stdout=pipe, stderr=pipe, text=True)


def _line(process: subprocess.Popen[str], name: str) -> str:
    stream = getattr(process, name)
    return stream.readline().strip()


@pytest.mark.parametrize('end', ['close', 'kill'])
def test_the_second_starts_when_the_first_ends(tmp_path: Path, end: str) -> None:
    lock = tmp_path / 'lock'
    with _start(lock) as first:
        assert _line(first, 'stdout') == 'in'
        with _start(lock) as second:
            assert 'waiting' in _line(second, 'stderr')
            time.sleep(1)
            assert second.poll() is None
            if end == 'kill':
                first.kill()
            else:
                first.communicate()
            assert _line(second, 'stdout') == 'in'
            second.communicate()


def test_a_turn_that_never_comes_does_not_block(tmp_path: Path) -> None:
    lock = tmp_path / 'lock'
    with _start(lock) as first:
        assert _line(first, 'stdout') == 'in'
        with _start(lock, max_wait_s=0.1) as second:
            assert _line(second, 'stdout') == 'in'
            assert 'starting anyway' in second.communicate()[1]
        first.communicate()


def test_the_command_keeps_its_exit_code_and_can_use_the_tool_again(tmp_path: Path) -> None:
    subprocess.run(['git', 'init', '--quiet', str(tmp_path)], check=True)  # its own lock, not the one of this clone
    tool = shutil.copy(TOOL, tmp_path)
    turn = [sys.executable, str(tool)]
    env = {name: value for name, value in os.environ.items() if name != 'DUCKYPAD_IN_TURN'}
    command = [*turn, *turn, sys.executable, '-c', 'raise SystemExit(7)']
    assert subprocess.run(command, env=env, check=False, timeout=60).returncode == 7
    assert (tmp_path / '.git' / 'duckypad-in-turn.lock').is_file()
