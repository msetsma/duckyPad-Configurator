"""B56 (fixed): a planned delete that fails on a Pro's drive or a local folder raises.

``sync_exec.apply_ops_msc`` used to remove files and folders through
the old ``shared.delete_path``, which ignored every error, so Save ended in "Done!" with
the file still there. Now a failed ``rmf``/``rmdir`` raises ``SyncDeleteError``
(a ``DuckypadError``), the ops after it do not run, and Save reports it like the
HID executor's ``DeviceError`` (B9). A path that is already gone is still fine.
"""

import os
from pathlib import Path

import pytest

import sync_exec
from domain_errors import DuckypadError, SyncDeleteError
from file_op import DpFileOp


def _op(action: str, parent: Path, path: str) -> DpFileOp:
    op = DpFileOp()
    op.action = action
    op.local_dir = ''
    op.source_parent = str(parent)
    op.source_path = path
    return op


def _lock(monkeypatch: pytest.MonkeyPatch, locked: set[str]) -> None:
    """Make ``os.unlink`` (used by ``Path.unlink`` and ``shutil.rmtree``) refuse the named files."""
    real_unlink = os.unlink

    def _unlink(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        if Path(path).name in locked:
            raise PermissionError(13, 'Access is denied', str(path))
        real_unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, 'unlink', _unlink)


def test_sync_delete_error_is_a_domain_error() -> None:
    assert issubclass(SyncDeleteError, DuckypadError)


def test_failed_file_delete_raises_and_stops_the_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device = tmp_path / 'device'
    device.mkdir()
    (device / 'locked.txt').write_bytes(b'x')
    (device / 'later.txt').write_bytes(b'x')
    _lock(monkeypatch, {'locked.txt'})
    ops = [_op('rmf', device, 'locked.txt'), _op('rmf', device, 'later.txt')]
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc(ops)
    assert str(caught.value).startswith(f'Could not delete {device / "locked.txt"}')
    assert 'Access is denied' in str(caught.value)
    assert isinstance(caught.value.__cause__, PermissionError)
    # The failed file stays; the op after it never ran.
    assert sorted(p.name for p in device.iterdir()) == ['later.txt', 'locked.txt']


def test_failed_folder_delete_removes_the_rest_then_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device = tmp_path / 'device'
    folder = device / 'profile_Old'
    folder.mkdir(parents=True)
    for name in ('a', 'b', 'c', 'd', 'e'):
        (folder / name).write_bytes(b'x')
    _lock(monkeypatch, {'c'})
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert str(caught.value).startswith(f'Could not delete {folder}')
    assert 'Access is denied' in str(caught.value)
    # Every other file went, as before; the locked one and its folder stay.
    assert [p.name for p in folder.iterdir()] == ['c']


def test_missing_paths_are_still_not_an_error(tmp_path: Path) -> None:
    device = tmp_path / 'device'
    device.mkdir()
    sync_exec.apply_ops_msc([_op('rmf', device, 'gone.txt'), _op('rmdir', device, 'gone_dir')])
    assert list(device.iterdir()) == []


def test_delete_on_a_gone_drive_raises(tmp_path: Path) -> None:
    """A drive (or local folder) that vanished before the delete phase is not "already deleted"."""
    gone_root = tmp_path / 'unplugged_drive'
    ops = [_op('rmf', gone_root, 'key1.dsb'), _op('rmdir', gone_root, 'profile_Old')]
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc(ops)
    assert str(caught.value).startswith(f'Could not delete {gone_root / "key1.dsb"}')
    assert str(gone_root) in str(caught.value)
