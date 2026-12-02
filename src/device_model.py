"""duckyPad model numbers and the device record the GUI keeps (step L1a).

Moved out of ``hid_common`` so modules that only need the model numbers do not
import ``hid``. The record was ``hid_common.dp_type``; as ``DuckyPadDevice`` it keeps its fields
and its ``str()`` text, which still starts ``dp_type(``.
"""

from collections.abc import Mapping
from typing import Any


__all__ = ['DP_MODEL_DUCKYPAD_PRO', 'DP_MODEL_OG_DUCKYPAD', 'DuckyPadDevice']

DP_MODEL_OG_DUCKYPAD = 20
DP_MODEL_DUCKYPAD_PRO = 24

_LOCAL_DIR = 2
_USBMSC = 3
_HIDMSG = 4
_UNKNOWN = 255


class DuckyPadDevice:
    """Which duckyPad is connected and how: model, connection type and the info reply."""

    def __init__(self) -> None:
        self.dp20 = DP_MODEL_OG_DUCKYPAD
        self.dp24 = DP_MODEL_DUCKYPAD_PRO
        self.local_dir = _LOCAL_DIR
        self.usbmsc = _USBMSC
        self.hidmsg = _HIDMSG
        self.unknown = _UNKNOWN
        self.device_type = self.unknown
        self.connection_type = self.unknown
        self.info_dict: Mapping[str, Any] | None = None

    def __str__(self) -> str:
        return (
            f'dp_type(\n'
            f'  device_type={self.device_type},\n'
            f'  connection_type={self.connection_type},\n'
            f'  info_dict={self.info_dict}\n'
            f')'
        )
