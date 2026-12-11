"""B202: the profile list's problem counts are checked between commands, not in one stall under the core's lock."""

import uuid
from typing import Any

import pytest

from core_process.core_support import Peer
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.entrypoints.core_process import core as core_module
from dpconfig.entrypoints.core_process.core import build_core, new_app_state, take_state
from dpconfig.entrypoints.core_process.editor import EditorView
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.protocol import PROTOCOL
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState


BAD_KEYS = (0, 1, 3)  # each profile's count of keys whose script fails
KEYS = 5


def _profile(row: int, bad: int) -> dp_profile:
    profile = dp_profile()
    profile.name = f'p{row}'
    for slot in range(KEYS):
        key = dp_key()
        command = 'NOT_A_COMMAND' if slot < bad else 'CONTROL c'
        key.script = f'{command}\nSTRING {uuid.uuid4().hex}'  # no other test compiled it: not checked yet
        profile.keylist[slot] = key
    return profile


def _app() -> AppState:
    app = new_app_state()
    app.session.profiles = [_profile(row, bad) for row, bad in enumerate(BAD_KEYS)]
    return app


def _peer(app: AppState) -> Peer:
    def build(writer: LineWriter, state: AppState) -> Any:
        return build_core(writer, state, Adapters.real(AppConfig.from_env({})))

    return Peer(build=build, app=app)


def _counts(state: dict[str, Any]) -> list[int | None]:
    return [summary['problems'] for summary in state['profile_summaries']]


def test_b202_a_state_compiles_no_script_outside_the_shown_profile() -> None:
    state = take_state(_app(), EditorView(), 0)
    assert [summary.problems for summary in state.profile_summaries] == [None, None, None]


def test_b202_idle_states_fill_in_the_counts() -> None:
    peer = _peer(_app())
    try:
        peer.send({'type': 'hello', 'protocol': PROTOCOL})
        state = peer.recv_until_type('state')  # the hello's: the newest, whether the idle ticks ran before it or not
        while None in _counts(state):
            state = peer.recv_until_type('state')
        assert _counts(state) == list(BAD_KEYS)
    finally:
        peer.close()


def _states_until_counted(peer: Peer) -> list[dict[str, Any]]:
    """Each state from the first until every count is known, once each: the hello sends the last state again."""
    states: list[dict[str, Any]] = []
    while not states or None in _counts(states[-1]):
        state = peer.recv_until_type('state')
        if not states or state['version'] != states[-1]['version']:
            states.append(state)
    return states


def test_b206_an_idle_state_goes_out_only_when_a_row_count_fills_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """A slice that compiled a script but filled in no row sent a state too: about 20 a second on a large tree."""
    monkeypatch.setattr(core_module, 'CHECK_SLICE_S', 0)  # each slice compiles one script
    peer = _peer(_app())
    try:
        peer.send({'type': 'hello', 'protocol': PROTOCOL})
        unknown = [_counts(state).count(None) for state in _states_until_counted(peer)]
    finally:
        peer.close()
    assert unknown == sorted(set(unknown), reverse=True)  # every state after the first knows one more row
    assert unknown[-1] == 0


def test_b208_a_background_result_that_raises_stops_no_problem_count() -> None:
    """The idle hook raised before it counted; the call is dropped before it is applied, so it raises once."""
    app = _app()
    applied: list[object] = []

    def apply(result: object) -> None:
        applied.append(result)
        message = 'a broken background result'
        raise RuntimeError(message)

    app.background.start('test-call', lambda: None, apply)
    peer = _peer(app)
    try:
        peer.send({'type': 'hello', 'protocol': PROTOCOL})
        states = _states_until_counted(peer)
    finally:
        peer.close()
    assert _counts(states[-1]) == list(BAD_KEYS)
    assert applied == [None]
