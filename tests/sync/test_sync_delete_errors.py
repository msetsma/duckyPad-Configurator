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

from dpconfig.adapters import sync_exec
from dpconfig.domain.domain_errors import DuckypadError, SyncDeleteError
from dpconfig.domain.file_op import DpFileOp


def _op(action: str, parent: Path, path: str) -> DpFileOp:
    return DpFileOp(action=action, local_dir='', source_parent=str(parent), source_path=path)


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


def _apple_double(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``os.unlink`` act like macOS on a FAT card: a file and its ``._`` file go together (B181)."""
    real_unlink = os.unlink

    def _unlink(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        file = Path(path)
        real_unlink(file, dir_fd=dir_fd)
        partner = file.with_name(file.name[2:] if file.name.startswith('._') else f'._{file.name}')
        if partner.exists():
            real_unlink(partner)

    monkeypatch.setattr(os, 'unlink', _unlink)


def test_b181_a_file_the_os_already_removed_with_its_partner_is_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B181 (fixed): macOS removes ``._key1.dsb`` with ``key1.dsb``; the delete of the profile still succeeds."""
    device = tmp_path / 'device'
    folder = device / 'profile_DPTEST'
    folder.mkdir(parents=True)
    for name in ('key1.dsb', '._key1.dsb', 'config.txt', '._config.txt'):
        (folder / name).write_bytes(b'x')
    _apple_double(monkeypatch)
    sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_DPTEST')])
    assert list(device.iterdir()) == []


def test_b181_a_folder_that_vanishes_mid_delete_still_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """B56 stays: when the whole folder is gone during the delete (a drive unplugged), the delete fails."""
    device = tmp_path / 'device'
    folder = device / 'profile_Old'
    folder.mkdir(parents=True)
    for name in ('a', 'b', 'c'):
        (folder / name).write_bytes(b'x')
    real_unlink = os.unlink

    def _unplug(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        for file in folder.iterdir():
            real_unlink(file)
        folder.rmdir()
        raise FileNotFoundError(2, 'No such file or directory', str(path))

    monkeypatch.setattr(os, 'unlink', _unplug)
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert str(caught.value).startswith(f'Could not delete {folder}')
