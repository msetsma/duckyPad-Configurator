"""Choices whose No goes on (loads a 2020, keeps files and writes) and a UI gone before it answers.

Rule 4 of ``docs/f2-new-ui/README.md`` with D17: a missing answer cancels such an operation
instead of counting as No. The scenarios, fakes and runs are those of ``test_operations``.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import Peer
from core_process.test_operations import (
    GONE,
    NOTICE,
    SCENARIOS,
    STALE,
    Side,
    Step,
    _core_build,
    _model,
    _run_core,
    _run_direct,
    _side,
)
from dpconfig.entrypoints.core_process.protocol import PROTOCOL
from dpconfig.service_layer import connect_prompts


@pytest.mark.parametrize('how', [*GONE, 'malformed'])
@pytest.mark.parametrize('at', [STALE, NOTICE], ids=['stale_key_files', 'skipped_notice'])
def test_a_gone_ui_at_a_save_question_that_goes_on_writing_cancels_the_save(
    tmp_path: Path, make_peer: Callable[..., Peer], at: tuple[str, str], how: str
) -> None:
    """D17: No at the stale key file question keeps the old files and OK at the skipped-items notice goes on,
    and both go on writing, so no answer must cancel the Save, not answer for the user.

    The Save stops before its device backup and sync: the target keeps its files, the edits stay
    unsaved, the old files are not remembered as kept (``skipped_on_load.keep`` is not called), and
    a notice that got no answer is still owed to the next Save.
    """
    scenario = SCENARIOS['open_and_save_every_data_loss_question']
    index = scenario.order.index(at)
    save = scenario.steps.index(Step('save'))
    before = _run_direct(_side(tmp_path, 'before', scenario), scenario.answers[:index], last_step=save - 1)
    peers: list[Peer] = []

    def capture(**kwargs: Any) -> Peer:
        peers.append(make_peer(**kwargs))
        return peers[-1]

    side = _side(tmp_path, 'core', scenario)
    first = before.steps_with_questions[0]
    core = _run_core(side, scenario.answers[:index], capture, gone_at=index, how=how, first_asking_step=first)
    assert core.order()[-1] == at or how == 'failed_write'
    assert core.files == before.files
    assert core.model[-1] is True  # unsaved
    skipped = peers[0].core.app.session.skipped_on_load
    assert not skipped.kept
    assert (skipped.pending_notice() != '') == (at == NOTICE)
    assert all(status != 'Done!' for status in core.statuses)


def _open(peer: Peer, side: Side, cid: int, answers: Sequence[object]) -> list[dict[str, Any]]:
    """``open_folder`` on the target, answering its questions from ``answers`` in turn; its messages."""
    peer.send({'type': 'cmd', 'id': cid, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    got: list[dict[str, Any]] = []
    left = list(answers)
    while not ((message := peer.recv())['type'] == 'reply' and message['id'] == cid):
        got.append(message)
        if message['type'] == 'question':
            peer.answer(message['id'], left.pop(0))
    return [*got, message]


@pytest.mark.parametrize('how', ['new_hello', 'refused_hello', 'end_of_input', 'malformed_answer'])
@pytest.mark.parametrize('at', ['made_from', 'use_on'])
def test_a_model_question_without_an_answer_keeps_the_previous_target(
    tmp_path: Path, make_peer: Callable[..., Peer], at: str, how: str
) -> None:
    """No means the duckyPad 2020 here, so a gone UI must not answer No: the load is cancelled (B6 keeps the target).

    The first Open loads the folder as a Pro folder for a Pro; the second one loses its UI at a model question.
    """
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_core_build(side))
    peer.hello()
    assert _open(peer, side, 1, [True, True])[-1]['ok'] is True
    session = peer.core.app.session
    before = _model(session, side)
    peer.send({'type': 'cmd', 'id': 2, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    made_from = peer.recv_until_type('question')
    question = made_from
    if at == 'use_on':
        peer.answer(made_from['id'], False)  # a 2020 folder, to be sure the answer below decides nothing
        question = peer.recv_until_type('question')
    assert question['kind'] == 'askyesno'
    match how:
        case 'new_hello':
            peer.send({'type': 'hello', 'protocol': PROTOCOL})
        case 'refused_hello':
            peer.send({'type': 'hello', 'protocol': PROTOCOL + 1})
        case 'end_of_input':
            peer.close()
        case 'malformed_answer':
            peer.send({'type': 'answer', 'id': question['id'], 'value': 'yes'})
    peer.close()
    assert _model(session, side) == before
    assert session.device.device_type == session.device.dp24


@pytest.mark.parametrize(
    ('platform', 'hint'),
    [('darwin', connect_prompts.INPUT_MONITORING_HINT), ('linux', connect_prompts.UDEV_RULE_HINT)],
    ids=['macos_input_monitoring', 'linux_udev_rule'],
)
def test_a_scan_failed_question_without_an_answer_loads_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer], platform: str, hint: str
) -> None:
    """The core shows the platform's hint (F6, F2 5.4), OK asks for a folder. A gone UI does nothing."""
    scenario = replace(SCENARIOS['connect_finds_nothing_and_opens_a_folder'], scan=None, platform=platform)
    side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_core_build(side))
    peer.hello()
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'connect'}})
    question = peer.recv_until_type('question')
    assert (question['kind'], question['title']) == ('askokcancel', 'Info')
    assert question['message'] == connect_prompts.open_failed_text(hint)
    assert 'sudo!' not in question['message']  # not Tk's "please run me in sudo!"
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    end = peer.recv_until_reply(1)
    assert end[-1]['ok'] is True
    assert [m for m in end if m['type'] == 'question'] == []
    assert side.opened_urls == []
    assert peer.core.app.session.root_path == ''
