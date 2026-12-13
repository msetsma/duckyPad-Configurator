"""F2 phase 3 done-when: the core process loads a local profile folder, edits it and saves it, driven only by messages.

The core runs as a child process (``local_core.py``: ``core.serve_stdio`` with the app's
adapters, the cached stdlib), and this test is its UI: it sends JSON lines on stdin and
reads them from stdout, nothing else. The edit the UI still holds when Save starts
reaches the core through the flush request. Then the window closes: ``close_request``
is ``ok`` and end of file on stdin ends the core with code 0.
"""

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

import pytest
from profile_support import TREES
from src_paths import SRC

from core_process.core_support import CORE_MESSAGE
from dpconfig.entrypoints.core_process.protocol import PROTOCOL


TIMEOUT_S = 60
LAUNCHER = Path(__file__).with_name('local_core.py')


class Ui:
    """The UI's end of the pipes. ``pending`` is the text the next flush request gets."""

    def __init__(self, env: dict[str, str] | None = None) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, str(LAUNCHER)],
            cwd=SRC,
            env={**os.environ, **(env or {}), 'PYTHONPATH': str(SRC)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._out: queue.SimpleQueue[dict[str, Any] | None] = queue.SimpleQueue()
        self._ids = iter(range(1, 1000))
        self.pending: list[dict[str, Any]] = []
        self.state: dict[str, Any] = {}
        self.questions: list[tuple[str, str | None]] = []
        self.statuses: list[str] = []
        assert self.proc.stdout is not None
        threading.Thread(target=self._read, args=(self.proc.stdout,), daemon=True).start()

    def _read(self, stream: IO[bytes]) -> None:
        for line in stream:
            CORE_MESSAGE.validate_json(line)
            self._out.put(json.loads(line))
        self._out.put(None)

    def send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message).encode() + b'\n')
        self.proc.stdin.flush()

    def recv(self) -> dict[str, Any]:
        message = self._out.get(timeout=TIMEOUT_S)
        assert message is not None, 'the core closed stdout'
        if message['type'] == 'state':
            assert message['version'] > self.state.get('version', -1)
            self.state = message
        return message

    def hello(self) -> None:
        self.send({'type': 'hello', 'protocol': PROTOCOL})
        assert self.recv()['accepted'] is True
        assert self.recv()['type'] == 'state'

    def run(self, command: dict[str, Any], answers: dict[str, object] | None = None) -> dict[str, Any]:
        """Send ``command`` and play the UI until its reply: answer each question by title (Yes, OK, closed
        by default), each flush request with ``pending``; return the reply."""
        cid = next(self._ids)
        self.send({'type': 'cmd', 'id': cid, 'command': command})
        while True:
            message = self.recv()
            match message['type']:
                case 'question':
                    self.questions.append((message['kind'], message['title']))
                    default = message['kind'].startswith(('ask', 'save_preview')) or None
                    value = (answers or {}).get(message['title'] or '', default)
                    self.send({'type': 'answer', 'id': message['id'], 'value': value})
                case 'flush':
                    edits, self.pending = self.pending, []
                    self.send({'type': 'flushed', 'id': message['id'], 'edits': edits})
                case 'status':
                    self.statuses.append(message['text'])
                case 'reply' if message['id'] == cid:
                    return message

    def ok(self, command: dict[str, Any], answers: dict[str, object] | None = None) -> None:
        reply = self.run(command, answers)
        assert reply['ok'] is True, reply


@pytest.fixture
def ui() -> Iterator[Ui]:
    started = Ui()
    yield started
    if started.proc.poll() is None:
        started.proc.kill()
    started.proc.wait(TIMEOUT_S)


def test_load_edit_and_save_a_local_folder_driven_only_by_messages(tmp_path: Path, ui: Ui) -> None:
    target = tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', target)
    ui.hello()

    ui.ok({'name': 'open_folder', 'path': str(target)})
    assert ui.state['editable'] is True
    assert ui.state['profile_names'] == ['Coding', 'Media', 'Gaming']
    assert ui.state['selected_profile'] == 0
    assert ui.state['unsaved'] is False

    ui.ok({'name': 'select_key', 'slot': 0})
    assert ui.state['key_editor']['script'] == 'CONTROL c'
    ui.ok({'name': 'rename_key', 'profile': 0, 'slot': 0, 'text': 'Kopie'})
    ui.ok({'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING first'})
    assert ui.state['unsaved'] is True
    # Typed after the last pause: the UI still holds it when Save starts, and the flush hands it over.
    ui.pending = [{'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING last'}]

    ui.ok({'name': 'save'})
    assert ('save_preview', 'Save these changes?') in ui.questions  # F21: on by default, answered Save
    assert ui.pending == []
    assert ui.statuses[-1] == 'Done!'
    assert ui.state['unsaved'] is False
    assert ui.state['operation'] is None
    coding = target / 'profile_Coding'
    assert (coding / 'key1.txt').read_bytes() == b'STRING last\n'
    assert b'z1 Kopie\n' in (coding / 'config.txt').read_bytes()
    assert (coding / 'key1.dsb').stat().st_size > 0

    ui.ok({'name': 'close_request'})  # nothing unsaved: the window may close without a question
    assert ('askyesno_warning', 'Unsaved changes') not in ui.questions
    assert ui.proc.stdin is not None
    ui.proc.stdin.close()
    assert ui.proc.wait(TIMEOUT_S) == 0


def test_copy_a_key_paste_it_into_another_profile_and_save_driven_only_by_messages(tmp_path: Path, ui: Ui) -> None:
    """F22b live: copy a key, paste it into another profile (an empty slot, then over a key), Save, compile."""
    target = tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', target)
    ui.hello()
    ui.ok({'name': 'open_folder', 'path': str(target)})

    ui.ok({'name': 'copy_key', 'slot': 0})  # Coding key 1: On Press and On Release
    assert ui.state['clipboard'] == {'name': 'Copy', 'name_line2': 'Text', 'color': '#ee82ee'}
    ui.ok({'name': 'select_profile', 'index': 1})  # Media
    ui.ok({'name': 'paste_key', 'slot': 9})  # an empty slot: key 10
    assert (ui.state['selected_key'], ui.state['unsaved']) == (9, True)
    ui.ok({'name': 'select_profile', 'index': 0})
    ui.ok({'name': 'copy_key', 'slot': 1})  # Coding key 2: On Press only
    ui.ok({'name': 'select_profile', 'index': 1})
    ui.ok({'name': 'paste_key', 'slot': 5})  # over Media key 6, which has an On Release file
    assert ui.state['key_undo'] == {'kind': 'paste', 'slot': 5}
    ui.ok({'name': 'select_profile', 'index': 0})
    ui.ok({'name': 'paste_key', 'slot': 25})  # over Coding key 26, whose On Release script is not blank

    ui.ok({'name': 'save'})
    assert ui.statuses[-1] == 'Done!'
    assert ui.state['unsaved'] is False
    coding, media = target / 'profile_Coding', target / 'profile_Media'
    assert (media / 'key10.txt').read_bytes() == (coding / 'key1.txt').read_bytes()
    assert (media / 'key10-release.txt').read_bytes() == (coding / 'key1-release.txt').read_bytes()
    assert (media / 'key10.dsb').read_bytes() == (coding / 'key1.dsb').read_bytes()  # the same bytecode
    assert (media / 'key6.dsb').read_bytes() == (coding / 'key2.dsb').read_bytes()
    assert not (media / 'key6-release.txt').exists()
    assert (coding / 'key26.txt').read_bytes() == (coding / 'key2.txt').read_bytes()
    assert not (coding / 'key26-release.txt').exists()  # nothing of the replaced key is left (B4)
    assert not (coding / 'key26-release.dsb').exists()
    assert b'z10 Copy\n' in (media / 'config.txt').read_bytes()


def _app_data_env(app_data: Path) -> dict[str, str]:
    """The variables that move the core's app-data folder (platformdirs) to ``app_data``, as ``conftest`` does."""
    env = {var: str(app_data) for var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME')}
    if sys.platform == 'darwin':
        del env['XDG_DATA_HOME']  # platformdirs honours it on macOS too; HOME gives the usual place
    return env


def _ended(ui: Ui) -> None:
    assert ui.proc.stdin is not None
    ui.proc.stdin.close()
    assert ui.proc.wait(TIMEOUT_S) == 0


def test_a_snippet_outlasts_the_core_and_inserts_into_another_profile_driven_only_by_messages(tmp_path: Path) -> None:
    """F22d live: save a snippet, end the core, start one on the same app data, insert it elsewhere, Save, compile."""
    env = _app_data_env(tmp_path / 'app_data')
    first_target, target = tmp_path / 'first', tmp_path / 'target'
    shutil.copytree(TREES / 'pro_typical', first_target)
    shutil.copytree(TREES / 'pro_typical', target)
    first = Ui(env)
    try:
        first.hello()
        assert first.state['snippets'] == []
        first.ok({'name': 'open_folder', 'path': str(first_target)})
        first.ok({'name': 'save_snippet', 'snippet_name': 'Copy text', 'slot': 0})  # Coding key 1: both scripts
        (snippet,) = first.state['snippets']
        _ended(first)
    finally:
        first.proc.kill()
    assert [path.name for path in (tmp_path / 'app_data').rglob('snippets/*.json')] == [f'{snippet["id"]}.json']

    second = Ui(env)
    try:
        second.hello()
        assert second.state['snippets'] == [snippet]
        second.ok({'name': 'open_folder', 'path': str(target)})
        second.ok({'name': 'select_profile', 'index': 1})  # Media
        second.ok({'name': 'insert_snippet', 'id': snippet['id'], 'slot': 9})  # an empty slot: key 10
        assert second.state['key_undo'] == {'kind': 'paste', 'slot': 9}
        second.ok({'name': 'save'})
        assert (second.statuses[-1], second.state['unsaved']) == ('Done!', False)
        _ended(second)
    finally:
        second.proc.kill()
    coding, media = target / 'profile_Coding', target / 'profile_Media'
    assert (media / 'key10.txt').read_bytes() == (coding / 'key1.txt').read_bytes()
    assert (media / 'key10-release.txt').read_bytes() == (coding / 'key1-release.txt').read_bytes()
    assert (media / 'key10.dsb').read_bytes() == (coding / 'key1.dsb').read_bytes()  # compiled, the same bytecode
    assert b'z10 Copy\n' in (media / 'config.txt').read_bytes()
