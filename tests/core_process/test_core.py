"""F2 phase 3: the core's handshake, its operation gate, the flow thread and its states, driven by a fake peer."""

import queue
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import pytest

from core_process.core_support import TIMEOUT_S, Edit, Fail, Peer, Slow
from dpconfig.entrypoints.core_process.core import Core, new_app_state
from dpconfig.entrypoints.core_process.protocol import PROTOCOL, GetState
from dpconfig.entrypoints.core_process.transport import LineWriter


GET_STATE = {'name': 'get_state'}


@pytest.fixture
def make_peer() -> Iterator[Callable[..., Peer]]:
    """Peers that end at teardown even when the test failed: a core left running would hang pytest's exit."""
    peers: list[Peer] = []

    def make(**kwargs: Any) -> Peer:
        peers.append(Peer(**kwargs))
        return peers[-1]

    yield make
    for peer in peers:
        peer.release.set()
        peer.close()


@pytest.fixture
def peer(make_peer: Callable[..., Peer]) -> Peer:
    return make_peer()


def _cmd(cid: int, command: Mapping[str, object]) -> dict[str, object]:
    return {'type': 'cmd', 'id': cid, 'command': command}


def test_commands_before_hello_are_refused(peer: Peer) -> None:
    peer.send(_cmd(1, GET_STATE))
    peer.submit(2, Edit(value=1))
    assert sorted((m['id'], m['error']['code']) for m in (peer.recv(), peer.recv())) == [
        (1, 'no_hello'),
        (2, 'no_hello'),
    ]
    assert peer.edits == []


def test_hello_answers_the_protocol_and_the_state(peer: Peer) -> None:
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    reply, state = peer.recv(), peer.recv()
    assert (reply['type'], reply['protocol'], reply['accepted'], reply['frozen']) == ('hello', PROTOCOL, True, False)
    assert state['type'] == 'state'
    assert state['operation'] is None
    assert (state['unsaved'], state['profile_names'], state['connection']) == (False, [], 'none')


def test_hello_of_another_protocol_is_refused_and_keeps_commands_out(peer: Peer) -> None:
    peer.send({'type': 'hello', 'protocol': PROTOCOL + 1})
    assert peer.recv()['accepted'] is False
    peer.send(_cmd(1, GET_STATE))
    assert peer.recv()['error']['code'] == 'no_hello'


def test_get_state_sends_the_state_then_the_reply(peer: Peer) -> None:
    peer.hello()
    peer.send(_cmd(7, GET_STATE))
    assert [(m['type'], m.get('id'), m.get('ok')) for m in peer.recv_until_reply(7)] == [
        ('state', None, None),
        ('reply', 7, True),
    ]


def test_bad_lines_are_answered_and_the_core_goes_on(peer: Peer) -> None:
    peer.hello()
    peer.send_line(b'not json')
    peer.send({'type': 'cmd', 'id': 4, 'command': {'name': 'no_such_command'}})
    peer.send({'type': 'cmd', 'id': True, 'command': GET_STATE})
    peer.send({'type': 'nonsense'})
    peer.send(_cmd(5, GET_STATE))
    got = peer.recv_until_reply(5)
    assert [(m['type'], m.get('id'), (m.get('error') or {}).get('code')) for m in got] == [
        ('error', None, 'bad_message'),
        ('reply', 4, 'bad_message'),
        ('error', None, 'bad_message'),
        ('error', None, 'bad_message'),
        ('state', None, None),
        ('reply', 5, None),
    ]


def test_edits_run_in_order_on_one_flow_thread_and_send_state_before_reply(peer: Peer) -> None:
    peer.hello()
    for value in range(1, 6):
        peer.submit(value, Edit(value=value))
    got = peer.recv_until_reply(5)
    assert [(m['type'], m.get('id')) for m in got] == [
        pair for cid in range(1, 6) for pair in (('state', None), ('reply', cid))
    ]
    assert [m['ok'] for m in got if m['type'] == 'reply'] == [True] * 5
    versions = [m['version'] for m in got if m['type'] == 'state']
    assert versions == sorted(set(versions))
    assert [value for value, _ in peer.edits] == [1, 2, 3, 4, 5]
    assert {thread for _, thread in peer.edits} == {'core-flow'}


def test_the_gate_refuses_edits_and_operations_during_an_operation_and_never_queues_them(peer: Peer) -> None:
    peer.hello()
    peer.submit(1, Slow())
    accepted = peer.recv()
    assert (accepted['type'], accepted['operation']) == ('state', 'slow')
    for cid in range(2, 102):
        peer.submit(cid, Edit(value=cid))
    peer.submit(102, Slow())
    refusals = [peer.recv() for _ in range(101)]
    assert [(m['id'], m['ok'], m['error']['code']) for m in refusals] == [
        (cid, False, 'refused') for cid in range(2, 103)
    ]
    assert all(m['error']['message'] == 'slow is running' for m in refusals)
    peer.release.set()
    end = peer.recv_until_reply(1)
    assert [(m['type'], m.get('operation'), m.get('ok')) for m in end] == [('state', None, None), ('reply', None, True)]
    assert end[0]['version'] > accepted['version']
    assert peer.edits == []
    peer.submit(103, Edit(value=103))
    assert peer.recv_until_reply(103)[-1]['ok'] is True
    assert [value for value, _ in peer.edits] == [103]


def test_get_state_during_an_operation_answers_at_once_with_the_operation(peer: Peer) -> None:
    """A reloaded page asks for the state before it enables controls; it must see the running operation."""
    peer.hello()
    peer.submit(1, Slow())
    accepted = peer.recv()
    peer.send(_cmd(2, GET_STATE))
    state, reply = peer.recv(), peer.recv()
    assert (state['type'], state['operation'], state['version']) == ('state', 'slow', accepted['version'])
    assert (reply['id'], reply['ok']) == (2, True)


def test_a_failing_command_is_an_internal_error_and_the_core_goes_on(peer: Peer) -> None:
    peer.hello()
    peer.submit(1, Fail())
    peer.submit(2, Edit(value=2))
    got = peer.recv_until_reply(2)
    replies = [m for m in got if m['type'] == 'reply']
    assert [(m['id'], m['ok']) for m in replies] == [(1, False), (2, True)]
    assert replies[0]['error'] == {'code': 'internal', 'message': 'RuntimeError: a bug in a command'}


def test_a_command_without_a_handler_is_an_internal_error(make_peer: Callable[..., Peer]) -> None:
    peer = make_peer(handlers={})
    peer.hello()
    peer.submit(1, Edit())
    assert peer.recv_until_reply(1)[-1]['error'] == {'code': 'internal', 'message': 'no handler for edit'}


def test_end_of_input_during_an_operation_finishes_it_and_the_queued_edits(peer: Peer) -> None:
    """Rule 4: the UI is gone, but a running operation (a Save in its writes) completes before the core ends."""
    peer.hello()
    peer.submit(1, Edit(value=1))
    peer.submit(2, Slow())
    peer.recv_until_reply(1)
    closer = threading.Thread(target=peer.close)
    closer.start()
    closer.join(0.3)
    assert closer.is_alive(), 'the core ended while the operation still ran'
    peer.release.set()
    closer.join(TIMEOUT_S)
    assert not closer.is_alive()
    assert peer.recv_until_reply(2)[-1]['ok'] is True


class _DeadPipe:
    """A stdout whose reader is gone: every write fails."""

    def __init__(self) -> None:
        self.writes = 0

    def write(self, _data: bytes) -> int:
        self.writes += 1
        raise BrokenPipeError

    def flush(self) -> None:
        pass


def test_a_dead_stdout_never_stops_a_command() -> None:
    """B177 at the transport: the first failed write marks the UI gone; the commands still run to their end."""
    pipe = _DeadPipe()
    writer = LineWriter(pipe)
    ran: list[Edit] = []
    core = Core(writer, new_app_state(), handlers={Edit: ran.append})
    lines: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
    serving = threading.Thread(target=core.serve, args=(iter(lines.get, None),))
    serving.start()
    lines.put(b'{"type":"hello","protocol":%d}\n' % PROTOCOL)
    for cid in range(1, 4):
        lines.put(b'{"type":"cmd","id":%d,"command":{"name":"get_state"}}\n' % cid)
    lines.put(None)
    serving.join(TIMEOUT_S)
    assert not serving.is_alive()
    assert writer.alive is False
    assert pipe.writes == 1


def test_edits_still_run_after_stdout_died() -> None:
    pipe = _DeadPipe()
    ran: list[Edit] = []
    peer_core = Core(LineWriter(pipe), new_app_state(), handlers={Edit: ran.append})
    lines: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
    serving = threading.Thread(target=peer_core.serve, args=(iter(lines.get, None),))
    serving.start()
    lines.put(b'{"type":"hello","protocol":%d}\n' % PROTOCOL)
    deadline = time.monotonic() + TIMEOUT_S
    while pipe.writes == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    for value in range(3):
        peer_core.submit(value, Edit(value=value))
    lines.put(None)
    serving.join(TIMEOUT_S)
    assert [edit.value for edit in ran] == [0, 1, 2]


def test_get_state_is_a_query() -> None:
    assert GetState.kind == 'query'
