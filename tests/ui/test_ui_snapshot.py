"""Widget-tree snapshots of the real GUI, the safety net for the step-7 UI split.

Each scenario builds ``src/duckypad_config.py`` in a subprocess
(``snapshot_runner.py``), runs a few steps through the GUI's own handlers and
compares the widget tree with ``golden/<platform>/<scenario>.txt``. Goldens
are per platform because Tk defaults, fonts and a few app branches (Linux
button colour, macOS highlight, monospace font) differ by OS.

The goldens live outside ``tests/fixtures/`` (owner decision, step 7). A
refactor slice must keep them byte for byte. Only a deliberate, documented UI
change (step 7.11/7.12) regenerates them, with ``DUCKYPAD_REGEN_UI_SNAPSHOTS=1``,
and every diff is reviewed. A mismatch or a missing golden writes the actual
snapshot to ``tests/ui/_actual/<platform>/`` (CI uploads it as an artifact).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from snapshot_runner import SCENARIOS


pytestmark = pytest.mark.gui

HERE = Path(__file__).resolve().parent
RUNNER = HERE / 'snapshot_runner.py'
REGEN = os.environ.get('DUCKYPAD_REGEN_UI_SNAPSHOTS') == '1'
RUN_TIMEOUT_S = 120


def _platform() -> str:
    if sys.platform.startswith('linux'):
        return 'linux'
    return sys.platform


GOLDEN = HERE / 'golden' / _platform()
ACTUAL = HERE / '_actual' / _platform()


def _snapshot(name: str, out: Path) -> str:
    result = subprocess.run(
        [sys.executable, str(RUNNER), name, str(out)],
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_S,
        check=False,
    )
    assert result.returncode == 0, f'snapshot runner failed for {name}:\n{result.stderr[-4000:]}'
    return out.read_text(encoding='utf-8')


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_widget_tree_matches_golden(name: str, tmp_path: Path) -> None:
    actual = _snapshot(name, tmp_path / f'{name}.txt')
    golden = GOLDEN / f'{name}.txt'
    if REGEN:
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(actual, encoding='utf-8', newline='\n')
        return
    expected = golden.read_text(encoding='utf-8') if golden.exists() else None
    if actual != expected:
        ACTUAL.mkdir(parents=True, exist_ok=True)
        (ACTUAL / golden.name).write_text(actual, encoding='utf-8', newline='\n')
    assert expected is not None, f'no golden for {name} on {_platform()}; actual written to {ACTUAL}'
    assert actual == expected, f'widget tree changed for {name}; actual written to {ACTUAL}'
