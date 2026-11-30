"""Check that src/requirements.txt lists every third-party runtime dependency.

B23: ``hid_op.py`` imports ``win32api`` on Windows, which comes from
``pywin32``. It must be listed with a ``sys_platform == "win32"`` marker so a
plain ``pip install -r requirements.txt`` works on every OS.
"""

from pathlib import Path

import pytest
from packaging.requirements import Requirement


REQUIREMENTS = Path(__file__).resolve().parent.parent / 'src' / 'requirements.txt'


def _requirements() -> dict[str, Requirement]:
    lines = REQUIREMENTS.read_text(encoding='utf-8').splitlines()
    parsed = [Requirement(line) for line in lines if line.strip() and not line.startswith('#')]
    return {req.name.lower(): req for req in parsed}


def test_b23_pywin32_is_listed() -> None:
    assert 'pywin32' in _requirements()


@pytest.mark.parametrize(('sys_platform', 'expected'), [('win32', True), ('linux', False), ('darwin', False)])
def test_b23_pywin32_installs_only_on_windows(sys_platform: str, expected: bool) -> None:
    marker = _requirements()['pywin32'].marker
    assert marker is not None
    assert marker.evaluate({'sys_platform': sys_platform}) is expected


def test_other_requirements_have_no_platform_marker() -> None:
    unmarked = {name for name, req in _requirements().items() if req.marker is None}
    assert unmarked == {'platformdirs', 'hidapi', 'psutil', 'pyinstaller', 'requests', 'darkdetect', 'certifi'}
