"""Steps 8.1 and 8.3 (B11): closing the window while an operation, or its worker job, runs."""

import subprocess
import sys
import tkinter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace

import pytest
from src_paths import SRC

from dpconfig.entrypoints.tk import ui_input_lock
from dpconfig.service_layer.close_flow import CLOSE_TEXT, CLOSE_TITLE, UNSAVED_TEXT, UNSAVED_TITLE, CloseGuard


pytestmark = pytest.mark.gui

END_TIMEOUT_S = 60


@dataclass(frozen=True)
class Closing:
    """The root's ``destroy`` and ``bell`` and the guard's calls, recorded; the flags say what runs."""

    calls: list[str] = field(default_factory=list)
    running: set[str] = field(default_factory=set)

    def guard(self, ask: Callable[[str, str], bool]) -> CloseGuard:
        return CloseGuard(
            is_busy=lambda: 'operation' in self.running,
            is_job_running=lambda: 'job' in self.running,
            has_unsaved_changes=lambda: 'unsaved' in self.running,
            ask=ask,
            end_process=lambda: self.calls.append('end'),
        )


def _close(root: tkinter.Tk) -> None:
    root.tk.eval(root.protocol('WM_DELETE_WINDOW'))


@pytest.fixture
def closing(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> Iterator[Closing]:
    record = Closing()
    monkeypatch.setattr(tk_root, 'destroy', lambda: record.calls.append('destroy'))
    monkeypatch.setattr(tk_root, 'bell', lambda: record.calls.append('bell'))
    yield record
    tk_root.protocol('WM_DELETE_WINDOW', '')


def _never_ask(title: str, text: str) -> bool:
    raise AssertionError((title, text))


def test_close_is_refused_while_busy_between_jobs(tk_root: tkinter.Tk, closing: Closing) -> None:
    ui_input_lock.guard_close(tk_root, closing.guard(_never_ask), platform='win32')
    closing.running.add('operation')
    _close(tk_root)
    closing.running.clear()
    _close(tk_root)
    assert closing.calls == ['bell', 'destroy']


@pytest.mark.parametrize(('answer', 'calls'), [(True, ['end']), (False, [])])
def test_close_asks_while_a_job_runs(tk_root: tkinter.Tk, closing: Closing, answer: bool, calls: list[str]) -> None:
    asked: list[tuple[str, str]] = []

    def ask(title: str, text: str) -> bool:
        asked.append((title, text))
        return answer

    closing.running.update({'operation', 'job'})
    ui_input_lock.guard_close(tk_root, closing.guard(ask), platform='win32')
    _close(tk_root)
    assert asked == [(CLOSE_TITLE, CLOSE_TEXT)]
    assert closing.calls == calls
    assert CLOSE_TEXT == (
        'Closing now can leave the duckyPad or a file half written. Changes that are not saved are lost.\n\nClose anyway?'
    )


@pytest.mark.parametrize(('answer', 'calls'), [(True, ['destroy']), (False, [])])
def test_b40_close_asks_with_unsaved_changes(
    tk_root: tkinter.Tk, closing: Closing, answer: bool, calls: list[str]
) -> None:
    asked: list[tuple[str, str]] = []

    def ask(title: str, text: str) -> bool:
        asked.append((title, text))
        return answer

    closing.running.add('unsaved')
    ui_input_lock.guard_close(tk_root, closing.guard(ask), platform='win32')
    _close(tk_root)
    assert asked == [(UNSAVED_TITLE, UNSAVED_TEXT)]
    assert closing.calls == calls


def test_b40_a_failing_check_asks_and_yes_still_closes(
    tk_root: tkinter.Tk, closing: Closing, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A colour above 255 in config.txt makes the key redraw raise, also when the close stores a queued edit."""
    errors: list[object] = []
    monkeypatch.setattr(tk_root, 'report_callback_exception', lambda *args: errors.append(args[1]))

    def failing_check() -> bool:
        raise tkinter.TclError('invalid color name')

    guard = replace(closing.guard(lambda title, text: title == UNSAVED_TITLE), has_unsaved_changes=failing_check)
    ui_input_lock.guard_close(tk_root, guard, platform='win32')
    _close(tk_root)
    assert closing.calls == ['destroy']
    assert [str(error) for error in errors] == ['invalid color name']


def test_b40_unsaved_changes_add_no_question_to_a_running_operation(tk_root: tkinter.Tk, closing: Closing) -> None:
    asked: list[str] = []

    def ask(title: str, text: str) -> bool:
        del text
        asked.append(title)
        return True

    ui_input_lock.guard_close(tk_root, closing.guard(ask), platform='win32')
    closing.running.update({'unsaved', 'operation'})
    _close(tk_root)
    closing.running.add('job')
    _close(tk_root)
    assert (asked, closing.calls) == ([CLOSE_TITLE], ['bell', 'end'])


@pytest.mark.parametrize('running', [{'operation', 'job'}, {'unsaved'}], ids=['job', 'unsaved'])
def test_a_second_close_under_the_question_only_beeps(tk_root: tkinter.Tk, closing: Closing, running: set[str]) -> None:
    """Window managers deliver the close while a message box is open."""
    asked: list[str] = []

    def ask(title: str, text: str) -> bool:
        del title
        asked.append(text)
        _close(tk_root)
        return False

    closing.running.update(running)
    ui_input_lock.guard_close(tk_root, closing.guard(ask), platform='win32')
    _close(tk_root)
    _close(tk_root)
    assert len(asked) == 2
    assert closing.calls == ['bell', 'bell']


def test_the_lock_takes_the_grab_back_after_no(tk_root: tkinter.Tk, closing: Closing) -> None:
    def ask(title: str, text: str) -> bool:
        del title, text
        tk_root.grab_release()
        tk_root.children[ui_input_lock.LOCK_NAME].grab_release()
        return False

    closing.running.update({'operation', 'job'})
    ui_input_lock.guard_close(tk_root, closing.guard(ask), platform='win32')
    with ui_input_lock.input_locked(tk_root):
        _close(tk_root)
        assert str(tk_root.grab_current()) == '.input_lock'


@contextmanager
def _mac_quit(root: tkinter.Tk) -> Iterator[None]:
    try:
        yield
    finally:
        root.tk.deletecommand('::tk::mac::Quit')


@pytest.mark.skipif(sys.platform != 'darwin', reason='only Tk Aqua has ::tk::mac::Quit')
def test_mac_quit_is_refused_while_busy(tk_root: tkinter.Tk, closing: Closing) -> None:
    """Cmd-Q calls ``::tk::mac::Quit``; without it Tk would call ``exit``, also in the middle of a Save."""
    closing.running.add('operation')
    ui_input_lock.guard_close(tk_root, closing.guard(_never_ask))
    with _mac_quit(tk_root):
        assert str(tk_root.tk.eval('info commands ::tk::mac::Quit')) == '::tk::mac::Quit'
        tk_root.tk.eval('::tk::mac::Quit')
        closing.running.clear()
        tk_root.tk.eval('::tk::mac::Quit')
    assert closing.calls == ['bell', 'destroy']


END_WITH_BROKEN_STDOUT = """
import os
import sys

from dpconfig.entrypoints.common.app_bootstrap import end_process

reader, writer = os.pipe()
os.close(reader)
sys.stdout = open(writer, 'w', encoding='utf-8')
try:
    end_process()
finally:
    os._exit(7)
"""


def test_end_process_ends_it_with_a_broken_stdout() -> None:
    result = subprocess.run([sys.executable, '-c', END_WITH_BROKEN_STDOUT], cwd=SRC, timeout=END_TIMEOUT_S, check=False)
    assert result.returncode == 1


YES_WHILE_JOB_RUNS = """
import threading
import tkinter

from dpconfig.entrypoints.tk import ui_input_lock
from dpconfig.entrypoints.common.app_bootstrap import end_process
from dpconfig.service_layer.close_flow import CloseGuard
from dpconfig.service_layer.worker import JobRunner

root = tkinter.Tk()
root.withdraw()
jobs = JobRunner()
ui_input_lock.guard_close(
    root,
    CloseGuard(
        is_busy=lambda: True,
        is_job_running=lambda: jobs.is_running,
        has_unsaved_changes=lambda: True,
        ask=lambda title, text: True,
        end_process=end_process,
    ),
)
root.after(1, lambda: root.tk.eval(root.protocol('WM_DELETE_WINDOW')))
jobs.run(lambda report: threading.Event().wait(600), root.update)
print('the job was waited for')
"""


def test_yes_ends_a_process_whose_job_hangs() -> None:
    """The job's thread is not a daemon, so only ``end_process`` gets past it."""
    result = subprocess.run(
        [sys.executable, '-c', YES_WHILE_JOB_RUNS],
        cwd=SRC,
        capture_output=True,
        text=True,
        timeout=END_TIMEOUT_S,
        check=False,
    )
    assert result.stdout == 'closed by the user while a job was running\n', result.stderr
    assert result.returncode == 1
