"""The local mirror of a 2020's card follows every HID op of a Save (B119), and what happens when it cannot."""

import shutil
from collections.abc import Callable, Iterator
from copy import deepcopy
from pathlib import Path

import pytest
from sync.abort_cases import CASES, INFO, read_folders, read_tree, reset_tree, write_tree

from device.fake_hid import FakeFirmware, FakeHidBus, eot_record, file_content_record, new_dir_record
from device.test_save_abort import SavingFirmware
from dpconfig.adapters import dp20_dumpsd, profile_store
from dpconfig.domain.domain_errors import DeviceError, DeviceReplyError, MirrorUpdateError
from dpconfig.service_layer import file_sync


pytestmark = pytest.mark.slow


OLD = {INFO: b'1 One\n', 'profile_One/config.txt': b'z1 one\n'}
KEY_2 = {'profile_New/key2.txt': b'STRING b', 'profile_New/key2.dsb': b'b' * 70}
KEY_1 = {'profile_New/key1.txt': b'STRING a', 'profile_New/key1.dsb': b'a' * 70}
NEW = {**OLD, INFO: b'1 One\n2 New\n', 'profile_New/config.txt': b'z1 a\n', **KEY_1, **KEY_2}
LAST = {
    'same': NEW,
    'without_key2': {path: content for path, content in NEW.items() if path not in KEY_2},
    'without_the_profile': OLD,
}


def _save(mirror: Path, backup: Path) -> None:
    file_sync.duckypad_file_sync_hid(b'dp20', str(mirror), str(backup))


def _stopped_twice(hid_bus: FakeHidBus, tmp_path: Path, budgets: tuple[int, int | None]) -> tuple[SavingFirmware, Path]:
    """Save ``NEW``, stopped; restart and Connect; save it again, stopped unless its budget is None."""
    backup = reset_tree(tmp_path / 'backup', NEW)
    fw = SavingFirmware(OLD)
    hid_bus.firmware[b'dp20'] = fw
    fw.budget = budgets[0]
    with pytest.raises(DeviceError):
        _save(reset_tree(tmp_path / 'first', OLD), backup)
    fw.restart()
    mirror = tmp_path / 'hid_dump'
    assert dp20_dumpsd.dump_sd(b'dp20', str(mirror), str(tmp_path / 'no_backups')) is True
    fw.handled = 0
    fw.budget = budgets[1]
    if fw.budget is None:
        _save(mirror, backup)
    else:
        with pytest.raises(DeviceError):
            _save(mirror, backup)
        fw.budget = None
    return fw, mirror


def _last_saves(hid_bus: FakeHidBus, tmp_path: Path, stops: tuple[int, int]) -> Iterator[tuple[str, bool]]:
    """Each last Save after the same two stops, and whether it ends without an error."""
    stopped, mirror = _stopped_twice(hid_bus, tmp_path, stops)
    files, folders = read_tree(mirror), read_folders(mirror)
    for name, last in LAST.items():
        fw = hid_bus.firmware[b'dp20'] = deepcopy(stopped)
        yield name, _finishes(fw, reset_tree(mirror, files, folders), tmp_path / name, last)


def _finishes(fw: SavingFirmware, mirror: Path, model: Path, last: dict[str, bytes]) -> bool:
    """Whether the last Save ends without an error; then the card is ``last``, or also has an unlisted folder."""
    refused = ''
    try:
        _save(mirror, reset_tree(model, last))
    except DeviceReplyError as e:
        refused = str(e)
    if refused:
        assert 'already has a folder /profile_New with other files' in refused
        return False
    assert {path: content for path, content in fw.sd.files.items() if path in last} == last
    assert set(fw.sd.files) == set(last) or last == OLD
    return True


def test_save_stopped_after_it_reused_a_folder(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B113: the reused folder may hold key files; a last Save without a Connect leaves none that its model lacks."""
    fw = SavingFirmware(OLD)
    hid_bus.firmware[b'dp20'] = fw
    _save(write_tree(tmp_path / 'full_mirror', OLD), write_tree(tmp_path / 'full', NEW))
    paths = [bytes.fromhex(packet)[3:20] for packet in hid_bus.writes()]
    finished: set[tuple[str, bool]] = set()
    for first in range(1, paths.index(b'/profile_info.txt') + 1):
        count = _stopped_twice(hid_bus, tmp_path, (first, None))[0].handled
        for second in {0, 1, 2, 3, *range(max(count - 14, 0), count)}:
            finished.update(_last_saves(hid_bus, tmp_path, (first, second)))
    # Stopped inside the check of the folder, the mirror does not have it yet: key 2 on the card is refused.
    assert finished == {*((name, True) for name in LAST), ('without_key2', False)}


class _FailingDisk:
    """Makes the ``fail_at``-th change of a file under ``root`` fail, like a locked file or a full disk."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = root
        self.fail_at: int | None = None
        self.count = 0
        for name in ('write_bytes', 'unlink', 'rmdir', 'mkdir'):
            monkeypatch.setattr(Path, name, self._wrap(getattr(Path, name), 0))
        monkeypatch.setattr(shutil, 'copy', self._wrap(shutil.copy, 1))

    def _wrap(self, real: Callable[..., object], index: int) -> Callable[..., object]:
        def change(*args: object, **kwargs: object) -> object:
            path = Path(str(args[index]))
            if self.fail_at is not None and path.is_relative_to(self.root):
                self.count += 1
                if self.count == self.fail_at:
                    raise PermissionError(13, 'in use by another program', str(path))
            return real(*args, **kwargs)

        return change


@pytest.mark.parametrize('undone', [False, True], ids=['same_edit', 'undone'])
@pytest.mark.parametrize('case', ['rename_and_edit', 'add_two', 'delete'])
def test_mirror_that_cannot_follow_stops_the_save(
    hid_bus: FakeHidBus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, undone: bool
) -> None:
    """The next Save then finishes, or stops with a device error; it never reports success for a card that differs."""
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    last = old if undone else new
    last_backup = write_tree(tmp_path / 'last', last)
    disk = _FailingDisk(tmp_path / 'mirrors', monkeypatch)
    for fail_at in range(1, 200):
        mirror = reset_tree(tmp_path / 'mirrors', old)
        fw = SavingFirmware(old)
        hid_bus.firmware[b'dp20'] = fw
        disk.fail_at, disk.count = fail_at, 0
        if not _stops(mirror, backup):
            assert fail_at > 5
            return
        disk.fail_at = None
        try:
            _save(mirror, last_backup)
        except DeviceError:
            assert undone
            assert case != 'add_two'
        else:
            assert fw.sd.files == dict(last)
    pytest.fail('the Save never finished')


def _stops(mirror: Path, backup: Path) -> bool:
    text = ''
    try:
        _save(mirror, backup)
    except MirrorUpdateError as e:
        text = str(e)
    if text:
        assert 'in use by another program' in text
        assert str(mirror) in text
        assert 'press Save again' in text
    return bool(text)


def test_device_error_is_not_replaced(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """The mirror is marked before the request, so nothing can fail between the device's error and the dialog."""
    old, new = CASES['edit_two']
    fw = SavingFirmware(old)
    hid_bus.firmware[b'dp20'] = fw
    fw.status_override[14] = 1
    mirror = write_tree(tmp_path / 'mirror', old)
    with pytest.raises(DeviceError, match='status 1'):
        _save(mirror, write_tree(tmp_path / 'backup', new))
    assert read_tree(mirror) != dict(old)


@pytest.mark.parametrize('name', ['Etc...', 'Work..', 'A. .', 'One.'])
def test_listed_name_with_dots_at_the_end_connects_and_can_be_renamed(
    hid_bus: FakeHidBus, tmp_path: Path, name: str
) -> None:
    """B120: the walk sends the listed name. Windows cannot open a file in such a folder, so the mirror has it trimmed."""
    key = b'x' * 70
    fw = FakeFirmware(model=20)
    for path, content in {INFO: f'1 {name}\n'.encode(), f'profile_{name}/config.txt': b'z1 a\n'}.items():
        fw.sd.put(path, content)
    fw.sd.put(f'profile_{name}/key1.txt', key)
    folder = f'/profile_{name}'
    records = fw.sd.walk_records()
    fw.walk = [new_dir_record(folder), file_content_record('config.txt', b'z1 a\n'), records[2], eot_record()]
    hid_bus.add_device(b'dp20', fw)
    mirror = tmp_path / 'hid_dump'
    assert dp20_dumpsd.dump_sd(b'dp20', str(mirror), str(tmp_path / 'no_backups')) is True
    assert f'{folder}/key1.txt'.encode().hex() in ''.join(hid_bus.writes())
    tree = profile_store.load_tree(str(mirror), is_dir_for_dp24=False)
    assert [profile.name for profile in tree.profiles] == [name]
    assert tree.report.is_empty
    new = {INFO: b'1 Fixed\n', 'profile_Fixed/config.txt': b'z1 a\n', 'profile_Fixed/key1.txt': key}
    _save(mirror, write_tree(tmp_path / 'backup', new))
    assert fw.sd.files == new
