"""Apply a backup tree to a duckyPad: HID file commands or a plain MSC/local copy.

Planning is in ``sync_plan`` (pure: two trees -> ops) and execution in
``sync_exec``. Imports run one way only:
``file_sync -> sync_exec -> hid_op`` and ``file_sync -> sync_plan``.
Progress goes to an optional callback, so nothing here needs Tk.
"""

from typing import cast

import sync_exec
import sync_plan
from hid_common import dp_type
from progress_report import ProgressCallback


__all__ = ['duckypad_file_sync', 'duckypad_file_sync_hid']


def duckypad_file_sync_hid(
    hid_path: bytes, orig_path: str, modified_path: str, progress: ProgressCallback | None = None
) -> int | None:
    """Make the 2020 SD card (mirrored at ``orig_path``) match ``modified_path`` over HID.

    Returns 0 without opening the device when there is nothing to do, else None.
    """
    sync_ops = sync_plan.get_file_sync_ops(orig_path, modified_path)
    if len(sync_ops) == 0:
        return 0
    sync_exec.apply_ops_hid(hid_path, sync_ops, progress)
    return None


def duckypad_file_sync(
    orig_path: str, modified_path: str, this_duckypad: dp_type, progress: ProgressCallback | None = None
) -> None:
    """Make ``orig_path`` (the device or local folder) match ``modified_path``.

    A HID-connected duckyPad gets the ops over HID; every other connection type
    (USB mass storage, local folder) gets a direct file copy, with no progress.
    """
    if this_duckypad.connection_type == this_duckypad.hidmsg:
        # dp_type.info_dict starts as None and is filled on Connect. cast() is a
        # no-op, so a missing dict still fails here with TypeError, as before.
        info_dict = cast('dict[str, bytes]', this_duckypad.info_dict)
        hid_path = info_dict['hid_path']
        duckypad_file_sync_hid(hid_path, orig_path, modified_path, progress)
    else:
        sync_ops = sync_plan.get_file_sync_ops(orig_path, modified_path)
        sync_exec.apply_ops_msc(sync_ops)
