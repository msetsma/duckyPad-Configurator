"""B4: ``file_sync.refresh_hid_mirror`` rebuilds the duckyPad 2020 ``hid_dump`` mirror after a HID Save.

The mirror becomes a copy of the backup tree plus the protected paths copied
back from the old mirror. These cases cover what tests/profile/test_sync_protected.py
does not: a protected folder with nested sub-folders, and a ``<mirror>_before_save``
folder left over from an interrupted refresh. Trees are hand-built in ``tmp_path``.
"""

from pathlib import Path

from dpconfig.adapters.shared import delete_path
from dpconfig.service_layer import file_sync


BASE = {'profile_info.txt': b'1 A\n', 'profile_A/config.txt': b'z1 a\n'}


def _write(root: Path, files: dict[str, bytes]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_protected_folder_keeps_its_nested_sub_folders(tmp_path: Path) -> None:
    mirror = _write(tmp_path / 'hid_dump', {**BASE, 'profile_Old/a/b/deep.txt': b'x'})
    backup = _write(tmp_path / 'backup', BASE)
    file_sync.refresh_hid_mirror(str(mirror), str(backup), frozenset({'profile_Old'}), delete_path=delete_path)
    assert _files(mirror) == {**BASE, 'profile_Old/a/b/deep.txt': b'x'}


def test_leftover_old_mirror_is_replaced_not_used(tmp_path: Path) -> None:
    """A ``hid_dump_before_save`` left by an interrupted refresh is deleted first; its files are not copied in."""
    _write(tmp_path / 'hid_dump_before_save', {'stale.txt': b'old'})
    mirror = _write(tmp_path / 'hid_dump', {'old.txt': b'x'})
    backup = _write(tmp_path / 'backup', BASE)
    file_sync.refresh_hid_mirror(str(mirror), str(backup), frozenset({'stale.txt'}), delete_path=delete_path)
    assert _files(mirror) == BASE
    assert sorted(p.name for p in tmp_path.iterdir()) == ['backup', 'hid_dump']
