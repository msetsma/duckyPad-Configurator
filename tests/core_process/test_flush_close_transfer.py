"""F2 phase 3 PR 5: the flush before each operation, the close request, Import and Export, background results.

The core runs in this process behind a fake peer (``core_support.Peer``), with the record
fakes of ``tests/profile`` behind its operations (``test_operations.Side``); Export's last
step (the file browser) is a recorder. No test reaches a device or the network.
"""

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from profile_support import STDLIB_LINES

from core_process.core_support import TIMEOUT_S, Peer
from core_process.test_operations import SCENARIOS, Side, _side
from dpconfig.adapters import check_update, ds_stdlib
from dpconfig.adapters.check_update import UpdateStatus
from dpconfig.entrypoints.common import device_wiring
from dpconfig.entrypoints.core_process import core as core_module
from dpconfig.entrypoints.core_process.bridge import Questions
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import EXPORT_TITLE, NOTHING_TO_TRANSFER_TEXT
from dpconfig.entrypoints.core_process.protocol import PROTOCOL, QuestionKind
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import close_flow, disk_guard, export_flow, startup_checks
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import ChoiceUnansweredError


Answers = dict[str, object]


@dataclass
class Rig:  # gate: mutable: one core over one copied folder, and what its fakes saw
    side: Side
    peer: Peer
    opened_folders: list[str] = field(default_factory=list)
    ids: Iterator[int] = field(default_factory=lambda: iter(range(1, 1000)))
    asked: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)

    def run(self, command: dict[str, Any], answers: Answers | None = None) -> dict[str, Any]:
        """Send ``command`` and answer its questions by title (Yes, OK, Save, closed by default); its reply."""
        cid = next(self.ids)
        self.peer.send({'type': 'cmd', 'id': cid, 'command': command})
        while True:
            message = self.peer.recv()
            if message['type'] == 'question':
                self.asked.append((message['kind'], message['title'], message['message']))
                default = message['kind'].startswith(('ask', 'save_preview')) or None
                self.peer.answer(message['id'], (answers or {}).get(message['title'] or '', default))
            elif message['type'] == 'status':
                self.statuses.append(message['text'])
            elif message['type'] == 'reply' and message['id'] == cid:
                return message

    def ok(self, command: dict[str, Any], answers: Answers | None = None) -> None:
        reply = self.run(command, answers)
        assert reply['ok'] is True, reply

    def state(self) -> dict[str, Any]:
        self.peer.send({'type': 'cmd', 'id': 0, 'command': {'name': 'get_state'}})
        got = self.peer.recv_until_reply(0)
        return got[-2]

    def open(self) -> None:
        self.ok({'name': 'open_folder', 'path': str(self.side.target)})
        self.asked.clear()

    def edit_first_key(self, text: str = 'STRING edited') -> None:
        self.ok({'name': 'select_key', 'slot': 0})
        self.ok({'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': text})


def _build(rig_side: Side, opened: list[str], app_version: str | None = None) -> Callable[[LineWriter, AppState], Core]:
    """The real ``core.build_core`` (its idle hook, the update check start) over the record fakes."""

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = list(STDLIB_LINES)

        def export_deps(ask_yesno: Callable[[str, str], bool]) -> export_flow.ExportDeps:
            return replace(device_wiring.export_deps(ask_yesno), open_folder=opened.append)

        def fetch_stdlib(app: AppState, show: Callable[[ds_stdlib.stdlib_fetch_result], object]) -> None:
            def fetch() -> ds_stdlib.stdlib_fetch_result:
                return ds_stdlib.stdlib_fetch_result.TOO_SOON

            def apply(result: ds_stdlib.stdlib_fetch_result | None) -> None:
                show(ds_stdlib.stdlib_fetch_result.OTHER_ERROR if result is None else result)

            app.background.start(startup_checks.STDLIB_FETCH, fetch, apply)

        adapters = replace(rig_side.adapters(app.session), export_deps=export_deps, fetch_stdlib=fetch_stdlib)
        return build_core(writer, app, adapters, app_version)

    return build


@pytest.fixture
def rig(tmp_path: Path, make_peer: Callable[..., Peer]) -> Rig:
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    opened: list[str] = []
    peer = make_peer(build=_build(side, opened))
    peer.hello()
    return Rig(side, peer, opened)


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


# --- the flush ------------------------------------------------------------------------------------


def test_every_operation_asks_for_the_pending_edits_first(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'save'})
    rig.ok({'name': 'export_profiles', 'profiles': []})
    rig.ok({'name': 'close_request'})
    assert len(rig.peer.flushes) == 4  # open_folder, save, export_profiles, close_request


def test_a_flushed_edit_runs_before_the_save_and_a_stale_one_is_dropped(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'select_key', 'slot': 0})
    header = (rig.side.target / 'user_header.txt').read_text(encoding='utf-8').rstrip('\n') + '\nREM flushed'
    rig.peer.pending = [
        {'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING flushed'},
        {'name': 'store_script', 'profile': 0, 'slot': 1, 'tab': 'press', 'text': 'STRING stale'},  # another key
        {'name': 'store_header', 'text': header},
    ]
    rig.ok({'name': 'save'})
    coding = rig.side.target / 'profile_Coding'
    assert (coding / 'key1.txt').read_bytes() == b'STRING flushed\n'
    assert b'stale' not in (coding / 'key2.txt').read_bytes()
    assert (rig.side.target / 'user_header.txt').read_bytes().endswith(b'REM flushed\n')
    assert rig.state()['unsaved'] is False


@pytest.mark.parametrize('how', ['end_of_input', 'new_hello', 'failed_write', 'malformed'])
def test_a_flush_without_an_answer_cancels_the_save(tmp_path: Path, make_peer: Callable[..., Peer], how: str) -> None:
    """D17: a Save never writes without the text the UI held. It stops before its backup and writes."""
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_build(side, []), auto_flush=False)
    peer.hello()
    rig = Rig(side, peer)
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    flush = peer.recv_until_type('flush')
    peer.send({'type': 'flushed', 'id': flush['id'], 'edits': []})
    while (message := peer.recv())['type'] != 'reply':
        if message['type'] == 'question':
            peer.answer(message['id'], True)
    rig.edit_first_key()
    before = _files(side.target)
    peer.send({'type': 'cmd', 'id': 9, 'command': {'name': 'save'}})
    flush = peer.recv_until_type('flush')
    match how:
        case 'end_of_input':
            peer.close()
        case 'new_hello':
            peer.send({'type': 'hello', 'protocol': PROTOCOL})
        case 'failed_write':
            peer.break_stdout()
            peer.send({'type': 'hello', 'protocol': PROTOCOL})  # its reply fails: the flush gets no answer
        case 'malformed':
            peer.send({'type': 'flushed', 'id': flush['id'], 'edits': [{'name': 'remove_key'}]})
    if how in {'new_hello', 'malformed'}:
        reply = peer.recv_until_reply(9)[-1]
        assert reply['error']['code'] == 'cancelled'
    peer.close()
    assert _files(side.target) == before
    assert peer.core.app.session.has_unsaved_changes()
    assert peer.core.app.operation is None


def test_flushed_for_a_question_counts_as_no_answer_and_an_answer_never_settles_a_flush() -> None:
    sent = threading.Semaphore(0)

    class Sink:
        def write(self, data: bytes) -> None:
            sent.release()

        def flush(self) -> None:
            pass

    questions = Questions(LineWriter(Sink()))
    questions.reset(attached=True, reason='test')
    results: list[object] = []
    asker = threading.Thread(target=lambda: results.append(questions.ask(QuestionKind.ASKOKCANCEL, 'T', 'M')))
    asker.start()
    assert sent.acquire(timeout=TIMEOUT_S)
    questions.flushed(1, [])
    asker.join(TIMEOUT_S)
    assert results == [False]

    def flush() -> None:
        try:
            results.append(questions.flush())
        except ChoiceUnansweredError:
            results.append('cancelled')

    flusher = threading.Thread(target=flush)
    flusher.start()
    assert sent.acquire(timeout=TIMEOUT_S)
    questions.answer(2, None)
    flusher.join(TIMEOUT_S)
    assert results[-1] == 'cancelled'


# --- the close request ----------------------------------------------------------------------------


def test_close_with_nothing_unsaved_is_ok_without_a_question(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'close_request'})
    assert rig.asked == []


@pytest.mark.parametrize(('answer', 'code'), [(True, None), (False, 'cancelled'), ('gone', 'cancelled')])
def test_close_with_unsaved_changes_asks_first(rig: Rig, answer: object, code: str | None) -> None:
    rig.open()
    rig.edit_first_key()
    rig.peer.send({'type': 'cmd', 'id': 5, 'command': {'name': 'close_request'}})
    question = rig.peer.recv_until_type('question')
    assert (question['kind'], question['title'], question['message']) == (
        'askyesno_warning',
        close_flow.UNSAVED_TITLE,
        close_flow.UNSAVED_TEXT,
    )
    if answer == 'gone':
        rig.peer.send({'type': 'hello', 'protocol': PROTOCOL})
    else:
        rig.peer.answer(question['id'], answer)
    reply = rig.peer.recv_until_reply(5)[-1]
    assert reply['ok'] is (code is None)
    assert (reply['error'] or {}).get('code') == code
    assert rig.state()['operation'] is None


def test_close_asks_when_only_the_flushed_text_is_unsaved(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'select_key', 'slot': 0})
    rig.peer.pending = [{'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING typed'}]
    reply = rig.run({'name': 'close_request'}, {close_flow.UNSAVED_TITLE: False})
    assert reply['error']['code'] == 'cancelled'
    assert rig.asked[-1][1] == close_flow.UNSAVED_TITLE


def test_close_needs_no_hello_and_without_one_unsaved_changes_are_kept(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_build(side, []))
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'close_request'}})
    assert peer.recv_until_reply(1)[-1]['ok'] is True  # no page ever attached: nothing to lose
    peer.hello()
    rig = Rig(side, peer)
    rig.open()
    rig.edit_first_key()
    peer.send({'type': 'hello', 'protocol': PROTOCOL + 1})  # refused: the page is detached
    peer.send({'type': 'cmd', 'id': 2, 'command': {'name': 'close_request'}})
    got = peer.recv_until_reply(2)
    assert [m['type'] for m in got if m['type'] in ('question', 'flush')] == []
    assert got[-1]['error']['code'] == 'cancelled'


def test_close_is_refused_while_an_operation_runs(rig: Rig) -> None:
    rig.open()
    rig.edit_first_key()
    (rig.side.target / 'profile_Gone').mkdir()
    (rig.side.target / 'profile_Gone' / 'key1.txt').write_bytes(b'STRING gone\n')
    rig.peer.send({'type': 'cmd', 'id': 7, 'command': {'name': 'save'}})
    question = rig.peer.recv_until_type('question')  # the delete confirmation: Save waits here
    rig.peer.send({'type': 'cmd', 'id': 8, 'command': {'name': 'close_request'}})
    refused = rig.peer.recv_until_reply(8)[-1]
    assert refused['error'] == {'code': 'refused', 'message': 'save is running'}
    rig.peer.answer(question['id'], True)
    preview = rig.peer.recv_until_type('question')
    assert preview['kind'] == 'save_preview'
    rig.peer.answer(preview['id'], True)
    changed = rig.peer.recv_until_type('question')  # profile_Gone came from outside the app (dpc-267)
    assert changed['title'] == disk_guard.DISK_CHANGED_TITLE
    rig.peer.answer(changed['id'], True)
    assert rig.peer.recv_until_reply(7)[-1]['ok'] is True


# --- Import and Export ----------------------------------------------------------------------------


def test_import_and_export_need_a_load(rig: Rig) -> None:
    rig.ok({'name': 'import_profile'})
    rig.ok({'name': 'export_profiles', 'profiles': [0]})
    assert rig.asked == [('showerror', 'Error', NOTHING_TO_TRANSFER_TEXT)] * 2


def test_export_then_import_round_trip(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    out = tmp_path / 'out'
    out.mkdir()
    rig.ok({'name': 'export_profiles', 'profiles': [1], 'folder': str(out)})
    assert rig.asked == [('askyesno', export_flow.EXPORTED_TITLE, export_flow.EXPORTED_TEXT)]
    assert rig.opened_folders == [str(out)]
    assert [p.name for p in out.iterdir()] == ['duckyPad_Profile_Media.zip']

    rig.ok({'name': 'select_profile', 'index': 1})
    rig.ok({'name': 'remove_profile'})
    assert rig.state()['profile_names'] == ['Coding', 'Gaming']
    rig.asked.clear()
    rig.ok({'name': 'import_profile'}, {'Select a file': str(out / 'duckyPad_Profile_Media.zip')})
    assert [(kind, title) for kind, title, _ in rig.asked] == [
        ('showinfo', 'Import'),
        ('askopenfilename', 'Select a file'),
    ]
    assert rig.state()['profile_names'] == ['Coding', 'Gaming', 'Media']


def test_export_asks_for_the_folder_and_cancel_does_nothing(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'export_profiles', 'profiles': [0]}, {EXPORT_TITLE: ''})
    assert rig.asked == [('askdirectory', EXPORT_TITLE, None)]
    assert rig.opened_folders == []


def test_export_checks_its_rows(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'export_profiles', 'profiles': []})  # Select with nothing picked does nothing
    assert rig.asked == []
    reply = rig.run({'name': 'export_profiles', 'profiles': [0, 3]})
    assert reply['error']['code'] == 'invalid'


# --- background results ---------------------------------------------------------------------------


def _state_where(peer: Peer, check: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    while not check(state := peer.recv_until_type('state')):
        pass
    return state


def test_fetch_latest_shows_running_then_its_result_from_the_flow_thread(rig: Rig) -> None:
    rig.peer.send({'type': 'cmd', 'id': 9, 'command': {'name': 'fetch_stdlib'}})  # needs nothing loaded
    got = rig.peer.recv_until_reply(9)
    assert got[-1]['ok'] is True
    assert got[-2]['stdlib_fetch'] == {'running': True, 'result': None}  # results apply only between commands
    done = _state_where(rig.peer, lambda s: s['stdlib_fetch']['running'] is False)
    assert done['stdlib_fetch'] == {'running': False, 'result': 'TOO_SOON'}


def test_the_idle_tick_rechecks_the_shown_script_with_no_check_script(rig: Rig) -> None:
    rig.open()
    rig.ok({'name': 'select_key', 'slot': 0})
    text = 'NOSUCH thing'
    rig.peer.send(
        {
            'type': 'cmd',
            'id': 9,
            'command': {'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': text},
        }
    )
    got = rig.peer.recv_until_reply(9)
    assert got[-2]['key_editor']['check']['ok'] is True  # stored, not checked yet
    later = _state_where(rig.peer, lambda s: not s['key_editor']['check']['ok'])
    assert later['key_editor']['script'] == text
    assert later['key_editor']['check']['line'] == 1


def test_the_app_update_check_reaches_the_state(
    tmp_path: Path, make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()

    def check(version: str) -> check_update.AppUpdateCheck:
        assert release.wait(TIMEOUT_S)
        return check_update.AppUpdateCheck(UpdateStatus.UPDATE_AVAILABLE, 'v4.3.0')

    monkeypatch.setattr(check_update, 'get_pc_app_update', check)
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_build(side, [], '4.2.0'))
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    peer.recv()
    first = peer.recv()
    assert first['app_update'] == {'text': 'This app (4.2.0): Checking...', 'update_available': False, 'tag': None}
    release.set()
    done = _state_where(peer, lambda s: s['app_update']['update_available'])
    assert done['app_update'] == {
        'text': 'This app (4.2.0): Update available! Click me!',
        'update_available': True,
        'tag': 'v4.3.0',
    }
    assert done['version'] > first['version']


def test_the_app_version_comes_from_the_command_line() -> None:
    assert core_module._app_version(['--app-version', '5.0.0']) == '5.0.0'
    assert core_module._app_version([]) is None
