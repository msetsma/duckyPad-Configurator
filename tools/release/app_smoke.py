"""Smoke test of a packaged app (F2 phase 4): launch it, wait for the main screen and check screenshots of it.

app-package.yml runs it on each OS on the app that the package installed or unpacked. It starts the app,
takes a screenshot of the whole screen every ``INTERVAL_S`` seconds and checks each with ``main_screen.check``:
layout B in the theme colours, the "No duckyPad loaded" card, no error colour, and Open folder and Connect
enabled, which they are only once the core has answered. It passes when ``STABLE_SHOTS`` screenshots in a row
pass, so a core that stops right after its start still fails it. It fails when the app exits, a screenshot
cannot be taken, or no screenshot passes within the timeout. Then it stops the app.

The screenshots come from the OS tools: System.Drawing through PowerShell on Windows, ``screencapture`` on
macOS (the runner must allow screen recording) and ImageMagick's ``import`` on Linux, which needs an X display
(run it under ``xvfb-run``). Run from the repo root::

    uv run --locked --no-dev python tools/release/app_smoke.py --shots <folder> -- <app executable>

The folder gets ``main-screen.png`` (pass) or ``last-screen.png`` (fail), ``verdicts.txt`` (the check of every
screenshot) and ``app.log`` (the app's output). Exits with status 1 and the problems when the check fails.
"""

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from main_screen import Verdict, check
from screen_png import PngError, read_png


__all__ = ['CaptureError', 'Options', 'SmokeError', 'capture_command', 'capture_screen', 'main', 'run']

TIMEOUT_S = 180.0
INTERVAL_S = 3.0
STABLE_SHOTS = 2
CAPTURE_TIMEOUT_S = 60
STOP_TIMEOUT_S = 15
SHOT_ENV = 'APP_SMOKE_SHOT'

# DPI aware, so a scaled display is captured whole and at its real size.
WINDOWS_CAPTURE = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
public static class SmokeScreen {{
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int index);
}}
'@
[void][SmokeScreen]::SetProcessDPIAware()
$x = [SmokeScreen]::GetSystemMetrics(76); $y = [SmokeScreen]::GetSystemMetrics(77)
$w = [SmokeScreen]::GetSystemMetrics(78); $h = [SmokeScreen]::GetSystemMetrics(79)
$bitmap = New-Object System.Drawing.Bitmap $w, $h
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen($x, $y, 0, 0, $bitmap.Size)
$bitmap.Save($env:{SHOT_ENV}, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose(); $bitmap.Dispose()
"""


class SmokeError(RuntimeError):
    """The app did not show its ready main screen."""


class CaptureError(SmokeError):
    """The screenshot could not be taken or read."""


@dataclass(frozen=True)
class Options:
    """How long and how the run waits; ``scale`` is the display's scale factor (1.0 at 100 %)."""

    timeout_s: float = TIMEOUT_S
    interval_s: float = INTERVAL_S
    scale: float = 1.0


def capture_command(platform: str, path: Path) -> list[str]:
    """The command that writes a screenshot of the whole screen to ``path`` (Windows reads it from ``SHOT_ENV``)."""
    if platform == 'win32':
        return [
            'powershell',
            '-NoProfile',
            '-NonInteractive',
            '-ExecutionPolicy',
            'Bypass',
            '-Command',
            WINDOWS_CAPTURE,
        ]
    if platform == 'darwin':
        return ['screencapture', '-x', '-t', 'png', str(path)]
    # -quality 10: zlib level 1 and no PNG filter, which the reader undoes fastest.
    return ['import', '-window', 'root', '-quality', '10', f'png24:{path}']


def capture_screen(path: Path) -> None:
    """Write a screenshot of the whole screen to ``path`` with this OS's tool."""
    env = {**os.environ, SHOT_ENV: str(path)}
    try:
        done = subprocess.run(
            capture_command(sys.platform, path),
            env=env,
            capture_output=True,
            text=True,
            timeout=CAPTURE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f'the screenshot tool failed: {error}'
        raise CaptureError(message) from error
    if done.returncode != 0 or not path.is_file():
        message = f'the screenshot tool exited with {done.returncode}: {done.stderr.strip()}'
        raise CaptureError(message)


def _log(message: str) -> None:
    sys.stdout.write(message + '\n')
    sys.stdout.flush()


def _read(path: Path, scale: float) -> tuple[str, Verdict]:
    try:
        shot = read_png(path.read_bytes())
    except (OSError, PngError) as error:
        message = f'the screenshot cannot be read: {error}'
        raise CaptureError(message) from error
    return f'{shot.width}x{shot.height}', check(shot, scale=scale)


def _watch(app: subprocess.Popen[bytes], shots: Path, capture: Callable[[Path], None], options: Options) -> Path:
    """Capture until ``STABLE_SHOTS`` pass in a row; returns the last screenshot, raises ``SmokeError`` otherwise."""
    latest = shots / 'latest.png'
    start = time.monotonic()
    passes = 0
    n = 0
    with (shots / 'verdicts.txt').open('w', encoding='utf-8', newline='\n') as log:
        while True:
            time.sleep(options.interval_s)
            n += 1
            elapsed = time.monotonic() - start
            if app.poll() is not None:
                message = f'the app exited with {app.returncode} after {elapsed:.0f} s'
                raise SmokeError(message)
            capture(latest)
            size, verdict = _read(latest, options.scale)
            line = f'#{n} at {elapsed:.0f} s, {size}, theme {verdict.theme}: '
            line += 'pass' if verdict.passed else '; '.join(verdict.problems)
            log.write(line + '\n')
            _log(line)
            passes = passes + 1 if verdict.passed else 0
            if passes >= STABLE_SHOTS:
                return latest
            if elapsed > options.timeout_s:
                message = f'no ready main screen after {elapsed:.0f} s: {"; ".join(verdict.problems)}'
                raise SmokeError(message)


def _stop(app: subprocess.Popen[bytes]) -> None:
    if app.poll() is not None:
        return
    app.terminate()
    try:
        app.wait(timeout=STOP_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        app.kill()
        app.wait(timeout=STOP_TIMEOUT_S)


def _keep(latest: Path, name: str) -> None:
    if latest.is_file():
        latest.replace(latest.with_name(name))


def run(app: Sequence[str], shots: Path, capture: Callable[[Path], None], options: Options) -> None:
    """Launch ``app`` and wait for its ready main screen; raises ``SmokeError`` when it does not come."""
    shots.mkdir(parents=True, exist_ok=True)
    latest = shots / 'latest.png'
    with (shots / 'app.log').open('wb') as app_log:
        process = subprocess.Popen(list(app), stdin=subprocess.DEVNULL, stdout=app_log, stderr=subprocess.STDOUT)
        try:
            _watch(process, shots, capture, options)
        except SmokeError:
            _keep(latest, 'last-screen.png')
            raise
        finally:
            _stop(process)
    _keep(latest, 'main-screen.png')


def main(argv: Sequence[str]) -> int:
    """Run the smoke test on the app named on the command line."""
    parser = argparse.ArgumentParser(description='Launch a packaged app and check that its main screen comes up.')
    parser.add_argument('--shots', type=Path, required=True, help='folder for the screenshots and logs')
    parser.add_argument('--timeout', type=float, default=TIMEOUT_S, help='seconds to wait for the main screen')
    parser.add_argument('--scale', type=float, default=1.0, help="the display's scale factor (1.0 at 100 %%)")
    parser.add_argument('app', nargs='+', help='the app executable and its arguments')
    args = parser.parse_args(argv)
    program = Path(args.app[0])
    command = [str(program.absolute()) if program.is_file() else args.app[0], *args.app[1:]]
    try:
        run(command, args.shots, capture_screen, Options(timeout_s=args.timeout, scale=args.scale))
    except (SmokeError, OSError) as error:
        sys.stderr.write(f'app smoke test failed: {error}\n')
        return 1
    _log(f'app smoke test passed: {args.shots / "main-screen.png"}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
