"""Snapshot on-disk profile tree files that Save can overwrite or delete.

Records each entry's POSIX relative path and raw-byte digest (excluding compiled
``*.dsb`` and runtime ``state_dpp.sps`` build outputs) so Git Commit can detect
external changes on disk before its nested Save overwrites or deletes them.
"""

import hashlib
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType

from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.git_rules import is_ignored_build_output
from dpconfig.domain.sync_plan import is_duckypad_file, op_rel_path, renamed_dirs


__all__ = ['DiskSnapshot', 'capture_disk_snapshot', 'diff_disk_snapshots', 'update_after_sync']

type DiskSnapshot = Mapping[str, str]

_CHUNK_SIZE = 65536


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, 'rb') as handle:
            while chunk := handle.read(_CHUNK_SIZE):
                digest.update(chunk)
    except OSError:
        return 'file:unreadable'
    return f'file:{digest.hexdigest()}'


def _entry_fingerprint(entry: os.DirEntry[str]) -> str:
    try:
        if entry.is_symlink() or entry.is_junction():
            return f'link:{Path(entry.path).readlink()}'
        if entry.is_dir(follow_symlinks=False):
            return 'dir'
    except OSError:
        return 'entry:unreadable'
    return _hash_file(Path(entry.path))


def _walk_dir(directory: Path, prefix: str, out: dict[str, str]) -> None:
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if is_ignored_build_output(entry.name):
                    continue
                rel = f'{prefix}/{entry.name}'
                fingerprint = _entry_fingerprint(entry)
                out[rel] = fingerprint
                if fingerprint == 'dir':
                    _walk_dir(Path(entry.path), rel, out)
    except OSError:
        out[prefix] = 'dir:unreadable'


def capture_disk_snapshot(root_path: str) -> DiskSnapshot | None:
    """Capture every on-disk entry under ``root_path`` that Save may overwrite or delete; None if root is unreadable."""
    out: dict[str, str] = {}
    try:
        with os.scandir(root_path) as entries:
            for entry in entries:
                if not is_duckypad_file(entry.name) or is_ignored_build_output(entry.name):
                    continue
                fingerprint = _entry_fingerprint(entry)
                out[entry.name] = fingerprint
                if fingerprint == 'dir':
                    _walk_dir(Path(entry.path), entry.name, out)
    except OSError:
        return None
    return MappingProxyType(out)


def _is_redundant_dir(path: str, expected: DiskSnapshot, actual: DiskSnapshot, changed: set[str]) -> bool:
    return {expected.get(path), actual.get(path)} == {'dir', None} and any(
        other.startswith(f'{path}/') for other in changed
    )


def diff_disk_snapshots(expected: DiskSnapshot, actual: DiskSnapshot) -> tuple[str, ...]:
    """Sorted relative paths whose on-disk state differs between ``expected`` and ``actual``."""
    changed = {path for path in expected.keys() | actual.keys() if expected.get(path) != actual.get(path)}
    if not changed:
        return ()
    return tuple(sorted(path for path in changed if not _is_redundant_dir(path, expected, actual, changed)))


def _exact_child_names(root_path: str) -> set[str]:
    try:
        with os.scandir(root_path) as entries:
            return {entry.name for entry in entries}
    except OSError:
        return set()


def _rename_prefix(entries: dict[str, str], old_name: str, new_name: str) -> None:
    prefix = f'{old_name}/'
    moved = {
        new_name if key == old_name else f'{new_name}/{key[len(prefix) :]}': entries.pop(key)
        for key in list(entries)
        if key == old_name or key.startswith(prefix)
    }
    entries.update(moved)


def _apply_removals(entries: dict[str, str], ops: Sequence[DpFileOp]) -> None:
    for op in ops:
        rel = op_rel_path(op)
        if op.action == FileAction.DELETE_FILE:
            entries.pop(rel, None)
        elif op.action == FileAction.RMDIR:
            prefix = f'{rel}/'
            for key in [k for k in entries if k == rel or k.startswith(prefix)]:
                entries.pop(key, None)


def _apply_renames(entries: dict[str, str], root_path: str, ops: Sequence[DpFileOp]) -> dict[str, str]:
    renamed = renamed_dirs(ops)
    if not renamed:
        return {}
    exact = _exact_child_names(root_path)
    actual_names: dict[str, str] = {}
    for old_name, new_name in renamed.items():
        if new_name in exact:
            _rename_prefix(entries, old_name, new_name)
            actual_names[new_name] = new_name
        else:
            actual_names[new_name] = old_name
    return actual_names


def update_after_sync(
    previous: DiskSnapshot | None, root_path: str, backup_path: str, ops: Sequence[DpFileOp]
) -> DiskSnapshot | None:
    """Advance ``previous`` by the sync ``ops`` applied from ``backup_path`` onto ``root_path``."""
    # dpc-8vr
    if previous is None:
        return capture_disk_snapshot(root_path) if root_path else None
    if not backup_path:
        return previous
    backup_snapshot = capture_disk_snapshot(backup_path)
    if backup_snapshot is None:
        return None
    updated = dict(previous)
    _apply_removals(updated, ops)
    actual_names = _apply_renames(updated, root_path, ops)
    for rel, fingerprint in backup_snapshot.items():
        top, slash, rest = rel.partition('/')
        updated[f'{actual_names.get(top, top)}{slash}{rest}'] = fingerprint
    return MappingProxyType(updated)
