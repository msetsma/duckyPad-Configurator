"""F16: one log format, a rotated file per entrypoint, the level switch, the console's route, B177 and B178."""

import io
import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest
from log_support import Configure, configured_logging

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common import log_setup


__all__ = ['configured_logging']

LINE = re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d (\w+) (\S+) \[([^\]]*)\] (.*)$')


def _lines(tmp_path: Path, name: str) -> list[str]:
    return (tmp_path / 'logs' / f'{name}.log').read_text(encoding='utf-8').splitlines()


def _parsed(line: str) -> tuple[str, ...]:
    match = LINE.match(line)
    assert match is not None, line
    return match.groups()


def test_a_line_has_iso_time_with_ms_level_logger_operation_and_message(
    tmp_path: Path, configured_logging: Configure
) -> None:
    configured_logging(log_setup.CORE)
    logging.getLogger('dpconfig.sample').info('hello %s', 'there')
    assert [_parsed(line) for line in _lines(tmp_path, 'core_process')] == [
        ('INFO', 'dpconfig.sample', '-', 'hello there')
    ]


def test_the_operation_field_follows_its_source(tmp_path: Path, configured_logging: Configure) -> None:
    tag = configured_logging(log_setup.CORE)
    running: list[str | None] = ['save']
    tag.follow(lambda: running[0])
    logging.getLogger('dpconfig.sample').info('during')
    running[0] = None
    logging.getLogger('dpconfig.sample').info('after')
    assert [_parsed(line)[2] for line in _lines(tmp_path, 'core_process')] == ['save', '-']


@pytest.mark.parametrize(
    ('entry', 'file_name'),
    [(log_setup.CORE, 'core_process.log'), (log_setup.CLI, 'cli.log'), (log_setup.MCP, 'mcp_server.log')],
)
def test_each_entrypoint_has_its_own_file(
    tmp_path: Path, configured_logging: Configure, entry: log_setup.Entry, file_name: str
) -> None:
    configured_logging(entry)
    logging.getLogger('dpconfig.sample').info('here')
    assert [p.name for p in (tmp_path / 'logs').iterdir()] == [file_name]


def _refuse_rename(source: str, dest: str) -> None:
    raise PermissionError(13, 'The process cannot access the file because it is being used by another process', source)


def test_a_rollover_whose_rename_fails_keeps_every_record_in_the_file(
    tmp_path: Path, configured_logging: Configure, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows refuses the rename while a second process (another MCP server, a push) has the file open.
    monkeypatch.setattr(log_setup, 'LOG_MAX_BYTES', 2_000)
    configured_logging(log_setup.CORE)
    for handler in logging.getLogger().handlers:
        if isinstance(handler, RotatingFileHandler):
            handler.rotator = _refuse_rename
    sample = logging.getLogger('dpconfig.sample')
    for i in range(200):
        sample.info('line %d %s', i, 'x' * 80)
    assert [p.name for p in (tmp_path / 'logs').iterdir()] == ['core_process.log']
    assert [_parsed(line)[3] for line in _lines(tmp_path, 'core_process')] == [
        f'line {i} {"x" * 80}' for i in range(200)
    ]


def test_a_full_file_rolls_over_and_the_oldest_goes(
    tmp_path: Path, configured_logging: Configure, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(log_setup, 'LOG_MAX_BYTES', 2_000)  # the real cap takes 12,000 lines to fill
    configured_logging(log_setup.CORE)
    sample = logging.getLogger('dpconfig.sample')
    for i in range(200):
        sample.info('line %d %s', i, 'x' * 80)
    names = sorted(p.name for p in (tmp_path / 'logs').iterdir())
    assert names == ['core_process.log', 'core_process.log.1', 'core_process.log.2', 'core_process.log.3']
    assert all(p.stat().st_size <= 2_000 for p in (tmp_path / 'logs').iterdir())
    assert _lines(tmp_path, 'core_process')[-1].endswith('line 199 ' + 'x' * 80)


@pytest.mark.parametrize(
    ('env', 'debug_kept'),
    [({}, False), ({'DUCKYPAD_LOG_LEVEL': 'DEBUG'}, True), ({'DUCKYPAD_LOG_LEVEL': 'debug'}, True)],
)
def test_info_by_default_and_debug_by_the_variable(
    tmp_path: Path, configured_logging: Configure, env: dict[str, str], debug_kept: bool
) -> None:
    configured_logging(log_setup.CORE, env)
    logging.getLogger('dpconfig.sample').debug('a debug line')
    logging.getLogger('dpconfig.sample').info('an info line')
    messages = [_parsed(line)[3] for line in _lines(tmp_path, 'core_process')]
    assert messages == (['a debug line', 'an info line'] if debug_kept else ['an info line'])


def test_a_bad_level_name_means_info() -> None:
    assert log_setup.log_level({'DUCKYPAD_LOG_LEVEL': 'chatty'}) == logging.INFO


def test_debug_never_reaches_a_library_logger(tmp_path: Path, configured_logging: Configure) -> None:
    # The MCP SDK's debug lines carry tool arguments, script text included.
    configured_logging(log_setup.MCP, {'DUCKYPAD_LOG_LEVEL': 'DEBUG'})
    logging.getLogger('mcp.server.lowlevel').debug('Received message: STRING s3cret')
    logging.getLogger('mcp.server.lowlevel').info('Processing request')
    assert [_parsed(line)[3] for line in _lines(tmp_path, 'mcp_server')] == ['Processing request']


@pytest.mark.parametrize('entry', [log_setup.CORE, log_setup.MCP])
def test_the_core_and_the_mcp_server_never_log_to_stdout(
    tmp_path: Path, configured_logging: Configure, capsys: pytest.CaptureFixture[str], entry: log_setup.Entry
) -> None:
    configured_logging(entry)
    console.info('a console line')
    console.error('a console error')
    logging.getLogger('dpconfig.sample').warning('a module warning')
    logging.getLogger('mcp.server').info('an sdk line')
    captured = capsys.readouterr()
    assert captured.out == ''
    messages = [_parsed(line)[3] for line in _lines(tmp_path, entry.name)]
    assert messages == ['a console line', 'a console error', 'a module warning', 'an sdk line']
    assert [_parsed(line)[3] for line in captured.err.splitlines()] == messages


def test_push_keeps_the_console_on_stdout_and_out_of_its_file(
    tmp_path: Path, configured_logging: Configure, capsys: pytest.CaptureFixture[str]
) -> None:
    # The console echoes every dialog; a compile error quotes the script line, so it stays out of the file.
    configured_logging(log_setup.CLI)
    console.error('Error: line 3: STRING s3cret')
    logging.getLogger('dpconfig.save').info('step sync done in 1.000 s')
    captured = capsys.readouterr()
    assert captured.out == 'Error: line 3: STRING s3cret\n'
    assert [_parsed(line)[3] for line in _lines(tmp_path, 'cli')] == ['step sync done in 1.000 s']
    assert 's3cret' not in captured.err


class _DeadPipe(io.StringIO):
    def write(self, text: str, /) -> int:
        del text
        raise BrokenPipeError(32, 'Broken pipe')


def test_b177_a_dead_stderr_never_stops_the_caller(
    tmp_path: Path, configured_logging: Configure, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, 'stderr', _DeadPipe())
    monkeypatch.setattr(logging, 'raiseExceptions', False)  # handleError would write its report to the dead pipe
    configured_logging(log_setup.CORE)
    logging.getLogger('dpconfig.sample').info('still saving')
    assert [_parsed(line)[3] for line in _lines(tmp_path, 'core_process')] == ['still saving']


def test_b178_a_character_stderr_cannot_encode_is_escaped(
    tmp_path: Path, configured_logging: Configure, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = io.BytesIO()
    monkeypatch.setattr(
        sys, 'stderr', io.TextIOWrapper(raw, encoding='cp1252', errors='strict', newline='\n', write_through=True)
    )
    configured_logging(log_setup.CORE)
    logging.getLogger('dpconfig.sample').info('profile %s', '\u2603')
    assert raw.getvalue().decode('cp1252').endswith('profile \\u2603\n')
    assert _parsed(_lines(tmp_path, 'core_process')[0])[3] == 'profile \u2603'


def test_a_lone_surrogate_in_a_path_is_escaped_in_the_file(tmp_path: Path, configured_logging: Configure) -> None:
    configured_logging(log_setup.CORE)
    # Straight to the file handler: pytest-xdist cannot send a lone surrogate in its captured-log report.
    record = logging.LogRecord('dpconfig.sample', logging.INFO, __file__, 0, 'path %s', ('caf\udce9',), None)
    files = [h for h in logging.getLogger().handlers if isinstance(h, RotatingFileHandler)]
    for handler in files:
        handler.handle(record)
        handler.flush()
    assert _parsed(_lines(tmp_path, 'core_process')[0])[3] == 'path caf\\udce9'


def test_a_log_folder_that_cannot_be_made_leaves_the_file_out(
    tmp_path: Path, configured_logging: Configure, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / 'logs').write_text('a file where the folder goes', encoding='utf-8')
    configured_logging(log_setup.CORE)
    logging.getLogger('dpconfig.sample').info('still running')
    err = [_parsed(line) for line in capsys.readouterr().err.splitlines()]
    assert err[0][0] == 'WARNING'
    assert err[0][3].startswith('no log file: cannot make')
    assert err[1][3] == 'still running'
