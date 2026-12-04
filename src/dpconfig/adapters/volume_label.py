"""The volume label of the drive a path is on, without a device library (F4).

Only Windows needs it: there the duckyPad Pro's drive is a letter such as
``E:\\`` and its label ``DP24_XXYY`` is not part of any path. macOS and Linux
mount the drive at a folder named after the label (``/Volumes/DP24_XXYY``).
"""

import sys
from pathlib import Path


if 'win32' in sys.platform:
    import win32api

__all__ = ['volume_label']


def volume_label(path: str) -> str | None:
    """The label of the Windows volume that holds ``path``; None elsewhere, for no drive, or when it cannot be read."""
    if 'win32' not in sys.platform:
        return None
    root = Path(path).resolve().anchor
    if not root:
        return None
    try:
        return win32api.GetVolumeInformation(root)[0]
    except win32api.error:
        return None
