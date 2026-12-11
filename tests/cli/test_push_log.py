"""F16: a push logs one line per Save step with its duration, and never a script's, a ``STRING``'s or the header's text."""

import itertools
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from log_support import Configure, configured_logging
from profile_support import TREES

from cli.push_fakes import FakePad, pad_info
from dpconfig.entrypoints.cli.push import PushAdapters, PushRequest, push
from dpconfig.entrypoints.common import log_setup
from dpconfig.entrypoints.common.device_wiring import SaveUi
from dpconfig.service_layer.ui_ports import SaveDeps


__all__ = ['configured_logging']

SECRET = 'hunter2-typed-secret'
HEADER_SECRET = 'header-only-secret'
STEP = re.compile(r'\[push\] step (\w+) (done|stopped) in (\d+\.\d{3}) s$')


def _pad(tmp_path: Path) -> FakePad:
    card = tmp_path / 'card'
    shutil.copytree(TREES / 'pro_typical', card)
    return FakePad(tmp_path=tmp_path, card=card, scan=(pad_info(),))


def _folder(tmp_path: Path, script: str) -> Path:
    folder = tmp_path / 'folder'
    shutil.copytree(TREES / 'pro_typical', folder)
    (folder / 'profile_Coding' / 'key2.txt').write_text(script, encoding='utf-8')
    header = folder / 'user_header.txt'
    header.write_text(f'// {HEADER_SECRET}\n' + header.read_text(encoding='utf-8'), encoding='utf-8')
    return folder


def _ticking(pad: FakePad) -> PushAdapters:
    """The pad's adapters with a clock that moves one second per reading."""
    ticks = itertools.count()

    def save_deps(ui: SaveUi) -> SaveDeps:
        return replace(pad.save_deps(ui), clock=lambda: float(next(ticks)))

    return replace(pad.adapters(), save_deps=save_deps)


def _push(tmp_path: Path, configured_logging: Configure, script: str) -> tuple[bool, str]:
    configured_logging(log_setup.CLI, {'DUCKYPAD_LOG_LEVEL': 'DEBUG'}).follow(lambda: 'push')
    pad = _pad(tmp_path)
    outcome = push(PushRequest(folder=str(_folder(tmp_path, script)), profile='Media'), _ticking(pad))
    return outcome.ok, (tmp_path / 'logs' / 'cli.log').read_text(encoding='utf-8')


def test_a_pro_push_logs_each_step_with_its_duration(tmp_path: Path, configured_logging: Configure) -> None:
    ok, log = _push(tmp_path, configured_logging, f'STRING {SECRET}\n')
    assert ok
    steps = [m.groups() for m in (STEP.search(line) for line in log.splitlines()) if m]
    assert [name for name, _, _ in steps] == [
        'compile',
        'write_tree',
        'find_target',
        'plan',
        'check_target',
        'device_backup',
        'sync',
        'eject',
        'reboot',
        'show_profile',
        'prune',
        'save',
    ]
    assert all(outcome == 'done' and float(seconds) >= 1 for _, outcome, seconds in steps)


def test_a_save_logs_no_script_string_or_header_text(
    tmp_path: Path, configured_logging: Configure, capsys: pytest.CaptureFixture[str]
) -> None:
    ok, log = _push(tmp_path, configured_logging, f'STRING {SECRET}\nSTRINGLN {SECRET}\n')
    assert ok
    err = capsys.readouterr().err
    assert 'step sync done' in log
    for text in (SECRET, HEADER_SECRET):
        assert text not in log
        assert text not in err


def test_a_compile_error_shows_its_line_on_stdout_but_logs_only_the_stopped_step(
    tmp_path: Path, configured_logging: Configure, capsys: pytest.CaptureFixture[str]
) -> None:
    ok, log = _push(tmp_path, configured_logging, f'NOT_A_COMMAND {SECRET}\n')
    assert not ok
    captured = capsys.readouterr()
    assert SECRET in captured.out  # the error dialog, as the push's own output
    assert SECRET not in log
    assert SECRET not in captured.err
    assert re.search(r'\[push\] step compile stopped in 1\.000 s', log) is not None
    assert 'step write_tree' not in log
