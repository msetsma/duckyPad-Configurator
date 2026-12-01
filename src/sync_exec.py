"""Run a list of planned ``dp_file_op`` sync ops (from ``sync_plan``).

Two executors, one per connection type:

- ``apply_ops_msc``: plain filesystem ops, for a duckyPad Pro mounted as USB
  mass storage and for a local folder.
- ``apply_ops_hid``: HID file commands, for a duckyPad 2020 (one handle for the
  whole list).

Both run the ops in list order and stop at the first error. Neither rolls back
(the planner puts writes before removals, B10). The HID executor checks every
reply (B9) and closes its handle when an op raises (step 5); the MSC executor
raises ``SyncDeleteError`` when a delete fails (B56).
"""

import logging
import os
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

import hid

import hid_op
from domain_errors import SyncDeleteError
from progress_report import ProgressCallback, report_progress
from shared import dp_file_op


__all__ = ['apply_ops_hid', 'apply_ops_msc']

logger = logging.getLogger(__name__)


def _join(parent: object, path: object) -> Path:
    """``parent / path`` for two ``dp_file_op`` fields.

    The fields are untyped (None until set); cast() only narrows for the type
    checker, so a missing field still raises TypeError, as os.path.join did.
    """
    return Path(cast('str', parent)) / cast('str', path)


def _delete_failed(path: Path, error: OSError) -> SyncDeleteError:
    return SyncDeleteError(f'Could not delete {path}\n\n{error}')


def _remove_dir_or_link(path: Path) -> None:
    """Remove an empty folder, or a symlink to a folder without following it."""
    if path.is_symlink():
        path.unlink()
    else:
        path.rmdir()


def _try_delete(path: Path, remove: Callable[[Path], None], errors: list[OSError]) -> None:
    try:
        remove(path)
    except OSError as e:
        errors.append(e)


def _delete_tree(path: Path) -> None:
    """Remove the folder ``path``, going on past entries the OS refuses, then raise for the first one."""
    # A bottom-up walk instead of shutil.rmtree(onexc=...), which needs Python 3.12;
    # the app still runs from source on 3.11.
    errors: list[OSError] = []
    for folder, dirs, files in os.walk(path, topdown=False, onerror=errors.append):
        for name in files:
            _try_delete(Path(folder) / name, Path.unlink, errors)
        for name in dirs:
            _try_delete(Path(folder) / name, _remove_dir_or_link, errors)
    _try_delete(path, _remove_dir_or_link, errors)
    if errors:
        raise _delete_failed(path, errors[0]) from errors[0]


def _delete_planned(root: Path, path: Path) -> None:
    """Delete the file or folder ``path`` under ``root`` for an ``rmf``/``rmdir`` op.

    A ``path`` already gone is fine; a ``root`` that is gone (a Pro drive
    unplugged or unmounted mid-sync, a local folder removed) is not.

    B56 (fixed): was ``shared.delete_path``, which ignored every error, so a
    file the OS refused to delete (read-only, locked, drive gone) stayed and
    Save still ended in "Done!". A failure now raises ``SyncDeleteError``.
    """
    if not root.is_dir():
        raise SyncDeleteError(f'Could not delete {path}\n\n{root} is no longer there.')
    if path.is_dir():
        _delete_tree(path)
        return
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        raise _delete_failed(path, e) from e


def _apply_op_msc(item: dp_file_op) -> None:
    if item.action == item.mkdir:
        _join(item.source_parent, item.source_path).mkdir(parents=True, exist_ok=True)
    elif item.action in {item.rmdir, item.delete_file}:
        _delete_planned(Path(cast('str', item.source_parent)), _join(item.source_parent, item.source_path))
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
