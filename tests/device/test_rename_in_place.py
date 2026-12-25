"""B118 and B120 on a 2020: a profile renamed only in case is one folder on the FAT card, and is never removed."""

from collections.abc import Sequence
from pathlib import Path

import pytest
from sync.abort_cases import INFO, read_tree, reset_tree, write_tree

from device.fake_hid import FakeHidBus, file_content_record, new_dir_record
from device.test_dump_resumed_walk import ACK
from device.test_save_abort import CREATE_DIR, DELETE_DIR, SavingFirmware
from dpconfig.adapters import dp20_dumpsd, profile_store, sync_exec
from dpconfig.adapters.shared import delete_path
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceError
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.sync_plan import SyncPlan, without_alias_deletes
from dpconfig.service_layer import file_sync


OLD = {
    INFO: b'1 One\n2 work\n',
    'profile_One/config.txt': b'z1 one\n',
    'profile_work/config.txt': b'z1 a\nz2 b\n',
    'profile_work/key1.txt': b'STRING a',
    'profile_work/key2.txt': b'STRING b',
}
NEW = {
    INFO: b'1 One\n2 Work\n',
    'profile_One/config.txt': b'z1 one\n',
    'profile_Work/config.txt': b'z1 a\nz3 c\n',
    'profile_Work/key1.txt': b'STRING changed',
    'profile_Work/key3.txt': b'STRING c',
}


class FatFirmware(SavingFirmware):
    """A card with one entry for ``profile_work`` and ``profile_Work``.

    ``scan_profiles`` and the walk name a folder as ``profile_info.txt`` does,
    whatever the card calls it. The model keeps every folder under its name in lower case.
    """

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        text = bytes(packet[3:])
        has_path = text.startswith(b'/profile_') and not text.startswith(b'/profile_info')
        folder, slash, rest = text.partition(b'/key') if b'/key' in text else text.partition(b'/config')
        lowered = folder.lower() + slash + rest
        return super().handle([*packet[:3], *lowered] if has_path else packet)

    def restart(self) -> None:
        super().restart()
        names = [line.split(b' ', 1)[1].decode() for line in self.sd.files[INFO].splitlines()]
        self.folders = [f'profile_{n}' for n in names if f'profile_{n}/config.txt'.lower() in self.sd.files]

    def _fresh_walk(self, folders: Sequence[str]) -> list[list[int]]:
        records = [ACK]
        for folder in folders:
            prefix = folder.lower() + '/'
            files = {k.removeprefix(prefix): v for k, v in self.sd.files.items() if k.startswith(prefix)}
            records += [new_dir_record(folder), *(file_content_record(k, v) for k, v in files.items()), ACK]
        return [*records, [4, 4] + [0] * 62]


def _firmware(hid_bus: FakeHidBus, files: dict[str, bytes]) -> FatFirmware:
    fw = FatFirmware({path if path == INFO else path.lower(): content for path, content in files.items()})
    hid_bus.firmware[b'dp20'] = fw
    return fw


def _mirror(tmp_path: Path) -> Path:
    mirror = tmp_path / 'hid_dump'
    assert dp20_dumpsd.dump_sd(b'dp20', str(mirror), str(tmp_path / 'no_backups')) is True
    return mirror


def _save(mirror: Path, backup: Path) -> None:
    file_sync.duckypad_file_sync_hid(b'dp20', str(mirror), str(backup))


def test_save_sends_no_create_and_no_delete_of_the_folder(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = _firmware(hid_bus, OLD)
    _save(write_tree(tmp_path / 'old', OLD), write_tree(tmp_path / 'backup', NEW))
    assert not {CREATE_DIR, DELETE_DIR} & {bytes.fromhex(packet)[2] for packet in hid_bus.writes()}
    fw.restart()
    assert read_tree(_mirror(tmp_path)) == NEW


def test_save_stopped_at_any_request(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """The profile always loads; ``key1.txt`` is the old one, the new one, or empty while it is written."""
    backup = write_tree(tmp_path / 'backup', NEW)
    fw = _firmware(hid_bus, OLD)
    _save(write_tree(tmp_path / 'old', OLD), backup)
    for budget in range(fw.handled):
        old_mirror = reset_tree(tmp_path / 'old', OLD)
        fw = _firmware(hid_bus, OLD)
        fw.budget = budget
        with pytest.raises(DeviceError):
            _save(old_mirror, backup)
        if not fw.sd.files[INFO]:
            continue
        assert fw.sd.files['profile_work/key1.txt'] in {b'STRING a', b'STRING changed', b''}
        fw.restart()
        mirror = _mirror(tmp_path)
        loaded = profile_store.load_tree(str(mirror), is_dir_for_dp24=True)
        assert [str(profile.name).lower() for profile in loaded.profiles] == ['one', 'work']
        # The same edits again, from the old mirror (no Connect), then from the new one.
        _save(old_mirror, backup)
        assert read_tree(old_mirror) == NEW
        _save(mirror, backup)
        fw.restart()
        assert read_tree(_mirror(tmp_path)) == NEW


def test_mirror_after_a_rename_keeps_a_protected_file_for_the_next_save(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B4: the file is in the folder under its new name, and the next Save still protects it."""
    orphan = {'profile_work/key9.txt': b'STRING orphan'}
    mirror, backup = write_tree(tmp_path / 'hid_dump', OLD | orphan), write_tree(tmp_path / 'backup', NEW)
    fw = _firmware(hid_bus, OLD | orphan)
    protected = frozenset(orphan)
    file_sync.duckypad_file_sync_hid(b'dp20', str(mirror), str(backup), protected=protected)
    file_sync.refresh_hid_mirror(str(mirror), str(backup), protected, delete_path=delete_path)
    assert read_tree(mirror) == NEW | {'profile_Work/key9.txt': b'STRING orphan'}
    assert sorted(p.name for p in mirror.iterdir() if p.is_dir()) == ['profile_One', 'profile_Work']
    assert file_sync.plan_sync(str(mirror), str(backup), protected).ops == ()
    assert fw.sd.files['profile_work/key9.txt'] == b'STRING orphan'


def _op(action: FileAction, name: str, local_dir: str = '') -> DpFileOp:
    return DpFileOp(action=action, local_dir=local_dir, source_parent='mirror', source_path=name)


def test_second_spelling_of_a_kept_folder_is_not_deleted_on_the_card() -> None:
    """B120: a mirror on Linux or macOS may hold both, when ``profile_info.txt`` lists both."""
    gone = [_op(FileAction.RMDIR, 'profile_Old'), _op(FileAction.DELETE_FILE, 'profile_x.txt')]
    alias = [_op(FileAction.RMDIR, 'profile_Work.'), _op(FileAction.DELETE_FILE, 'key1.txt', 'profile_work')]
    kept = [_op(FileAction.DELETE_FILE, 'key2.txt', 'profile_Work')]
    assert without_alias_deletes([*gone, *alias, *kept], ['profile_Work', 'profile_X.txt']) == (*gone, *kept)
    renamed = _op(FileAction.RENAME_DIR, 'profile_work')
    assert without_alias_deletes([alias[1], renamed], ['profile_Work']) == (alias[1], renamed)


def test_folder_rename_sends_nothing(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    _firmware(hid_bus, OLD)
    mirror = write_tree(tmp_path / 'mirror', OLD)
    rename = DpFileOp(
        action=FileAction.RENAME_DIR,
        local_dir='',
        source_parent=str(mirror),
        source_path='profile_work',
        destination_parent=str(mirror),
        destination_path='profile_Work',
    )
    sync_exec.apply_ops_hid(b'dp20', [rename])
    assert hid_bus.writes() == []
    assert 'profile_Work' in {p.name for p in mirror.iterdir()}


ONE_FOLDER = {INFO: b'1 work\n2 Work\n', 'profile_work/config.txt': b'z1 a\n', 'profile_work/key1.txt': b'STRING a'}
KEPT = {INFO: b'1 Work\n', 'profile_Work/config.txt': b'z1 a\n', 'profile_Work/key1.txt': b'STRING a'}


def test_hid_sync_does_not_send_a_delete_of_the_kept_folder(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B120: with the plan of a case-sensitive mirror, on every OS."""
    fw = _firmware(hid_bus, ONE_FOLDER)
    mirror, backup = write_tree(tmp_path / 'mirror', ONE_FOLDER), write_tree(tmp_path / 'backup', KEPT)
    rmdir = DpFileOp(action=FileAction.RMDIR, local_dir='', source_parent=str(mirror), source_path='profile_work')
    device = DuckyPadDevice()
    device.connection_type, device.info_dict = device.hidmsg, fw.info(b'dp20')
    hid_bus.add_interface(b'dp20')
    file_sync.apply_sync(SyncPlan(device_root=str(mirror), model_root=str(backup), ops=(rmdir,)), device)
    assert fw.sd.files['profile_work/key1.txt'] == b'STRING a'


def test_one_of_two_spellings_is_removed(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B120: the list names one folder twice, the mirror holds both, and the user removes one profile."""
    fw = _firmware(hid_bus, ONE_FOLDER)
    mirror = write_tree(tmp_path / 'mirror', ONE_FOLDER)
    if (mirror / 'profile_Work').exists():
        pytest.skip('this file system has one folder for both names')
    write_tree(mirror, {path: content for path, content in KEPT.items() if path != INFO})
    _save(mirror, write_tree(tmp_path / 'backup', KEPT))
    assert fw.sd.files == {path if path == INFO else path.lower(): content for path, content in KEPT.items()}
