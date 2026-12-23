"""Read the device and backup trees for a Save plan: listings, folder tests and MD5 (step L1d).

This module only reads the two trees; it never changes either. ``scan_trees``
collects what the pure planner ``sync_plan.plan_sync_ops`` needs into a
``sync_plan.TreeScan``, and ``get_file_sync_ops`` runs both. Inside a folder
the scan is one level deep, like the plan (B36).

A folder where the model has a file, or a file where it has a folder, ends the
scan with ``NameTakenError`` (dpc-vnk): no op can write there, and Save must not
delete what someone else put there.
"""

import hashlib
import logging
import os
import stat
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType

from dpconfig.adapters import profile_reader
from dpconfig.domain.domain_errors import NameTakenError
from dpconfig.domain.dp_constants import profile_info_dot_txt
from dpconfig.domain.file_op import DpFileOp
from dpconfig.domain.sync_plan import (
    CONFIG_FILE_NAME,
    DirDiff,
    DirEntry,
    TreeScan,
    is_duckypad_file,
    must_empty_around,
    pair_renamed_dirs,
    plan_sync_ops,
    rel_path_in,
    respell_path,
)


__all__ = ['compare_dir', 'get_file_sync_ops', 'is_file_different', 'scan_trees']

_logger = logging.getLogger(__name__)

_PROFILE_PREFIX = 'profile_'


def is_file_different(file1: str | os.PathLike[str], file2: str | os.PathLike[str]) -> bool:
    """Compare two files by MD5 of their whole contents."""
    with open(file1, 'rb') as f1, open(file2, 'rb') as f2:
        hash1 = hashlib.md5(f1.read(), usedforsecurity=False).hexdigest()
        hash2 = hashlib.md5(f2.read(), usedforsecurity=False).hexdigest()
    return hash1 != hash2


def _child(parent: str, name: str) -> str:
    """``parent`` joined with one entry name (stands in for ``os.path.join``)."""
    return str(Path(parent) / name)


def _list_names(dir_path: str) -> list[str]:
    """Entry names in ``dir_path``, in directory order, as ``os.listdir`` gives them.

    ``os.scandir`` keeps os.listdir's errors: '' raises FileNotFoundError
    (``Path('').iterdir()`` would list the working directory instead).
    """
    with os.scandir(dir_path) as entries:
        return [entry.name for entry in entries]


def _is_dir(path: str | os.PathLike[str]) -> bool:
    """``os.path.isdir``: False on any OSError (``Path.is_dir`` re-raises e.g. PermissionError)."""
    try:
        return stat.S_ISDIR(Path(path).stat().st_mode)
    except (OSError, ValueError):
        return False


def _only_duckypad(names: Iterable[str]) -> tuple[str, ...]:
    """The synced names, sorted, so the plan's op order is the same on every run (step 5)."""
    return tuple(sorted(x for x in names if is_duckypad_file(x)))


def _changed_and_unchecked(orig_path: str, new_path: str, items_in_both: set[str]) -> tuple[set[str], set[str]]:
    """Split names on both sides into changed files and folders left for a deeper look."""
    changed: set[str] = set()
    unchecked: set[str] = set()
    for item in items_in_both:
        new_full_path = _child(new_path, item)
        old_full_path = _child(orig_path, item)
        if _is_dir(new_full_path) or _is_dir(old_full_path):
            unchecked.add(item)
        elif is_file_different(old_full_path, new_full_path):
            changed.add(item)
    return changed, unchecked


def compare_dir(orig_path: str, new_path: str) -> DirDiff:
    """Diff the entries directly inside ``orig_path`` and ``new_path`` (one level only)."""
    old_items = set(_list_names(orig_path))
    new_items = set(_list_names(new_path))
    items_to_add = new_items - old_items
    items_to_delete = old_items - new_items

    files_to_add = {x for x in items_to_add if not _is_dir(_child(new_path, x))}
    dirs_to_create = {x for x in items_to_add if _is_dir(_child(new_path, x))}
    files_to_delete = {x for x in items_to_delete if not _is_dir(_child(orig_path, x))}
    dirs_to_delete = {x for x in items_to_delete if _is_dir(_child(orig_path, x))}

    changed, unchecked = _changed_and_unchecked(orig_path, new_path, new_items.intersection(old_items))
    files_to_delete |= changed
    files_to_add |= changed

    return DirDiff(
        orig_path=orig_path,
        new_path=new_path,
        files_to_add=_only_duckypad(files_to_add),
        files_to_delete=_only_duckypad(files_to_delete),
        dirs_to_create=_only_duckypad(dirs_to_create),
        dirs_to_delete=_only_duckypad(dirs_to_delete),
        dir_in_both_not_checked=_only_duckypad(unchecked),
    )


def _taken_names(diff: DirDiff) -> list[str]:
    """The names that ``diff`` writes and that the device has as the other kind, a folder for a file or a file for a folder.

    The device is asked for each name, so a disk that ignores case also finds another spelling.
    """
    names = sorted({*diff.files_to_add, *diff.dirs_to_create, *diff.dir_in_both_not_checked})

    def is_taken(name: str) -> bool:
        on_device = _child(diff.orig_path, name)
        return _is_dir(on_device) != _is_dir(_child(diff.new_path, name)) and Path(on_device).exists()

    return [name for name in names if is_taken(name)]


def _refuse_taken(device_root: str, paths: Sequence[str]) -> None:
    if not paths:
        return
    kinds = [(path, 'folder' if _is_dir(_child(device_root, path)) else 'file') for path in paths]
    listed = '\n'.join(f'- {path} is a {kind}' for path, kind in kinds)
    raise NameTakenError(
        f'Nothing was written to:\n{device_root}\n\n'
        'A folder there has the name of a file to write, or a file has the name of a folder:\n'
        f'{listed}\n\nMove or rename each of them.'
    )


def _new_dir_files(new_dir: str) -> tuple[str, ...]:
    """The sorted file names directly in ``new_dir``; sub-folders are left out (B36)."""
    return tuple(name for name in sorted(_list_names(new_dir)) if not _is_dir(_child(new_dir, name)))


def _scan_device_dir(device_dir: str, rel_dir: str, protected: frozenset[str]) -> dict[str, tuple[DirEntry, ...]]:
    """The sorted listing of ``device_dir``, then of each sub-folder emptied around a protected path, by relative path."""
    entries = tuple(DirEntry(name, _is_dir(_child(device_dir, name))) for name in sorted(_list_names(device_dir)))
    found = {rel_dir: entries}
    for entry in entries:
        if entry.is_dir and must_empty_around(f'{rel_dir}/{entry.name}', protected):
            found |= _scan_device_dir(_child(device_dir, entry.name), rel_path_in(rel_dir, entry.name), protected)
    return found


def _device_dirs(top: DirDiff, protected: frozenset[str]) -> Mapping[str, tuple[DirEntry, ...]]:
    """Listings of every removed device folder the plan empties around a protected path (B4)."""
    found: dict[str, tuple[DirEntry, ...]] = {}
    for name in top.dirs_to_delete:
        rel_dir = rel_path_in('', name)
        if must_empty_around(rel_dir, protected):
            found |= _scan_device_dir(_child(top.orig_path, name), rel_dir, protected)
    return MappingProxyType(found)


def _listed_dirs(device_root: str) -> frozenset[str]:
    """The folders a load of ``device_root`` finds through ``profile_info.txt``.

    None when it is missing or does not decode (cut by a stopped Save).
    """
    info_path = Path(device_root) / profile_info_dot_txt
    if not info_path.is_file():
        return frozenset()
    try:
        return frozenset(folder for _, folder in profile_reader.listed_folders(device_root, str(info_path)))
    except ValueError as e:
        _logger.warning('%s does not decode, every profile folder counts as unlisted: %s', info_path, e)
        return frozenset()


def _unfinished_dirs(device_root: str, kept_dirs: Mapping[str, DirDiff]) -> frozenset[str]:
    """The profile folders of ``kept_dirs`` that a load of ``device_root`` leaves out, as after a stopped Save (B114).

    Not in ``profile_info.txt`` (folders found as ``profile_reader`` does), or without a ``config.txt``.
    """
    listed = _listed_dirs(device_root)
    return frozenset(
        name
        for name in kept_dirs
        if name.lower().startswith(_PROFILE_PREFIX)
        and (name not in listed or not (Path(device_root) / name / CONFIG_FILE_NAME).is_file())
    )


def scan_trees(original_dir_root: str, modified_dir_root: str, protected: Collection[str] = frozenset()) -> TreeScan:
    """Read what the plan of ``original_dir_root`` (device) to ``modified_dir_root`` (backup) needs.

    Reads the top level, each folder on both sides, each new folder, then the
    device folders emptied around ``protected`` paths, in sorted order. Before
    L1d the planner read those last folders in op order and skipped the folder
    test of protected entries; the ops and the error types are the same.

    A device folder that the model has under another spelling is a kept folder
    (``pair_renamed_dirs``, B118, B120); its ``kept_dirs`` diff has the two paths.

    Raises ``NameTakenError`` with every name that is a folder on one side and a file on the other (dpc-vnk).
    """
    device_names = _list_names(original_dir_root) if protected else []
    frozen = frozenset(respell_path(path, device_names) for path in protected)
    found = compare_dir(original_dir_root, modified_dir_root)
    taken = _taken_names(found)
    top, renamed = pair_renamed_dirs(found, frozen)
    kept_dirs = {
        name: compare_dir(_child(original_dir_root, name), _child(modified_dir_root, renamed.get(name, name)))
        for name in top.dir_in_both_not_checked
        if name not in taken
    }
    taken_inside = [f'{name}/{item}' for name, diff in kept_dirs.items() for item in _taken_names(diff)]
    _refuse_taken(original_dir_root, sorted((*taken, *taken_inside)))
    new_dir_files = {name: _new_dir_files(_child(modified_dir_root, name)) for name in top.dirs_to_create}
    return TreeScan(
        top=top,
        kept_dirs=MappingProxyType(kept_dirs),
        unfinished_dirs=_unfinished_dirs(original_dir_root, kept_dirs),
        new_dir_files=MappingProxyType(new_dir_files),
        device_dirs=_device_dirs(top, frozen),
        protected=frozen,
    )


def get_file_sync_ops(
    original_dir_root: str, modified_dir_root: str, protected: Collection[str] = frozenset()
) -> list[DpFileOp]:
    """Every op that makes ``original_dir_root`` (device) match ``modified_dir_root`` (backup).

    ``scan_trees`` then ``sync_plan.plan_sync_ops``, which documents the op
    order (B10) and how ``protected`` paths are kept (B4).
    """
    return plan_sync_ops(scan_trees(original_dir_root, modified_dir_root, protected))
