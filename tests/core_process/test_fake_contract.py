"""The fake core's contract: recordings of the real core that the page's fake core must replay.

Each scenario runs through a real core (the real adapters over a copy of a profile folder: a local
folder reaches no device). The messages the page reacts to are kept in a recording under
``app/src/transport/contract/``, and ``app/src/transport/contract.test.ts`` sends the same commands
and answers to the fake core (``fake.ts``) and expects the same messages. So a question, a button or a
reply the core changes fails here until the recording is written again, and then fails in Vitest until
the fake asks the same. Write the recordings again with ``DUCKYPAD_REGEN_CONTRACT=1``.
"""

import json
import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from profile_support import STDLIB_LINES, TREES

from core_process.core_support import Peer
from dpconfig.entrypoints.core_process import snippets
from dpconfig.entrypoints.core_process.core import build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.snippet_store import SnippetStore
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState


CONTRACT_DIR = Path(__file__).resolve().parents[2] / 'app' / 'src' / 'transport' / 'contract'
REGEN_ENV = 'DUCKYPAD_REGEN_CONTRACT'
FOLDER = '<folder>'  # the scenario's folder in a recorded command; the replay picks its own


@dataclass(frozen=True)
class Step:
    """One command, as the page sends it, and the answers to its questions in order."""

    command: Mapping[str, object]
    answers: Sequence[object] = ()


@dataclass(frozen=True)
class Scenario:
    """A recording's folder and commands. With ``state``, each reply comes after the editor fields of the last state."""

    tree: str
    steps: Sequence[Step]
    state: bool = False


def _cmd(name: str, **fields: object) -> Step:
    return Step({'name': name, **fields})


OPEN_PRO = Step({'name': 'open_folder', 'path': FOLDER}, (True, True))
OPEN_2020 = Step({'name': 'open_folder', 'path': FOLDER}, (False, False))
# F22c: copy key 1 of the first profile (Coding; the fake's Shortcuts), paste it onto itself (nothing unsaved), into an empty slot and over key 1 of
# the second (Media in both), undo each and redo; the refusals of an empty clipboard, an empty or unshown slot, no undo and no redo.
KEY_CLIPBOARD_PRO = (
    _cmd('copy_key', slot=0),
    OPEN_PRO,
    _cmd('paste_key', slot=10),
    _cmd('copy_key', slot=2),
    _cmd('copy_key', slot=30),
    _cmd('copy_key', slot=0),
    _cmd('paste_key', slot=0),
    _cmd('undo'),
    _cmd('select_profile', index=1),
    _cmd('paste_key', slot=10),
    _cmd('undo'),
    _cmd('undo'),
    _cmd('paste_key', slot=0),
    _cmd('undo'),
    _cmd('redo'),
    _cmd('redo'),
    _cmd('paste_key', slot=30),
)
# A 2020 shows no column 4: a paste there is refused, a paste into a shown slot is not.
KEY_CLIPBOARD_2020 = (OPEN_2020, _cmd('copy_key', slot=0), _cmd('paste_key', slot=3), _cmd('paste_key', slot=5))


FIRST = '1'.zfill(32)
SNIPPETS = (
    _cmd('save_snippet', snippet_name='No clipboard', slot=None),
    OPEN_PRO,
    _cmd('save_snippet', snippet_name='  Shortcut  ', slot=0),
    _cmd('save_snippet', snippet_name='SHORTCUT', slot=0),
    _cmd('copy_key', slot=0),
    _cmd('save_snippet', snippet_name='Another', slot=None),
    _cmd('rename_snippet', id=FIRST, snippet_name='another'),
    _cmd('rename_snippet', id=FIRST, snippet_name='Action'),
    _cmd('select_profile', index=1),
    _cmd('insert_snippet', id=FIRST, slot=0),
    _cmd('undo'),
    _cmd('remove_snippet', id=FIRST),
    _cmd('insert_snippet', id=FIRST, slot=0),
)

SCENARIOS = {
    'snippets': Scenario('pro_typical', SNIPPETS, state=True),
    'open_folder_pro': Scenario('pro_typical', (OPEN_PRO,)),
    'open_folder_2020': Scenario('pro_typical', (OPEN_2020,)),
    'key_clipboard_pro': Scenario('pro_typical', KEY_CLIPBOARD_PRO, state=True),
    'key_clipboard_2020': Scenario('pro_typical', KEY_CLIPBOARD_2020, state=True),
    # F21: rename Coding, remove Gaming, then Save twice: Cancel at the preview, then Save.
    'save_folder_preview': Scenario(
        'pro_typical',
        (
            Step({'name': 'open_folder', 'path': FOLDER}, (True, True)),
            Step({'name': 'rename_profile', 'new_name': 'Work'}),
            Step({'name': 'select_profile', 'index': 2}),
            Step({'name': 'remove_profile'}, (True,)),
            Step({'name': 'save'}, (True, False)),
            Step({'name': 'save'}, (True, True)),
        ),
    ),
    # F21: after a first Save, the header is a change outside the profiles, and a script edit changes its own profile.
    'save_folder_edits': Scenario(
        'pro_typical',
        (
            Step({'name': 'open_folder', 'path': FOLDER}, (True, True)),
            Step({'name': 'save'}, (True,)),
            Step({'name': 'store_header', 'text': 'DEFINE HDR_DELAY 30\nFUN GREET()\n    STRING hi\nEND_FUN\n'}),
            Step({'name': 'save'}, (True,)),
            Step({'name': 'select_profile', 'index': 1}),
            Step({'name': 'select_key', 'slot': 0}),
            Step({'name': 'store_script', 'profile': 1, 'slot': 0, 'tab': 'press', 'text': 'STRING edited'}),
            Step({'name': 'select_profile', 'index': 0}),
            Step({'name': 'save'}, (True,)),
        ),
    ),
}


def _kept(message: Mapping[str, Any]) -> dict[str, Any] | None:
    """What the recording keeps of a core message: the questions and the replies, without their ids."""
    match message['type']:
        case 'question':
            return {key: message[key] for key in ('type', 'kind', 'title', 'message', 'buttons', 'preview')}
        case 'reply':
            return {'type': 'reply', 'ok': message['ok'], 'error': (message['error'] or {}).get('code')}
        case _:
            return None


def _editor(state: Mapping[str, Any]) -> dict[str, Any]:
    """What a recording with ``state`` keeps of the last state before a reply: the fields both cores share."""
    return {
        'type': 'state',
        'unsaved': state['unsaved'],
        'selected_profile': state['selected_profile'],
        'selected_key': state['selected_key'],
        'history': state['history'],
        'clipboard': state['clipboard'] is not None,
        **({'snippets': [item['name'] for item in state['snippets']]} if state['snippets'] else {}),
    }


def _run(peer: Peer, scenario: Scenario, folder: Path) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    last: Mapping[str, Any] = {}
    for cid, step in enumerate(scenario.steps, start=1):
        command = {key: str(folder) if value == FOLDER else value for key, value in step.command.items()}
        peer.send({'type': 'cmd', 'id': cid, 'command': command})
        answers = list(step.answers)
        while True:
            message = peer.recv()
            if message['type'] == 'question':
                peer.answer(message['id'], answers.pop(0))
            if message['type'] == 'state':
                last = message
            if message['type'] == 'reply' and scenario.state:
                kept.append(_editor(last))
            if (entry := _kept(message)) is not None:
                kept.append(entry)
            if message['type'] == 'reply' and message['id'] == cid:
                break
        assert not answers, f'unasked answers left: {answers}'
    return kept


def _record(name: str, scenario: Scenario, tmp_path: Path, make_peer: Callable[..., Peer]) -> dict[str, Any]:
    folder = tmp_path / scenario.tree
    shutil.copytree(TREES / scenario.tree, folder)

    def build(writer: LineWriter, app: AppState) -> Any:
        app.session.settings.stdlib_line_list = list(STDLIB_LINES)  # Save compiles; no fetch in tests
        adapters = replace(Adapters.real(AppConfig.from_env({})), snippets=SnippetStore(tmp_path / 'snippets'))
        return build_core(writer, app, adapters)

    peer = make_peer(build=build)
    peer.hello()
    steps = [{'command': dict(step.command), 'answers': list(step.answers)} for step in scenario.steps]
    return {
        'scenario': name,
        'tree': scenario.tree,
        'state': scenario.state,
        'steps': steps,
        'messages': _run(peer, scenario, folder),
    }


@pytest.mark.parametrize('name', SCENARIOS)
def test_the_recording_is_what_the_real_core_sends_now(
    tmp_path: Path, make_peer: Callable[..., Peer], name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Stable ids let later steps address the same files in the recording and the fake.
    ids = iter((FIRST, '2'.zfill(32)))
    monkeypatch.setattr(snippets, 'new_snippet_id', lambda: next(ids))
    text = json.dumps(_record(name, SCENARIOS[name], tmp_path, make_peer), indent=2, ensure_ascii=False) + '\n'
    path = CONTRACT_DIR / f'{name}.json'
    if os.environ.get(REGEN_ENV) == '1':
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='\n')
    assert path.is_file(), f'no recording {path.name}; write it with {REGEN_ENV}=1'
    assert path.read_text(encoding='utf-8') == text, f'{path.name} is stale; write it again with {REGEN_ENV}=1'


def test_every_recording_has_a_scenario() -> None:
    recorded = {path.stem for path in CONTRACT_DIR.glob('*.json')}
    assert recorded == set(SCENARIOS)
