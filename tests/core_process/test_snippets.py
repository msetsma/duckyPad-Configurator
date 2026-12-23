"""F22d: the snippet library through messages only, over a copy of a profile folder and a temp snippet folder.

A snippet is a whole key under a name (owner decision 6). ``insert_snippet`` is a paste: it
replaces the slot's key and ``undo`` brings that key back. The library outlasts the core.
"""

import shutil
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from profile_support import TREES

from core_process.core_support import Peer
from core_process.test_editor import Ui
from dpconfig.entrypoints.core_process.core import build_core
from dpconfig.entrypoints.core_process.editor import NOTHING_TO_EDIT_TEXT
from dpconfig.entrypoints.core_process.key_clipboard import EMPTY_CLIPBOARD_TEXT
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.protocol import (
    CommandKind,
    InsertSnippet,
    RemoveSnippet,
    RenameSnippet,
    SaveSnippet,
)
from dpconfig.entrypoints.core_process.snippet_store import SnippetStore
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState


COPY_VIEW = {'key_name': 'Copy', 'key_name_line2': 'Text', 'color': '#ee82ee'}  # pro_typical's Coding, key 1


class Cores:
    """Cores over one snippet folder; ``start`` makes one, ``load`` one with a copy of ``pro_typical`` open."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.store = SnippetStore(root / 'snippets')
        self.peers: list[Peer] = []

    def start(self) -> Ui:
        def build(writer: LineWriter, app: AppState) -> Any:
            return build_core(writer, app, replace(Adapters.real(AppConfig.from_env({})), snippets=self.store))

        self.peers.append(Peer(build=build))
        ui = Ui(self.peers[-1])
        ui.peer.hello()
        ui.ok('get_state')
        return ui

    def load(self, *, pro: bool = True) -> Ui:
        ui = self.start()
        target = self.root / f'target_{len(self.peers)}'
        shutil.copytree(TREES / ('pro_typical' if pro else 'dp20_typical'), target)
        ui.ok('open_folder', (pro,), path=str(target))  # the tree's own model (dpc-7yv)
        return ui

    def files(self) -> list[str]:
        return sorted(path.name for path in self.store.folder.iterdir()) if self.store.folder.is_dir() else []


@pytest.fixture
def cores(tmp_path: Path) -> Iterator[Cores]:
    made = Cores(tmp_path)
    yield made
    for peer in made.peers:
        peer.close()


def _names(ui: Ui) -> list[str]:
    return [snippet['name'] for snippet in ui.state['snippets']]


def _error(ui: Ui, name: str, **fields: object) -> dict[str, str]:
    reply = ui.cmd(name, **fields)
    assert reply['ok'] is False, reply
    return reply['error']


def _save(ui: Ui, name: str, slot: int | None = 0) -> dict[str, Any]:
    ui.ok('save_snippet', snippet_name=name, slot=slot)
    return next(snippet for snippet in ui.state['snippets'] if snippet['name'] == name.strip())


def test_save_a_key_as_a_snippet_lists_it_and_writes_one_file(cores: Cores) -> None:
    ui = cores.load()
    assert ui.state['snippets'] == []
    snippet = _save(ui, '  Copy text ')
    assert {k: snippet[k] for k in COPY_VIEW} == COPY_VIEW
    assert snippet['name'] == 'Copy text'
    assert cores.files() == [f'{snippet["id"]}.json']
    assert ui.state['unsaved'] is False  # the library is not the model


def test_save_from_the_clipboard_and_the_list_is_by_name(cores: Cores) -> None:
    ui = cores.load()
    assert _error(ui, 'save_snippet', snippet_name='x', slot=None) == {
        'code': 'invalid',
        'message': EMPTY_CLIPBOARD_TEXT,
    }
    ui.ok('copy_key', slot=1)
    _save(ui, 'b from clipboard', slot=None)
    _save(ui, 'A from slot')
    assert _names(ui) == ['A from slot', 'b from clipboard']
    assert ui.state['snippets'][1]['key_name'] == ui.slots()[1]['name']


def test_a_taken_name_an_empty_slot_and_a_bad_name_are_refused_and_write_nothing(cores: Cores) -> None:
    ui = cores.load()
    _save(ui, 'Copy text')
    files = cores.files()
    empty = next(slot for slot in ui.state['visible_slots'] if slot not in ui.slots())
    for fields in (
        {'snippet_name': 'COPY TEXT', 'slot': 0},
        {'snippet_name': 'Other', 'slot': empty},
        {'snippet_name': '   ', 'slot': 0},
        {'snippet_name': 'two\nlines', 'slot': 0},
        {'snippet_name': 'x' * 41, 'slot': 0},
    ):
        assert _error(ui, 'save_snippet', **fields)['code'] == 'invalid', fields
    assert (cores.files(), _names(ui)) == (files, ['Copy text'])


def test_insert_into_another_profile_replaces_the_key_and_undo_brings_it_back(cores: Cores) -> None:
    ui = cores.load()
    snippet = _save(ui, 'Copy text')
    ui.ok('select_profile', index=1)
    replaced = ui.slots()[0]
    state = ui.ok('insert_snippet', id=snippet['id'], slot=0)
    key = ui.app.session.profiles[1].keylist[0]
    assert key is not None
    assert (key.name, key.script, key.script_on_release) == ('Copy', 'CONTROL c\n', 'STRING released\n')
    assert (state['selected_key'], state['unsaved'], state['history']['undo']) == (0, True, 'insert snippet')
    assert state['clipboard'] is None  # an insert is not a copy
    ui.ok('insert_snippet', id=snippet['id'], slot=0)  # the same insert again changes nothing: no new step
    ui.ok('undo')
    assert ui.slots()[0] == replaced


def test_insert_refuses_an_unknown_id_and_an_unshown_slot(cores: Cores) -> None:
    ui = cores.load(pro=False)
    snippet = _save(ui, 'Copy text')
    assert _error(ui, 'insert_snippet', id='0' * 32, slot=1)['code'] == 'invalid'
    assert _error(ui, 'insert_snippet', id=snippet['id'], slot=20)['code'] == 'invalid'  # an encoder: not on a 2020
    assert ui.cmd('insert_snippet', id='../x', slot=1)['error']['code'] == 'bad_message'


def test_rename_and_remove(cores: Cores) -> None:
    ui = cores.load()
    first = _save(ui, 'First')
    second = _save(ui, 'Second')
    assert _error(ui, 'rename_snippet', id=first['id'], snippet_name='second')['code'] == 'invalid'
    ui.ok('rename_snippet', id=first['id'], snippet_name='first')  # its own name, case changed
    ui.ok('rename_snippet', id=second['id'], snippet_name='A second')
    assert _names(ui) == ['A second', 'first']
    assert [snippet.name for snippet in cores.store.load() if snippet.id == second['id']] == ['A second']
    ui.ok('remove_snippet', id=first['id'])
    assert (_names(ui), cores.files()) == (['A second'], [f'{second["id"]}.json'])
    assert _error(ui, 'remove_snippet', id=first['id'])['code'] == 'invalid'


def test_the_library_outlasts_the_core_and_a_bad_file_does_not_stop_it(cores: Cores) -> None:
    ui = cores.load()
    snippet = _save(ui, 'Copy text')
    (cores.store.folder / f'{"f" * 32}.json').write_text('{ not json')
    (cores.store.folder / 'stray.txt').write_text('mine')
    later = cores.load()
    assert later.state['snippets'] == [snippet]
    later.ok('select_profile', index=2)
    later.ok('insert_snippet', id=snippet['id'], slot=9)
    assert later.slots()[9]['name'] == 'Copy'


def test_with_nothing_loaded_insert_is_refused_but_rename_and_remove_work(cores: Cores) -> None:
    snippet = _save(cores.load(), 'Copy text')
    ui = cores.start()
    assert ui.state['snippets'] == [snippet]
    assert _error(ui, 'insert_snippet', id=snippet['id'], slot=0)['message'] == NOTHING_TO_EDIT_TEXT
    assert _error(ui, 'save_snippet', snippet_name='x', slot=0)['message'] == NOTHING_TO_EDIT_TEXT
    ui.ok('rename_snippet', id=snippet['id'], snippet_name='Renamed')
    ui.ok('remove_snippet', id=snippet['id'])
    assert (ui.state['snippets'], cores.files()) == ([], [])


def test_a_disk_error_is_invalid_and_changes_nothing(cores: Cores, monkeypatch: pytest.MonkeyPatch) -> None:
    ui = cores.load()
    snippet = _save(ui, 'Copy text')

    def full(source: str, target: object) -> None:
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr('dpconfig.entrypoints.core_process.snippet_store.os.replace', full)
    assert 'could not save' in _error(ui, 'save_snippet', snippet_name='Other', slot=0)['message']
    assert 'could not save' in _error(ui, 'rename_snippet', id=snippet['id'], snippet_name='Other')['message']
    assert (_names(ui), cores.files()) == (['Copy text'], [f'{snippet["id"]}.json'])


def test_the_snippet_commands_are_edits_so_a_running_operation_refuses_them() -> None:
    """The core refuses every ``EDIT`` while an operation runs (``test_operations``)."""
    kinds = {SaveSnippet.kind, InsertSnippet.kind, RenameSnippet.kind, RemoveSnippet.kind}
    assert kinds == {CommandKind.EDIT}


# --- what interrogate found ------------------------------------------------------------------------


def test_two_files_with_one_name_list_once_and_both_stay_on_disk(cores: Cores) -> None:
    ui = cores.load()
    snippet = _save(ui, 'Copy text')
    copied = 'f' * 32  # a copy of the file, as a sync tool or a restored backup makes; the lower id stays listed
    shutil.copy(cores.store.folder / f'{snippet["id"]}.json', cores.store.folder / f'{copied}.json')
    later = cores.start()
    assert _names(later) == ['Copy text']
    assert len(cores.files()) == 2
    later.ok('rename_snippet', id=later.state['snippets'][0]['id'], snippet_name='copy TEXT')  # its own name


def test_a_key_too_large_for_a_snippet_is_invalid_and_writes_nothing(cores: Cores) -> None:
    ui = cores.load()
    ui.ok('select_key', slot=0)
    ui.script('\u4e00' * 400_000)
    error = _error(ui, 'save_snippet', snippet_name='Big', slot=0)
    assert (error['code'], 'too large' in error['message']) == ('invalid', True)
    assert _error(ui, 'save_snippet', snippet_name='bad\ud800', slot=0)['code'] == 'invalid'
    assert (cores.files(), _names(ui)) == ([], [])


def test_a_core_behind_the_lock_reads_the_library_when_its_gate_opens(cores: Cores) -> None:
    first = cores.load()
    free = threading.Event()

    def build(writer: LineWriter, app: AppState) -> Any:
        adapters = replace(Adapters.real(AppConfig.from_env({})), snippets=cores.store)
        return build_core(writer, app, adapters, take_lock=free.is_set)

    cores.peers.append(Peer(build=build))
    waiting = Ui(cores.peers[-1])
    waiting.peer.hello()
    assert waiting.ok('get_state')['operation'] == 'other_session'
    snippet = _save(first, 'Copy text')  # the core with the lock changes the library, then ends
    free.set()
    deadline = time.monotonic() + 10
    while waiting.ok('get_state')['operation'] is not None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert waiting.state['snippets'] == [snippet]
    assert 'exists' in _error(waiting, 'save_snippet', snippet_name='copy TEXT', slot=None)['message']
