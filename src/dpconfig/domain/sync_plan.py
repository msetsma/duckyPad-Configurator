"""Plan a Save: turn a scan of the device and backup trees into the list of file ops.

Pure since step L1d: no file system access. ``sync_scan`` reads the two trees
(directory listings and MD5 of files in both) into a ``TreeScan``;
``plan_sync_ops`` turns it into ops and ``sync_exec`` runs them.

Since refactor step 5 the plan writes before it removes (B10): every mkdir
and copy runs before the deletes of removed files and folders, and a changed
file is copied over its old version (no delete: ``shutil.copy`` and the 2020
firmware's open-for-write, ``FA_CREATE_ALWAYS``, both truncate). A removal
whose name differs from an added name only by case runs first, because FAT
(and NTFS) see the two names as one entry. ``state_dpp.sps`` deletes target the
device folder (B14). Inside a folder the plan is one level deep: sub-folders
are neither created, copied nor deleted (B36).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePath

from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.file_op import DpFileOp, FileAction


__all__ = [
    'CONFIG_FILE_NAME',
    'DUCKYPAD_FILE_BLACKLIST',
    'DUCKYPAD_FILE_WHITELIST',
    'STATE_SPS_NAME',
    'DirDiff',
    'DirEntry',
    'SyncPlan',
    'TreeScan',
    'get_remove_sps_ops',
    'holds_protected',
    'is_duckypad_file',
    'is_protected',
    'make_file_op',
    'must_empty_around',
    'op_rel_path',
    'plan_sync_ops',
    'rel_path_in',
]

DUCKYPAD_FILE_WHITELIST = ('profile_', 'dpkm_', 'config.txt', 'key', profile_info_dot_txt, user_header_dot_txt)
DUCKYPAD_FILE_BLACKLIST = ('keymaps',)

CONFIG_FILE_NAME = 'config.txt'
STATE_SPS_NAME = 'state_dpp.sps'
PROFILE_DIR_PREFIX = 'profile'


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


@dataclass(frozen=True)
class DirEntry:
    """One entry of a device folder listing: its name and whether it is a folder."""

    name: str
    is_dir: bool


@dataclass(frozen=True)
class TreeScan:
    """Everything the planner reads from the two trees, scanned by ``sync_scan.scan_trees``.

    ``kept_dirs`` holds the diff of each folder in ``top.dir_in_both_not_checked``;
    ``unfinished_dirs`` names those of them that no load takes yet (not in the device's
    ``profile_info.txt``, or without a ``config.txt``): the rest of a stopped Save (B114);
    ``new_dir_files`` the sorted file names (folders left out, names unfiltered)
    of each folder in ``top.dirs_to_create``; ``device_dirs`` the sorted listing
    of each device folder the plan empties around a ``protected`` path, keyed by
    its path relative to the device root (``rel_path_in``).
    """

    top: DirDiff
    kept_dirs: Mapping[str, DirDiff]
    unfinished_dirs: frozenset[str]
    new_dir_files: Mapping[str, tuple[str, ...]]
    device_dirs: Mapping[str, tuple[DirEntry, ...]]
    protected: frozenset[str]


@dataclass(frozen=True)
class SyncPlan:
    """The ops that make ``device_root`` match ``model_root``, planned but not yet run.

    Save plans first so it can ask before deleting profiles (guardrail, data-loss
    pass), then hands the same plan to ``apply_sync``.
    """

    device_root: str
    model_root: str
    ops: tuple[DpFileOp, ...]


def is_duckypad_file(name: str) -> bool:
    """True when the sync may touch ``name`` (whitelist prefix, no blacklist part)."""
    folded = name.lower().strip()
    if any(item.lower().strip() in folded for item in DUCKYPAD_FILE_BLACKLIST):
        return False
    return any(folded.startswith(item.lower().strip()) for item in DUCKYPAD_FILE_WHITELIST)


def _child(parent: str, name: str) -> str:
    """``parent`` joined with one entry name (stands in for ``os.path.join``); no file system access."""
    return str(PurePath(parent) / name)


def _new_op(
    action: str, local_dir: str, source: tuple[str, str], destination: tuple[str, str] | None = None
) -> DpFileOp:
    """Build a ``DpFileOp``; ``source`` and ``destination`` are (parent, path) pairs."""
    destination_parent, destination_path = destination or (None, None)
    return DpFileOp(
        action=action,
        local_dir=local_dir,
        source_parent=source[0],
        source_path=source[1],
        destination_parent=destination_parent,
        destination_path=destination_path,
    )


@dataclass(frozen=True)
class _DiffOps:
    """The ops of one ``DirDiff`` in three groups: run ``first``, then ``writes``, then ``last``."""

    first: tuple[DpFileOp, ...]
    writes: tuple[DpFileOp, ...]
    last: tuple[DpFileOp, ...]


def _write_ops(diff: DirDiff, current_dir: str) -> list[DpFileOp]:
    """mkdir of every new folder, then a copy of every new or changed file.

    A changed file is copied over the old one: ``shutil.copy`` truncates, and
    the 2020 firmware opens a file for writing with ``FA_CREATE_ALWAYS``
    (dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``), which truncates too.
    """
    ops = [_new_op(FileAction.MKDIR, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_create]
    ops += [
        _new_op(FileAction.COPY_FILE, current_dir, (diff.new_path, x), (diff.orig_path, x)) for x in diff.files_to_add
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
        _new_op(FileAction.DELETE_FILE, current_dir, (diff.orig_path, x))
        for x in diff.files_to_delete
        if x not in changed
    ]
    removals += [_new_op(FileAction.RMDIR, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_delete]
    first = tuple(op for op in removals if op.source_path.casefold() in added)
    last = tuple(op for op in removals if op not in first)
    return _DiffOps(first=first, writes=tuple(_write_ops(diff, current_dir)), last=last)


def make_file_op(diff: DirDiff, current_dir: str) -> list[DpFileOp]:
    """Ops for one ``DirDiff``: case-colliding removals, mkdir, copies, then the other removals (B10)."""
    grouped = _diff_ops(diff, current_dir)
    return [*grouped.first, *grouped.writes, *grouped.last]


def _new_dir_copy_ops(scan: TreeScan) -> list[DpFileOp]:
    """A ``cpf`` for every file of each new top-level folder (names unfiltered).

    B36 (fixed in step 5): sub-folders are skipped (one level deep), where the
    plan used to emit a ``cpf`` of the folder itself, which fails on MSC and HID.
    """
    top = scan.top
    ops: list[DpFileOp] = []
    for this_dir in top.dirs_to_create:
        for this_file in scan.new_dir_files[this_dir]:
            rel_path = _child(this_dir, this_file)
            ops.append(_new_op(FileAction.COPY_FILE, '', (top.new_path, rel_path), (top.orig_path, rel_path)))
    return ops


def _kept_dir_ops(scan: TreeScan) -> dict[str, _DiffOps]:
    """Grouped ops inside each folder present on both sides (one level deep only), by folder name."""
    grouped: dict[str, _DiffOps] = {}
    for this_dir in scan.top.dir_in_both_not_checked:
        subdir_diff = scan.kept_dirs[this_dir]
        subdir_diff = replace(subdir_diff, dirs_to_create=(), dirs_to_delete=(), dir_in_both_not_checked=())
        grouped[this_dir] = _diff_ops(subdir_diff, this_dir)
    return grouped


def _is_profile_config(op: DpFileOp) -> bool:
    return PurePath(op.source_path).name == CONFIG_FILE_NAME


def _is_profile_list(op: DpFileOp) -> bool:
    return op.action == FileAction.COPY_FILE and op.source_path == profile_info_dot_txt


def _writes(scan: TreeScan, top_ops: _DiffOps, kept: Mapping[str, _DiffOps]) -> list[DpFileOp]:
    """Every write of the plan; ``profile_info.txt`` lists a new profile once it is complete.

    B114: the firmware and the load take a profile that is listed and has a
    ``config.txt``. So a new folder gets its ``config.txt`` after its other files,
    and ``profile_info.txt`` follows the last new folder: a Save stopped before
    that leaves the old list, whose profiles are all still there. A folder that a
    stopped Save left (``scan.unfinished_dirs``) counts as new. When a removal
    has to run first (a rename only in case), an old profile is gone already and
    the old list would name a folder with another case, which the load skips:
    that plan keeps the list first (B118).
    """
    new_files = _new_dir_copy_ops(scan)
    if top_ops.first:
        return [*top_ops.writes, *new_files, *(op for sub_ops in kept.values() for op in sub_ops.writes)]
    new_files += [op for name, sub_ops in kept.items() if name in scan.unfinished_dirs for op in sub_ops.writes]
    return [
        *(op for op in top_ops.writes if not _is_profile_list(op)),
        *(op for op in new_files if not _is_profile_config(op)),
        *(op for op in new_files if _is_profile_config(op)),
        *(op for op in top_ops.writes if _is_profile_list(op)),
        *(op for name, sub_ops in kept.items() if name not in scan.unfinished_dirs for op in sub_ops.writes),
    ]


def _ordered_ops(scan: TreeScan) -> list[DpFileOp]:
    """Every op of the plan, writes before removals across all folders (B10)."""
    top_ops = _diff_ops(scan.top, '')
    kept = _kept_dir_ops(scan)
    ops = [*top_ops.first]
    for sub_ops in kept.values():
        ops += sub_ops.first
    ops += _writes(scan, top_ops, kept)
    for sub_ops in kept.values():
        ops += sub_ops.last
    ops += top_ops.last
    return ops


def plan_sync_ops(scan: TreeScan) -> list[DpFileOp]:
    """Every op that makes the device tree (``scan.top.orig_path``) match the backup tree (``new_path``).

    Order (B10, fixed in step 5): removals of names that collide with an added
    name ignoring case; then every write (top-level mkdir and copies, files of
    new top-level folders with each ``config.txt`` last, ``profile_info.txt``
    (B114, ``_writes``), writes inside kept folders); then the other
    removals (inside kept folders, then top level); then the ``state_dpp.sps``
    deletes. A changed file is copied over its old version, never deleted.

    B4 (fixed in the data-loss pass): ``scan.protected`` holds paths relative to
    the device root (POSIX, from ``load_report``) that the load left
    out. No op deletes one of them or anything inside a protected folder; a
    folder that holds a protected path is emptied around it instead of
    removed. Copies are kept, so files the model owns are still written.
    """
    file_ops_all = _ordered_ops(scan)
    protected = scan.protected
    if protected:
        file_ops_all = _keep_protected(file_ops_all, scan)
        sps_ops = [op for op in get_remove_sps_ops(file_ops_all) if not _deletes_protected(op, protected)]
        return file_ops_all + [op for op in sps_ops if op not in file_ops_all]
    return file_ops_all + get_remove_sps_ops(file_ops_all)


def rel_path_in(local_dir: str, name: str) -> str:
    """``name`` inside ``local_dir``, relative to the device root, with '/' separators."""
    return (PurePath(local_dir) / name).as_posix().lstrip('/')


def op_rel_path(op: DpFileOp) -> str:
    """The device path an op acts on, relative to the device root, with '/' separators.

    The same path ``hid_op.make_hid_file_path`` sends: ``local_dir`` joined with ``source_path``.
    """
    return rel_path_in(op.local_dir, op.source_path)


def is_protected(rel_path: str, protected: Collection[str]) -> bool:
    """True when ``rel_path`` is a protected path or lies inside a protected folder."""
    return any(rel_path == item or rel_path.startswith(item + '/') for item in protected)


def holds_protected(rel_path: str, protected: Collection[str]) -> bool:
    """True when a protected path lies inside the folder ``rel_path``."""
    return any(item.startswith(rel_path + '/') for item in protected)


def must_empty_around(rel_path: str, protected: Collection[str]) -> bool:
    """True when the plan empties the removed folder ``rel_path`` around a protected path instead of removing it."""
    return not is_protected(rel_path, protected) and holds_protected(rel_path, protected)


def _deletes_protected(op: DpFileOp, protected: Collection[str]) -> bool:
    return op.action in {FileAction.DELETE_FILE, FileAction.RMDIR} and is_protected(op_rel_path(op), protected)


def _empty_dir_around(op: DpFileOp, scan: TreeScan) -> list[DpFileOp]:
    """Ops that delete everything in the folder of rmdir ``op`` except the protected paths.

    The folder itself stays, holding only the protected entries.
    """
    protected = scan.protected
    rel_dir = op_rel_path(op)
    device_dir = _child(op.source_parent, op.source_path)
    ops: list[DpFileOp] = []
    for entry in scan.device_dirs[rel_dir]:
        rel = f'{rel_dir}/{entry.name}'
        if is_protected(rel, protected):
            continue
        action = FileAction.RMDIR if entry.is_dir else FileAction.DELETE_FILE
        child = _new_op(action, rel_dir, (device_dir, entry.name))
        if entry.is_dir and holds_protected(rel, protected):
            ops += _empty_dir_around(child, scan)
        else:
            ops.append(child)
    return ops


def _keep_protected(ops: Sequence[DpFileOp], scan: TreeScan) -> list[DpFileOp]:
    """``ops`` without deletes of protected paths; an rmdir around a protected path empties the folder instead."""
    kept: list[DpFileOp] = []
    for op in ops:
        if _deletes_protected(op, scan.protected):
            continue
        if op.action == FileAction.RMDIR and holds_protected(op_rel_path(op), scan.protected):
            kept += _empty_dir_around(op, scan)
        else:
            kept.append(op)
    return kept


def get_remove_sps_ops(fops: Sequence[DpFileOp]) -> list[DpFileOp]:
    """One ``rmf state_dpp.sps`` per distinct (local_dir, device folder) under a ``profile*`` folder.

    B14 (fixed in step 5): a copy's folder is its destination on the device,
    so a profile that only gains files also loses its stale state_dpp.sps on MSC
    (it used to target the backup folder).
    """
    sps_delete_ops: set[DpFileOp] = set()
    for item in fops:
        parent = item.device_parent
        if not PurePath(parent).name.strip().startswith(PROFILE_DIR_PREFIX):
            continue
        sps_delete_ops.add(_new_op(FileAction.DELETE_FILE, item.local_dir, (parent, STATE_SPS_NAME)))
    return sorted(sps_delete_ops, key=lambda op: (op.local_dir, op.source_parent))
