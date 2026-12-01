"""Characterization: the op list get_file_sync_ops plans for each fixture tree pair.

Each case under tests/fixtures/sync/trees/<case>/ holds a `device` tree (what is on
the SD card, `orig_path`) and a `backup` tree (the new save, `modified_path`). The
golden goldens/plan/<case>.json records the top-level compare_dir result and every
op with all dp_file_op fields, paths relative to the case roots.

Fixed in step 5 (goldens updated): B10, every write runs before the removals,
and a changed file's rmf sits right before its cpf; B14, state.sps deletes
target the device folder (cases added_file_existing_profile, state_sps).

Known bugs these goldens record on purpose (update the golden when fixing them):
- B36: subfolder `dirs_to_create` is not cleared (typo `dirs_to_add`), so a nested
  folder new inside a kept profile gets an mkdir op and its files are never copied
  (case nested_subfolder_b36).
- Only one level of subfolders is compared (case deep_nesting_existing_profile).
- New top-level folders copy every entry, unfiltered, including subfolders as
  `cpf` ops (case new_profile_with_subfolder).
"""

import dataclasses
from pathlib import Path

import pytest

import sync_exec
import sync_plan
from sync.sync_helpers import (
    BLOCK_RANK,
    CASES,
    CasePaths,
    assert_golden,
    canonical_ops,
    copy_case,
    is_sorted,
    op_block,
    serialize_op,
    snapshot_tree,
)


# A name that is a file on the device and a folder in the backup makes compare_dir
# call os.listdir on a file. Planning fails before any op runs.
PLAN_ERROR_CASES = {'file_vs_dir_clash'}
PLAN_CASES = [c for c in CASES if c not in PLAN_ERROR_CASES]


def _plan(paths: CasePaths) -> list[dict[str, object]]:
    ops = sync_plan.get_file_sync_ops(str(paths.device), str(paths.backup))
    return [serialize_op(op, paths) for op in ops]


def _compare_dir_top(paths: CasePaths) -> dict[str, object]:
    result = dataclasses.asdict(sync_plan.compare_dir(str(paths.device), str(paths.backup)))
    return {key: paths.rel(value) if isinstance(value, str) else sorted(value) for key, value in result.items()}


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_matches_golden(case: str, tmp_path: Path) -> None:
    paths = copy_case(case, tmp_path)
    golden = {'compare_dir_top': _compare_dir_top(paths), 'ops': canonical_ops(_plan(paths))}
    assert_golden(f'plan/{case}', golden)


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_phase_order(case: str, tmp_path: Path) -> None:
    """Raw order (B10, fixed in step 5): every write, then every removal, then state.sps deletes.

    A write is a mkdir, a cpf, or the rmf of a changed file, which sits right
    before the cpf of the same path. No fixture renames by case only, so no
    removal runs before the writes here (see test_case_only_rename_removes_first).
    """
    ops = _plan(copy_case(case, tmp_path))
    phases = [_phase(ops, i) for i in range(len(ops))]
    assert is_sorted(phases)


_WRITE, _REMOVE, _SPS = 0, 1, 2


def _phase(ops: list[dict[str, object]], index: int) -> int:
    op = ops[index]
    if op_block(op)[0] == BLOCK_RANK['sps']:
        return _SPS
    if op['action'] in {'mkdir', 'cpf'}:
        return _WRITE
    following = ops[index + 1] if index + 1 < len(ops) else None
    is_paired = (
        op['action'] == 'rmf'
        and following is not None
        and following['action'] == 'cpf'
        and following['destination_parent'] == op['source_parent']
        and following['destination_path'] == op['source_path']
    )
    return _WRITE if is_paired else _REMOVE


def test_changed_file_is_deleted_right_before_its_copy(tmp_path: Path) -> None:
    ops = _plan(copy_case('changed_file', tmp_path))
    deletes = [i for i, op in enumerate(ops) if op['action'] == 'rmf' and op['source_path'] != 'state.sps']
    assert deletes
    for i in deletes:
        assert ops[i + 1]['action'] == 'cpf'
        assert (ops[i + 1]['destination_parent'], ops[i + 1]['destination_path']) == (
            ops[i]['source_parent'],
            ops[i]['source_path'],
        )


def _write_files(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode('ascii'))
    return root


def test_renamed_profile_is_written_before_the_old_one_is_removed(tmp_path: Path) -> None:
    device = _write_files(tmp_path / 'device', {'profile_info.txt': 'a\n', 'profile_Old/key1.txt': 'x\n'})
    backup = _write_files(tmp_path / 'backup', {'profile_info.txt': 'b\n', 'profile_New/key1.txt': 'x\n'})
    ops = sync_plan.get_file_sync_ops(str(device), str(backup))
    actions = [(op.action, Path(str(op.source_path)).as_posix()) for op in ops]
    assert actions == [
        ('mkdir', 'profile_New'),
        ('rmf', 'profile_info.txt'),
        ('cpf', 'profile_info.txt'),
        ('cpf', 'profile_New/key1.txt'),
        ('rmdir', 'profile_Old'),
    ]


def test_case_only_rename_removes_first(tmp_path: Path) -> None:
    """FAT and NTFS see profile_Alpha and profile_alpha as one folder: remove it before writing."""
    device = _write_files(tmp_path / 'device', {'profile_Alpha/key1.txt': 'x\n', 'Key2.txt': 'y\n'})
    backup = _write_files(tmp_path / 'backup', {'profile_alpha/key1.txt': 'x\n', 'key2.txt': 'y\n'})
    ops = sync_plan.get_file_sync_ops(str(device), str(backup))
    actions = [(op.action, Path(str(op.source_path)).as_posix()) for op in ops]
    assert sorted(actions[:2]) == [('rmdir', 'profile_Alpha'), ('rmf', 'Key2.txt')]
    assert sorted(actions[2:]) == [('cpf', 'key2.txt'), ('cpf', 'profile_alpha/key1.txt'), ('mkdir', 'profile_alpha')]
    # On a case-insensitive file system the old order deleted what it had just written.
    sync_exec.apply_ops_msc(ops)
    assert snapshot_tree(device) == snapshot_tree(backup)


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_does_not_touch_trees(case: str, tmp_path: Path) -> None:
    paths = copy_case(case, tmp_path)
    before = sorted(p.as_posix() for p in tmp_path.rglob('*'))
    sync_plan.get_file_sync_ops(str(paths.device), str(paths.backup))
    assert sorted(p.as_posix() for p in tmp_path.rglob('*')) == before


def test_plan_state_sps_ops_are_unique(tmp_path: Path) -> None:
    ops = _plan(copy_case('state_sps', tmp_path))
    sps = [tuple(sorted(op.items())) for op in ops if op['source_path'] == 'state.sps']
    assert len(sps) == len(set(sps))


def test_plan_file_vs_dir_clash_raises(tmp_path: Path) -> None:
    paths = copy_case('file_vs_dir_clash', tmp_path)
    with pytest.raises(NotADirectoryError):
        sync_plan.get_file_sync_ops(str(paths.device), str(paths.backup))
