"""Characterization: the op list get_file_sync_ops plans for each fixture tree pair.

Each case under tests/fixtures/sync/trees/<case>/ holds a `device` tree (what is on
the SD card, `orig_path`) and a `backup` tree (the new save, `modified_path`). The
golden goldens/plan/<case>.json records the top-level compare_dir result and every
op with all DpFileOp fields, paths relative to the case roots.

Fixed in step 5 (goldens updated): B10, every write runs before the removals
and a changed file is copied over its old version (no rmf); B14, state_dpp.sps
deletes target the device folder (cases added_file_existing_profile,
state_sps); B36, the plan is one level deep inside folders: no mkdir for a
nested folder (case nested_subfolder_b36) and no cpf of a subfolder of a new
profile (case new_profile_with_subfolder).

Known limits these goldens record on purpose:
- Only one level of subfolders is compared (case deep_nesting_existing_profile).
- Files of new top-level folders are copied without the name filter.
"""

import dataclasses
import os
from pathlib import Path

import pytest

from dpconfig.adapters import sync_exec, sync_scan
from dpconfig.domain.domain_errors import NameTakenError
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


PLAN_ERROR_CASES = {'file_vs_dir_clash'}
PLAN_CASES = [c for c in CASES if c not in PLAN_ERROR_CASES]


def _plan(paths: CasePaths) -> list[dict[str, object]]:
    ops = sync_scan.get_file_sync_ops(str(paths.device), str(paths.backup))
    return [serialize_op(op, paths) for op in ops]


def _compare_dir_top(paths: CasePaths) -> dict[str, object]:
    result = dataclasses.asdict(sync_scan.compare_dir(str(paths.device), str(paths.backup)))
    return {key: paths.rel(value) if isinstance(value, str) else sorted(value) for key, value in result.items()}


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_matches_golden(case: str, tmp_path: Path) -> None:
    paths = copy_case(case, tmp_path)
    golden = {'compare_dir_top': _compare_dir_top(paths), 'ops': canonical_ops(_plan(paths))}
    assert_golden(f'plan/{case}', golden)


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_phase_order(case: str, tmp_path: Path) -> None:
    """Raw order (B10, fixed in step 5): every write, then every removal.

    Each state_dpp.sps delete comes right before the first other op in its folder (B104).

    No fixture renames by case only, so no removal runs before the writes here
    (see test_file_renamed_only_in_case_is_removed_right_before_its_copy).
    """
    ops = _plan(copy_case(case, tmp_path))
    assert is_sorted([_phase(op) for op in ops if _phase(op) != _SPS])
    folders = [str(op['destination_parent'] or op['source_parent']) for op in ops]
    for index, op in enumerate(ops):
        if _phase(op) == _SPS:
            assert folders.index(folders[index]) == index
            assert folders[index + 1] == folders[index]


_WRITE, _REMOVE, _SPS = 0, 1, 2


def _phase(op: dict[str, object]) -> int:
    if op_block(op)[0] == BLOCK_RANK['sps']:
        return _SPS
    return _WRITE if op['action'] in {'mkdir', 'cpf'} else _REMOVE


def test_changed_file_is_copied_over_without_a_delete(tmp_path: Path) -> None:
    ops = _plan(copy_case('changed_file', tmp_path))
    assert [op for op in ops if op['action'] == 'rmf' and op['source_path'] != 'state_dpp.sps'] == []
    assert any(op['action'] == 'cpf' for op in ops)


def _write_files(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode('ascii'))
    return root


def test_renamed_profile_is_written_before_the_old_one_is_removed(tmp_path: Path) -> None:
    device = _write_files(tmp_path / 'device', {'profile_info.txt': 'a\n', 'profile_Old/key1.txt': 'x\n'})
    backup = _write_files(tmp_path / 'backup', {'profile_info.txt': 'b\n', 'profile_New/key1.txt': 'x\n'})
    ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    actions = [(op.action, Path(str(op.source_path)).as_posix()) for op in ops]
    assert actions == [
        ('mkdir', 'profile_New'),
        ('cpf', 'profile_New/key1.txt'),
        ('cpf', 'profile_info.txt'),
        ('rmdir', 'profile_Old'),
    ]


def test_case_only_rename_updates_the_folder_in_place(tmp_path: Path) -> None:
    """B118 fixed: FAT has one entry for both names, so the folder is not removed; its name changes last."""
    device = _write_files(
        tmp_path / 'device',
        {'profile_info.txt': 'a\n', 'profile_Alpha/key1.txt': 'x\n', 'profile_Alpha/key2.txt': 'y\n'},
    )
    backup = _write_files(
        tmp_path / 'backup',
        {'profile_info.txt': 'b\n', 'profile_alpha/config.txt': 'c\n', 'profile_alpha/key1.txt': 'x\n'},
    )
    ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    assert [(op.action, op.local_dir, op.source_path) for op in ops] == [
        ('rmf', 'profile_Alpha', 'state_dpp.sps'),
        ('cpf', 'profile_Alpha', 'config.txt'),
        ('cpf', '', 'profile_info.txt'),
        ('rmf', 'profile_Alpha', 'key2.txt'),
        ('mvdir', '', 'profile_Alpha'),
    ]
    sync_exec.apply_ops_msc(ops)
    assert snapshot_tree(device) == snapshot_tree(backup)


def test_file_renamed_only_in_case_is_removed_right_before_its_copy(tmp_path: Path) -> None:
    """The profile list too: a Save that stops earlier leaves the old list (B114, B118)."""
    device = _write_files(tmp_path / 'device', {'Key2.txt': 'y\n', 'PROFILE_INFO.TXT': '1 A\n'})
    backup = _write_files(
        tmp_path / 'backup', {'key2.txt': 'y\n', 'profile_info.txt': '1 B\n', 'profile_B/config.txt': 'c\n'}
    )
    ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    assert [(op.action, Path(op.source_path).as_posix()) for op in ops] == [
        ('mkdir', 'profile_B'),
        ('rmf', 'Key2.txt'),
        ('cpf', 'key2.txt'),
        ('cpf', 'profile_B/config.txt'),
        ('rmf', 'PROFILE_INFO.TXT'),
        ('cpf', 'profile_info.txt'),
    ]
    sync_exec.apply_ops_msc(ops)
    assert snapshot_tree(device) == snapshot_tree(backup)


@pytest.mark.parametrize('case', PLAN_CASES)
def test_plan_does_not_touch_trees(case: str, tmp_path: Path) -> None:
    paths = copy_case(case, tmp_path)
    before = sorted(p.as_posix() for p in tmp_path.rglob('*'))
    sync_scan.get_file_sync_ops(str(paths.device), str(paths.backup))
    assert sorted(p.as_posix() for p in tmp_path.rglob('*')) == before


def test_plan_file_vs_dir_clash_raises(tmp_path: Path) -> None:
    paths = copy_case('file_vs_dir_clash', tmp_path)
    with pytest.raises(NameTakenError, match='is a file'):
        sync_scan.get_file_sync_ops(str(paths.device), str(paths.backup))


def test_protected_path_elsewhere_still_removes_a_deleted_profile_folder(tmp_path: Path) -> None:
    """B4: a protected path in profile_A only empties folders that hold it; profile_Y is still one rmdir."""
    device = _write_files(
        tmp_path / 'device', {'profile_A/key1.txt': 'x\n', 'profile_A/notes.bin': 'n\n', 'profile_Y/key1.txt': 'y\n'}
    )
    backup = _write_files(tmp_path / 'backup', {'profile_A/key1.txt': 'x\n'})
    ops = sync_scan.get_file_sync_ops(str(device), str(backup), frozenset({'profile_A/notes.bin'}))
    actions = [(op.action, Path(str(op.source_path)).as_posix()) for op in ops]
    assert actions == [('rmdir', 'profile_Y')]


def test_entry_whose_stat_fails_is_planned_as_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """compare_dir's folder test (_is_dir) acts like os.path.isdir and calls Path.stat.

    An entry it cannot stat (e.g. PermissionError) is planned as a file.
    """
    device = _write_files(tmp_path / 'device', {'user_header.txt': 'x\n'})
    backup = _write_files(tmp_path / 'backup', {'profile_info.txt': 'p\n'})
    real_stat = Path.stat
    denied: list[str] = []

    def stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self.name == 'user_header.txt':
            denied.append(self.name)
            raise PermissionError(13, 'denied', str(self))
        return real_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, 'stat', stat)
    result = sync_scan.compare_dir(str(device), str(backup))
    assert denied, 'the patched Path.stat never ran: _is_dir no longer calls Path.stat'
    assert (result.files_to_delete, result.dirs_to_delete) == (('user_header.txt',), ())
