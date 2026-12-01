"""Shared test setup.

The app modules compute their app-data folder (backups, hid_dump, stdlib cache)
from platformdirs at import time. Point every home/app-data variable at a
throwaway folder before any of them is imported, so tests never read or write
the real user's backups.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest


_SANDBOX = Path(tempfile.mkdtemp(prefix='duckypad_test_home_'))
for _var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME'):
    os.environ[_var] = str(_SANDBOX)

FIXTURES = Path(__file__).parent / 'fixtures'


def _has_display() -> bool:
    """Tk needs an X display on Linux (CI runs under xvfb-run); Windows and macOS always have one."""
    if sys.platform.startswith('linux'):
        return bool(os.environ.get('DISPLAY'))
    return True


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip hardware tests unless DUCKYPAD_HW_TESTS=1, and gui tests without a display."""
    del config
    skips = []
    if os.environ.get('DUCKYPAD_HW_TESTS') != '1':
        skips.append(('hardware', pytest.mark.skip(reason='set DUCKYPAD_HW_TESTS=1 to run hardware tests')))
    if not _has_display():
        skips.append(('gui', pytest.mark.skip(reason='no display: run under xvfb-run on Linux')))
    for item in items:
        for keyword, marker in skips:
            if keyword in item.keywords:
                item.add_marker(marker)


@pytest.fixture
def sandbox_home() -> Path:
    """The fake home/app-data folder all app modules see."""
    return _SANDBOX
