"""F21: Save's preview question, from the bridge to a real core over stdio.

The core asks ``save_preview`` after Save's last question (the B4 delete question and the stale key files) and
before the device backup. True writes; False, a wrong answer or no answer (D17) stops Save before it writes.
``set_save_preview`` turns it off, and Save then asks what it asked before the preview: the parity tests in
``test_operations`` run with the preview off for that reason. Every test here works on a copy of a fixture folder.
"""

import shutil
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from profile_support import STDLIB_LINES, TREES

from core_process.core_support import TIMEOUT_S, Peer
from core_process.test_end_to_end import Ui
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, Questions
from dpconfig.entrypoints.core_process.core import build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.protocol import PROTOCOL
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.save_changes import PREVIEW_TITLE, SaveChanges


PREVIEW = ('save_preview', PREVIEW_TITLE)
DELETE = ('askyesno_warning', 'Delete profiles?')


def _tree(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob('*')) if path.is_file()}


class Run:
    """A core with the app's adapters over a copy of ``pro_typical``, and the questions it asked."""

    def __init__(self, tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
        self.target = tmp_path / 'target'
        shutil.copytree(TREES / 'pro_typical', self.target)

        def build(writer: LineWriter, app: AppState) -> Any:
            app.session.settings.stdlib_line_list = list(STDLIB_LINES)
            return build_core(writer, app, Adapters.real(AppConfig.from_env({})))

        self.peer = make_peer(build=build)
        self.peer.hello()
        self.ids = iter(range(1, 1000))
        self.asked: list[dict[str, Any]] = []
        self.statuses: list[str] = []

    def run(self, command: dict[str, Any], answers: dict[str, object] | None = None) -> dict[str, Any]:
        """``command`` to its reply; each question gets its answer by title, else True (Yes, OK, Save)."""
        cid = next(self.ids)
        self.peer.send({'type': 'cmd', 'id': cid, 'command': command})
        while True:
            message = self.peer.recv()
            if message['type'] == 'question':
                self.asked.append(message)
                self.peer.answer(message['id'], (answers or {}).get(message['title'] or '', True))
            elif message['type'] == 'status':
                self.statuses.append(message['text'])
            elif message['type'] == 'reply' and message['id'] == cid:
                assert message['ok'] is True, message
                return message

    def kinds(self) -> list[tuple[str, str | None]]:
        return [(question['kind'], question['title']) for question in self.asked]

    def rename_and_remove(self) -> None:
        """Coding becomes Work, Gaming goes: Save then deletes two profile folders and adds one."""
        self.run({'name': 'open_folder', 'path': str(self.target)})
        self.run({'name': 'rename_profile', 'new_name': 'Work'})
        self.run({'name': 'select_profile', 'index': 2})
        self.run({'name': 'remove_profile'})
        self.asked.clear()


@pytest.fixture
def run(tmp_path: Path, make_peer: Callable[..., Peer]) -> Run:
    return Run(tmp_path, make_peer)


def test_the_preview_comes_last_lists_the_changes_and_cancel_writes_nothing(run: Run) -> None:
    run.rename_and_remove()
    before = _tree(run.target)
    run.run({'name': 'save'}, {PREVIEW_TITLE: False})
    assert run.kinds() == [DELETE, PREVIEW]
    preview = run.asked[-1]
    assert preview['preview'] == {
        'added': ['Work'],
        'changed': ['Media'],
        'removed': ['Coding', 'Gaming'],
        'other': True,
        'pad_changed': [],
    }
    assert preview['buttons'] == {'yes': 'Save', 'no': 'Cancel', 'danger': True}
    assert run.statuses[-1] == 'Save cancelled'
    assert _tree(run.target) == before

    run.run({'name': 'save'})
    assert run.statuses[-1] == 'Done!'
    assert sorted(path.name for path in run.target.glob('profile_*') if path.is_dir()) == [
        'profile_Media',
        'profile_Work',
    ]


def test_save_is_no_danger_button_when_nothing_is_removed(run: Run) -> None:
    run.run({'name': 'open_folder', 'path': str(run.target)})
    run.run({'name': 'new_profile', 'new_name': 'Photo'})
    run.asked.clear()
    run.run({'name': 'save'})
    assert run.kinds() == [PREVIEW]
    assert run.asked[0]['preview']['added'] == ['Photo']
    assert run.asked[0]['buttons']['danger'] is False
    assert (run.target / 'profile_Photo').is_dir()


def test_with_the_preview_off_save_asks_what_it_asked_before(run: Run) -> None:
    run.run({'name': 'set_save_preview', 'on': False})
    run.rename_and_remove()
    run.run({'name': 'save'})
    assert run.kinds() == [DELETE]
    assert run.statuses[-1] == 'Done!'
    run.run({'name': 'set_save_preview', 'on': True})
    run.run({'name': 'new_profile', 'new_name': 'Photo'})
    run.asked.clear()
    run.run({'name': 'save'})
    assert run.kinds() == [PREVIEW]


@pytest.mark.parametrize('answer', ['yes', 1, None])
def test_an_answer_that_is_no_bool_cancels_the_save(run: Run, answer: object) -> None:
    run.rename_and_remove()
    before = _tree(run.target)
    run.run({'name': 'save'}, {PREVIEW_TITLE: answer})
    assert run.statuses[-1] == 'Save cancelled'
    assert _tree(run.target) == before


def test_a_page_that_goes_at_the_preview_cancels_the_save(run: Run) -> None:
    """D17: a new hello (a reloaded page) answers the open preview No; nothing is written."""
    run.rename_and_remove()
    before = _tree(run.target)
    run.peer.send({'type': 'cmd', 'id': 500, 'command': {'name': 'save'}})
    while (message := run.peer.recv())['type'] != 'question' or message['kind'] != 'save_preview':
        if message['type'] == 'question':
            run.peer.answer(message['id'], True)
    run.peer.send({'type': 'hello', 'protocol': PROTOCOL})
    got = run.peer.recv_until_reply(500)
    assert {'type': 'status', 'text': 'Save cancelled'} in got
    assert _tree(run.target) == before


def test_no_ui_answers_the_preview_no() -> None:
    """With no page attached the preview is False at once: Save never writes without an OK."""
    sent = threading.Semaphore(0)

    class Sink:
        def write(self, data: bytes) -> None:
            sent.release()

        def flush(self) -> None:
            pass

    dialogs = BridgeDialogs(Questions(LineWriter(Sink())))
    changes = SaveChanges(added=(), changed=('Media',), removed=(), other=False)
    assert dialogs.ask_save_preview(changes, 'folder') is False
    assert not sent.acquire(timeout=0.05)


@pytest.fixture
def live() -> Iterator[Ui]:
    started = Ui()
    yield started
    if started.proc.poll() is None:
        started.proc.kill()
    started.proc.wait(TIMEOUT_S)


def test_the_live_core_over_stdio_writes_only_after_the_preview_ok(tmp_path: Path, live: Ui) -> None:
    ui = live
    """The real core process: Cancel at the preview leaves the folder as it was; Save then writes the edit."""
    target = tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', target)
    ui.hello()
    ui.ok({'name': 'open_folder', 'path': str(target)})
    ui.ok({'name': 'select_key', 'slot': 0})
    ui.ok({'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING previewed'})
    before = _tree(target)

    ui.ok({'name': 'save'}, {PREVIEW_TITLE: False})
    assert ui.questions[-1] == PREVIEW
    assert ui.statuses[-1] == 'Save cancelled'
    assert _tree(target) == before
    assert ui.state['unsaved'] is True

    ui.ok({'name': 'save'})
    assert ui.questions[-1] == PREVIEW
    assert ui.statuses[-1] == 'Done!'
    assert (target / 'profile_Coding' / 'key1.txt').read_bytes() == b'STRING previewed\n'
    assert ui.state['unsaved'] is False
