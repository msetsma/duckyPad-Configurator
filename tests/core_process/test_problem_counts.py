"""B202: the profile list's problem counts are checked between commands, not in one stall under the core's lock."""

import uuid
from typing import Any

from core_process.core_support import Peer
from dpconfig.domain.duck_objs import dp_key, dp_profile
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
