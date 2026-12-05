"""B178: a console line that ``sys.stdout``'s codec cannot encode must not raise into the caller.

On Windows a piped ``sys.stdout`` uses the locale codec (cp1252) unless Python
runs in UTF-8 mode, as when the F2 shell runs the core as a child process.
``console`` then writes the line again with each character the codec cannot
encode as a backslash escape (``\\u2603``), so the line stays readable and the
caller goes on: a Save in the middle of its file writes finishes instead of
leaving the target folder partial.

Each test swaps ``sys.stdout`` in its own body: pytest's output capture sets
``sys.stdout`` again after the fixtures run.
"""

import io
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dpconfig.adapters.console_log import console


SRC = Path(__file__).resolve().parents[2] / 'src'
NOT_CP1252 = 'profile \u2603 key \U0001f986'
ESCAPED = b'profile \\u2603 key \\U0001f986\n'


def _cp1252_stdout() -> tuple[io.BytesIO, io.TextIOWrapper]:
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding='cp1252', newline='\n', write_through=True)


def _log_then_continue(text: str) -> str:
    console.info('%s', text)
    return 'continued'


def _fail_with(text: str) -> None:
    raise OSError(text)


def test_premise_cp1252_stream_refuses_the_text() -> None:
    _, stream = _cp1252_stdout()
    with pytest.raises(UnicodeEncodeError):
        stream.write(NOT_CP1252)


def test_unencodable_line_does_not_raise_and_is_escaped(monkeypatch: pytest.MonkeyPatch) -> None:
    raw, stream = _cp1252_stdout()
    monkeypatch.setattr('sys.stdout', stream)
    assert _log_then_continue(NOT_CP1252) == 'continued'
    assert raw.getvalue() == ESCAPED


def test_exception_line_with_unencodable_text_is_escaped(monkeypatch: pytest.MonkeyPatch) -> None:
    """``console.exception`` adds the traceback; the whole line is escaped, the traceback included."""
    raw, stream = _cp1252_stdout()
    monkeypatch.setattr('sys.stdout', stream)
    try:
        _fail_with(NOT_CP1252)
    except OSError as e:
        console.exception('save_click: %s', e)
    text = raw.getvalue()
    assert text.startswith(b'save_click: ' + ESCAPED)
    assert text.endswith(b'OSError: ' + ESCAPED)


@pytest.mark.parametrize(
    'text',
    [
        pytest.param('plain ASCII line', id='ascii'),
        pytest.param('caf\u00e9 \u20ac \u2122 \u00e9', id='cp1252'),
        pytest.param('a back\\slash \\u2603 kept', id='backslashes'),
    ],
)
def test_encodable_text_is_written_byte_for_byte(text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    raw, stream = _cp1252_stdout()
    monkeypatch.setattr('sys.stdout', stream)
    console.info('%s', text)
    assert raw.getvalue() == (text + '\n').encode('cp1252')


def test_utf8_stream_keeps_the_text(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = io.StringIO()
    monkeypatch.setattr('sys.stdout', stream)
    console.info('%s', NOT_CP1252)
    assert stream.getvalue() == NOT_CP1252 + '\n'


class _AsciiOnlyDeadStream(io.StringIO):
    """Refuses non-ASCII text like a strict codec, then fails every write like a dead pipe."""

    encoding = 'ascii'

    def __init__(self) -> None:
        super().__init__()
        self.attempts = 0

    def write(self, s: str, /) -> int:
        self.attempts += 1
        if not s.isascii():
            raise UnicodeEncodeError('ascii', s, 0, 1, 'ordinal not in range(128)')
        raise BrokenPipeError(32, 'Broken pipe')


def test_escaped_retry_to_a_dead_stream_goes_to_handle_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """The B177 rule holds for the second write too."""
    monkeypatch.setattr(logging, 'raiseExceptions', True)
    dead, stderr = _AsciiOnlyDeadStream(), io.StringIO()
    monkeypatch.setattr('sys.stdout', dead)
    monkeypatch.setattr('sys.stderr', stderr)
    assert _log_then_continue(NOT_CP1252) == 'continued'
    assert dead.attempts == 2
    assert 'BrokenPipeError' in stderr.getvalue()


def test_a_closed_stream_object_still_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _, stream = _cp1252_stdout()
    stream.close()
    monkeypatch.setattr('sys.stdout', stream)
    with pytest.raises(ValueError, match='closed file'):
        console.info('%s', NOT_CP1252)


def test_child_process_with_cp1252_pipe() -> None:
    """The F2 case: the core runs as a child with its stdout piped and a cp1252 codec."""
    code = (
        'from dpconfig.adapters.console_log import console\n'
        f'console.info("%s", {NOT_CP1252!r})\n'
        'console.info("%s", "continued")\n'
    )
    env = {**os.environ, 'PYTHONIOENCODING': 'cp1252', 'PYTHONUTF8': '0', 'PYTHONPATH': str(SRC)}
    done = subprocess.run([sys.executable, '-c', code], capture_output=True, env=env, timeout=60, check=False)
    assert done.stderr == b''
    assert done.returncode == 0
    assert done.stdout.replace(b'\r\n', b'\n') == ESCAPED + b'continued\n'
