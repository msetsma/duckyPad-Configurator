"""B102: a READ_FILE reply that reports a failure ends the 2020 dump instead of passing for end of file.

Reply byte 1 is the FatFs ``f_read`` result and byte 2 the chunk length. A
failed read can still carry the bytes read before the failure. BUSY is
``[4, 0, 2, 0, ...]``: the same report as a chunk of two NUL bytes.
"""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard
from device.goldens import local_tree
from dpconfig.adapters import dp20_dumpsd
from dpconfig.domain.domain_errors import DeviceBusyError, DeviceReplyError


READ_FILE = 11
FR_DISK_ERR = 1
FR_INT_ERR = 2
FR_INVALID_OBJECT = 9
KEY_PATH = 'profile_Main/key1.dsb'
TREE = {
    'profile_info.txt': b'1 Main\n' * 20,
    'user_header.txt': b'DEFINE X 1\n' * 10,
    'profile_Main/config.txt': b'BG 0 0 0\n',
    KEY_PATH: bytes(range(1, 151)),
}
BUSY = [4, 0, 2] + [0] * 61


def _chunk(data: bytes, result: int = 0) -> list[int]:
    return [4, result, len(data), *data] + [0] * (61 - len(data))


@pytest.fixture
def dp20(hid_bus: FakeHidBus) -> FakeFirmware:
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard(TREE)
    return fw


def _replace_reads(fw: FakeFirmware, replies: Mapping[int, Sequence[int]]) -> None:
    """Answer the n-th READ_FILE (from 0) with ``replies[n]``, without running it."""
    original: Callable[[Sequence[int]], list[int] | None] = fw.handle
    reads: list[int] = []

    def handle(packet: Sequence[int]) -> list[int] | None:
        if packet[2] != READ_FILE:
            return original(packet)
        reads.append(1)
        reply = replies.get(len(reads) - 1)
        return original(packet) if reply is None else list(reply)

    vars(fw)['handle'] = handle


def _dump(tmp_path: Path) -> bool:
    return dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'hid_dump'), str(tmp_path / 'backups'))


def _read_key(hid_bus: FakeHidBus) -> bytes:
    dev = hid_bus.device()
    dev.open_path(b'dp20')
    return dp20_dumpsd.hid_dump_file(KEY_PATH, dev)


@pytest.mark.parametrize('result', [FR_DISK_ERR, FR_INT_ERR, FR_INVALID_OBJECT])
@pytest.mark.parametrize('data', [b'', b'partial'], ids=['no_bytes', 'some_bytes'])
@pytest.mark.parametrize('failing_read', [0, 1], ids=['first_read', 'later_read'])
def test_failed_read_raises(
    hid_bus: FakeHidBus, dp20: FakeFirmware, result: int, data: bytes, failing_read: int
) -> None:
    _replace_reads(dp20, {failing_read: _chunk(data, result)})
    with pytest.raises(DeviceReplyError, match=rf'could not read profile_Main/key1\.dsb .*\(error {result}\)'):
        _read_key(hid_bus)


# Reads per file, EOF included: key1.dsb 0-3, profile_info.txt 4-7, user_header.txt 8-10.
@pytest.mark.parametrize(('failing_read', 'missing'), [(1, KEY_PATH), (5, 'profile_info.txt'), (9, 'user_header.txt')])
def test_failed_read_leaves_no_partial_file_and_closes(
    hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path, failing_read: int, missing: str
) -> None:
    """Every file in the mirror is complete, and nothing reaches the backups the MD5 cache is built from."""
    _replace_reads(dp20, {failing_read: _chunk(b'', FR_DISK_ERR)})
    with pytest.raises(DeviceReplyError, match=missing):
        _dump(tmp_path)
    mirror = local_tree(tmp_path / 'hid_dump')
    assert missing not in mirror
    assert mirror == {path: TREE[path].hex() for path in mirror}
    assert local_tree(tmp_path / 'backups') == {}
    assert hid_bus.transcript[-1] == 'close dp20'


def test_next_dump_after_a_failed_one_is_complete(dp20: FakeFirmware, tmp_path: Path) -> None:
    _replace_reads(dp20, {1: _chunk(b'', FR_DISK_ERR)})
    with pytest.raises(DeviceReplyError):
        _dump(tmp_path)
    dp20.walk = None
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == {path: content.hex() for path, content in TREE.items()}


# key1.dsb is three data chunks (60, 60, 30 bytes); [3] is one BUSY between the short last chunk and EOF.
@pytest.mark.parametrize('busy_reads', [[0], [1], [0, 1], [3], [3, 4]], ids=str)
def test_busy_reply_is_not_file_data(hid_bus: FakeHidBus, dp20: FakeFirmware, busy_reads: list[int]) -> None:
    _replace_reads(dp20, dict.fromkeys(busy_reads, BUSY))
    with pytest.raises(DeviceBusyError, match=r'busy .* while reading profile_Main/key1\.dsb'):
        _read_key(hid_bus)


@pytest.mark.parametrize('size', [2, 61, 63, 122, 124])
def test_files_that_end_in_nul_bytes_still_read(hid_bus: FakeHidBus, dp20: FakeFirmware, size: int) -> None:
    """The firmware's 61-byte chunks; 2, 63 and 124 bytes end in a chunk that looks like BUSY."""
    content = bytes(size)
    chunks = [content[start : start + 61] for start in range(0, size, 61)]
    _replace_reads(dp20, {index: _chunk(chunk) for index, chunk in enumerate([*chunks, b''])})
    assert _read_key(hid_bus) == content


def test_reply_shorter_than_its_chunk_raises(hid_bus: FakeHidBus, dp20: FakeFirmware) -> None:
    dp20.reply_length[READ_FILE] = 10
    with pytest.raises(DeviceReplyError, match='incomplete reply'):
        _read_key(hid_bus)
