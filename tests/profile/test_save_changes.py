"""F18 R9: Save's result line reads the planned sync (``save_changes``) as profiles added, changed and removed."""

from pathlib import Path

import pytest

from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import file_sync
from dpconfig.service_layer.save_changes import SaveChanges, save_changes


KEY = b'STRING hi\n'


def _write(root: Path, files: dict[str, bytes]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _changes(tmp_path: Path, device: dict[str, bytes], model: dict[str, bytes]) -> SaveChanges:
    _write(tmp_path / 'device', device)
    _write(tmp_path / 'model', model)
    return save_changes(file_sync.plan_sync(str(tmp_path / 'device'), str(tmp_path / 'model')))


def test_a_save_adds_changes_and_removes_profiles(tmp_path: Path) -> None:
    device = {'profile_A/key1.txt': KEY, 'profile_B/key1.txt': KEY, 'profile_Same/key1.txt': KEY}
    model = {'profile_A/key1.txt': b'STRING new\n', 'profile_C/key1.txt': KEY, 'profile_Same/key1.txt': KEY}
    assert _changes(tmp_path, device, model) == SaveChanges(added=('C',), changed=('A',), removed=('B',), other=False)


def test_a_deleted_key_file_changes_its_profile(tmp_path: Path) -> None:
    device = {'profile_A/key1.txt': KEY, 'profile_A/key2.txt': KEY}
    model = {'profile_A/key1.txt': KEY}
    assert _changes(tmp_path, device, model) == SaveChanges(added=(), changed=('A',), removed=(), other=False)


def test_files_outside_the_profiles_count_as_other(tmp_path: Path) -> None:
    device = {'profile_A/key1.txt': KEY, 'profile_info.txt': b'A\n'}
    model = {'profile_A/key1.txt': KEY, 'profile_info.txt': b'A\nB\n'}
    assert _changes(tmp_path, device, model) == SaveChanges(added=(), changed=(), removed=(), other=True)


def test_a_profile_spelled_another_way_is_changed_not_removed(tmp_path: Path) -> None:
    """B118: the folder is renamed in place, so the result names it once, by its new name."""
    changes = _changes(tmp_path, {'profile_work/key1.txt': KEY}, {'profile_Work/key1.txt': KEY})
    assert changes == SaveChanges(added=(), changed=('Work',), removed=(), other=False)


@pytest.mark.parametrize('tree', [{}, {'profile_A/key1.txt': KEY}])
def test_a_target_that_already_matches_changes_nothing(tmp_path: Path, tree: dict[str, bytes]) -> None:
    assert _changes(tmp_path, tree, tree) == SaveChanges(added=(), changed=(), removed=(), other=False)


ODD_PATHS = ('', '/', 'profile_', 'PROFILE_X', 'profile_A/sub/key1.txt', 'Key_backup', 'dpkm_x.txt', '..', 'ü')


@pytest.mark.parametrize('action', list(FileAction))
@pytest.mark.parametrize('local_dir', ['', 'profile_A', 'Key_backup', '/'])
def test_any_op_reads_without_an_error(tmp_path: Path, action: FileAction, local_dir: str) -> None:
    """B201: the result line is computed before the sync, so it must read every plan (only listing the backup may
    raise ``OSError``, which the feedback catches)."""
    ops = tuple(
        DpFileOp(
            action=action, local_dir=local_dir, source_parent='d', source_path=path, destination_path=path[::-1] or None
        )
        for path in ODD_PATHS
    )
    assert isinstance(save_changes(SyncPlan(device_root='d', model_root=str(tmp_path), ops=ops)), SaveChanges)


def test_a_renamed_folder_outside_the_profiles_counts_as_other(tmp_path: Path) -> None:
    """B200: a case-only rename of a synced folder that is not a profile named a profile ("Changed up.")."""
    device = {'profile_A/key1.txt': KEY, 'Key_backup/key1.txt': KEY}
    model = {'profile_A/key1.txt': KEY, 'key_backup/key1.txt': KEY}
    assert _changes(tmp_path, device, model) == SaveChanges(added=(), changed=(), removed=(), other=True)
