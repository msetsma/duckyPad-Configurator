"""F2 phase 3: a Save in its writes, in the core run as a child process (``slow_save_core.py``) on a local folder.

The commands that come meanwhile are refused, a reloaded page sees the Save, and
end of file on stdin does not stop it: the core finishes the writes, then exits 0.
"""

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

import pytest
from profile_support import TREES
from src_paths import SRC

from core_process.core_support import CORE_MESSAGE
from dpconfig.entrypoints.core_process.protocol import PROTOCOL
from dpconfig.service_layer.disk_guard import DISK_CHANGED_TITLE


TIMEOUT_S = 60
LAUNCHER = Path(__file__).with_name('slow_save_core.py')


class Child:
    """The core as a child process; ``recv`` gives its messages, each checked as a ``CoreMessage``."""

    def __init__(self, gate: Path) -> None:
        env = {**os.environ, 'PYTHONPATH': str(SRC)}
        self.proc = subprocess.Popen(
            [sys.executable, str(LAUNCHER), str(gate)],
            cwd=SRC,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._out: queue.SimpleQueue[dict[str, Any] | None] = queue.SimpleQueue()
        assert self.proc.stdout is not None
        threading.Thread(target=self._read, args=(self.proc.stdout,), daemon=True).start()

    def _read(self, stream: IO[bytes]) -> None:
        for line in stream:
            CORE_MESSAGE.validate_json(line)
            self._out.put(json.loads(line))
        self._out.put(None)

    def send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message).encode() + b'\n')
        self.proc.stdin.flush()

    def recv(self) -> dict[str, Any]:
        message = self._out.get(timeout=TIMEOUT_S)
        assert message is not None, 'the core closed stdout'
        return message

    def run(self, cid: int, command: dict[str, Any]) -> list[dict[str, Any]]:
        """Send a command, answer its questions (Yes, OK, Save, closed), return its messages up to the reply."""
        self.send({'type': 'cmd', 'id': cid, 'command': command})
        return self.until_reply(cid)

    def until_reply(self, cid: int) -> list[dict[str, Any]]:
        got = []
        while True:
            message = self.recv()
            got.append(message)
            if message['type'] == 'question':
                kind = message['kind']
                self.send(
                    {'type': 'answer', 'id': message['id'], 'value': kind.startswith(('ask', 'save_preview')) or None}
                )
            if message['type'] == 'flush':
                self.send({'type': 'flushed', 'id': message['id'], 'edits': []})
            if message['type'] == 'reply' and message['id'] == cid:
                return got

    def rest(self) -> list[dict[str, Any]]:
        """Every message until stdout closes."""
        got = []
        while (message := self._out.get(timeout=TIMEOUT_S)) is not None:
            got.append(message)
        return got


@pytest.fixture
def child(tmp_path: Path) -> Iterator[Child]:
    started = Child(tmp_path / 'gate')
    yield started
    (tmp_path / 'gate').touch()
    if started.proc.poll() is None:
        started.proc.kill()
    started.proc.wait(TIMEOUT_S)


def _wait_for(path: Path) -> None:
    deadline = time.monotonic() + TIMEOUT_S
    while not path.exists():
        assert time.monotonic() < deadline, f'{path.name} never appeared'
        time.sleep(0.05)


def test_a_save_in_its_writes_refuses_commands_and_outlives_end_of_input(tmp_path: Path, child: Child) -> None:
    target = tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', target)
    child.send({'type': 'hello', 'protocol': PROTOCOL})
    assert child.recv()['accepted'] is True
    assert child.run(1, {'name': 'open_folder', 'path': str(target)})[-1]['ok'] is True
    (target / 'profile_Gone').mkdir()
    (target / 'profile_Gone' / 'key1.txt').write_bytes(b'STRING gone\n')

    child.send({'type': 'cmd', 'id': 2, 'command': {'name': 'save'}})
    deleting = child.recv()
    while deleting['type'] != 'question':
        if deleting['type'] == 'flush':
            child.send({'type': 'flushed', 'id': deleting['id'], 'edits': []})
        deleting = child.recv()
    assert deleting['kind'] == 'askyesno_warning'
    child.send({'type': 'answer', 'id': deleting['id'], 'value': True})
    preview = child.recv()
    assert preview['kind'] == 'save_preview'
    child.send({'type': 'answer', 'id': preview['id'], 'value': True})
    changed = child.recv()
    while changed['type'] != 'question':
        changed = child.recv()
    assert changed['title'] == DISK_CHANGED_TITLE  # profile_Gone came from outside the app (dpc-267)
    child.send({'type': 'answer', 'id': changed['id'], 'value': True})
    _wait_for(tmp_path / 'gate.reached')

    child.send({'type': 'cmd', 'id': 3, 'command': {'name': 'connect'}})
    child.send({'type': 'cmd', 'id': 4, 'command': {'name': 'get_state'}})
    got = child.until_reply(4)
    refused = next(m for m in got if m['type'] == 'reply' and m['id'] == 3)
    assert refused['error'] == {'code': 'refused', 'message': 'save is running'}
    assert got[-2]['operation'] == 'save'

    assert child.proc.stdin is not None
    child.proc.stdin.close()  # the UI is gone in the middle of the writes
    time.sleep(0.3)
    assert child.proc.poll() is None, 'the core ended while its Save still waited to write'
    assert (target / 'profile_Gone').exists()
    (tmp_path / 'gate').touch()
    assert child.proc.wait(TIMEOUT_S) == 0
    rest = child.rest()
    assert rest[-1] == {'type': 'reply', 'id': 2, 'ok': True, 'error': None}
    assert rest[-2]['operation'] is None
    assert not (target / 'profile_Gone').exists()
    assert {'type': 'status', 'text': 'Done!'} in rest
