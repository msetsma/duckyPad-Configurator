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
from typing import TYPE_CHECKING

import pytest


if TYPE_CHECKING:
    import tkinter


_SANDBOX = Path(tempfile.mkdtemp(prefix='duckypad_test_home_'))
for _var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME'):
    os.environ[_var] = str(_SANDBOX)
if sys.platform == 'darwin':
    # platformdirs 4.14 honours XDG_DATA_HOME on macOS too; without it the app
    # folder is $HOME/Library/Application Support, still inside the sandbox.
    del os.environ['XDG_DATA_HOME']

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


@pytest.fixture(scope='session')
def _tk_session_root() -> Iterator['tkinter.Tk']:
    """One withdrawn Tk root per test session.

    Tk is imported here, not at the top, so tests without ``tk_root`` never load
    it. One root, not one per test: CPython 3.13 on Windows can fail to create a
    second Tk interpreter in the same process (``couldn't read file .../tk.tcl``).
    """
    import tkinter

    root = tkinter.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def tk_root(_tk_session_root: 'tkinter.Tk') -> Iterator['tkinter.Tk']:
    """The session's withdrawn Tk root for ``gui`` tests that build widgets in the test process (step 7.8).

    Every widget and pending ``after`` callback a test leaves behind is removed afterwards.
    """
    yield _tk_session_root
    for child in _tk_session_root.winfo_children():
        child.destroy()
    for after_id in _tk_session_root.tk.splitlist(_tk_session_root.tk.call('after', 'info')):
        _tk_session_root.after_cancel(after_id)
