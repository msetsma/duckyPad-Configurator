"""F2 phase 3: the core's handshake, its operation gate, the flow thread and its states, driven by a fake peer."""

import io
import json
import queue
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import TIMEOUT_S, Block, Edit, Fail, Peer, Slow
from dpconfig.entrypoints.core_process import core as core_module
from dpconfig.entrypoints.core_process.core import Core, new_app_state
from dpconfig.entrypoints.core_process.editor import EditorView
from dpconfig.entrypoints.core_process.protocol import PROTOCOL, GetState
from dpconfig.entrypoints.core_process.transport import LineWriter


GET_STATE = {'name': 'get_state'}
# The fake core's copy of the compiler's names (app e2e and unit tests); the hello test keeps it equal.
FAKE_KEYWORDS = Path(__file__).resolve().parents[2] / 'app' / 'src' / 'transport' / 'fake-keywords.json'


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


def test_hello_sends_the_compilers_names(peer: Peer) -> None:
    """F19: the action builder's names, from the compiler's tables, once per hello."""
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    keywords = peer.recv()['keywords']
    assert {'MK_VOLUP', 'MK_PP'} <= set(keywords['media_keys'])
    assert {'CTRL', 'SHIFT', 'ALT', 'GUI'} <= set(keywords['modifiers'])
    assert {'ENTER', 'F13', 'KP_1'} <= set(keywords['keys'])
    assert {'a', '1', ';'} <= set(keywords['combo_chars'])
    assert {'STRING', 'DELAY', 'GOTO_PROFILE', 'OLED_PRINT', 'MOUSE_MOVE'} <= set(keywords['functions'])
    assert {'NEXT_PROFILE', 'MOUSE_WHEEL'} <= set(keywords['commands'])
    fake = json.loads(FAKE_KEYWORDS.read_text(encoding='utf-8'))
    assert fake == keywords, f'rewrite {FAKE_KEYWORDS.name} with the keywords of a HelloReply'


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


def test_end_of_input_during_an_operation_finishes_it(peer: Peer) -> None:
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


def test_end_of_input_finishes_the_edits_already_queued(peer: Peer) -> None:
    """Edits accepted before end of file still run, in order, after the one that blocks them."""
    peer.hello()
    peer.submit(1, Block())
    for cid in (2, 3, 4):
        peer.submit(cid, Edit(value=cid))
    closer = threading.Thread(target=peer.close)
    closer.start()
    closer.join(0.3)
    assert closer.is_alive(), 'the core ended with edits still queued'
    assert peer.edits == []
    peer.release.set()
    closer.join(TIMEOUT_S)
    assert not closer.is_alive()
    assert [value for value, _ in peer.edits] == [2, 3, 4]
    assert [m['ok'] for m in peer.recv_until_reply(4) if m['type'] == 'reply'] == [True] * 4


def test_a_hello_of_another_protocol_detaches_an_accepted_ui(peer: Peer) -> None:
    peer.hello()
    peer.send({'type': 'hello', 'protocol': PROTOCOL + 1})
    assert peer.recv()['accepted'] is False
    peer.send(_cmd(1, GET_STATE))
    assert peer.recv()['error']['code'] == 'no_hello'


def test_a_state_that_cannot_be_built_still_ends_the_operation_and_replies(
    make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A broken model (``take_state`` raises) must not kill the flow thread or leave the gate shut."""
    peer = make_peer()
    peer.hello()
    peer.release.set()
    real = core_module.take_state
    calls = {'n': 0}

    def broken_once(app: Any, view: Any, version: int) -> Any:
        calls['n'] += 1
        if calls['n'] == 1:
            message = 'a broken model'
            raise ValueError(message)
        return real(app, view, version)

    monkeypatch.setattr(core_module, 'take_state', broken_once)
    peer.submit(1, Slow())
    got = peer.recv_until_reply(1)
    assert got[-1]['error'] == {'code': 'internal', 'message': 'state: ValueError: a broken model'}
    assert got[-2]['type'] == 'state'
    assert got[-2]['operation'] is None
    assert peer.core.app.operation is None
    peer.submit(2, Edit(value=2))
    assert peer.recv_until_reply(2)[-1]['ok'] is True


def test_a_path_that_is_not_utf8_goes_out_escaped_and_comes_back_unchanged() -> None:
    """A ``surrogateescape`` path (a non-UTF-8 file name on Linux) in a state must not break ``send``."""
    sink = io.BytesIO()
    writer = LineWriter(sink)
    path = '/media/\udcff\udcfeprofiles/é'
    app = new_app_state()
    app.session.root_path = path
    writer.send(core_module.take_state(app, EditorView(), 1))
    line = sink.getvalue()
    assert writer.alive is True
    assert line.isascii()
    assert line.endswith(b'\n')
    assert json.loads(line)['root_path'] == path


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
    core = Core(writer, new_app_state(), handlers={})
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


def test_target_unknown_is_set_from_a_started_sync_until_a_save_ends_well() -> None:
    """B144: after a Save's sync started and failed, the state says the target is unknown; a good Save clears it."""
    app = new_app_state()
    assert core_module.take_state(app, EditorView(), 1).target_unknown is False
    app.session.mark_sync_started()
    state = core_module.take_state(app, EditorView(), 2)
    assert (state.target_unknown, state.unsaved) == (True, True)
    app.session.mark_saved()
    state = core_module.take_state(app, EditorView(), 3)
    assert (state.target_unknown, state.unsaved) == (False, False)
