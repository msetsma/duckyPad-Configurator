"""Apply a backup tree to a duckyPad: HID file commands or a plain MSC/local copy.

This dispatcher used to live in ``my_compare``, which made ``my_compare`` and
``hid_op`` import each other. Here both are imported one way only:
``file_sync -> hid_op -> my_compare`` and ``file_sync -> my_compare``.
"""

from typing import cast

import hid_op
import my_compare
from hid_common import dp_type


__all__ = ['duckypad_file_sync']


def duckypad_file_sync(
    orig_path: str,
    modified_path: str,
    this_duckypad: dp_type,
    tk_root_obj: object | None = None,
    ui_text_obj: object | None = None,
) -> None:
    """Make ``orig_path`` (the device or local folder) match ``modified_path``.

    A HID-connected duckyPad gets the ops over HID; every other connection type
    (USB mass storage, local folder) gets a direct file copy.
    """
    if this_duckypad.connection_type == this_duckypad.hidmsg:
        # dp_type.info_dict starts as None and is filled on Connect. cast() is a
        # no-op, so a missing dict still fails here with TypeError, as before.
        info_dict = cast('dict[str, object]', this_duckypad.info_dict)
        hid_path = info_dict['hid_path']
        hid_op.duckypad_file_sync_hid(hid_path, orig_path, modified_path, tk_root_obj, ui_text_obj)
    else:
        sync_ops = my_compare.get_file_sync_ops(orig_path, modified_path)
        my_compare.execute_sync_ops_msc(sync_ops)
