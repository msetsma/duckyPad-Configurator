"""Plan a Save: compare the device tree with the new backup tree and list the file ops.

This module only reads the two trees (directory listings and MD5 of files in
both). It never changes either tree; ``sync_exec`` runs the ops it returns.

Since refactor step 5 the plan writes before it removes (B10): every mkdir
and copy runs before the deletes of removed files and folders, and a changed
file is copied over its old version (no delete: ``shutil.copy`` and the 2020
firmware's open-for-write, ``FA_CREATE_ALWAYS``, both truncate). A removal
whose name differs from an added name only by case runs first, because FAT
(and NTFS) see the two names as one entry. ``state.sps`` deletes target the
device folder (B14). Inside a folder the plan is one level deep: sub-folders
are neither created, copied nor deleted (B36).
"""

import hashlib
import os
import stat
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePath
from typing import cast

from shared import dp_file_op, profile_info_dot_txt, user_header_dot_txt


__all__ = [
    'DUCKYPAD_FILE_BLACKLIST',
    'DUCKYPAD_FILE_WHITELIST',
    'DirDiff',
    'compare_dir',
    'get_file_sync_ops',
    'get_remove_sps_ops',
    'holds_protected',
    'is_duckypad_file',
    'is_file_different',
    'is_protected',
    'make_file_op',
    'op_rel_path',
]

# A name is synced when it starts with one of these (case-insensitive)...
DUCKYPAD_FILE_WHITELIST = ('profile_', 'dpkm_', 'config.txt', 'key', profile_info_dot_txt, user_header_dot_txt)
# ...and contains none of these.
DUCKYPAD_FILE_BLACKLIST = ('keymaps',)

STATE_SPS_NAME = 'state.sps'
PROFILE_DIR_PREFIX = 'profile'
# dp_file_op keeps its action names as instance attributes; read them once.
_ACTIONS = dp_file_op()


@dataclass(frozen=True)
class DirDiff:
    """One level of difference between ``orig_path`` (device) and ``new_path`` (backup).

    Every name list is already filtered by ``is_duckypad_file``. A changed file
    is in both ``files_to_delete`` and ``files_to_add``. Names that are a
    folder on either side land in ``dir_in_both_not_checked``.
    """

    orig_path: str
    new_path: str
    files_to_add: tuple[str, ...]
    files_to_delete: tuple[str, ...]
    dirs_to_create: tuple[str, ...]
    dirs_to_delete: tuple[str, ...]
    dir_in_both_not_checked: tuple[str, ...]


def is_duckypad_file(name: str) -> bool:
    """True when the sync may touch ``name`` (whitelist prefix, no blacklist part)."""
    folded = name.lower().strip()
    if any(item.lower().strip() in folded for item in DUCKYPAD_FILE_BLACKLIST):
        return False
    return any(folded.startswith(item.lower().strip()) for item in DUCKYPAD_FILE_WHITELIST)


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
    # A changed file is in both lists; the plan copies it over the old one (B10).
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


def _new_op(
    action: str, local_dir: str, source: tuple[str, str], destination: tuple[str, str] | None = None
) -> dp_file_op:
    """Build a ``dp_file_op``; ``source`` and ``destination`` are (parent, path) pairs."""
    op = dp_file_op()
    op.local_dir = local_dir
    op.action = action
    op.source_parent, op.source_path = source
    if destination is not None:
        op.destination_parent, op.destination_path = destination
    return op


@dataclass(frozen=True)
class _DiffOps:
    """The ops of one ``DirDiff`` in three groups: run ``first``, then ``writes``, then ``last``."""

    first: tuple[dp_file_op, ...]
    writes: tuple[dp_file_op, ...]
    last: tuple[dp_file_op, ...]


def _write_ops(diff: DirDiff, current_dir: str) -> list[dp_file_op]:
    """mkdir of every new folder, then a copy of every new or changed file.

    A changed file is copied over the old one: ``shutil.copy`` truncates, and
    the 2020 firmware opens a file for writing with ``FA_CREATE_ALWAYS``
    (dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``), which truncates too.
    """
    ops = [_new_op(_ACTIONS.mkdir, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_create]
    ops += [
        _new_op(_ACTIONS.copy_file, current_dir, (diff.new_path, x), (diff.orig_path, x)) for x in diff.files_to_add
    ]
    return ops


def _diff_ops(diff: DirDiff, current_dir: str) -> _DiffOps:
    """Group the ops of ``diff`` so writes run before removals (B10, fixed in step 5).

    A removed name that equals an added name ignoring case is removed first:
    on a case-insensitive file system (FAT, NTFS) both names are one entry, so
    removing it after the write would delete what was just written.
    """
    changed = set(diff.files_to_add) & set(diff.files_to_delete)
    added = {x.casefold() for x in (*diff.files_to_add, *diff.dirs_to_create)}
    removals = [
        _new_op(_ACTIONS.delete_file, current_dir, (diff.orig_path, x))
        for x in diff.files_to_delete
        if x not in changed
    ]
    removals += [_new_op(_ACTIONS.rmdir, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_delete]
    first = tuple(op for op in removals if cast('str', op.source_path).casefold() in added)
    last = tuple(op for op in removals if op not in first)
    return _DiffOps(first=first, writes=tuple(_write_ops(diff, current_dir)), last=last)


def make_file_op(diff: DirDiff, current_dir: str) -> list[dp_file_op]:
    """Ops for one ``DirDiff``: case-colliding removals, mkdir, copies, then the other removals (B10)."""
    grouped = _diff_ops(diff, current_dir)
    return [*grouped.first, *grouped.writes, *grouped.last]


def _new_dir_copy_ops(top: DirDiff, modified_dir_root: str) -> list[dp_file_op]:
    """A ``cpf`` for every file of each new top-level folder (names unfiltered).

    B36 (fixed in step 5): sub-folders are skipped (one level deep), where the
    plan used to emit a ``cpf`` of the folder itself, which fails on MSC and HID.
    """
    ops: list[dp_file_op] = []
    for this_dir in top.dirs_to_create:
        new_dir = _child(modified_dir_root, this_dir)
        for this_file in sorted(_list_names(new_dir)):
            if _is_dir(_child(new_dir, this_file)):
                continue
            rel_path = _child(this_dir, this_file)
            ops.append(_new_op(_ACTIONS.copy_file, '', (top.new_path, rel_path), (top.orig_path, rel_path)))
    return ops


def _kept_dir_ops(top: DirDiff, original_dir_root: str, modified_dir_root: str) -> list[_DiffOps]:
    """Grouped ops inside each folder present on both sides (one level deep only)."""
    grouped: list[_DiffOps] = []
    for this_dir in top.dir_in_both_not_checked:
        subdir_diff = compare_dir(_child(original_dir_root, this_dir), _child(modified_dir_root, this_dir))
        # B36 (fixed in step 5): one level deep, as the original meant (it cleared a
        # misspelled "dirs_to_add" key): no sub-folder is created or deleted here.
        subdir_diff = replace(subdir_diff, dirs_to_create=(), dirs_to_delete=(), dir_in_both_not_checked=())
        grouped.append(_diff_ops(subdir_diff, this_dir))
    return grouped


def _ordered_ops(top: DirDiff, original_dir_root: str, modified_dir_root: str) -> list[dp_file_op]:
    """Every op of the plan, writes before removals across all folders (B10)."""
    top_ops = _diff_ops(top, '')
    kept = _kept_dir_ops(top, original_dir_root, modified_dir_root)
    ops = [*top_ops.first]
    for sub_ops in kept:
        ops += sub_ops.first
    ops += top_ops.writes
    ops += _new_dir_copy_ops(top, modified_dir_root)
    for sub_ops in kept:
        ops += sub_ops.writes
    for sub_ops in kept:
        ops += sub_ops.last
    ops += top_ops.last
    return ops


def get_file_sync_ops(
    original_dir_root: str, modified_dir_root: str, protected: Collection[str] = frozenset()
) -> list[dp_file_op]:
    """Every op that makes ``original_dir_root`` (device) match ``modified_dir_root`` (backup).

    Order (B10, fixed in step 5): removals of names that collide with an added
    name ignoring case; then every write (top-level mkdir and copies, files of
    new top-level folders, writes inside kept folders); then the other
    removals (inside kept folders, then top level); then the ``state.sps``
    deletes. A changed file is copied over its old version, never deleted.

    B4 (fixed in the data-loss pass): ``protected`` holds paths relative to
    ``original_dir_root`` (POSIX, from ``load_report``) that the load left
    out. No op deletes one of them or anything inside a protected folder; a
    folder that holds a protected path is emptied around it instead of
    removed. Copies are kept, so files the model owns are still written.
    """
    top = compare_dir(original_dir_root, modified_dir_root)
    file_ops_all = _ordered_ops(top, original_dir_root, modified_dir_root)
    if protected:
        file_ops_all = _keep_protected(file_ops_all, frozenset(protected))
        sps_ops = [op for op in get_remove_sps_ops(file_ops_all) if not _deletes_protected(op, protected)]
        return file_ops_all + [op for op in sps_ops if op not in file_ops_all]
    return file_ops_all + get_remove_sps_ops(file_ops_all)


def op_rel_path(op: dp_file_op) -> str:
    """The device path an op acts on, relative to the device root, with '/' separators.

    The same path ``hid_op.make_hid_file_path`` sends: ``local_dir`` joined with ``source_path``.
    """
    rel = PurePath(cast('str', op.local_dir)) / cast('str', op.source_path)
    return rel.as_posix().lstrip('/')


def is_protected(rel_path: str, protected: Collection[str]) -> bool:
    """True when ``rel_path`` is a protected path or lies inside a protected folder."""
    return any(rel_path == item or rel_path.startswith(item + '/') for item in protected)


def holds_protected(rel_path: str, protected: Collection[str]) -> bool:
    """True when a protected path lies inside the folder ``rel_path``."""
    return any(item.startswith(rel_path + '/') for item in protected)


def _deletes_protected(op: dp_file_op, protected: Collection[str]) -> bool:
    return op.action in {_ACTIONS.delete_file, _ACTIONS.rmdir} and is_protected(op_rel_path(op), protected)


def _empty_dir_around(op: dp_file_op, protected: frozenset[str]) -> list[dp_file_op]:
    """Ops that delete everything in the folder of rmdir ``op`` except the protected paths.

    The folder itself stays, holding only the protected entries.
    """
    rel_dir = op_rel_path(op)
    device_dir = _child(cast('str', op.source_parent), cast('str', op.source_path))
    ops: list[dp_file_op] = []
    for name in sorted(_list_names(device_dir)):
        rel = f'{rel_dir}/{name}'
        if is_protected(rel, protected):
            continue
        is_dir = _is_dir(_child(device_dir, name))
        child = _new_op(_ACTIONS.rmdir if is_dir else _ACTIONS.delete_file, rel_dir, (device_dir, name))
        if is_dir and holds_protected(rel, protected):
            ops += _empty_dir_around(child, protected)
        else:
            ops.append(child)
    return ops


def _keep_protected(ops: Sequence[dp_file_op], protected: frozenset[str]) -> list[dp_file_op]:
    """``ops`` without deletes of protected paths; an rmdir around a protected path empties the folder instead."""
    kept: list[dp_file_op] = []
    for op in ops:
        if _deletes_protected(op, protected):
            continue
        if op.action == _ACTIONS.rmdir and holds_protected(op_rel_path(op), protected):
            kept += _empty_dir_around(op, protected)
        else:
            kept.append(op)
    return kept


def _device_parent(op: dp_file_op) -> str:
    """The device-side folder ``op`` acts in: a copy's destination, else its source (B14)."""
    if op.action == _ACTIONS.copy_file:
        return cast('str', op.destination_parent)
    return cast('str', op.source_parent)


def get_remove_sps_ops(fops: Sequence[dp_file_op]) -> list[dp_file_op]:
    """One ``rmf state.sps`` per distinct (local_dir, device folder) under a ``profile*`` folder.

    B14 (fixed in step 5): a copy's folder is its destination on the device,
    so a profile that only gains files also loses its stale state.sps on MSC
    (it used to target the backup folder).
    """
    sps_delete_ops: set[dp_file_op] = set()
    for item in fops:
        # dp_file_op fields are untyped (None until set); cast() only narrows for
        # the type checker, so a missing field still raises TypeError as before.
        parent = _device_parent(item)
        last_part = Path(parent).name
        if not str(last_part).strip().startswith(PROFILE_DIR_PREFIX):
            continue
        local_dir = cast('str', item.local_dir)
        sps_delete_ops.add(_new_op(_ACTIONS.delete_file, local_dir, (parent, STATE_SPS_NAME)))
    return sorted(sps_delete_ops, key=lambda op: (str(op.local_dir), str(op.source_parent)))
