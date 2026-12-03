"""Plan a Save: turn a scan of the device and backup trees into the list of file ops.

Pure since step L1d: no file system access. ``sync_scan`` reads the two trees
(directory listings and MD5 of files in both) into a ``TreeScan``;
``plan_sync_ops`` turns it into ops and ``sync_exec`` runs them.

Since refactor step 5 the plan writes before it removes (B10): every mkdir
and copy runs before the deletes of removed files and folders, and a changed
file is copied over its old version (no delete: ``shutil.copy`` and the 2020
firmware's open-for-write, ``FA_CREATE_ALWAYS``, both truncate). A removal
whose name differs from an added name only by case runs first, because FAT
(and NTFS) see the two names as one entry. A profile folder under another
spelling (case, dots at the end) is not removed at all: its files are updated in
place and the folder is renamed last (B118, B120). ``state_dpp.sps`` deletes target the
device folder (B14). Inside a folder the plan is one level deep: sub-folders
are neither created, copied nor deleted (B36).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePath
from types import MappingProxyType

from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.profile_names import folder_key, name_key, same_folder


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
    'pair_renamed_dirs',
    'plan_sync_ops',
    'rel_path_in',
    'renamed_dirs',
    'respell_path',
    'without_alias_deletes',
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

    ``kept_dirs`` holds the diff of each folder in ``top.dir_in_both_not_checked``,
    by its name on the device (the model's name is the end of the diff's ``new_path``);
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


def pair_renamed_dirs(top: DirDiff, protected: Collection[str]) -> tuple[DirDiff, Mapping[str, str]]:
    """``top`` with each removed folder that a new one only spells in another way kept, and {device name: model name}.

    FAT has one entry for both names (``folder_key``), so removing one after the
    other is written deletes the new files (B120), and removing it first loses the
    profile when the Save stops (B118). A protected folder is not the model's, on a
    case-sensitive file system not even the same one, and is left as it is.
    """
    renamed: dict[str, str] = {}
    for new_name in top.dirs_to_create:
        candidates = [
            old
            for old in top.dirs_to_delete
            if folder_key(old) == folder_key(new_name) and old not in protected and old not in renamed
        ]
        if candidates:
            renamed[candidates[0]] = new_name
    paired = replace(
        top,
        dirs_to_create=tuple(name for name in top.dirs_to_create if name not in renamed.values()),
        dirs_to_delete=tuple(name for name in top.dirs_to_delete if name not in renamed),
        dir_in_both_not_checked=tuple(sorted((*top.dir_in_both_not_checked, *renamed))),
    )
    return paired, MappingProxyType(renamed)


def respell_path(path: str, names: Collection[str]) -> str:
    """``path`` with its top name spelled as in ``names``, the listing of the place it is in.

    A folder may have been renamed since the load, or not although the plan said so (B118);
    the path must still protect its file (B4).
    """
    top, slash, rest = path.partition('/')
    return f'{same_folder(top, names) or top}{slash}{rest}'


def renamed_dirs(ops: Sequence[DpFileOp]) -> Mapping[str, str]:
    """{old name: new name} of the folders that ``ops`` rename."""
    return MappingProxyType({op.source_path: op.device_path for op in ops if op.action == FileAction.RENAME_DIR})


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
    """The ops of one ``DirDiff`` in three groups: run ``first``, then ``writes``, then ``last``.

    ``writes`` also holds the removal of a file under another spelling, right before its copy.
    """

    first: tuple[DpFileOp, ...]
    writes: tuple[DpFileOp, ...]
    last: tuple[DpFileOp, ...]


def _collision_key(name: str) -> str:
    """Names with equal keys may be one entry on FAT, NTFS or APFS (more than ``folder_key``, to be safe)."""
    return name_key(name).casefold()


def _write_ops(diff: DirDiff, current_dir: str, colliding: Mapping[str, Sequence[DpFileOp]]) -> list[DpFileOp]:
    """mkdir of every new folder, then a copy of every new or changed file, each after its ``colliding`` removals.

    A changed file is copied over the old one: ``shutil.copy`` truncates, and
    the 2020 firmware opens a file for writing with ``FA_CREATE_ALWAYS``
    (dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``), which truncates too.
    """
    ops = [_new_op(FileAction.MKDIR, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_create]
    for x in diff.files_to_add:
        ops += colliding.get(_collision_key(x), ())
        ops.append(_new_op(FileAction.COPY_FILE, current_dir, (diff.new_path, x), (diff.orig_path, x)))
    return ops


def _diff_ops(diff: DirDiff, current_dir: str) -> _DiffOps:
    """Group the ops of ``diff`` so writes run before removals (B10, fixed in step 5).

    A removed name that equals an added name ignoring case (and dots or spaces
    at the end) is removed before the write: on FAT and NTFS both names are one
    entry, so removing it later would delete what was just written. A file goes
    right before its copy, so a stopped Save leaves the shortest gap (B118).
    """
    changed = set(diff.files_to_add) & set(diff.files_to_delete)
    added_files = {_collision_key(x) for x in diff.files_to_add}
    added = added_files | {_collision_key(x) for x in diff.dirs_to_create}
    removals = [
        _new_op(FileAction.DELETE_FILE, current_dir, (diff.orig_path, x))
        for x in diff.files_to_delete
        if x not in changed
    ]
    removals += [_new_op(FileAction.RMDIR, current_dir, (diff.orig_path, x)) for x in diff.dirs_to_delete]
    colliding: dict[str, tuple[DpFileOp, ...]] = {}
    for op in removals:
        key = _collision_key(op.source_path)
        if op.action == FileAction.DELETE_FILE and key in added_files:
            colliding[key] = (*colliding.get(key, ()), op)
    before_copy = {op for group in colliding.values() for op in group}
    others = [op for op in removals if op not in before_copy]
    return _DiffOps(
        first=tuple(op for op in others if _collision_key(op.source_path) in added),
        writes=tuple(_write_ops(diff, current_dir, colliding)),
        last=tuple(op for op in others if _collision_key(op.source_path) not in added),
    )


def make_file_op(diff: DirDiff, current_dir: str) -> list[DpFileOp]:
    """Ops for one ``DirDiff``: case-colliding removals, mkdir, copies, then the other removals (B10)."""
    grouped = _diff_ops(diff, current_dir)
    return [*grouped.first, *grouped.writes, *grouped.last]


def _new_dir_copy_ops(scan: TreeScan) -> list[DpFileOp]:
    """A ``cpf`` for every file of each new top-level folder (names unfiltered).

    B36 (fixed in step 5): sub-folders are skipped (one level deep), where the
    plan used to emit a ``cpf`` of the folder itself, which fails on MSC and HID.
    B149: on FAT a folder may be one the load skipped, under another spelling;
    its state file is deleted before the first copy.
    """
    top = scan.top
    skipped = {_collision_key(name) for name in top.dirs_to_delete if is_protected(name, scan.protected)}
    ops: list[DpFileOp] = []
    for this_dir in top.dirs_to_create:
        if _collision_key(this_dir) in skipped:
            ops.append(_new_op(FileAction.DELETE_FILE, this_dir, (_child(top.orig_path, this_dir), STATE_SPS_NAME)))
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
    return _collision_key(PurePath(op.source_path).name) == CONFIG_FILE_NAME


def _is_profile_list(op: DpFileOp) -> bool:
    return op.local_dir == '' and _collision_key(op.source_path) == profile_info_dot_txt


def _writes(scan: TreeScan, top_ops: _DiffOps, kept: Mapping[str, _DiffOps]) -> list[DpFileOp]:
    """Every write of the plan; ``profile_info.txt`` lists a new profile once it is complete.

    B114: the firmware and the load take a profile that is listed and has a
    ``config.txt``. So a new folder gets its ``config.txt`` after its other files,
    and ``profile_info.txt`` follows the last new folder: a Save stopped before
    that leaves the old list, whose profiles are all still there. A folder that a
    stopped Save left (``scan.unfinished_dirs``) counts as new. When a removal
    has to run first (a folder replaced by one whose name differs only in the
    case of a letter that is not ASCII), an old profile is gone already: that
    plan keeps the list first.
    """
    new_files = _new_dir_copy_ops(scan)
    if any(not _deletes_protected(op, scan.protected) for op in top_ops.first):
        return [*top_ops.writes, *new_files, *(op for sub_ops in kept.values() for op in sub_ops.writes)]
    new_files += [op for name, sub_ops in kept.items() if name in scan.unfinished_dirs for op in sub_ops.writes]
    return [
        *(op for op in top_ops.writes if not _is_profile_list(op)),
        *(op for op in new_files if not _is_profile_config(op)),
        *(op for op in new_files if _is_profile_config(op)),
        *(op for op in top_ops.writes if _is_profile_list(op)),
        *(op for name, sub_ops in kept.items() if name not in scan.unfinished_dirs for op in sub_ops.writes),
    ]


def _rename_ops(scan: TreeScan) -> list[DpFileOp]:
    """Give each kept folder the model's spelling, after every other op: those use the device's spelling (B118)."""
    root = scan.top.orig_path
    names = [(name, PurePath(diff.new_path).name) for name, diff in scan.kept_dirs.items()]
    return [_new_op(FileAction.RENAME_DIR, '', (root, old), (root, new)) for old, new in names if old != new]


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

    Order (B10, fixed in step 5): removals of folders that collide with an added
    name ignoring case; then every write (top-level mkdir and copies, files of
    new top-level folders with each ``config.txt`` last, ``profile_info.txt``
    (B114, ``_writes``), writes inside kept folders); then the other
    removals (inside kept folders, then top level); then the renames of folders
    whose spelling changed (B118). The ``state_dpp.sps`` of a changed folder is
    deleted before the first other op in it (``_state_deletes_first``). A changed
    file is copied over its old version, never deleted.

    B4 (fixed in the data-loss pass): ``scan.protected`` holds paths relative to
    the device root (POSIX, from ``load_report``) that the load left
    out. No op deletes one of them or anything inside a protected folder; a
    folder that holds a protected path is emptied around it instead of
    removed. Copies are kept, so files the model owns are still written.

    B149: the ``state_dpp.sps`` of a folder the model owns is deleted like any
    other (B104), also when the load skipped that folder: the firmware would give the
    new profile the old colours and LOOP counts.
    """
    file_ops_all = _ordered_ops(scan)
    protected = scan.protected
    if protected:
        file_ops_all = _keep_protected(file_ops_all, scan)
    sps_ops = [
        op
        for op in get_remove_sps_ops(file_ops_all)
        if op.local_dir in scan.kept_dirs or not _deletes_protected(op, protected)
    ]
    return _state_deletes_first(file_ops_all, sps_ops) + _rename_ops(scan)


def _state_deletes_first(ops: Sequence[DpFileOp], sps_ops: Sequence[DpFileOp]) -> list[DpFileOp]:
    """``ops`` with each of ``sps_ops`` before the first op in its folder.

    A Save after a stopped one may find nothing to change in a folder that was finished,
    so the old state file must be gone by then (B104). Neither firmware writes one during a Save.
    """
    waiting = {op.source_parent: op for op in sps_ops if op not in ops}
    ordered: list[DpFileOp] = []
    for op in ops:
        state_delete = waiting.pop(op.device_parent, None)
        ordered += [op] if state_delete is None else [state_delete, op]
    return ordered


def without_alias_deletes(ops: Sequence[DpFileOp], model_names: Collection[str]) -> tuple[DpFileOp, ...]:
    """``ops`` for a FAT card that is not mounted, without deletes of (in) a folder the model has under another spelling.

    The mirror of a 2020's card may hold two spellings of one folder of the card, when
    ``profile_info.txt`` lists both. Deleting one of them would delete the other (B120).
    A folder that the plan renames is updated in place, so its deletes stay.
    """
    own = {*model_names, *renamed_dirs(ops)}
    model_keys = {folder_key(name) for name in model_names}

    def is_alias_delete(op: DpFileOp) -> bool:
        top, inside, _ = op_rel_path(op).partition('/')
        is_folder = bool(inside) or op.action == FileAction.RMDIR
        is_delete = op.action in {FileAction.DELETE_FILE, FileAction.RMDIR}
        return is_delete and is_folder and top not in own and folder_key(top) in model_keys

    return tuple(op for op in ops if not is_alias_delete(op))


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

    Never for a top-level op: a user-picked root may be named ``Profiles`` too.

    B14 (fixed in step 5): a copy's folder is its destination on the device,
    so a profile that only gains files also loses its stale state_dpp.sps on MSC
    (it used to target the backup folder).
    """
    sps_delete_ops: set[DpFileOp] = set()
    for item in fops:
        parent = item.device_parent
        if not item.local_dir or not PurePath(parent).name.strip().lower().startswith(PROFILE_DIR_PREFIX):
            continue
        sps_delete_ops.add(_new_op(FileAction.DELETE_FILE, item.local_dir, (parent, STATE_SPS_NAME)))
    return sorted(sps_delete_ops, key=lambda op: (op.local_dir, op.source_parent))
