"""hid_op HID file operations: path building (B47), chunking, request bytes, reply checks (B9)."""

from pathlib import Path

import pytest

import hid_op
from device.fake_hid import FakeFirmware, FakeHidBus, FakeHidDevice
from device.goldens import assert_golden
from domain_errors import DeviceReplyError
from shared import dp_file_op


def make_op(action: str, local_dir: str, source_path: str, source_parent: str = '') -> dp_file_op:
    op = dp_file_op()
    op.action = action
    op.local_dir = local_dir
    op.source_path = source_path
    op.source_parent = source_parent
    return op


@pytest.mark.parametrize(
    ('local_dir', 'source_path', 'expected'),
    [
        ('', 'profile_info.txt', '/profile_info.txt'),
        ('profile_1', 'key1.txt', '/profile_1/key1.txt'),
        ('', '//profile_1', '/profile_1'),
        # B47 (fixed in step 5): every backslash becomes '/' on every OS, so the
        # device never sees one (Windows used to send '/profile_1\\key1.txt').
        ('', 'profile_new\\key1.txt', '/profile_new/key1.txt'),
        ('', '\\profile_1', '/profile_1'),
        ('profile_1', 'sub\\key1.txt', '/profile_1/sub/key1.txt'),
    ],
)
def test_make_hid_file_path(local_dir: str, source_path: str, expected: str) -> None:
    assert hid_op.make_hid_file_path(make_op('rmf', local_dir, source_path)) == expected


def test_make_hid_file_path_length_limit() -> None:
    ok = make_op('rmf', '', 'p' * 54)
    assert len(hid_op.make_hid_file_path(ok)) == 55
    with pytest.raises(OSError, match=r'HID file path too long: /p{55}$'):
        hid_op.make_hid_file_path(make_op('rmf', '', 'p' * 55))


@pytest.mark.parametrize(('size', 'chunks'), [(0, []), (1, [1]), (60, [60]), (61, [60, 1]), (125, [60, 60, 5])])
def test_split_file_to_chunks(tmp_path: Path, size: int, chunks: list[int]) -> None:
    data = bytes(i % 251 for i in range(size))
    (tmp_path / 'f').write_bytes(data)
    result = hid_op.split_file_to_chunks(tmp_path / 'f')
    assert [len(c) for c in result] == chunks
    assert b''.join(result) == data
    assert [len(c) for c in hid_op.split_file_to_chunks(str(tmp_path / 'f'), chunk_size=50)] == [
        min(50, size - i) for i in range(0, size, 50)
    ]


def _open(bus: FakeHidBus, fw: FakeFirmware) -> FakeHidDevice:
    bus.add_device(b'dp20', fw)
    dev = bus.device()
    dev.open_path(b'dp20')
    return dev


@pytest.mark.parametrize('size', [0, 60, 125])
def test_hid_write_file_packets(hid_bus: FakeHidBus, tmp_path: Path, size: int) -> None:
    fw = FakeFirmware(model=20)
    dev = _open(hid_bus, fw)
    data = bytes((i * 7 + 1) % 256 for i in range(size))
    (tmp_path / 'key1.dsb').write_bytes(data)
    hid_op.hid_write_file(make_op('cpf', '', 'key1.dsb', str(tmp_path)), dev)
    assert fw.sd.files == {'key1.dsb': data}
    assert_golden(f'hid_write_file_{size}', hid_bus.transcript)


@pytest.mark.parametrize('action', ['rmf', 'rmdir', 'mkdir', 'bogus'])
def test_do_hid_fileop_packets(hid_bus: FakeHidBus, action: str) -> None:
    fw = FakeFirmware(model=20)
    if action == 'rmdir':
        fw.sd.dirs.add('profile_9')
    dev = _open(hid_bus, fw)
    assert hid_op.do_hid_fileop(make_op(action, '', 'profile_9'), dev) is None
    assert_golden(f'do_hid_fileop_{action}', {'transcript': hid_bus.transcript})


@pytest.mark.parametrize('opcode', [14, 15, 16])
def test_write_stops_at_the_first_error_reply(hid_bus: FakeHidBus, tmp_path: Path, opcode: int) -> None:
    # B9 (fixed in step 5): an ERROR reply raises; nothing after it is sent.
    fw = FakeFirmware(model=20)
    fw.status_override[opcode] = 1
    dev = _open(hid_bus, fw)
    (tmp_path / 'k').write_bytes(b'x' * 70)
    with pytest.raises(DeviceReplyError, match=r'status 1\) while writing /k'):
        hid_op.hid_write_file(make_op('cpf', '', 'k', str(tmp_path)), dev)
    opcodes = [bytes.fromhex(p)[2] for p in hid_bus.writes()]
    assert opcodes == [14, 15, 15, 16][: [14, 15, 15, 16].index(opcode) + 1]


@pytest.mark.parametrize(('action', 'verb'), [('rmdir', 'deleting folder'), ('mkdir', 'creating folder')])
def test_folder_op_error_reply_raises(hid_bus: FakeHidBus, action: str, verb: str) -> None:
    fw = FakeFirmware(model=20)
    fw.status_override = {18: 1, 19: 1}
    dev = _open(hid_bus, fw)
    with pytest.raises(DeviceReplyError, match=f'while {verb} /p'):
        hid_op.do_hid_fileop(make_op(action, '', 'p'), dev)


def test_delete_of_a_missing_file_is_ok(hid_bus: FakeHidBus) -> None:
    # The firmware answers OK whether or not the file existed (state.sps deletes rely on it).
    dev = _open(hid_bus, FakeFirmware(model=20))
    hid_op.do_hid_fileop(make_op('rmf', 'profile_1', 'state.sps'), dev)


def test_busy_replies_are_resent(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    # BUSY means the firmware did not run the command, so it is sent again.
    fw = FakeFirmware(model=20)
    fw.busy_replies = {14: 2, 15: 1}
    dev = _open(hid_bus, fw)
    (tmp_path / 'k').write_bytes(b'abc')
    hid_op.hid_write_file(make_op('cpf', '', 'k', str(tmp_path)), dev)
    assert fw.sd.files == {'k': b'abc'}
    assert [bytes.fromhex(p)[2] for p in hid_bus.writes()] == [14, 14, 14, 15, 15, 16]
