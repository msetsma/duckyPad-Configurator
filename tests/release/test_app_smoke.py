"""``tools/release/app_smoke.py``: the run loop of the app smoke test, with a stand-in app and painted screenshots."""

import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from app_smoke import Options, SmokeError, capture_command, main, run

from release.screens import Look, paint


FAST = Options(timeout_s=2.0, interval_s=0.05)
SLEEPING_APP = [sys.executable, '-c', 'import time; time.sleep(60)']
READY = paint(Look()).png()
STARTING = paint(Look(disabled=(True, True, True))).png()


def _screens(*pngs: bytes) -> Callable[[Path], None]:
    """A capture that writes ``pngs`` in turn, then the last one again."""
    queue: Iterator[bytes] = iter(pngs)
    last = [pngs[-1]]

    def capture(path: Path) -> None:
        last[0] = next(queue, last[0])
        path.write_bytes(last[0])

    return capture


def test_the_ready_main_screen_passes(tmp_path: Path) -> None:
    run(SLEEPING_APP, tmp_path, _screens(STARTING, READY), FAST)
    assert (tmp_path / 'main-screen.png').read_bytes() == READY
    lines = (tmp_path / 'verdicts.txt').read_text(encoding='utf-8').splitlines()
    assert '3 disabled buttons' in lines[0]
    assert lines[1:] == [line for line in lines[1:] if line.endswith('theme light: pass')]
    assert len(lines) == 3


def test_a_screen_that_passes_once_is_not_enough(tmp_path: Path) -> None:
    run(SLEEPING_APP, tmp_path, _screens(READY, STARTING, READY, READY), FAST)
    assert len((tmp_path / 'verdicts.txt').read_text(encoding='utf-8').splitlines()) == 4


def test_no_main_screen_before_the_timeout_fails(tmp_path: Path) -> None:
    broken = paint(replace(Look(), error_dot=True)).png()
    with pytest.raises(SmokeError, match=r'no ready main screen.*error colours'):
        run(SLEEPING_APP, tmp_path, _screens(broken), replace(FAST, timeout_s=0.2))
    assert (tmp_path / 'last-screen.png').read_bytes() == broken


def test_an_app_that_exits_fails(tmp_path: Path) -> None:
    with pytest.raises(SmokeError, match='the app exited with 4'):
        run([sys.executable, '-c', 'raise SystemExit(4)'], tmp_path, _screens(READY), replace(FAST, interval_s=1.0))


def test_an_unreadable_screenshot_fails(tmp_path: Path) -> None:
    with pytest.raises(SmokeError, match='cannot be read'):
        run(SLEEPING_APP, tmp_path, _screens(b'not a png'), FAST)


def test_the_app_output_is_kept(tmp_path: Path) -> None:
    app = [sys.executable, '-c', 'import sys, time; print("shell up", flush=True); time.sleep(60)']
    run(app, tmp_path, _screens(READY), replace(FAST, interval_s=0.5))
    assert 'shell up' in (tmp_path / 'app.log').read_text(encoding='utf-8')


@pytest.mark.parametrize(
    ('platform', 'program'), [('win32', 'powershell'), ('darwin', 'screencapture'), ('linux', 'import')]
)
def test_each_os_has_a_screenshot_tool(platform: str, program: str, tmp_path: Path) -> None:
    command = capture_command(platform, tmp_path / 'shot.png')
    assert command[0] == program
    if platform != 'win32':
        assert command[-1].endswith(str(tmp_path / 'shot.png'))


def test_main_reports_an_app_that_cannot_start(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(['--shots', str(tmp_path), str(tmp_path / 'no_app')]) == 1
    assert 'app smoke test failed' in capsys.readouterr().err
