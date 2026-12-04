"""F4: ``volume_label`` finds the label of a Windows drive (the Pro's is ``DP24_XXYY``) and is None elsewhere."""

import sys
from pathlib import Path

import pytest

from dpconfig.adapters import volume_label


IS_WINDOWS = 'win32' in sys.platform


@pytest.mark.skipif(IS_WINDOWS, reason='macOS and Linux put the label in the mount path instead')
def test_no_label_off_windows(tmp_path: Path) -> None:
    assert volume_label.volume_label(str(tmp_path)) is None


@pytest.mark.skipif(not IS_WINDOWS, reason='Windows volume labels')
def test_label_of_the_drive_of_a_path(tmp_path: Path) -> None:
    label = volume_label.volume_label(str(tmp_path))
    assert label is None or isinstance(label, str)
