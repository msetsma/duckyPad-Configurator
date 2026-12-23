"""Guardrail: Save copies the device's current profile tree into app data before the sync.

Temp trees stand in for the three device roots Save syncs into: a duckyPad Pro
drive (USB mass storage, with the system folders an OS puts there), the
``hid_dump`` mirror of a duckyPad 2020 card, and a local folder. Nothing talks
to a device.
"""

import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from dpconfig.adapters import device_backup, profile_store
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.domain.domain_errors import DeviceBackupError, DuckypadError


KEY = b'STRING hi\n'
PROFILE_TREE = {
    'profile_info.txt': b'1 A\n',
    'user_header.txt': b'VAR $x = 1\n',
    'profile_A/config.txt': b'z1 a\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key1.dsb': b'\x01\x02',
    'profile_A/state_dpp.sps': b'\x00',
    'profile_A/notes.txt': b'kept by the sync, deleted with the folder',
    'profile_A/key9.txt': b'orphan key file (B4)',
    'profile_Unlisted/key1.txt': KEY,
    'dpkm_custom.txt': b'keymap',
}
SYSTEM_FILES = {
    'System Volume Information/IndexerVolumeGuid': b'x',
    '$RECYCLE.BIN/desktop.ini': b'x',
    '.Trashes/501/x': b'x',
    '.Spotlight-V100/Store-V2/x': b'x',
    '.fseventsd/fseventsd-uuid': b'x',
    '._profile_A': b'apple double',
    '.DS_Store': b'x',
    'keymaps/dpkm_German.txt': b'blacklisted folder',
    'firmware.bin': b'not a profile file',
}


def _write(root: Path, files: dict[str, bytes]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('mode', ['pro_msc_drive', 'hid_dump_mirror', 'local_folder'])
def test_copies_the_profile_tree_and_nothing_else(tmp_path: Path, mode: str) -> None:
    device_root = tmp_path / mode
    _write(device_root, PROFILE_TREE)
    if mode == 'pro_msc_drive':
        _write(device_root, SYSTEM_FILES)
    destination = tmp_path / 'backups' / 'b1_device_before_save'
    result = device_backup.back_up_device_tree(str(device_root), str(destination))
    assert _snapshot(destination) == PROFILE_TREE
    assert result.source == str(device_root)
    assert result.destination == str(destination)
    assert result.entries == ('dpkm_custom.txt', 'profile_A', 'profile_Unlisted', 'profile_info.txt', 'user_header.txt')
    assert _snapshot(device_root) == ({**PROFILE_TREE, **SYSTEM_FILES} if mode == 'pro_msc_drive' else PROFILE_TREE)


def test_empty_device_gives_an_empty_backup_folder(tmp_path: Path) -> None:
    device_root = tmp_path / 'device'
    device_root.mkdir()
    destination = tmp_path / 'backups' / 'b1_device_before_save'
    result = device_backup.back_up_device_tree(str(device_root), str(destination))
    assert destination.is_dir()
    assert list(destination.iterdir()) == []
    assert result.entries == ()


def test_existing_destination_fails_and_is_not_merged(tmp_path: Path) -> None:
    device_root = tmp_path / 'device'
    _write(device_root, PROFILE_TREE)
    destination = tmp_path / 'backups' / 'b1_device_before_save'
    _write(destination, {'older.txt': b'x'})
    with pytest.raises(DeviceBackupError) as caught:
        device_backup.back_up_device_tree(str(device_root), str(destination))
    assert _snapshot(destination) == {'older.txt': b'x'}
    assert isinstance(caught.value, DuckypadError)


def test_missing_device_root_fails(tmp_path: Path) -> None:
    with pytest.raises(DeviceBackupError):
        device_backup.back_up_device_tree(str(tmp_path / 'gone'), str(tmp_path / 'backup'))


def test_copy_error_raises_with_dialog_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device_root = tmp_path / 'device'
    _write(device_root, PROFILE_TREE)

    def failing_copy(src: str, dst: str, *, follow_symlinks: bool = True) -> str:
        del src, dst, follow_symlinks
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(shutil, 'copy2', failing_copy)
    with pytest.raises(DeviceBackupError) as caught:
        device_backup.back_up_device_tree(str(device_root), str(tmp_path / 'backup'))
    assert str(caught.value) == device_backup.backup_failed_text(caught.value.__cause__, 'duckyPad')
    assert 'No space left on device' in str(caught.value)
    assert 'Nothing on the duckyPad was changed' in str(caught.value)


def test_failed_text_names_the_target() -> None:
    text = device_backup.backup_failed_text(OSError('boom'), 'folder')
    assert text.startswith('Could not back up the folder before saving')
    assert 'Nothing in the folder was changed' in text


def test_device_backup_sits_next_to_the_new_backup() -> None:
    new_backup = str(Path('backups') / 'duckyPad_Pro_backup_2026-01-02T03-04-05')
    path = device_backup.device_backup_path(new_backup)
    assert path == new_backup + '_device_before_save'
    assert device_backup.is_device_backup_name(Path(path).name)
    assert not device_backup.is_device_backup_name(Path(new_backup).name)


def test_free_path_skips_taken_names(tmp_path: Path) -> None:
    new_backup = str(tmp_path / 'duckyPad_backup_2026-01-02T03-04-05')
    assert device_backup.free_device_backup_path(new_backup) == new_backup + '_device_before_save'
    Path(new_backup + '_device_before_save').mkdir()
    Path(new_backup + '_2_device_before_save').write_bytes(b'')
    free = device_backup.free_device_backup_path(new_backup)
    assert free == new_backup + '_3_device_before_save'
    assert device_backup.is_device_backup_name(Path(free).name)


def test_free_path_gives_the_plain_path_when_every_name_is_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Past MAX_NAME_TRIES the plain (taken) path comes back; the backup then fails and never merges into it."""
    new_backup = str(tmp_path / 'b1')
    monkeypatch.setattr(device_backup, 'MAX_NAME_TRIES', 2)
    for name in ('b1_device_before_save', 'b1_2_device_before_save', 'b1_3_device_before_save'):
        (tmp_path / name).mkdir()
    _write(tmp_path / 'b1_device_before_save', {'older.txt': b'x'})
    free = device_backup.free_device_backup_path(new_backup)
    assert free == new_backup + '_device_before_save'
    device_root = tmp_path / 'device'
    _write(device_root, PROFILE_TREE)
    with pytest.raises(DeviceBackupError) as caught:
        device_backup.back_up_device_tree(str(device_root), free, 'folder')
    assert str(caught.value) == (
        'Save stopped: the files in the folder kept changing while Save backed them up.\n\n'
        'Nothing in the folder was changed; your edits stay in the app and in the new backup.'
    )
    assert _snapshot(Path(free)) == {'older.txt': b'x'}


def test_name_reuses_the_backup_naming() -> None:
    name = profile_store.make_backup_dir_name(DP_MODEL_DUCKYPAD_PRO, datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC))
    assert (
        Path(device_backup.device_backup_path(name)).name
        == 'duckyPad_Pro_backup_2026-01-02T03-04-05_device_before_save'
    )
