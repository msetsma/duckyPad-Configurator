"""F2 phase 6.1: one core per app-data folder. A core that finds the lock taken starts behind the ``other_session`` gate.

The gate refuses every edit and operation, answers queries, lets the window close at
once, and opens when the core gets the lock. The first tests drive a ``Core`` in this
process with a fake lock; the last runs two real cores (``local_core.py``) on one
app-data folder.
"""

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import IO, Any

import pytest
from profile_support import TREES
from src_paths import SRC

from core_process.core_support import CORE_MESSAGE, Edit, Peer, Slow
from dpconfig.entrypoints.core_process.core import IDLE_S, Core, FlowHooks, Handler
from dpconfig.entrypoints.core_process.protocol import OTHER_SESSION, PROTOCOL, Record
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_state import AppState


LAUNCHER = Path(__file__).with_name('local_core.py')


class _Lock:
    """A fake ``take_lock``: busy until ``free`` is set; counts its tries."""

    def __init__(self, *, free: bool = False) -> None:
        self.free = threading.Event()
        if free:
            self.free.set()
        self.tries = 0

    def __call__(self) -> bool:
        self.tries += 1
        return self.free.is_set()


def _peer(make_peer: Callable[..., Peer], lock: _Lock, edits: list[int]) -> Peer:
    def build(writer: LineWriter, app: AppState) -> Core:
        handlers: dict[type[Record], Handler] = {
            Edit: lambda command: edits.append(command.value),
            Slow: lambda _: None,
        }
        return Core(writer, app, handlers=handlers, hooks=FlowHooks(take_lock=lock))

    return make_peer(build=build)


def _cmd(cid: int, name: str, **fields: object) -> dict[str, object]:
    return {'type': 'cmd', 'id': cid, 'command': {'name': name, **fields}}


def _hello_state(peer: Peer) -> dict[str, Any]:
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    assert peer.recv()['accepted'] is True
    state = peer.recv()
    assert state['type'] == 'state'
    return state


def test_a_core_that_finds_the_lock_taken_starts_behind_the_gate(make_peer: Callable[..., Peer]) -> None:
    peer = _peer(make_peer, _Lock(), [])
    assert _hello_state(peer)['operation'] == OTHER_SESSION == 'other_session'


def test_behind_the_gate_every_edit_and_operation_is_refused_and_queries_answer(make_peer: Callable[..., Peer]) -> None:
    edits: list[int] = []
    peer = _peer(make_peer, _Lock(), edits)
    _hello_state(peer)
    peer.submit(1, Edit(value=1))
    peer.submit(2, Slow())
    peer.send(_cmd(3, 'open_folder', path='x'))
    peer.send(_cmd(4, 'set_backup_keep', keep=3))
    peer.send(_cmd(5, 'get_state'))
    got = peer.recv_until_reply(5)
    refusals = [
        (m['id'], m['error']['code'], m['error']['message']) for m in got if m['type'] == 'reply' and m['id'] < 5
    ]
    assert refusals == [(cid, 'refused', 'other_session is running') for cid in (1, 2, 3, 4)]
    assert [m['operation'] for m in got if m['type'] == 'state'] == [OTHER_SESSION]
    assert edits == []


def test_behind_the_gate_a_close_is_ok_at_once_without_a_flush(make_peer: Callable[..., Peer]) -> None:
    peer = _peer(make_peer, _Lock(), [])
    _hello_state(peer)
    peer.send(_cmd(-1, 'close_request'))
    assert peer.recv_until_reply(-1) == [{'type': 'reply', 'id': -1, 'ok': True, 'error': None}]
    assert peer.flushes == []


def test_the_shells_close_needs_no_hello_behind_the_gate(make_peer: Callable[..., Peer]) -> None:
    peer = _peer(make_peer, _Lock(), [])
    peer.send(_cmd(-1, 'close_request'))
    assert peer.recv() == {'type': 'reply', 'id': -1, 'ok': True, 'error': None}


def test_the_gate_opens_when_the_lock_comes_and_commands_run_then(make_peer: Callable[..., Peer]) -> None:
    lock, edits = _Lock(), []
    peer = _peer(make_peer, lock, edits)
    _hello_state(peer)
    lock.free.set()
    opened = peer.recv_until_type('state')
    assert opened['operation'] is None
    peer.submit(1, Edit(value=7))
    assert [m['type'] for m in peer.recv_until_reply(1)] == ['state', 'reply']
    assert edits == [7]


def test_a_core_that_takes_the_lock_at_start_has_no_gate_and_tries_once(make_peer: Callable[..., Peer]) -> None:
    lock = _Lock(free=True)
    peer = _peer(make_peer, lock, [])
    assert _hello_state(peer)['operation'] is None
    time.sleep(3 * IDLE_S)
    assert lock.tries == 1


def test_end_of_input_behind_the_gate_ends_the_core(make_peer: Callable[..., Peer]) -> None:
    lock = _Lock()
    peer = _peer(make_peer, lock, [])
    _hello_state(peer)
    peer.close()
    assert not lock.free.is_set()


class _Child:
    """A real core (``local_core.py``) on the app-data folder ``home``; ``recv`` gives its messages."""

    def __init__(self, home: Path) -> None:
        env = {**os.environ, 'PYTHONPATH': str(SRC)}
        for var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME'):
            env[var] = str(home)
        if sys.platform == 'darwin':
            del env['XDG_DATA_HOME']  # platformdirs honours it on macOS too (tests/conftest.py)
        self.proc = subprocess.Popen(
            [sys.executable, str(LAUNCHER)],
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
        message = self._out.get(timeout=60)
        assert message is not None, 'the core closed stdout'
        return message

    def hello(self) -> dict[str, Any]:
        self.send({'type': 'hello', 'protocol': PROTOCOL})
        assert self.recv()['accepted'] is True
        return self.recv()

    def until_reply(self, cid: int) -> list[dict[str, Any]]:
        got = []
        while (message := self.recv())['type'] != 'reply' or message['id'] != cid:
            got.append(message)
            if message['type'] == 'question':
                self.send({'type': 'answer', 'id': message['id'], 'value': message['kind'].startswith('ask') or None})
            elif message['type'] == 'flush':
                self.send({'type': 'flushed', 'id': message['id'], 'edits': []})
        return [*got, message]

    def end(self) -> int:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        return self.proc.wait(60)


@pytest.fixture
def children(tmp_path: Path) -> Iterator[Callable[[], _Child]]:
    started: list[_Child] = []

    def start() -> _Child:
        started.append(_Child(tmp_path / 'home'))
        return started[-1]

    yield start
    for child in started:
        if child.proc.poll() is None:
            child.proc.kill()
        child.proc.wait(60)


def test_a_second_core_waits_behind_the_gate_until_the_first_ends(
    tmp_path: Path, children: Callable[[], _Child]
) -> None:
    target = tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', target)
    first = children()
    assert first.hello()['operation'] is None
    second = children()
    assert second.hello()['operation'] == OTHER_SESSION

    second.send(_cmd(1, 'open_folder', path=str(target)))
    refused = second.until_reply(1)[-1]
    assert (refused['ok'], refused['error']['code']) == (False, 'refused')
    first.send(_cmd(1, 'open_folder', path=str(target)))
    assert first.until_reply(1)[-1]['ok'] is True

    assert first.end() == 0
    while (state := second.recv())['type'] != 'state':
        pass
    assert state['operation'] is None
    second.send(_cmd(2, 'open_folder', path=str(target)))
    assert second.until_reply(2)[-1]['ok'] is True
    assert second.end() == 0
