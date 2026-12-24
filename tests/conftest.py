"""Shared test setup.

The app modules compute their app-data folder (backups, hid_dump, stdlib cache)
from platformdirs at import time. Point every home/app-data variable at a
throwaway folder before any of them is imported, so tests never read or write
the real user's backups.
"""

import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest


_SANDBOX = Path(tempfile.mkdtemp(prefix='duckypad_test_home_'))
for _var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME'):
    os.environ[_var] = str(_SANDBOX)
if sys.platform == 'darwin':
    # platformdirs 4.14 honours XDG_DATA_HOME on macOS too.
    del os.environ['XDG_DATA_HOME']

FIXTURES = Path(__file__).parent / 'fixtures'


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip hardware tests unless DUCKYPAD_HW_TESTS=1."""
    del config
    if os.environ.get('DUCKYPAD_HW_TESTS') == '1':
        return
    skip = pytest.mark.skip(reason='set DUCKYPAD_HW_TESTS=1 to run hardware tests')
    for item in items:
        if 'hardware' in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope='session', autouse=True)
def no_disk_flush() -> Iterator[None]:
    """``os.fsync`` returns at once: no test can see a power cut, and waiting for the disk was a main cost.

    Runs on a real pad keep the flush. A test about the flush patches ``os.fsync`` itself.
    """
    with pytest.MonkeyPatch.context() as patch:
        if os.environ.get('DUCKYPAD_HW_TESTS') != '1':
            patch.setattr(os, 'fsync', lambda fd: None)
        yield


@pytest.fixture
def sandbox_home() -> Path:
    """The fake home/app-data folder all app modules see."""
    return _SANDBOX
