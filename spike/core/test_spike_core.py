"""Protocol tests of the spike core, run as a real subprocess over stdio. THROWAWAY.

Run from the repo root: ``uv run python -m pytest spike/core -p no:cacheprovider``.
They cover what S7, S8 and S10 need from the core without a window: question
order equals the record fake's, edits are refused during Save, a missing UI
answers No, end of file during the writes still completes the Save, and stdout
carries only protocol lines.
"""

import contextlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, make_save_run
from spike_core import write_demo_tree

from dpconfig.adapters import profile_store
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.service_layer import file_sync


CORE = Path(__file__).with_name('spike_core.py')
DRAIN = 'import sys\nsys.stdin.buffer.read()'
SRC = Path(__file__).resolve().parents[2] / 'src'
TIMEOUT = 30

Msg = dict[str, Any]


class Peer:
    """The shell and the page in one: writes commands, reads every stdout line, fails on a line that is not JSON."""

    def __init__(self, data_dir: Path) -> None:
        env = {**os.environ, 'PYTHONPATH': str(SRC), 'DUCKYPAD_SPIKE_DATA': str(data_dir)}
        self.proc = subprocess.Popen(
            [sys.executable, str(CORE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
        )
        self.lines: queue.Queue[Msg | None] = queue.Queue()
        self.garbage: list[bytes] = []
        self.ids = iter(range(1, 10**6))
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        self.send({'type': 'hello'})
        assert self.expect(lambda m: m['type'] == 'hello')['protocol'] == 1

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for raw in self.proc.stdout:
            self._take(raw)
        self.lines.put(None)

    def _take(self, raw: bytes) -> None:
        try:
            self.lines.put(json.loads(raw))
        except ValueError:
            self.garbage.append(raw)

    def _drain_stderr(self) -> None:
        assert self.proc.stderr is not None
        self.stderr = self.proc.stderr.read()

    def send(self, msg: Msg) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write((json.dumps(msg) + '\n').encode())
        self.proc.stdin.flush()

    def cmd(self, name: str, **args: object) -> int:
        cid = next(self.ids)
        self.send({'type': 'cmd', 'id': cid, 'name': name, 'args': args})
        return cid

    def expect(self, pred: Callable[[Msg], bool], answer: Callable[[Msg], object] | None = None) -> Msg:
        """The next message ``pred`` accepts; questions on the way get ``answer`` (when given)."""
        deadline = time.monotonic() + TIMEOUT
        while True:
            msg = self.lines.get(timeout=max(0.1, deadline - time.monotonic()))
            assert msg is not None, 'core closed stdout'
            if pred(msg):
                return msg
            if msg['type'] == 'question' and answer is not None:
                self.send({'type': 'answer', 'id': msg['id'], 'value': answer(msg)})

    def run(self, name: str, answer: Callable[[Msg], object] | None = None, **args: object) -> Msg:
        cid = self.cmd(name, **args)
        return self.expect(lambda m: m['type'] == 'reply' and m['id'] == cid, answer)

    def close(self) -> int:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        return self.proc.wait(TIMEOUT)


def yes(msg: Msg) -> object:
    return msg['kind'] not in ('askdirectory', 'askopenfilename') or ''


def tree_bytes(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


@pytest.fixture
def demo(tmp_path: Path) -> Path:
    target = tmp_path / 'target'
    write_demo_tree(str(target))
    return target


@pytest.fixture
def peer(tmp_path: Path) -> Iterator[Peer]:
    p = Peer(tmp_path / 'spike_data')
    yield p
    if p.proc.poll() is None:
        p.proc.kill()
    assert not p.garbage, p.garbage[:5]


def _open(peer: Peer, demo: Path) -> None:
    reply = peer.run('open_folder', answer=yes, path=str(demo))
    assert reply['ok'], reply
    assert reply['result']['profiles'] == 3, reply


@dataclass(frozen=True)
class QuestionFake(RecordingGui):
    """The record fake of ``tests/profile``, answering Yes, with each dialog as ``[kind, title]`` like the core's."""

    questions: list[list[str | None]] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str) -> bool:
        self.questions.append(['askyesno_warning', title])
        return True

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self.questions.append(['showinfo', title])

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self.questions.append(['showerror', title])

    def showwarning(self, title: str | None = None, message: str | None = None) -> None:
        self.questions.append(['showwarning', title])


def _fake_questions(tmp_path: Path, demo: Path) -> list[list[str | None]]:
    """The same Save (first profile removed, every question Yes) through ``save_fakes.make_save_run``."""
    copy = tmp_path / 'fake_target'
    shutil.copytree(demo, copy)
    loaded = profile_store.load_tree(str(copy), is_dir_for_dp24=True)
    device = DuckyPadDevice()
    device.device_type = device.dp24
    device.connection_type = device.local_dir
    state = make_session(device=device, profiles=loaded.profiles, root_path=str(copy))
    state.skipped_on_load.loaded(loaded.report)
    state.mark_saved()
    del state.profiles[0]
    gui = QuestionFake()
    make_save_run(tmp_path / 'fake', gui, state, apply_sync=file_sync.apply_sync).save_click()
    assert gui.calls[-1] == 'status:Done!', gui.calls
    return gui.questions


def test_save_question_order_equals_the_record_fake(peer: Peer, demo: Path, tmp_path: Path) -> None:
    expected = _fake_questions(tmp_path, demo)
    _open(peer, demo)
    assert peer.run('remove_profile', index=0)['ok']
    cid = peer.cmd('save')
    done = peer.expect(lambda m: m['type'] == 'op_done', yes)
    assert peer.expect(lambda m: m['type'] == 'reply' and m['id'] == cid)['result']['unsaved'] is False
    assert expected, 'the scenario must ask at least one question'
    assert done['questions'] == expected
    assert not (demo / 'profile_Spike1').exists()


def test_edits_during_save_are_refused(peer: Peer, demo: Path) -> None:
    _open(peer, demo)
    cid = peer.cmd('save', slow_ms=40)
    edits = [peer.cmd('swap', a=0, b=1) for _ in range(100)]
    replies: dict[int, Msg] = {}
    while len(replies) < 101:
        msg = peer.expect(lambda m: m['type'] == 'reply', yes)
        replies[msg['id']] = msg
    assert replies[cid]['ok']
    assert [replies[e]['ok'] for e in edits] == [False] * 100
    assert all('refused' in replies[e]['error'] for e in edits)


@pytest.mark.parametrize('how', ['eof', 'ui_gone'])
def test_missing_ui_at_the_question_answers_no(peer: Peer, demo: Path, how: str) -> None:
    before = tree_bytes(demo)
    _open(peer, demo)
    assert peer.run('remove_profile', index=0)['ok']
    peer.cmd('save')
    question = peer.expect(lambda m: m['type'] == 'question')
    assert question['kind'] == 'askyesno_warning'
    if how == 'eof':
        assert peer.close() == 0
    else:
        peer.send({'type': 'ui_gone'})
        done = peer.expect(lambda m: m['type'] == 'op_done')
        assert done['questions'] == [['askyesno_warning', question['title']]]
        assert peer.close() == 0
    assert tree_bytes(demo) == before


def test_end_of_file_during_the_writes_completes_the_save(peer: Peer, demo: Path, tmp_path: Path) -> None:
    _open(peer, demo)
    assert peer.run('remove_profile', index=0)['ok']
    assert peer.run('set_script', slot=0, text='STRING changed')['ok']
    peer.cmd('save', slow_ms=150)
    peer.expect(lambda m: m['type'] == 'progress' and m['text'].startswith('Saving'), yes)
    assert peer.close() == 0
    backups = sorted((tmp_path / 'spike_data' / 'profile_backups').iterdir())
    model = next(b for b in backups if not b.name.endswith('_device_before_save'))
    assert tree_bytes(demo) == tree_bytes(model)


@dataclass(frozen=True)
class StderrSink:
    """Where the core's stderr goes, and what a crashed shell does to it."""

    target: IO[bytes]
    crash: Callable[[], None]


@contextlib.contextmanager
def _stderr_sink(kind: str, tmp_path: Path) -> Iterator[StderrSink]:
    """``file``: stderr stays writable. ``dead_pipe``: a drain process reads it and is killed at the crash.

    A drain process, not a thread: a pipe cannot be broken while a thread of this process reads it.
    """
    if kind == 'file':
        with (tmp_path / 'stderr.log').open('wb') as err:
            yield StderrSink(err, lambda: None)
        return
    drain = subprocess.Popen([sys.executable, '-c', DRAIN], stdin=subprocess.PIPE)
    assert drain.stdin is not None

    def crash() -> None:
        drain.kill()
        drain.wait(TIMEOUT)

    try:
        yield StderrSink(drain.stdin, crash)
    finally:
        crash()


@pytest.mark.parametrize('stderr_kind', ['file', 'dead_pipe'])
def test_shell_crash_during_the_writes_completes_the_save(demo: Path, tmp_path: Path, stderr_kind: str) -> None:
    """A crashed shell breaks stdin, stdout and stderr at once; the core keeps writing until the Save is done.

    ``dead_pipe`` is S8 (e) on Windows: the core's log lines go to a dead stderr, which ``console_log`` must
    survive (B177).
    """
    data = tmp_path / 'spike_data'
    env = {**os.environ, 'PYTHONPATH': str(SRC), 'DUCKYPAD_SPIKE_DATA': str(data)}
    with _stderr_sink(stderr_kind, tmp_path) as sink:
        proc = subprocess.Popen(
            [sys.executable, str(CORE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sink.target, env=env
        )
        sink.target.close()  # only the core holds the write end now
        _save_until_the_writes(proc, demo)
        sink.crash()
        _break_the_pipes(proc)
        proc.wait(TIMEOUT)
    backups = sorted((data / 'profile_backups').iterdir())
    model = next(b for b in backups if not b.name.endswith('_device_before_save'))
    assert tree_bytes(demo) == tree_bytes(model)
    assert not (demo / 'profile_Spike1').exists()


def _break_the_pipes(proc: subprocess.Popen[bytes]) -> None:
    assert proc.stdin is not None
    assert proc.stdout is not None
    proc.stdin.close()
    proc.stdout.close()


def _save_until_the_writes(proc: subprocess.Popen[bytes], demo: Path) -> None:
    """Open the demo, remove the first profile, start a slow Save, answer Yes, return once the writes start."""
    stdin, stdout = proc.stdin, proc.stdout
    assert stdin is not None
    assert stdout is not None

    def write(msg: Msg) -> None:
        stdin.write((json.dumps(msg) + '\n').encode())
        stdin.flush()

    def until(pred: Callable[[Msg], bool]) -> None:
        for raw in stdout:
            msg = json.loads(raw)
            if msg['type'] == 'question':
                write({'type': 'answer', 'id': msg['id'], 'value': True})
            if pred(msg):
                return

    write({'type': 'hello'})
    steps = [('open_folder', {'path': str(demo)}), ('remove_profile', {'index': 0}), ('save', {'slow_ms': 150})]
    for cid, (name, args) in enumerate(steps, 1):
        write({'type': 'cmd', 'id': cid, 'name': name, 'args': args})
        if name != 'save':
            until(lambda m, cid=cid: m['type'] == 'reply' and m['id'] == cid)
    until(lambda m: m['type'] == 'progress' and m['text'].startswith('Saving'))


def test_close_request_verdicts(peer: Peer, demo: Path) -> None:
    def verdict() -> str:
        peer.send({'type': 'close_request'})
        return peer.expect(lambda m: m['type'] == 'close_reply')['verdict']

    assert verdict() == 'ok'
    _open(peer, demo)
    assert verdict() == 'ok'
    assert peer.run('swap', a=0, b=20)['ok']
    assert verdict() == 'ask'
    peer.cmd('fake_job', seconds=2)
    peer.expect(lambda m: m['type'] == 'state' and m['operation'] == 'fake_job')
    assert verdict() == 'refused'


def test_check_script_marks_the_compiler_line(peer: Peer) -> None:
    reply = peer.run('check_script', text='STRING hi\nDELAY 10\nNOT_A_COMMAND\nENTER')
    assert reply['result']['line'] == 3
    assert reply['result']['ok'] is False


def test_stdout_carries_only_protocol_lines(peer: Peer) -> None:
    cid = peer.cmd('log_flood', lines=300)
    ticks = 0
    while True:
        msg = peer.expect(lambda m: m['type'] in ('tick', 'reply'))
        if msg['type'] == 'reply' and msg['id'] == cid:
            break
        ticks += msg['type'] == 'tick'
    assert ticks == 300
    assert peer.close() == 0
    assert b'raw fd1 line 299' in peer.stderr
    assert b'console_log line 299' in peer.stderr
