"""F2 phase 3: the core process run as the shell runs it, a child process speaking JSON lines over stdio."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from src_paths import SRC

from core_process.core_support import CORE_MESSAGE
from dpconfig.entrypoints.core_process.protocol import PROTOCOL


TIMEOUT_S = 60
NOISY_CORE = Path(__file__).with_name('noisy_core.py')
LOGGED_CORE = Path(__file__).with_name('logged_core.py')
HELLO = json.dumps({'type': 'hello', 'protocol': PROTOCOL})


def _get_state(cid: int) -> str:
    return json.dumps({'type': 'cmd', 'id': cid, 'command': {'name': 'get_state'}})


def _run(argv: list[str], lines: list[str]) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, 'PYTHONPATH': str(SRC)}
    stdin = ''.join(f'{line}\n' for line in lines).encode()
    return subprocess.run(argv, cwd=SRC, env=env, input=stdin, capture_output=True, timeout=TIMEOUT_S, check=False)


def _messages(stdout: bytes) -> list[dict[str, Any]]:
    """Every stdout line as a message; fails on a line that is not one."""
    lines = stdout.decode('utf-8').splitlines()
    for line in lines:
        CORE_MESSAGE.validate_json(line)
    return [json.loads(line) for line in lines]


@pytest.mark.parametrize(
    'argv', [['duckypad_core.py'], ['-m', 'dpconfig.entrypoints.core_process']], ids=['entry_file', 'module']
)
def test_the_core_serves_over_stdio_and_ends_at_end_of_input(argv: list[str]) -> None:
    done = _run([sys.executable, *argv], [HELLO, _get_state(1)])
    assert done.returncode == 0, done.stderr.decode(errors='replace')
    got = _messages(done.stdout)
    assert [m['type'] for m in got] == ['hello', 'state', 'state', 'reply']
    assert (got[0]['accepted'], got[0]['frozen']) == (True, False)
    assert got[3] == {'type': 'reply', 'id': 1, 'ok': True, 'error': None}


def test_a_line_nested_too_deep_is_a_bad_message_and_the_core_goes_on() -> None:
    """``'[' * 100000`` makes ``json.loads`` raise ``RecursionError``; the core must answer it, not exit."""
    done = _run([sys.executable, 'duckypad_core.py'], [HELLO, '[' * 100_000, _get_state(1)])
    assert done.returncode == 0, done.stderr.decode(errors='replace')
    got = _messages(done.stdout)
    assert [m['type'] for m in got] == ['hello', 'state', 'error', 'state', 'reply']
    assert got[2]['error']['code'] == 'bad_message'
    assert got[4] == {'type': 'reply', 'id': 1, 'ok': True, 'error': None}


def test_log_output_never_reaches_the_protocol_stream() -> None:
    """S10: ``sys.stdout``, fd 1, ``console_log`` and stderr all land in stderr, next to the protocol."""
    count = 300
    done = _run([sys.executable, str(NOISY_CORE), str(count)], [HELLO, *(_get_state(cid) for cid in range(count))])
    assert done.returncode == 0, done.stderr.decode(errors='replace')
    got = _messages(done.stdout)
    assert len(got) == 2 + 2 * count
    assert [m['id'] for m in got if m['type'] == 'reply'] == list(range(count))
    stderr = set(done.stderr.decode().splitlines())  # Windows writes text stderr with CRLF
    last = count - 1
    for kind in ('sys.stdout', 'raw fd1', 'console_log', 'stderr'):
        assert f'{kind} line {last}' in stderr


def test_f16_log_lines_reach_stderr_and_the_file_never_the_protocol_stream(tmp_path: Path) -> None:
    count = 200
    logs = tmp_path / 'logs'
    argv = [sys.executable, str(LOGGED_CORE), str(count), str(logs)]
    done = _run(argv, [HELLO, *(_get_state(cid) for cid in range(count))])
    assert done.returncode == 0, done.stderr.decode(errors='replace')
    got = _messages(done.stdout)
    assert [m['id'] for m in got if m['type'] == 'reply'] == list(range(count))
    last = count - 1
    stderr = done.stderr.decode().splitlines()
    in_file = (logs / 'core_process.log').read_text(encoding='utf-8').splitlines()
    for lines in (stderr, in_file):
        for text in (
            f'INFO duckypad.console [-] console_log line {last}',
            f'DEBUG dpconfig.noise [-] debug line {last}',
            f'WARNING dpconfig.noise [-] warning line {last}',
        ):
            assert any(line.endswith(text) for line in lines), text
