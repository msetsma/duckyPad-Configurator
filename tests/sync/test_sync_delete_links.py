"""B101 (fixed): a planned folder delete never deletes content outside the folder it is asked to delete.

``sync_exec`` used to walk into the target of a symlink or junction that was
itself the planned path, and on Windows into every junction inside the folder,
deleting the content found there. Now a link is removed as a link.
"""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from dpconfig.adapters import sync_exec, sync_scan
from dpconfig.domain.domain_errors import SyncDeleteError
from dpconfig.domain.file_op import DpFileOp


MakeLink = Callable[[Path, Path], None]
OUTSIDE_TREE = ['inner', 'inner/deep.txt', 'key1.txt']


def _make_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as e:
        pytest.skip(f'the OS refuses to create a symlink: {e}')


def _make_junction(link: Path, target: Path) -> None:
    """Create a junction with ``mklink /J``, which needs no admin rights."""
    if sys.platform != 'win32':
        pytest.skip('junctions exist only on Windows')
    command = ['cmd', '/c', 'mklink', '/J', str(link), str(target)]
    subprocess.run(command, check=True, capture_output=True)
    assert link.is_junction()


@pytest.fixture(params=[_make_symlink, _make_junction], ids=['symlink', 'junction'])
def make_link(request: pytest.FixtureRequest) -> MakeLink:
    return request.param


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    folder = tmp_path / 'outside'
    (folder / 'inner').mkdir(parents=True)
    (folder / 'key1.txt').write_bytes(b'x')
    (folder / 'inner' / 'deep.txt').write_bytes(b'x')
    return folder


@pytest.fixture
def device(tmp_path: Path) -> Path:
    folder = tmp_path / 'device'
    folder.mkdir()
    return folder


def _tree(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob('*'))


def _op(action: str, parent: Path, path: str) -> DpFileOp:
    op = DpFileOp()
    op.action = action
    op.local_dir = ''
    op.source_parent = str(parent)
    op.source_path = path
    return op


@pytest.mark.parametrize('action', ['rmdir', 'rmf'])
def test_planned_path_that_is_a_link(action: str, make_link: MakeLink, device: Path, outside: Path) -> None:
    make_link(device / 'profile_Old', outside)
    sync_exec.apply_ops_msc([_op(action, device, 'profile_Old')])
    assert _tree(outside) == OUTSIDE_TREE
    assert not os.path.lexists(device / 'profile_Old')


@pytest.mark.parametrize('parent', ['.', 'a/b'], ids=['direct', 'deeper'])
def test_link_inside_the_folder(parent: str, make_link: MakeLink, device: Path, outside: Path) -> None:
    folder = device / 'profile_Old'
    (folder / parent).mkdir(parents=True)
    (folder / parent / 'key1.txt').write_bytes(b'x')
    make_link(folder / parent / 'link', outside)
    sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert _tree(outside) == OUTSIDE_TREE
    assert _tree(device) == []


@pytest.mark.parametrize('link_path', ['profile_Old', 'profile_Old/link'], ids=['top', 'nested'])
def test_link_whose_target_is_gone(
    link_path: str, make_link: MakeLink, device: Path, outside: Path, tmp_path: Path
) -> None:
    link = device / link_path
    link.parent.mkdir(exist_ok=True)
    make_link(link, outside)
    outside.rename(tmp_path / 'moved')
    sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert list(device.iterdir()) == []
    assert _tree(tmp_path / 'moved') == OUTSIDE_TREE


def test_link_that_cannot_be_removed(
    make_link: MakeLink, device: Path, outside: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused link is reported like a refused file: the rest goes, the target stays."""
    folder = device / 'profile_Old'
    folder.mkdir()
    (folder / 'key1.txt').write_bytes(b'x')
    link = folder / 'link'
    make_link(link, outside)

    def refuse(real: Callable[[Path], None]) -> Callable[[Path], None]:
        def remove(path: Path) -> None:
            if path == link:
                raise PermissionError(13, 'Access is denied', str(path))
            real(path)

        return remove

    monkeypatch.setattr(Path, 'unlink', refuse(Path.unlink))
    monkeypatch.setattr(Path, 'rmdir', refuse(Path.rmdir))
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert isinstance(caught.value.__cause__, PermissionError)
    assert _tree(outside) == OUTSIDE_TREE
    assert [p.name for p in folder.iterdir()] == ['link']


def test_folder_that_cannot_be_checked_is_not_entered(device: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the OS does not say whether an entry is a link, its content stays and the delete fails."""
    folder = device / 'profile_Old'
    unknown = folder / 'unknown'
    unknown.mkdir(parents=True)
    (unknown / 'key1.txt').write_bytes(b'x')
    (folder / 'key2.txt').write_bytes(b'x')
    real_lstat = Path.lstat

    def lstat(self: Path) -> os.stat_result:
        if self == unknown:
            raise PermissionError(13, 'Access is denied', str(self))
        return real_lstat(self)

    monkeypatch.setattr(Path, 'lstat', lstat)
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    assert isinstance(caught.value.__cause__, PermissionError)
    monkeypatch.undo()
    assert _tree(folder) == ['unknown', 'unknown/key1.txt']


def test_delete_order_is_bottom_up_and_the_first_error_is_raised(device: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unchanged by B101: sub-folder content first, then the folder's files, then its sub-folders, then itself."""
    folder = device / 'profile_Old'
    (folder / 'a' / 'b').mkdir(parents=True)
    for name in ('a/b/1', 'a/2', '3'):
        (folder / name).write_bytes(b'x')
    tried: list[str] = []

    def refuse(self: Path) -> None:
        tried.append(self.relative_to(device).as_posix())
        raise PermissionError(13, 'Access is denied', str(self))

    monkeypatch.setattr(Path, 'unlink', refuse)
    monkeypatch.setattr(Path, 'rmdir', refuse)
    with pytest.raises(SyncDeleteError) as caught:
        sync_exec.apply_ops_msc([_op('rmdir', device, 'profile_Old')])
    expected = ['a/b/1', 'a/2', 'a/b', '3', 'a']
    assert tried == [*(f'profile_Old/{name}' for name in expected), 'profile_Old']
    cause = caught.value.__cause__
    assert isinstance(cause, PermissionError)
    assert cause.filename == str(folder / 'a' / 'b' / '1')


def test_planned_sync_of_a_removed_profile_that_is_a_link(
    make_link: MakeLink, device: Path, outside: Path, tmp_path: Path
) -> None:
    """The scan follows links, so a Save to a local folder really plans this delete."""
    model = tmp_path / 'model'
    model.mkdir()
    make_link(device / 'profile_Old', outside)
    ops = sync_scan.get_file_sync_ops(str(device), str(model))
    assert [(op.action, op.source_path) for op in ops] == [('rmdir', 'profile_Old')]
    sync_exec.apply_ops_msc(ops)
    assert _tree(outside) == OUTSIDE_TREE
    assert _tree(device) == []
