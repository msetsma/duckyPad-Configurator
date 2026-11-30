"""Characterization: the op list get_file_sync_ops plans for each fixture tree pair.

Each case under tests/fixtures/sync/trees/<case>/ holds a `device` tree (what is on
the SD card, `orig_path`) and a `backup` tree (the new save, `modified_path`). The
golden goldens/plan/<case>.json records the top-level compare_dir result and every
op with all dp_file_op fields, paths relative to the case roots.

Known bugs these goldens record on purpose (update the golden when fixing them):
- B10: changed files are planned as delete-then-copy (rmf before cpf).
- B14: state.sps deletes for files only *added* to a profile point at the backup
  folder (source_parent '<backup>/profile_*'), not at the device
  (cases added_file_existing_profile, state_sps).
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

import sync_plan
from sync.sync_helpers import (
    ACTION_RANK,
    CASES,
    CasePaths,
    assert_golden,
    canonical_ops,
    copy_case,
    is_sorted,
    op_block,
    serialize_op,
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
    """Raw order: top level, new-folder files, kept folders, then state.sps deletes.

    Inside the top level and each kept folder: rmf, cpf, rmdir, mkdir (B10).
    Each kept folder's ops are contiguous.
    """
    ops = _plan(copy_case(case, tmp_path))
    blocks = [op_block(op) for op in ops]
    assert is_sorted([rank for rank, _ in blocks])
    sub_dirs_in_order = [b for i, b in enumerate(blocks) if i == 0 or blocks[i - 1] != b]
    assert len(sub_dirs_in_order) == len(set(sub_dirs_in_order))
    for block in set(blocks):
        ranks = [ACTION_RANK[str(op['action'])] for op, b in zip(ops, blocks, strict=True) if b == block]
        assert is_sorted(ranks)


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
