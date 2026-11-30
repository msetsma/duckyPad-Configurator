"""Apply a backup tree to a duckyPad: HID file commands or a plain MSC/local copy.

Planning is in ``sync_plan`` (pure: two trees -> ops) and execution in
``sync_exec``. Imports run one way only:
``file_sync -> sync_exec -> hid_op`` and ``file_sync -> sync_plan``.
Progress goes to an optional callback, so nothing here needs Tk.

``plan_sync`` and ``apply_sync`` split the same work in two so Save can show
the plan's profile deletes before running it (``profile_delete_confirm``).

``protected`` (B4, fixed in the data-loss pass) is the set of paths the load
left out (``load_report.LoadReport.protected_paths``); the sync never deletes
them, on every connection type.
"""

import shutil
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import sync_exec
import sync_plan
from hid_common import dp_type
from progress_report import ProgressCallback
from shared import delete_path, dp_file_op


__all__ = ['SyncPlan', 'apply_sync', 'duckypad_file_sync', 'duckypad_file_sync_hid', 'plan_sync', 'refresh_hid_mirror']

_NO_PROTECTED: frozenset[str] = frozenset()
_OLD_MIRROR_SUFFIX = '_before_save'


@dataclass(frozen=True)
class SyncPlan:
    """The ops that make ``device_root`` match ``model_root``, planned but not yet run.

    Save plans first so it can ask before deleting profiles (guardrail, data-loss
    pass), then hands the same plan to ``apply_sync``.
    """

    device_root: str
    model_root: str
    ops: tuple[dp_file_op, ...]


def plan_sync(orig_path: str, modified_path: str, protected: Collection[str] = _NO_PROTECTED) -> SyncPlan:
    """Plan the sync of ``orig_path`` (device, HID mirror or local folder) to ``modified_path``; writes nothing."""
    ops = sync_plan.get_file_sync_ops(orig_path, modified_path, protected)
    return SyncPlan(device_root=orig_path, model_root=modified_path, ops=tuple(ops))


def _apply_hid(hid_path: bytes, plan: SyncPlan, progress: ProgressCallback | None) -> int | None:
    """Send ``plan`` over HID; 0 without opening the device when it is empty, else None."""
    if len(plan.ops) == 0:
        return 0
    sync_exec.apply_ops_hid(hid_path, plan.ops, progress)
    return None


def apply_sync(plan: SyncPlan, this_duckypad: dp_type, progress: ProgressCallback | None = None) -> None:
    """Run ``plan``: HID file commands for a HID-connected duckyPad, else a direct file copy (no progress)."""
    if this_duckypad.connection_type == this_duckypad.hidmsg:
        # dp_type.info_dict starts as None and is filled on Connect. cast() is a
        # no-op, so a missing dict still fails here with TypeError, as before.
        info_dict = cast('dict[str, bytes]', this_duckypad.info_dict)
        _apply_hid(info_dict['hid_path'], plan, progress)
    else:
        sync_exec.apply_ops_msc(plan.ops)


def duckypad_file_sync_hid(
    hid_path: bytes,
    orig_path: str,
    modified_path: str,
    progress: ProgressCallback | None = None,
    protected: Collection[str] = _NO_PROTECTED,
) -> int | None:
    """Make the 2020 SD card (mirrored at ``orig_path``) match ``modified_path`` over HID.

    Returns 0 without opening the device when there is nothing to do, else None.
    """
    return _apply_hid(hid_path, plan_sync(orig_path, modified_path, protected), progress)


def duckypad_file_sync(
    orig_path: str,
    modified_path: str,
    this_duckypad: dp_type,
    progress: ProgressCallback | None = None,
    protected: Collection[str] = _NO_PROTECTED,
) -> None:
    """Make ``orig_path`` (the device or local folder) match ``modified_path``, keeping ``protected``.

    ``plan_sync`` then ``apply_sync`` with no question in between. A
    HID-connected duckyPad gets the ops over HID; every other connection type
    (USB mass storage, local folder) gets a direct file copy, with no progress.
    """
    apply_sync(plan_sync(orig_path, modified_path, protected), this_duckypad, progress)


def _copy_missing(source: Path, destination: Path) -> None:
    """Copy ``source`` (a file, or every file under a folder) where ``destination`` has nothing yet."""
    if source.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
    files = [source] if source.is_file() else sorted(p for p in source.rglob('*') if p.is_file())
    for this_file in files:
        target = destination / this_file.relative_to(source) if this_file != source else destination
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(this_file, target)


def refresh_hid_mirror(mirror_path: str, backup_path: str, protected: Collection[str] = _NO_PROTECTED) -> None:
    """After a HID save, make the local mirror of the 2020 SD card match the card again.

    The card now holds the backup tree plus the ``protected`` paths the sync
    kept (B4), so the mirror becomes a copy of ``backup_path`` with those paths
    copied back from the old mirror. A file the backup also holds keeps the
    backup's version: the sync wrote that one to the card.
    """
    mirror = Path(mirror_path)
    old_mirror = mirror.with_name(mirror.name + _OLD_MIRROR_SUFFIX)
    delete_path(old_mirror)
    if mirror.exists():
        mirror.rename(old_mirror)
    shutil.copytree(backup_path, mirror)
    for rel in sorted(protected):
        source = old_mirror / rel
        if source.exists():
            _copy_missing(source, mirror / rel)
    delete_path(old_mirror)
