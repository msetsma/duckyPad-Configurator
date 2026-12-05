"""B177: a console line to a dead ``sys.stdout`` must not raise into the caller.

When the process that reads the app's output dies (the F2 shell, or a detached
console), ``sys.stdout.write`` raises ``OSError`` (``BrokenPipeError`` on macOS
and Linux, ``[Errno 22] Invalid argument`` on Windows). ``console`` then hands
the record to ``logging.Handler.handleError``, as the stdlib stream handler
does, and the caller goes on: a Save in the middle of its file writes finishes
instead of leaving the target folder partial.

Each test swaps ``sys.stdout`` in its own body: pytest's output capture sets
``sys.stdout`` again after the fixtures run.
"""

import errno
import io
import logging
import os
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from typing import TextIO

import pytest
from sync.abort_cases import INFO, read_tree, write_tree

from dpconfig.adapters import sync_exec
from dpconfig.adapters.console_log import console
from dpconfig.service_layer import file_sync


class _DeadStream(io.StringIO):
    """A text stream whose every write and flush raises ``error``, like a pipe whose reader is gone."""

    def __init__(self, error: OSError) -> None:
        super().__init__()
        self.error = error
        self.attempts = 0

    def write(self, s: str, /) -> int:
        self.attempts += 1
        raise self.error

    def flush(self) -> None:
        raise self.error


DEAD_ERRORS = [
    pytest.param(BrokenPipeError(errno.EPIPE, 'Broken pipe'), id='broken_pipe'),
    pytest.param(OSError(errno.EINVAL, 'Invalid argument'), id='windows_einval'),
]


def _route(monkeypatch: pytest.MonkeyPatch, stdout: TextIO, stderr: TextIO) -> None:
    monkeypatch.setattr('sys.stdout', stdout)
    monkeypatch.setattr('sys.stderr', stderr)


def _log_then_continue() -> str:
    console.info('%s', 'a line nobody reads')
    console.exception('%s', 'an error line nobody reads')
    return 'continued'


@pytest.mark.parametrize('error', DEAD_ERRORS)
def test_dead_stdout_does_not_raise_into_the_caller(error: OSError, monkeypatch: pytest.MonkeyPatch) -> None:
    dead = _DeadStream(error)
    _route(monkeypatch, dead, io.StringIO())
    assert _log_then_continue() == 'continued'
    assert dead.attempts == 2


@pytest.mark.parametrize('error', DEAD_ERRORS)
def test_a_dead_stderr_too_does_not_raise(error: OSError, monkeypatch: pytest.MonkeyPatch) -> None:
    """``handleError`` writes its traceback to ``sys.stderr`` while ``raiseExceptions`` is True; a dead one is ignored."""
    monkeypatch.setattr(logging, 'raiseExceptions', True)
    dead_stdout, dead_stderr = _DeadStream(error), _DeadStream(error)
    _route(monkeypatch, dead_stdout, dead_stderr)
    assert _log_then_continue() == 'continued'
    assert dead_stdout.attempts == 2
    assert dead_stderr.attempts == 2


@pytest.mark.parametrize('error', DEAD_ERRORS)
def test_a_live_stderr_gets_the_logging_error(error: OSError, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging, 'raiseExceptions', True)
    stderr = io.StringIO()
    _route(monkeypatch, _DeadStream(error), stderr)
    console.info('%s', 'lost line')
    text = stderr.getvalue()
    assert text.startswith('--- Logging error ---\n')
    assert type(error).__name__ in text
    assert 'lost line' in text


@pytest.mark.parametrize('error', DEAD_ERRORS)
def test_raise_exceptions_off_writes_nothing(error: OSError, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging, 'raiseExceptions', False)
    stderr = io.StringIO()
    _route(monkeypatch, _DeadStream(error), stderr)
    assert _log_then_continue() == 'continued'
    assert stderr.getvalue() == ''


def test_a_closed_stream_object_still_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a dead stream is swallowed; a stream object this process closed is a bug and still raises."""
    closed = io.StringIO()
    closed.close()
    _route(monkeypatch, closed, io.StringIO())
    with pytest.raises(ValueError, match='closed file'):
        console.info('%s', 'x')


@pytest.fixture
def pipe_without_reader() -> Iterator[TextIO]:
    """The line-buffered write end of a real OS pipe whose read end is closed."""
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    stream = os.fdopen(write_fd, 'w', buffering=1, encoding='utf-8')
    yield stream
    with suppress(OSError):
        stream.close()


def test_real_pipe_write_end_raises_without_a_reader(pipe_without_reader: TextIO) -> None:
    """The premise: the OS refuses the write (EPIPE on macOS and Linux, EINVAL on Windows)."""
    refused = rf'\[Errno ({errno.EPIPE}|{errno.EINVAL})\]'
    with pytest.raises(OSError, match=refused):
        pipe_without_reader.write('x\n')


def test_real_pipe_without_a_reader_does_not_raise(
    pipe_without_reader: TextIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    _route(monkeypatch, pipe_without_reader, io.StringIO())
    assert _log_then_continue() == 'continued'


def test_msc_sync_finishes_with_a_dead_console(
    pipe_without_reader: TextIO, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The F2 spike case (S8 e): a progress line per op goes to the console, and the drive still equals the backup."""
    old = {INFO: b'1 a\n', 'profile_a/config.txt': b'z1 a\n', 'profile_a/key1.txt': b'STRING a'}
    new = {
        INFO: b'1 a\n2 b\n',
        'profile_a/config.txt': b'z1 a2\n',
        'profile_a/key1.txt': b'STRING a2',
        'profile_b/config.txt': b'z1 b\n',
        'profile_b/key1.txt': b'STRING b',
    }
    backup, device = write_tree(tmp_path / 'backup', new), write_tree(tmp_path / 'device', old)
    ops = file_sync.plan_sync(str(device), str(backup)).ops
    assert len(ops) > 1
    _route(monkeypatch, pipe_without_reader, io.StringIO())
    sync_exec.apply_ops_msc(ops, lambda text: console.info('%s', text))
    assert read_tree(device) == new
