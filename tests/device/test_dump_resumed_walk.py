"""B107: a dump that starts where an aborted one stopped reads the card again from the start.

The 2020 keeps its place in the SD walk until the walk ends or the device
resets (dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``, ``sd_walk``). The
next ``DUMP_SD`` then goes on from there, and the folders before that place
are missing from the mirror.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from device.fake_hid import (
    DUMP_SD_ACK,
    DUMP_SD_EOT,
    DUMP_SD_NEW_DIR,
    FakeFirmware,
    FakeHidBus,
    FakeSdCard,
    file_content_record,
)
from device.goldens import local_tree
from dpconfig.adapters import dp20_dumpsd


DUMP_SD = 32
ACK = [4, DUMP_SD_ACK] + [0] * 62
TREE = {
    'profile_info.txt': b'1 Main\n2 Second\n3 Last one\n',
    'user_header.txt': b'DEFINE X 1\n',
    'profile_Main/config.txt': b'BG 0 0 0\n',
    'profile_Main/key1.dsb': bytes(150),
    'profile_Second/config.txt': b'BG 1 1 1\n',
    'profile_Last one/config.txt': b'BG 2 2 2\n',
}
# ACK; NEW_DIR, two files, ACK; twice NEW_DIR, one file, ACK; EOT.
FRESH_WALK_LENGTH = 12


class WalkingFirmware(FakeFirmware):
    """A 2020 whose walk position outlives the HID handle, like ``sd_walk_state``."""

    def __init__(self, files: Mapping[str, bytes], folders: Sequence[str]) -> None:
        super().__init__(model=20)
        self.sd = FakeSdCard(files)
        self.position = 0
        self.walks_ended = 0
        self.records = self._fresh_walk(folders)

    def _fresh_walk(self, folders: Sequence[str]) -> list[list[int]]:
        records = [ACK]
        for folder in folders:
            card = FakeSdCard({k: v for k, v in self.sd.files.items() if k.startswith(f'{folder}/')})
            records += [*card.walk_records()[:-1], ACK]
        return [*records, [4, DUMP_SD_EOT] + [0] * 62]

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        if packet[2] != DUMP_SD:
            return super().handle(packet)
        record = self.records[self.position]
        self.position = (self.position + 1) % len(self.records)
        self.walks_ended += self.position == 0
        return record


def _device(
    hid_bus: FakeHidBus, files: Mapping[str, bytes] = TREE, skip: frozenset[str] = frozenset()
) -> WalkingFirmware:
    folders = [f for f in ('profile_Main', 'profile_Second', 'profile_Last one') if f not in skip]
    fw = WalkingFirmware(files, folders)
    hid_bus.add_device(b'dp20', fw)
    return fw


def _dump(tmp_path: Path) -> bool:
    return dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'hid_dump'), str(tmp_path / 'backups'))


def _hex_tree(files: Mapping[str, bytes]) -> dict[str, str]:
    return {path: content.hex() for path, content in files.items()}


def test_fresh_walk_reads_the_card_once(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = _device(hid_bus)
    assert len(fw.records) == FRESH_WALK_LENGTH
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == _hex_tree(TREE)
    assert fw.walks_ended == 1


@pytest.mark.parametrize('position', range(1, FRESH_WALK_LENGTH))
def test_resumed_walk_still_mirrors_the_whole_card(hid_bus: FakeHidBus, tmp_path: Path, position: int) -> None:
    fw = _device(hid_bus)
    fw.position = position
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == _hex_tree(TREE)
    # Position 1 is the first folder's NEW_DIR: nothing was missed.
    assert fw.walks_ended == (1 if position == 1 else 2)
    assert fw.position == 0
    assert hid_bus.transcript[-1] == 'close dp20'


def test_dump_after_a_device_that_stopped_answering(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = _device(hid_bus)
    answered = fw.records
    fw.records = [*answered[:6], [4], *answered[7:]]
    assert _dump(tmp_path) is False
    fw.records = answered
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == _hex_tree(TREE)


def test_listed_profile_the_firmware_skips_costs_one_more_walk(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """``scan_profiles`` skips a folder without ``config.txt``; the second walk is taken as it is."""
    expected = {k: v for k, v in TREE.items() if not k.startswith('profile_Second/')}
    files = expected | {'profile_Second/key1.txt': b'STRING x'}
    fw = _device(hid_bus, files, skip=frozenset({'profile_Second'}))
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == _hex_tree(expected)
    assert fw.walks_ended == 2


@pytest.mark.parametrize('line', [b'32 Beyond\n', b'\n', b'no number\n'], ids=['over_31', 'blank', 'no_number'])
def test_line_the_firmware_ignores_is_not_expected(hid_bus: FakeHidBus, tmp_path: Path, line: bytes) -> None:
    fw = _device(hid_bus, TREE | {'profile_info.txt': TREE['profile_info.txt'] + line})
    assert _dump(tmp_path) is True
    assert fw.walks_ended == 1


def test_repeated_name_with_an_ignored_number_is_still_expected(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    files = TREE | {'profile_info.txt': TREE['profile_info.txt'] + b'40 Main\n'}
    fw = _device(hid_bus, files)
    fw.position = 5
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == _hex_tree(files)


def test_non_ascii_name_is_compared_byte_for_byte(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    files = {'profile_info.txt': '1 Caf\xe9\r\n'.encode(), 'profile_Caf\xc3\xa9/config.txt': b'BG 0 0 0\n'}
    fw = WalkingFirmware(files, ['profile_Caf\xc3\xa9'])
    hid_bus.add_device(b'dp20', fw)
    assert fw.records[1][1] == DUMP_SD_NEW_DIR
    assert _dump(tmp_path) is True
    assert fw.walks_ended == 1


def test_file_before_folder_on_both_walks_raises(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B49: the second walk starts at the beginning, so a file record first is a fault."""
    fw = _device(hid_bus)
    fw.records = [file_content_record('key1.txt', b'x'), *fw.records]
    with pytest.raises(OSError, match='SD walk sent a file before its folder'):
        _dump(tmp_path)
    assert fw.walks_ended == 2
    assert hid_bus.transcript[-1] == 'close dp20'
