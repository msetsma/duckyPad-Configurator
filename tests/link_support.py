"""Make directory links for the symlink and junction tests (B101, B108)."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest


__all__ = ['LINK_IDS', 'LINK_MAKERS', 'MakeLink', 'make_junction', 'make_symlink']

type MakeLink = Callable[[Path, Path], None]


def make_symlink(link: Path, target: Path) -> None:
    """Create a symlink to ``target`` (a folder or a file), or skip the test when the OS refuses."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError as e:
        pytest.skip(f'the OS refuses to create a symlink: {e}')


def make_junction(link: Path, target: Path) -> None:
    """Create a junction with ``mklink /J``, which needs no admin rights."""
    if sys.platform != 'win32':
        pytest.skip('junctions exist only on Windows')
    command = ['cmd', '/c', 'mklink', '/J', str(link), str(target)]
    subprocess.run(command, check=True, capture_output=True)
    assert link.is_junction()


LINK_MAKERS = (make_symlink, make_junction)
LINK_IDS = ('symlink', 'junction')
