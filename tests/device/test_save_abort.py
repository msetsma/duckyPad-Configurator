"""B113 and B114: a 2020 Save that stops at any HID request, then a restart and a Connect, or a second Save.

The firmware model follows dekuNukem/duckyPad ``46dffb33`` (``firmware/evo/Src``):
``scan_profiles`` runs only at start and lists a profile when its
``config.txt`` exists; a file opened for writing is empty until it is closed;
``CREATE_DIR`` answers ERROR for every ``f_mkdir`` failure, an existing folder
included; opening a missing file tells a missing folder (5) from a missing file (4).
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from sync.abort_cases import CASES, INFO, assert_whole_profiles, read_tree, write_tree

from device.fake_hid import FakeHidBus, FakeSdCard
from device.test_dump_resumed_walk import DUMP_SD, WalkingFirmware
from dpconfig.adapters import dp20_dumpsd
from dpconfig.domain.domain_errors import DeviceError, DeviceReplyError
from dpconfig.service_layer import file_sync


OPEN_WRITE = 14
CREATE_DIR = 18
OPEN_READ = 33


class SavingFirmware(WalkingFirmware):
    """A 2020 that stops answering after ``budget`` requests, until ``restart``."""

    def __init__(self, files: Mapping[str, bytes]) -> None:
        super().__init__(files, [])
        self.budget: int | None = None
        self.handled = 0
        self.folders: list[str] = []
        self.restart()

    def restart(self) -> None:
        """``scan_profiles``: the profiles of ``profile_info.txt`` that have a ``config.txt``."""
        self._writing = None
        self.budget = None
        self.handled = self.position = 0
        names = [line.split(b' ', 1)[1].decode() for line in self.sd.files[INFO].splitlines()]
        self.folders = [f'profile_{name}' for name in names if f'profile_{name}/config.txt' in self.sd.files]

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        if self.handled == self.budget:
            return None
        self.handled += 1
        if packet[2] == DUMP_SD and self.position == 0:
            self.records = self._fresh_walk(self.folders)
        if packet[2] == OPEN_READ and self._writing is not None:
            self._close_file(packet)
        reply = super().handle(packet)
        if packet[2] == OPEN_WRITE and self._writing is not None:
            self.sd.put(self._writing[0], b'')
        return reply


def _connect(fw: SavingFirmware, tmp_path: Path) -> Path:
    mirror = tmp_path / 'hid_dump'
    assert dp20_dumpsd.dump_sd(b'dp20', str(mirror), str(tmp_path / 'no_backups')) is True
    assert fw.position == 0
    return mirror


def _save(mirror: Path, backup: Path) -> None:
    file_sync.duckypad_file_sync_hid(b'dp20', str(mirror), str(backup))


def _walked(mirror: Path) -> dict[str, dict[str, bytes]]:
    files = read_tree(mirror)
    return {
        folder.name.removeprefix('profile_'): {k: v for k, v in files.items() if k.startswith(f'{folder.name}/')}
        for folder in mirror.iterdir()
        if folder.is_dir()
    }


def _request_count(hid_bus: FakeHidBus, case: str, tmp_path: Path) -> int:
    old, new = CASES[case]
    fw = SavingFirmware(old)
    hid_bus.firmware[b'dp20'] = fw
    _save(write_tree(tmp_path / 'full' / 'mirror', old), write_tree(tmp_path / 'full' / 'backup', new))
    assert fw.sd.files == dict(new)
    return fw.handled


@pytest.mark.parametrize('case', CASES)
def test_save_stopped_at_any_request_then_restart(hid_bus: FakeHidBus, tmp_path: Path, case: str) -> None:
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    old_mirror = write_tree(tmp_path / 'old_mirror', old)
    for budget in range(_request_count(hid_bus, case, tmp_path)):
        fw = SavingFirmware(old)
        hid_bus.firmware[b'dp20'] = fw
        fw.budget = budget
        with pytest.raises(DeviceError):
            _save(old_mirror, backup)
        if not fw.sd.files[INFO]:
            continue  # It stopped inside profile_info.txt: the firmware has no profile at all, in every order.
        fw.restart()
        mirror = _connect(fw, tmp_path)
        assert_whole_profiles(case, (mirror / INFO).read_bytes(), _walked(mirror))
        # The same edits made again: the new folders may be on the card already (B113).
        _save(mirror, backup)
        assert new.items() <= fw.sd.files.items()
        fw.restart()
        assert read_tree(_connect(fw, tmp_path)) == dict(new)


@pytest.mark.parametrize('case', CASES)
def test_second_save_without_a_connect(hid_bus: FakeHidBus, tmp_path: Path, case: str) -> None:
    """B113. Not after a folder removal: the second Save's ``rmdir`` then fails (B119)."""
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    old_mirror = write_tree(tmp_path / 'old_mirror', old)
    for budget in range(_request_count(hid_bus, case, tmp_path)):
        fw = SavingFirmware(old)
        hid_bus.firmware[b'dp20'] = fw
        fw.budget = budget
        with pytest.raises(DeviceError):
            _save(old_mirror, backup)
        fw.budget = None
        if not {path.partition('/')[0] for path in old if '/' in path} <= fw.sd.dirs:
            continue
        _save(old_mirror, backup)
        assert fw.sd.files == dict(new)


NEW = {INFO: b'1 One\n2 New\n', 'profile_New/config.txt': b'z1 a\n', 'profile_New/key1.txt': b'STRING new'}
OLD = {INFO: b'1 One\n'}


def _save_over(hid_bus: FakeHidBus, tmp_path: Path, leftover: Mapping[str, bytes]) -> SavingFirmware:
    """Save ``NEW`` to a card that holds ``leftover`` in a folder the mirror does not have."""
    fw = SavingFirmware({**OLD, **leftover})
    hid_bus.add_device(b'dp20', fw)
    fw.sd.dirs.add('profile_New')
    _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))
    return fw


@pytest.mark.parametrize(
    'leftover',
    [
        {},
        {'profile_New/key1.txt': b'half'},
        {'profile_New/config.txt': b''},
        {'profile_New/config.txt': b'z1 '},
        {'profile_New/config.txt': b'z1 a\n', 'profile_New/key1.txt': b'STRING new'},
        {'profile_New/state_dpp.sps': b'DP'},
    ],
    ids=['empty', 'no_config', 'torn_config', 'half_config', 'same_profile', 'state_file'],
)
def test_leftover_of_a_stopped_save_is_completed(
    hid_bus: FakeHidBus, tmp_path: Path, leftover: Mapping[str, bytes]
) -> None:
    assert _save_over(hid_bus, tmp_path, leftover).sd.files == NEW


@pytest.mark.parametrize(
    'leftover',
    [
        {'profile_New/config.txt': b'z1 b\n', 'profile_New/key1.txt': b'STRING other'},
        {'profile_New/config.txt': b'z1 a\nz2 b\n'},
        {'profile_New/key2.txt': b'STRING keep'},
        {'profile_New/key2.dsb': b'old macro'},
        {'profile_New/key1-release.dsb': b'old macro'},
        {'profile_New/key68-release.txt': b'STRING keep'},
    ],
    ids=['other_config', 'longer_config', 'other_key', 'other_macro', 'release_macro', 'last_key'],
)
def test_folder_with_anything_else_is_not_written(
    hid_bus: FakeHidBus, tmp_path: Path, leftover: Mapping[str, bytes]
) -> None:
    card = FakeSdCard({**OLD, **leftover})
    fw = SavingFirmware(card.files)
    hid_bus.add_device(b'dp20', fw)
    with pytest.raises(DeviceReplyError, match=r'already has a folder /profile_New(?s:.*)another name'):
        _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))
    assert fw.sd.files == card.files
    assert hid_bus.transcript[-1] == 'close dp20'


def test_real_create_failure_still_stops_the_save(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = SavingFirmware(OLD)
    fw.status_override[CREATE_DIR] = 1
    hid_bus.add_device(b'dp20', fw)
    with pytest.raises(DeviceReplyError, match=r'status 1\) while creating folder /profile_New'):
        _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))
    assert fw.sd.files == OLD


@pytest.mark.parametrize('status', [1, 2, 3], ids=['disk_error', 'busy_or_internal', 'not_ready'])
def test_failed_check_of_the_folder_stops_the_save(hid_bus: FakeHidBus, tmp_path: Path, status: int) -> None:
    fw = SavingFirmware(OLD)
    fw.status_override = {CREATE_DIR: 1, OPEN_READ: status}
    hid_bus.add_device(b'dp20', fw)
    with pytest.raises(DeviceReplyError, match=r'status 1\) while creating folder /profile_New'):
        _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))
    assert fw.sd.files == OLD
