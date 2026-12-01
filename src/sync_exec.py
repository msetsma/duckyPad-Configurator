"""Run a list of planned ``dp_file_op`` sync ops (from ``sync_plan``).

Two executors, one per connection type:

- ``apply_ops_msc``: plain filesystem ops, for a duckyPad Pro mounted as USB
  mass storage and for a local folder.
- ``apply_ops_hid``: HID file commands, for a duckyPad 2020 (one handle for the
  whole list).

Both run the ops in list order and stop at the first error. Neither rolls back
(the planner puts writes before removals, B10). The HID executor checks every
reply (B9) and closes its handle when an op raises (step 5).
"""

import logging
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import hid

import hid_op
from progress_report import ProgressCallback, report_progress
from shared import delete_path, dp_file_op


__all__ = ['apply_ops_hid', 'apply_ops_msc']

logger = logging.getLogger(__name__)


def _join(parent: object, path: object) -> Path:
    """``parent / path`` for two ``dp_file_op`` fields.

    The fields are untyped (None until set); cast() only narrows for the type
    checker, so a missing field still raises TypeError, as os.path.join did.
    """
    return Path(cast('str', parent)) / cast('str', path)


def _apply_op_msc(item: dp_file_op) -> None:
    if item.action == item.mkdir:
        _join(item.source_parent, item.source_path).mkdir(parents=True, exist_ok=True)
    elif item.action in {item.rmdir, item.delete_file}:
        delete_path(_join(item.source_parent, item.source_path))
    elif item.action == item.copy_file:
        src = _join(item.source_parent, item.source_path)
        dst = _join(item.destination_parent, item.destination_path)
        shutil.copy(src, dst)


def apply_ops_msc(op_list: Sequence[dp_file_op]) -> None:
    """Apply ``op_list`` with direct file operations. Unknown actions do nothing."""
    for item in op_list:
        logger.debug('%s', item)
        _apply_op_msc(item)


def apply_ops_hid(hid_path: bytes, op_list: Sequence[dp_file_op], progress: ProgressCallback | None = None) -> None:
    """Send ``op_list`` to the duckyPad at ``hid_path``, reporting ``Saving: <path>`` per op.

    B9 (fixed in step 5): a reply other than OK, a silent device or a device
    that stays busy raises a ``DeviceError`` and stops the sync there. The
    handle is closed either way.
    """
    myh = hid.device()
    myh.open_path(hid_path)
    try:
        for item in op_list:
            logger.debug('%s', item)
            report_progress(progress, f'Saving: {item.source_path}')
            hid_op.do_hid_fileop(item, myh)
    finally:
        myh.close()
