"""Undo and Redo stop at a load (dpc-5be): no step of the profiles before it is left, on every way to load.

A load that is cancelled or fails, a Save and a Connect that keeps the open copy leave the steps as they are.
Pull's load is in ``test_git``.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig
from core_process.test_operations import MIXED_TREE, PRO, _snapshot, _write
from core_process.test_pad_copies import KEEP_COPY, PAD, _copy, _rig
from dpconfig.entrypoints.core_process.operations import CoreGrid
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE
from dpconfig.service_layer import connect_prompts


Command = dict[str, Any]
Answers = Mapping[str, object]
MakeRig = Callable[[], Rig]

NO_STEPS = {'undo': None, 'redo': None}
STEPS = {'undo': 'edit script', 'redo': 'rename profile'}
USE_PAD = 0
DISCARD_NO: Answers = {connect_prompts.UNSAVED_TITLE: False}
SCAN: list[Mapping[str, object]] = [PRO]


def _run(rig: Rig, command: Command, answers: Answers | None = None) -> None:
    """``Rig.ok`` with the answers by title or by kind: the folder picker and the model questions have no title."""
    given = answers or {}
    rig.peer.send({'type': 'cmd', 'id': 9000, 'command': command})
    while (message := rig.peer.recv())['type'] != 'reply':
        if message['type'] == 'question':
            kind = message['kind']
            default = kind.startswith(('ask', 'save_preview')) or None
            rig.peer.answer(message['id'], given.get(message['title'] or kind, given.get(kind, default)))
    assert message['ok'] is True, message


def _leave_steps(rig: Rig) -> None:
    """One step to undo and one to redo."""
    rig.edit_first_key('STRING before the load')
    rig.ok({'name': 'rename_profile', 'new_name': 'Before'})
    rig.ok({'name': 'undo'})
    assert rig.state()['history'] == STEPS


def _other_folder(rig: Rig) -> Path:
    folder = rig.side.root / 'other'
    _write(folder, MIXED_TREE)
    return folder


def _change_pad(rig: Rig) -> None:
    (rig.side.target / 'profile_Coding' / 'key2.txt').write_bytes(b'STRING on the pad\n')


def _connect(rig: Rig) -> None:
    rig.ok({'name': 'connect'})


def _connect_then_new_copy(rig: Rig) -> None:
    _connect(rig)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    rig.ok({'name': 'new_profile', 'new_name': 'Mine'})
    rig.ok({'name': 'select_key', 'slot': 0})
    rig.ok({'name': 'rename_key', 'profile': 0, 'slot': 0, 'text': 'Key'})
    rig.ok({'name': 'set_allow_abort', 'value': True})  # so later typing in this key is a step of its own
    rig.ok({'name': 'save'})


def _connect_then_change_pad(rig: Rig) -> None:
    _connect(rig)
    _change_pad(rig)


def _new_copy_then_change_pad(rig: Rig) -> None:
    _connect_then_new_copy(rig)
    _change_pad(rig)


def _open_target(rig: Rig) -> None:
    rig.open()


@dataclass(frozen=True)
class Case:
    """``before`` opens the first profiles, ``command`` is the load; ``{root}`` in a path is the rig's folder."""

    before: Callable[[Rig], None]
    command: Command
    answers: Answers = field(default_factory=dict)
    scan: tuple[Mapping[str, object], ...] = (PRO,)


def _placed(rig: Rig, value: object) -> object:
    return value.replace('{root}', str(rig.side.root)) if isinstance(value, str) else value


def _do(rig: Rig, case: Case) -> None:
    command = {name: _placed(rig, value) for name, value in case.command.items()}
    _run(rig, command, {name: _placed(rig, value) for name, value in case.answers.items()})


LOADS = {
    'open_folder': Case(_open_target, {'name': 'open_folder', 'path': '{root}/other'}),
    'open_folder_picked': Case(_open_target, {'name': 'open_folder', 'path': None}, {'askdirectory': '{root}/other'}),
    'open_folder_again': Case(_open_target, {'name': 'open_folder', 'path': '{root}/target'}),
    'open_folder_over_a_copy': Case(_connect, {'name': 'open_folder', 'path': '{root}/other'}),
    'new_pad_copy': Case(_connect, {'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'}),
    'open_pad_copy': Case(_connect_then_new_copy, {'name': 'open_pad_copy', 'folder': PAD}),
    'open_pad_copy_again': Case(_connect, {'name': 'open_pad_copy', 'folder': PAD}),
    'connect_makes_the_copy': Case(_open_target, {'name': 'connect'}),
    'connect_opens_the_closed_copy': Case(_connect_then_new_copy, {'name': 'connect'}),
    'connect_use_the_pads_profiles': Case(_connect_then_change_pad, {'name': 'connect'}, {DIFF_TITLE: USE_PAD}),
    'connect_keep_the_closed_copy': Case(_new_copy_then_change_pad, {'name': 'connect'}, {DIFF_TITLE: KEEP_COPY}),
    'connect_falls_back_to_a_folder': Case(
        _open_target, {'name': 'connect'}, {'askdirectory': '{root}/other'}, scan=()
    ),
}


@pytest.mark.parametrize('name', LOADS)
def test_a_load_leaves_no_step_of_the_profiles_before_it(
    tmp_path: Path, make_peer: Callable[..., Peer], name: str
) -> None:
    case = LOADS[name]
    rig = _rig(tmp_path, make_peer, [*case.scan])
    _other_folder(rig)
    case.before(rig)
    _leave_steps(rig)
    loads = rig.state()['loads']
    _do(rig, case)
    loaded = rig.state()
    assert loaded['loads'] > loads
    assert (loaded['history'], loaded['unsaved'], loaded['selected_key']) == (NO_STEPS, False, None)
    for step in ('undo', 'redo'):
        assert rig.run({'name': step})['error']['code'] == 'invalid'
    after = rig.state()
    assert (after['profile_names'], after['profile'], after['unsaved']) == (
        loaded['profile_names'],
        loaded['profile'],
        False,
    )


@pytest.mark.parametrize('step', ['undo', 'redo'])
def test_a_save_never_writes_the_profiles_of_the_copy_open_before(
    tmp_path: Path, make_peer: Callable[..., Peer], step: str
) -> None:
    rig = _rig(tmp_path, make_peer)
    for script in rig.side.target.rglob('key*.txt'):
        script.write_bytes(b'STRING first pad\n')  # needs no user header, so it compiles in any copy
    _connect(rig)
    _leave_steps(rig)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    rig.run({'name': step})
    rig.asked.clear()
    rig.ok({'name': 'save'})
    assert [kind for kind, _title, _text in rig.asked if kind == 'showerror'] == []
    assert [rel for rel in _snapshot(_copy(rig, 'new-1')) if rel.startswith('profile_') and '/' in rel] == []


KEEPS = {
    'open_folder_no_to_the_unsaved_question': Case(
        _open_target, {'name': 'open_folder', 'path': '{root}/other'}, DISCARD_NO
    ),
    'open_folder_cancelled_at_the_picker': Case(
        _open_target, {'name': 'open_folder', 'path': None}, {'askdirectory': ''}
    ),
    'open_folder_that_does_not_load': Case(_open_target, {'name': 'open_folder', 'path': '{root}/missing'}),
    'new_pad_copy_no_to_the_unsaved_question': Case(
        _connect, {'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'}, DISCARD_NO
    ),
    'open_pad_copy_that_is_not_there': Case(_connect, {'name': 'open_pad_copy', 'folder': 'gone'}),
    'connect_no_to_the_unsaved_question': Case(_open_target, {'name': 'connect'}, DISCARD_NO),
    'connect_cancelled_at_the_changed_pad': Case(_connect_then_change_pad, {'name': 'connect'}, {DIFF_TITLE: None}),
    'connect_keeps_the_open_copy': Case(_connect, {'name': 'connect'}),
    'connect_keeps_the_open_copy_over_a_changed_pad': Case(
        _connect_then_change_pad, {'name': 'connect'}, {DIFF_TITLE: KEEP_COPY}
    ),
    'connect_finds_nothing': Case(_open_target, {'name': 'connect'}, {'askokcancel': False}, scan=()),
    'connect_fallback_no_to_the_unsaved_question': Case(
        _open_target, {'name': 'connect'}, {'askdirectory': '{root}/other', **DISCARD_NO}, scan=()
    ),
    'library_root_while_a_copy_is_open': Case(_connect, {'name': 'set_library_root', 'path': '{root}/library2'}),
    'save': Case(_open_target, {'name': 'save'}),
    'save_into_a_copy': Case(_connect, {'name': 'save'}),
    'deploy': Case(_connect, {'name': 'deploy'}),
}


@pytest.mark.parametrize('name', KEEPS)
def test_what_loads_nothing_keeps_the_steps(tmp_path: Path, make_peer: Callable[..., Peer], name: str) -> None:
    case = KEEPS[name]
    rig = _rig(tmp_path, make_peer, [*case.scan])
    _other_folder(rig)
    case.before(rig)
    _leave_steps(rig)
    first = rig.state()['profile_names'][0]
    _do(rig, case)
    assert rig.state()['history'] == STEPS
    rig.ok({'name': 'redo'})
    assert rig.state()['profile_names'][0] == 'Before'
    rig.ok({'name': 'undo'})
    assert rig.state()['profile_names'][0] == first


@pytest.mark.parametrize('name', ['open_folder', 'connect_makes_the_copy'])
def test_a_load_put_back_after_its_tree_was_read_keeps_the_steps(
    tmp_path: Path, make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """``connect_flow._restore_model``: the profiles before the load come back, with ``State.loads`` counted up."""
    rig = _rig(tmp_path, make_peer)
    other = _other_folder(rig)
    rig.open()
    _leave_steps(rig)
    names, loads = rig.state()['profile_names'], rig.state()['loads']

    def fails(_grid: CoreGrid) -> None:
        raise OSError('no display')

    with monkeypatch.context() as patched:
        patched.setattr(CoreGrid, 'enable_buttons', fails)
        _do(rig, LOADS[name])
    state = rig.state()
    assert state['loads'] == loads + 2  # the load, then the profiles put back
    assert (state['profile_names'], state['history'], state['editable']) == (names, STEPS, False)
    assert rig.run({'name': 'undo'})['ok'] is False  # editing is off until a load

    rig.ok({'name': 'open_folder', 'path': str(other)})
    state = rig.state()
    assert (state['history'], state['editable']) == (NO_STEPS, True)
