"""Apply a backup tree to a duckyPad: HID file commands or a plain MSC/local copy.

Planning is in ``sync_scan`` (reads the two trees) and ``sync_plan`` (pure: scan -> ops), execution in
``sync_exec``. Imports run one way only:
``file_sync -> sync_exec -> hid_op`` and ``file_sync -> sync_scan -> sync_plan``.
Progress goes to an optional callback, so nothing here needs a UI.

``plan_sync`` and ``apply_sync`` split the same work in two so Save can show
the plan's profile deletes before running it (``profile_delete_confirm``).

``protected`` (B4, fixed in the data-loss pass) is the set of paths the load
left out (``load_report.LoadReport.protected_paths``); the sync never deletes
them, on every connection type.
"""

import shutil
from collections.abc import Callable, Collection
from pathlib import Path

from dpconfig.adapters import hid_find, sync_exec, sync_scan
from dpconfig.adapters.hid_transport import Pacing
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan, respell_path, without_alias_deletes
from dpconfig.service_layer.connect_state import connected_info


__all__ = ['apply_sync', 'duckypad_file_sync', 'duckypad_file_sync_hid', 'plan_sync', 'refresh_hid_mirror']

_NO_PROTECTED: frozenset[str] = frozenset()
_NEW_MIRROR_SUFFIX = '_new'
_OLD_MIRROR_SUFFIX = '_before_save'


def plan_sync(orig_path: str, modified_path: str, protected: Collection[str] = _NO_PROTECTED) -> SyncPlan:
    """Plan the sync of ``orig_path`` (device, HID mirror or local folder) to ``modified_path``; writes nothing."""
    ops = sync_scan.get_file_sync_ops(orig_path, modified_path, protected)
    return SyncPlan(device_root=orig_path, model_root=modified_path, ops=tuple(ops))


def _apply_hid(hid_path: bytes, plan: SyncPlan, progress: ProgressCallback | None) -> int | None:
    """Send ``plan`` over HID; 0 without opening the device when it is empty, else None."""
    if len(plan.ops) == 0:
        return 0
    model_names = [entry.name for entry in Path(plan.model_root).iterdir()]
    sync_exec.apply_ops_hid(hid_path, without_alias_deletes(plan.ops, model_names), progress)
    return None


def apply_sync(
    plan: SyncPlan,
    this_duckypad: DuckyPadDevice,
    progress: ProgressCallback | None = None,
    *,
    pacing: Pacing = hid_find.FIND_PACING,
) -> None:
    """Run ``plan``: HID file commands for a HID-connected duckyPad, else a direct file copy.

    ``DeviceError`` for a HID sync with no connected duckyPad, also for an empty plan (B93, fixed).
    An empty plan sends nothing. Else the duckyPad is found again first, because its path may
    have changed since Connect (B154, ``hid_find``); ``this_duckypad`` is only read.
    """
    if this_duckypad.connection_type == this_duckypad.hidmsg:
        connected = connected_info(this_duckypad)
        if plan.ops:
            _apply_hid(hid_find.find_connected_path(connected, plan.device_root, progress, pacing), plan, progress)
    else:
        sync_exec.apply_ops_msc(plan.ops, progress)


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
    this_duckypad: DuckyPadDevice,
    progress: ProgressCallback | None = None,
    protected: Collection[str] = _NO_PROTECTED,
) -> None:
    """Make ``orig_path`` (the device or local folder) match ``modified_path``, keeping ``protected``.

    ``plan_sync`` then ``apply_sync`` with no question in between. A
    HID-connected duckyPad gets the ops over HID; every other connection type
    (USB mass storage, local folder) gets a direct file copy.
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


def _swap_in(new_mirror: Path, mirror: Path, delete_path: Callable[[Path], object]) -> None:
    """Put ``new_mirror`` in the place of ``mirror``; on an error ``mirror`` is there as it was."""
    old_mirror = mirror.with_name(mirror.name + _OLD_MIRROR_SUFFIX)
    delete_path(old_mirror)
    if mirror.exists():
        mirror.rename(old_mirror)
    try:
        new_mirror.rename(mirror)
    except OSError:
        if old_mirror.exists():
            old_mirror.rename(mirror)
        raise
    delete_path(old_mirror)


def refresh_hid_mirror(
    mirror_path: str,
    backup_path: str,
    protected: Collection[str] = _NO_PROTECTED,
    *,
    delete_path: Callable[[Path], object],
) -> None:
    """After a HID save, make the local mirror of the 2020 SD card match the card again.

    The card now holds the backup tree plus the ``protected`` paths the sync
    kept (B4), so the mirror becomes a copy of ``backup_path`` with those paths
    copied back from the old mirror, into the backup's spelling of their folder
    (B118; the sync may have renamed it in the old mirror too).
    A file the backup also holds keeps the backup's version: the sync wrote that one to the card.
    The new mirror is built in another folder and then renamed into place, so when that
    fails the old one, which followed the sync, is still whole (B151). ``delete_path`` removes
    a file or folder tree, or nothing when it is missing (the GUI passes ``shared.delete_path``).
    """
    mirror = Path(mirror_path)
    new_mirror = mirror.with_name(mirror.name + _NEW_MIRROR_SUFFIX)
    delete_path(new_mirror)
    shutil.copytree(backup_path, new_mirror)
    old_names = [entry.name for entry in mirror.iterdir()] if mirror.is_dir() else []
    names = [entry.name for entry in new_mirror.iterdir()]
    for rel in sorted(protected):
        source = mirror / respell_path(rel, old_names)
        if source.exists():
            _copy_missing(source, new_mirror / respell_path(rel, names))
    _swap_in(new_mirror, mirror, delete_path)
