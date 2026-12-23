"""Characterization: sync edge cases built in tmp_path (empty folders cannot live in git).

Covers what the fixture cases do not: a folder on the device that is a file in the
backup, clashes on names outside the whitelist, an empty new profile, unfiltered
files inside a new profile, and sync_exec.apply_ops_msc run on hand-made ops.
"""

from collections.abc import Mapping
from pathlib import Path

import pytest

from dpconfig.adapters import sync_exec, sync_scan
from dpconfig.domain.domain_errors import NameTakenError
from dpconfig.domain.file_op import DpFileOp


def _write_tree(root: Path, files: Mapping[str, bytes]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


def _plan_view(device: Path, backup: Path) -> list[tuple[object, ...]]:
    ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    return sorted(
        (
            op.action,
            op.local_dir,
            Path(op.source_parent).name,
            Path(op.source_path).as_posix(),
            None if op.destination_parent is None else Path(op.destination_parent).name,
            None if op.destination_path is None else Path(op.destination_path).as_posix(),
        )
        for op in ops
    )


def _op(action: str, parent: Path, path: str, dest_parent: Path | None = None) -> DpFileOp:
    return DpFileOp(
        action=action,
        local_dir='',
        source_parent=str(parent),
        source_path=path,
        destination_parent=None if dest_parent is None else str(dest_parent),
        destination_path=None if dest_parent is None else path,
    )


def test_folder_on_device_file_in_backup_raises(tmp_path: Path) -> None:
    """Reverse of fixture file_vs_dir_clash: the backup has the *file*."""
    device = _write_tree(tmp_path / 'device', {'profile_Clash/config.txt': b'a'})
    backup = _write_tree(tmp_path / 'backup', {'profile_Clash': b'a'})
    with pytest.raises(NameTakenError, match='profile_Clash is a folder'):
        sync_scan.get_file_sync_ops(str(device), str(backup))


def test_clash_on_non_whitelisted_name_is_ignored(tmp_path: Path) -> None:
    """The whitelist filter drops the clash before any subfolder is listed."""
    device = _write_tree(tmp_path / 'device', {'notes/a.txt': b'a', 'profile_info.txt': b'p'})
    backup = _write_tree(tmp_path / 'backup', {'notes': b'a', 'profile_info.txt': b'p'})
    assert sync_scan.get_file_sync_ops(str(device), str(backup)) == []


def test_new_empty_profile_is_only_mkdir(tmp_path: Path) -> None:
    device = _write_tree(tmp_path / 'device', {'profile_info.txt': b'p'})
    backup = _write_tree(tmp_path / 'backup', {'profile_info.txt': b'p'})
    (backup / 'profile_Empty').mkdir()
    assert _plan_view(device, backup) == [('mkdir', '', 'device', 'profile_Empty', None, None)]
    sync_exec.apply_ops_msc(sync_scan.get_file_sync_ops(str(device), str(backup)))
    assert (device / 'profile_Empty').is_dir()
    assert list((device / 'profile_Empty').iterdir()) == []


def test_new_profile_copies_every_file_unfiltered_without_state_sps(tmp_path: Path) -> None:
    """Files in a new top-level folder skip is_duckypad_file, and get no state_dpp.sps delete.

    The ops' source_parent is the backup root (not a profile_* folder), so
    get_remove_sps_ops adds nothing for them.
    """
    device = _write_tree(tmp_path / 'device', {'profile_info.txt': b'p'})
    backup = _write_tree(
        tmp_path / 'backup', {'profile_info.txt': b'p', 'profile_New/key1.txt': b'k', 'profile_New/notes.md': b'n'}
    )
    assert _plan_view(device, backup) == [
        ('cpf', '', 'backup', 'profile_New/key1.txt', 'device', 'profile_New/key1.txt'),
        ('cpf', '', 'backup', 'profile_New/notes.md', 'device', 'profile_New/notes.md'),
        ('mkdir', '', 'device', 'profile_New', None, None),
    ]


def test_non_whitelisted_change_in_kept_profile_is_ignored(tmp_path: Path) -> None:
    device = _write_tree(tmp_path / 'device', {'profile_A/key1.txt': b'k', 'profile_A/notes.md': b'old'})
    backup = _write_tree(tmp_path / 'backup', {'profile_A/key1.txt': b'k', 'profile_A/notes.md': b'new'})
    assert sync_scan.get_file_sync_ops(str(device), str(backup)) == []


def test_execute_msc_copy_overwrites_and_deletes(tmp_path: Path) -> None:
    device = _write_tree(
        tmp_path / 'device', {'key1.txt': b'old', 'gone.txt': b'x', 'old_dir/a/b.txt': b'x', 'kept/k.txt': b'k'}
    )
    backup = _write_tree(tmp_path / 'backup', {'key1.txt': b'new'})
    ops = [
        _op('cpf', backup, 'key1.txt', device),
        _op('rmf', device, 'gone.txt'),
        _op('rmf', device, 'never_existed.txt'),
        _op('rmdir', device, 'old_dir'),
        _op('mkdir', device, 'p/q'),
        _op('mkdir', device, 'kept'),
        _op('bogus', device, 'key1.txt'),
    ]
    sync_exec.apply_ops_msc(ops)
    found = sorted(p.relative_to(device).as_posix() for p in device.rglob('*'))
    assert found == ['kept', 'kept/k.txt', 'key1.txt', 'p', 'p/q']
    assert (device / 'key1.txt').read_bytes() == b'new'
    assert (backup / 'key1.txt').read_bytes() == b'new'


def test_execute_msc_copy_into_missing_folder_raises(tmp_path: Path) -> None:
    """Ops run in list order; a cpf before its mkdir fails (no parent creation)."""
    device = _write_tree(tmp_path / 'device', {})
    backup = _write_tree(tmp_path / 'backup', {'profile_X/key1.txt': b'k'})
    op = _op('cpf', backup, 'profile_X/key1.txt', device)
    with pytest.raises(FileNotFoundError):
        sync_exec.apply_ops_msc([op])


@pytest.mark.parametrize('name', ['key1.txt', 'state_dpp.sps'])
def test_execute_msc_file_delete_leaves_a_folder_that_took_the_name(tmp_path: Path, name: str) -> None:
    """dpc-vnk: the planned file is gone already, and the folder is not the app's to delete."""
    device = _write_tree(tmp_path / 'device', {f'{name}/mine.md': b'mine'})
    sync_exec.apply_ops_msc([_op('rmf', device, name)])
    assert (device / name / 'mine.md').read_bytes() == b'mine'
