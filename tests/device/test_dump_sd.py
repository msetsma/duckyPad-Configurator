"""dp20_dumpsd: the 2020 SD walk (DUMP_SD), file reads, and the MD5 backup cache."""

from pathlib import Path

import pytest

import dp20_dumpsd
from device.conftest import UiRecorder
from device.fake_hid import (
    FakeFirmware,
    FakeHidBus,
    FakeSdCard,
    eot_record,
    file_content_record,
    file_md5_record,
    new_dir_record,
)
from device.goldens import assert_golden, local_tree


CACHED = bytes(range(100))
OPEN_FOR_READING = 33
SD_TREE = {
    'profile_info.txt': b'1 Main\n2 Second\n',
    'user_header.txt': b'DEFINE X 1\n',
    'profile_1/config.txt': b'BG 0 0 0\n',
    'profile_1/key1.txt': b'STRING hi\n',
    'profile_1/key1.dsb': CACHED,
    'profile_1/key2.txt': b'STRING ' + b'a' * 63,
    'profile_2/key1.txt': bytes((i * 3) % 256 for i in range(130)),
}


@pytest.fixture
def dp20(hid_bus: FakeHidBus) -> FakeFirmware:
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard(SD_TREE)
    return fw


@pytest.fixture
def backups(tmp_path: Path) -> Path:
    root = tmp_path / 'profile_backups'
    cached = root / 'duckyPad_backup_2025-01-01T00-00-00' / 'profile_9' / 'other_name.dsb'
    cached.parent.mkdir(parents=True)
    cached.write_bytes(CACHED)
    return root


def _dump(tmp_path: Path, backups: Path, ui: UiRecorder | None = None) -> bool:
    return dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'hid_dump'), str(backups), ui.progress if ui else None)


def test_dump_sd_scenario(
    hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path, backups: Path, ui: UiRecorder
) -> None:
    stale = tmp_path / 'hid_dump' / 'stale.txt'
    stale.parent.mkdir()
    stale.write_bytes(b'old')
    assert _dump(tmp_path, backups, ui) is True
    tree = local_tree(tmp_path / 'hid_dump')
    assert_golden('dump_sd_scenario', {'transcript': hid_bus.transcript, 'ui': ui.messages, 'local_tree': tree})
    # The dump folder is wiped first.
    assert 'stale.txt' not in tree
    # Cache hit: key1.dsb is copied from the backup and never read over HID.
    assert tree['profile_1/key1.dsb'] == CACHED.hex()
    assert not any(bytes.fromhex(p)[3:].startswith(b'profile_1/key1.dsb') for p in hid_bus.writes())
    # B15 (fixed in step 5): the walk never covers root files, so user_header.txt is fetched by name.
    assert tree['user_header.txt'] == SD_TREE['user_header.txt'].hex()
    assert tree['profile_info.txt'] == SD_TREE['profile_info.txt'].hex()


def test_dump_without_cache_reads_every_md5_file(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    empty = tmp_path / 'no_backups'
    assert _dump(tmp_path, empty) is True
    assert empty.is_dir()  # get_md5_dict creates the folder
    fetched = sorted(
        bytes(bytes.fromhex(p)[3:]).split(b'\0')[0].decode() for p in hid_bus.writes() if bytes.fromhex(p)[2] == 33
    )
    assert fetched == [
        '/profile_info.txt',
        '/user_header.txt',
        'profile_1/key1.dsb',
        'profile_1/key2.txt',
        'profile_2/key1.txt',
    ]


def test_card_without_user_header_skips_it(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    # B15: the open answers FR_NO_FILE (4); the dump goes on without the file.
    dp20.sd.files.pop('user_header.txt')
    assert _dump(tmp_path, tmp_path / 'b') is True
    assert 'user_header.txt' not in local_tree(tmp_path / 'hid_dump')
    assert hid_bus.transcript[-1] == 'close dp20'


def test_user_header_open_error_raises(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    # Any other open failure (not 'no file' or 'no path') still stops the dump.
    dp20.walk = [eot_record()]
    original = dp20.handle
    opens: list[int] = []

    def fail_second_open(packet: list[int]) -> list[int] | None:
        if packet[2] == OPEN_FOR_READING:
            opens.append(1)
            if len(opens) == 2:
                return [4, 0, 1] + [0] * 61
        return original(packet)

    monkey = vars(dp20)
    monkey['handle'] = fail_second_open
    with pytest.raises(OSError, match='HID open file for read failed'):
        _dump(tmp_path, tmp_path / 'b')
    assert hid_bus.transcript[-1] == 'close dp20'


def test_ack_is_resent_and_names_decode_latin1(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.walk = [
        [4, 0] + [0] * 62,
        new_dir_record('profile_\xe9'),
        [4, 0] + [0] * 62,
        file_content_record('k\xe91.txt', b'abc'),
        eot_record(),
    ]
    assert _dump(tmp_path, tmp_path / 'b') is True
    tree = local_tree(tmp_path / 'hid_dump')
    assert tree == {
        'profile_\xe9/k\xe91.txt': b'abc'.hex(),
        'profile_info.txt': SD_TREE['profile_info.txt'].hex(),
        'user_header.txt': SD_TREE['user_header.txt'].hex(),
    }
    assert [bytes.fromhex(p)[2] for p in hid_bus.writes()][:5] == [32] * 5


def test_unknown_op_type_is_ignored(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.walk = [[4, 9, 1, 2, 3] + [0] * 59, eot_record()]
    assert _dump(tmp_path, tmp_path / 'b') is True
    assert local_tree(tmp_path / 'hid_dump') == {
        'profile_info.txt': SD_TREE['profile_info.txt'].hex(),
        'user_header.txt': SD_TREE['user_header.txt'].hex(),
    }


def test_short_reply_returns_false_and_closes(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.reply_length[32] = 0
    assert _dump(tmp_path, tmp_path / 'b') is False
    assert hid_bus.transcript[-1] == 'close dp20'


@pytest.mark.parametrize(
    'record', [file_content_record('key1.txt', b'x'), file_md5_record('key1.txt', b'z' * 70)], ids=['content', 'md5']
)
def test_file_before_new_dir_raises(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path, record: list[int]) -> None:
    # B49 (fixed in step 5): a file record before any NEW_DIR raises a clear error
    # (it used to crash on None.lstrip or open 'None/key1.txt'); the handle is closed.
    dp20.walk = [record, eot_record()]
    with pytest.raises(OSError, match='SD walk sent a file before its folder'):
        _dump(tmp_path, tmp_path / 'b')
    assert hid_bus.transcript[-1] == 'close dp20'


def test_open_for_read_failure_raises(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.status_override[OPEN_FOR_READING] = 1
    with pytest.raises(OSError, match='HID open file for read failed'):
        _dump(tmp_path, tmp_path / 'b')
    # Step 5: the handle is closed when a read fails (it used to leak).
    assert hid_bus.transcript[-1] == 'close dp20'


def test_silent_device_during_walk_returns_false(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    # B11 (device part, fixed in step 5): the read times out instead of hanging.
    dp20.walk = []
    vars(dp20)['handle'] = lambda packet: None
    assert _dump(tmp_path, tmp_path / 'b') is False
    assert hid_bus.transcript[-2:] == ['read timeout', 'close dp20']


def test_missing_nul_in_dir_name_raises(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.walk = [[4, 1] + [0x41] * 62]
    with pytest.raises(ValueError, match='not in list'):
        _dump(tmp_path, tmp_path / 'b')


def test_hid_dump_file_chunks_and_limit(hid_bus: FakeHidBus, dp20: FakeFirmware) -> None:
    dev = hid_bus.device()
    dev.open_path(b'dp20')
    assert dp20_dumpsd.hid_dump_file('profile_2/key1.txt', dev) == SD_TREE['profile_2/key1.txt']
    assert_golden('hid_dump_file_130', hid_bus.transcript)
    with pytest.raises(OSError, match='SD file path too long'):
        dp20_dumpsd.hid_dump_file('/' + 'p' * 55, dev)
    # Exactly 55 characters is allowed (and here fails only because the file is missing).
    with pytest.raises(OSError, match='open file for read failed'):
        dp20_dumpsd.hid_dump_file('/' + 'p' * 54, dev)


def test_save_to_file_strips_leading_separators(tmp_path: Path) -> None:
    dp20_dumpsd.save_to_file('\\/profile_1', str(tmp_path), 'k.txt', b'\x00\xff')
    dp20_dumpsd.save_to_file('', str(tmp_path), 'root.txt', b'r')
    assert local_tree(tmp_path) == {'profile_1/k.txt': '00ff', 'root.txt': '72'}
    assert dp20_dumpsd.read_binary_file(tmp_path / 'root.txt') == b'r'


def test_walk_constants() -> None:
    ops = (dp20_dumpsd.SD_WALK_OP_ACK, dp20_dumpsd.SD_WALK_OP_NEW_DIR, dp20_dumpsd.SD_WALK_OP_FILE_CONTENT)
    assert (*ops, dp20_dumpsd.SD_WALK_OP_FILE_MD5, dp20_dumpsd.SD_WALK_OP_EOT) == (0, 1, 2, 3, 4)
    assert dp20_dumpsd.SD_WALK_OP_TYPE_INDEX == 1
