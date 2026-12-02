"""Helpers for the sync characterization tests: goldens, tree snapshots, op serialization.

Goldens live in tests/fixtures/sync/goldens/. Set DUCKYPAD_REGEN_GOLDENS=1 to rewrite
them from the current src code instead of asserting. Only regenerate from unmodified
src code, and review the diff: every change to a golden is a behaviour change.
"""

import hashlib
import itertools
import json
import os
import shutil
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from conftest import FIXTURES

from file_op import DpFileOp


__all__ = [
    'ACTION_RANK',
    'CASES',
    'GOLDEN_DIR',
    'TREES_DIR',
    'CasePaths',
    'assert_golden',
    'canonical_ops',
    'copy_case',
    'is_sorted',
    'op_block',
    'serialize_op',
    'snapshot_tree',
]

SYNC_FIXTURES = FIXTURES / 'sync'
TREES_DIR = SYNC_FIXTURES / 'trees'
GOLDEN_DIR = SYNC_FIXTURES / 'goldens'
REGEN_ENV = 'DUCKYPAD_REGEN_GOLDENS'
DEVICE_TAG = '<device>'
BACKUP_TAG = '<backup>'
BACKSLASH = chr(0x5C)
CASES = sorted(p.name for p in TREES_DIR.iterdir() if p.is_dir())

# Sort order for canonical_ops only; the raw order is checked by test_plan_phase_order.
ACTION_RANK = {'rmf': 0, 'cpf': 1, 'rmdir': 2, 'mkdir': 3}
# Order get_file_sync_ops emits its phases in.
BLOCK_RANK = {'top': 0, 'newdir': 1, 'sub': 2, 'sps': 3}


@dataclass(frozen=True)
class CasePaths:
    """A writable copy of one fixture case: device tree (orig) and backup tree (new)."""

    device: Path
    backup: Path

    def rel(self, value: object) -> str | None:
        """Make a path field relative to the case roots, with '/' separators."""
        if value is None:
            return None
        text = str(value)
        text = text.replace(str(self.device), DEVICE_TAG).replace(str(self.backup), BACKUP_TAG)
        return text.replace(BACKSLASH, '/')


def copy_case(name: str, dest: Path) -> CasePaths:
    """Copy fixture case `name` into `dest` and return its roots."""
    paths = CasePaths(device=dest / name / 'device', backup=dest / name / 'backup')
    shutil.copytree(TREES_DIR / name / 'device', paths.device)
    shutil.copytree(TREES_DIR / name / 'backup', paths.backup)
    return paths


def serialize_op(op: DpFileOp, paths: CasePaths) -> dict[str, object]:
    """All DpFileOp fields, with paths made relative and '/'-separated."""
    return {
        'action': op.action,
        'local_dir': paths.rel(op.local_dir),
        'source_parent': paths.rel(op.source_parent),
        'source_path': paths.rel(op.source_path),
        'destination_parent': paths.rel(op.destination_parent),
        'destination_path': paths.rel(op.destination_path),
    }


def op_block(op: Mapping[str, object]) -> tuple[int, str]:
    """Which phase of get_file_sync_ops produced a serialized op."""
    if op['action'] == 'rmf' and op['source_path'] == 'state.sps':
        return BLOCK_RANK['sps'], ''
    local_dir = str(op['local_dir'])
    if local_dir:
        return BLOCK_RANK['sub'], local_dir
    if '/' in str(op['source_path']):
        return BLOCK_RANK['newdir'], ''
    return BLOCK_RANK['top'], ''


def _sort_key(op: Mapping[str, object]) -> tuple[int, str, int, str]:
    rank, local_dir = op_block(op)
    return rank, local_dir, ACTION_RANK[str(op['action'])], json.dumps(op, sort_keys=True)


def canonical_ops(ops: Iterable[Mapping[str, object]]) -> list[Mapping[str, object]]:
    """Sort ops by phase, then by action order, then by content.

    Within a phase the src code iterates Python sets and os.listdir, so the raw
    order varies between runs and platforms. The phase and action order do not;
    test_sync_plan checks those on the raw list separately.
    """
    return sorted(ops, key=_sort_key)


def snapshot_tree(root: Path) -> dict[str, str]:
    """Map every '/'-relative path under root to a sha256 of its bytes ('<dir>' for folders)."""
    result: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        base = Path(dirpath)
        for name in dirnames:
            result[(base / name).relative_to(root).as_posix() + '/'] = '<dir>'
        for name in sorted(filenames):
            data = (base / name).read_bytes()
            result[(base / name).relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()
    return dict(sorted(result.items()))


def _to_text(data: object) -> str:
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True) + '\n'


def assert_golden(name: str, data: object) -> None:
    """Compare data with goldens/<name>.json, or rewrite it when DUCKYPAD_REGEN_GOLDENS=1."""
    path = GOLDEN_DIR / f'{name}.json'
    text = _to_text(data)
    if os.environ.get(REGEN_ENV) == '1':
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('ascii'))
        return
    expected = json.loads(path.read_bytes().decode('ascii'))
    assert json.loads(text) == expected, f'golden mismatch: {path.name}'


def is_sorted(values: Sequence[int]) -> bool:
    """True when values never decrease."""
    return all(a <= b for a, b in itertools.pairwise(values))
