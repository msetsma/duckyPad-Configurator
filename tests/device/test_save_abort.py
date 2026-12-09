"""B113 and B114: a 2020 Save that stops at any HID request, then a restart and a Connect, or a second Save.

The firmware model follows dekuNukem/duckyPad ``46dffb33`` (``firmware/evo/Src``):
``scan_profiles`` runs only at start and lists a profile when its
``config.txt`` exists; a file opened for writing is empty until it is closed;
``CREATE_DIR`` answers ERROR for every ``f_mkdir`` failure, an existing folder
included; opening a missing file tells a missing folder (5) from a missing file (4).
"""

import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from sync.abort_cases import CASES, INFO, assert_whole_profiles, read_tree, write_tree

from device.fake_hid import FakeHidBus, FakeSdCard
from device.test_dump_resumed_walk import DUMP_SD, WalkingFirmware
from dpconfig.adapters import dp20_dumpsd, sync_exec
from dpconfig.domain.domain_errors import DeviceError, DeviceReplyError, DeviceUnreachableError, FolderTakenError
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.sync_plan import DirDiff, TreeScan, pair_renamed_dirs, plan_sync_ops
from dpconfig.service_layer import file_sync


pytestmark = pytest.mark.slow


READ_FILE = 11
OPEN_WRITE = 14
DELETE_FILE = 17
CREATE_DIR = 18
DELETE_DIR = 19
OPEN_READ = 33
STATE = 'state_dpp.sps'


class SavingFirmware(WalkingFirmware):
    """A 2020 that stops answering after ``budget`` requests, until ``restart``."""

    def __init__(self, files: Mapping[str, bytes]) -> None:
        super().__init__(files, [])
        self.budget: int | None = None
        self.handled = 0
        self.is_last_run = False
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
        """With ``is_last_run`` the request that gets no answer is still run."""
        if self.handled != self.budget:
            self.handled += 1
            return self._run(packet)
        if self.is_last_run:
            self._run(packet)
        return None

    def _run(self, packet: Sequence[int]) -> list[int] | None:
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


def _with_states(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """``files`` and a ``state_dpp.sps`` in each profile folder, which the walk and the mirror do not show."""
    folders = {path.partition('/')[0] for path in files if '/' in path}
    return {**files, **{f'{folder}/{STATE}': b'DP' for folder in folders}}


def _stale_states(hid_bus: FakeHidBus, fw: SavingFirmware) -> list[str]:
    """B104: the state files left in folders where a request changed another file."""
    packets = [bytes.fromhex(packet) for packet in hid_bus.writes()]
    changed = [p[3:].split(b'\0')[0].decode().strip('/') for p in packets if p[2] in {OPEN_WRITE, DELETE_FILE}]
    folders = {path.partition('/')[0] for path in changed if '/' in path and not path.endswith(STATE)}
    return [path for path in fw.sd.files if path.endswith(STATE) and path.partition('/')[0] in folders]


def _without_states(fw: SavingFirmware) -> dict[str, bytes]:
    return {path: content for path, content in fw.sd.files.items() if not path.endswith(STATE)}


def _request_count(hid_bus: FakeHidBus, case: str, tmp_path: Path) -> int:
    old, new = CASES[case]
    fw = SavingFirmware(_with_states(old))
    hid_bus.firmware[b'dp20'] = fw
    _save(write_tree(tmp_path / 'full' / 'mirror', old), write_tree(tmp_path / 'full' / 'backup', new))
    assert _without_states(fw) == dict(new)
    assert _stale_states(hid_bus, fw) == []
    return fw.handled


@pytest.mark.parametrize('case', CASES)
def test_save_stopped_at_any_request_then_restart(hid_bus: FakeHidBus, tmp_path: Path, case: str) -> None:
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    for budget in range(_request_count(hid_bus, case, tmp_path)):
        fw = SavingFirmware(old)
        hid_bus.firmware[b'dp20'] = fw
        fw.budget = budget
        with pytest.raises(DeviceError):
            _save(write_tree(tmp_path / f'old{budget}', old), backup)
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
    """B113, and B119: the second Save also removes a folder that the first one removed."""
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    for budget in range(_request_count(hid_bus, case, tmp_path)):
        fw = SavingFirmware(_with_states(old))
        hid_bus.firmware[b'dp20'] = fw
        hid_bus.transcript.clear()
        fw.budget = budget
        mirror = write_tree(tmp_path / f'old{budget}', old)
        with pytest.raises(DeviceError):
            _save(mirror, backup)
        fw.budget = None
        _save(mirror, backup)
        assert _without_states(fw) == dict(new)
        assert _stale_states(hid_bus, fw) == []
        assert read_tree(mirror) == dict(new)


@pytest.mark.parametrize('dropped', ['//', '/key2.'], ids=['undone', 'undone_without_key2'])
@pytest.mark.parametrize('is_last_run', [False, True], ids=['not_run', 'answer_lost'])
@pytest.mark.parametrize('case', CASES)
def test_undone_edit_after_a_stopped_save(
    hid_bus: FakeHidBus, tmp_path: Path, case: str, is_last_run: bool, dropped: str
) -> None:
    """B119: the mirror follows the card, so the old profiles are written back, or Save stops with an error.

    It never reports success for a card that differs: the second Save sees a folder
    that is gone, and files the first one changed. Only the delete whose answer was
    lost leaves a doubt; writing into a folder that is gone fails on the card. Without
    key 2 the second Save also deletes files that a folder delete may have left.
    """
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    last = {path: content for path, content in old.items() if dropped not in path}
    undone = write_tree(tmp_path / 'undone', last)
    for budget in range(_request_count(hid_bus, case, tmp_path)):
        fw = SavingFirmware(_with_states(old))
        hid_bus.firmware[b'dp20'] = fw
        hid_bus.transcript.clear()
        fw.budget, fw.is_last_run = budget, is_last_run
        mirror = write_tree(tmp_path / f'old{budget}', old)
        with pytest.raises(DeviceError):
            _save(mirror, backup)
        fw.budget = None
        stopped_in_rmdir = bytes.fromhex(hid_bus.writes()[-1])[2] == DELETE_DIR
        try:
            _save(mirror, undone)
        except DeviceReplyError:
            assert stopped_in_rmdir
            assert is_last_run
            assert fw.sd.files[INFO] in {old[INFO], new[INFO]}
        else:
            assert _without_states(fw) == last
            assert _stale_states(hid_bus, fw) == []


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
    with pytest.raises(FolderTakenError, match='already has a folder /profile_New'):
        _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))
    assert fw.sd.files == card.files
    assert hid_bus.transcript[-1] == 'close dp20'


_NO_SUCH_FOLDER = pytest.mark.skipif(sys.platform == 'win32', reason='Windows cannot open files in such a folder')


def _rename_ops(mirror: Path, backup: Path, old_name: str, new_name: str) -> list[DpFileOp]:
    """The plan of a rename, from a hand-built scan: Windows cannot hold a folder name that ends in a dot."""

    def diff(sub_dirs: tuple[str, str], **names: tuple[str, ...]) -> DirDiff:
        fields = ('files_to_add', 'files_to_delete', 'dirs_to_create', 'dirs_to_delete', 'dir_in_both_not_checked')
        return DirDiff(
            orig_path=str(mirror / sub_dirs[0]),
            new_path=str(backup / sub_dirs[1]),
            **{name: names.get(name, ()) for name in fields},
        )

    top = diff(
        ('', ''), files_to_add=(INFO,), files_to_delete=(INFO,), dirs_to_create=(new_name,), dirs_to_delete=(old_name,)
    )
    paired, renamed = pair_renamed_dirs(top, frozenset())
    assert renamed == {old_name: new_name}
    return plan_sync_ops(
        TreeScan(
            top=paired,
            kept_dirs={old_name: diff((old_name, new_name), files_to_add=('key1.txt',), files_to_delete=('key1.txt',))},
            unfinished_dirs=frozenset(),
            new_dir_files={},
            device_dirs={},
            protected=frozenset(),
        )
    )


@pytest.mark.parametrize(
    ('old_name', 'new_name'),
    [
        ('Work', 'Work.'),
        ('Work.', 'Work'),
        pytest.param('Work .', 'Work', marks=_NO_SUCH_FOLDER),
        pytest.param('Work', 'Work ', marks=_NO_SUCH_FOLDER),
    ],
)
def test_rename_by_a_trailing_dot_updates_the_one_folder_on_the_card(
    hid_bus: FakeHidBus, tmp_path: Path, old_name: str, new_name: str
) -> None:
    """B120: FatFs drops dots and spaces after a name, so the new name is the old folder: no create, no delete."""
    old = {INFO: f'1 {old_name}\n'.encode(), f'profile_{old_name}/key1.txt': b'STRING a'}
    new = {INFO: f'1 {new_name}\n'.encode(), f'profile_{new_name}/key1.txt': b'STRING b'}
    fw = SavingFirmware(old)
    hid_bus.add_device(b'dp20', fw)
    mirror, backup = write_tree(tmp_path / 'mirror', old), write_tree(tmp_path / 'backup', new)
    ops = _rename_ops(mirror, backup, f'profile_{old_name}', f'profile_{new_name}')
    sync_exec.apply_ops_hid(b'dp20', ops)
    assert fw.sd.files == {INFO: new[INFO], 'profile_Work/key1.txt': b'STRING b'}
    assert not {CREATE_DIR, DELETE_DIR} & {bytes.fromhex(packet)[2] for packet in hid_bus.writes()}


@pytest.mark.parametrize('in_mirror', [True, False], ids=['mirror_holds_it', 'plan_deletes_in_it'])
def test_folder_that_is_live_under_another_spelling_is_not_reused(
    hid_bus: FakeHidBus, tmp_path: Path, in_mirror: bool
) -> None:
    fw = SavingFirmware({**OLD, 'profile_new/config.txt': b'z1 a\n'})
    fw.sd.dirs.add('profile_New')  # One folder on a FAT card, whatever the case.
    hid_bus.add_device(b'dp20', fw)
    mirror = write_tree(tmp_path / 'mirror', {**OLD, **({'profile_new/key1.txt': b''} if in_mirror else {})})
    create = DpFileOp(action=FileAction.MKDIR, local_dir='', source_parent=str(mirror), source_path='profile_New')
    delete = replace(create, action=FileAction.DELETE_FILE, local_dir='profile_new', source_path='key1.txt')
    before = dict(fw.sd.files)
    with pytest.raises(DeviceReplyError, match='while creating folder /profile_New'):
        sync_exec.apply_ops_hid(b'dp20', [create] if in_mirror else [create, delete])
    assert fw.sd.files == before


def test_cable_pulled_while_the_folder_is_checked(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B152: the error names the lost connection, not the ``CREATE_DIR`` that started the check."""
    fw = SavingFirmware({**OLD, 'profile_New/config.txt': b'z1 a\n'})
    fw.sd.dirs.add('profile_New')
    hid_bus.add_device(b'dp20', fw)
    answer = fw.handle

    def handle(packet: Sequence[int]) -> list[int] | None:
        if packet[2] == READ_FILE:
            raise OSError('read error')
        return answer(packet)

    vars(fw)['handle'] = handle
    with pytest.raises(DeviceUnreachableError, match='read error'):
        _save(write_tree(tmp_path / 'mirror', OLD), write_tree(tmp_path / 'backup', NEW))


def test_unreadable_mirror_stops_the_save(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = SavingFirmware(OLD)
    fw.sd.dirs.add('profile_New')
    hid_bus.add_device(b'dp20', fw)
    gone = str(tmp_path / 'gone')
    create = DpFileOp(action=FileAction.MKDIR, local_dir='', source_parent=gone, source_path='profile_New')
    with pytest.raises(DeviceReplyError, match='while creating folder /profile_New'):
        sync_exec.apply_ops_hid(b'dp20', [create])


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


GONE = {INFO: b'1 One\n2 Gone\n', 'profile_Gone/config.txt': b'z1 a\n'}


def _remove_gone(hid_bus: FakeHidBus, tmp_path: Path, fw: SavingFirmware) -> None:
    hid_bus.add_device(b'dp20', fw)
    _save(write_tree(tmp_path / 'mirror', GONE), write_tree(tmp_path / 'backup', OLD))


def test_folder_that_is_gone_already_does_not_stop_the_save(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B119: a Save that stopped after ``DELETE_DIR`` can be tried again without a Connect."""
    fw = SavingFirmware(OLD)
    _remove_gone(hid_bus, tmp_path, fw)
    assert fw.sd.files == OLD


@pytest.mark.parametrize('with_config', [True, False], ids=['with_config', 'config_deleted_already'])
def test_folder_that_cannot_be_deleted_stops_the_save(hid_bus: FakeHidBus, tmp_path: Path, with_config: bool) -> None:
    """B119: ``DELETE_DIR`` may fail half way; then the folder, empty or not, is still there."""
    fw = SavingFirmware(GONE)
    if not with_config:
        fw.sd.remove_file('profile_Gone/config.txt')
    fw.status_override[DELETE_DIR] = 1
    with pytest.raises(DeviceReplyError, match=r'status 1\) while deleting folder /profile_Gone'):
        _remove_gone(hid_bus, tmp_path, fw)
    assert 'profile_Gone' in fw.sd.dirs
    assert hid_bus.transcript[-1] == 'close dp20'


@pytest.mark.parametrize('status', [status for status in range(1, 20) if status != 5])
def test_only_no_path_proves_that_a_folder_is_gone(hid_bus: FakeHidBus, tmp_path: Path, status: int) -> None:
    """B119: a busy device (2) or any other FatFs result says nothing about the folder."""
    fw = SavingFirmware(OLD)
    fw.status_override[OPEN_READ] = status
    with pytest.raises(DeviceReplyError, match=r'status 1\) while deleting folder /profile_Gone'):
        _remove_gone(hid_bus, tmp_path, fw)


def test_path_the_firmware_would_cut_proves_nothing(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    hid_bus.add_device(b'dp20', SavingFirmware(OLD))
    name = 'profile_' + 'x' * 40
    rmdir = DpFileOp(action=FileAction.RMDIR, local_dir='', source_parent=str(tmp_path), source_path=name)
    with pytest.raises(DeviceReplyError, match='while deleting folder'):
        sync_exec.apply_ops_hid(b'dp20', [rmdir])
    assert len(hid_bus.writes()) == 1
