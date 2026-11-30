"""hid_op HID file operations: path building (B47), chunking, request bytes, ignored replies (B9)."""

import ntpath
import posixpath
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import hid_op
from device.fake_hid import FakeFirmware, FakeHidBus, FakeHidDevice
from device.goldens import assert_golden
from shared import dp_file_op


def make_op(action: str, local_dir: str, source_path: str, source_parent: str = '') -> dp_file_op:
    op = dp_file_op()
    op.action = action
    op.local_dir = local_dir
    op.source_path = source_path
    op.source_parent = source_parent
    return op


@pytest.fixture
def path_flavour(monkeypatch: pytest.MonkeyPatch) -> Callable[[ModuleType], None]:
    """Run make_hid_file_path with a chosen os.path flavour (hid_op only)."""

    def _use(flavour: ModuleType) -> None:
        monkeypatch.setattr(hid_op, 'os', SimpleNamespace(path=flavour))

    return _use


@pytest.mark.parametrize(
    ('flavour', 'local_dir', 'source_path', 'expected'),
    [
        (posixpath, '', 'profile_info.txt', '/profile_info.txt'),
        (posixpath, 'profile_1', 'key1.txt', '/profile_1/key1.txt'),
        (posixpath, '', '//profile_1', '/profile_1'),
        # B47: Windows joins with a backslash; only leading separators are stripped.
        (ntpath, 'profile_1', 'key1.txt', '/profile_1\\key1.txt'),
        (ntpath, '', 'profile_new\\key1.txt', '/profile_new\\key1.txt'),
        (ntpath, '', '\\profile_1', '/profile_1'),
        (posixpath, '', 'profile_new\\key1.txt', '/profile_new\\key1.txt'),
    ],
)
def test_make_hid_file_path(
    path_flavour: Callable[[ModuleType], None], flavour: ModuleType, local_dir: str, source_path: str, expected: str
) -> None:
    path_flavour(flavour)
    assert hid_op.make_hid_file_path(make_op('rmf', local_dir, source_path)) == expected


def test_make_hid_file_path_length_limit() -> None:
    ok = make_op('rmf', '', 'p' * 54)
    assert len(hid_op.make_hid_file_path(ok)) == 55
    with pytest.raises(OSError, match=r'HID file path too long: /p{55}$'):
        hid_op.make_hid_file_path(make_op('rmf', '', 'p' * 55))


def test_write_str_and_bytes_into_buf() -> None:
    buf = [5] + [0] * 63
    hid_op.write_str_into_buf('/a\xe9', buf)
    assert buf[:7] == [5, 0, 0, 0x2F, 0x61, 0xE9, 0]
    buf = [5] + [0] * 63
    hid_op.write_bytes_into_buf(b'\x00\xff', buf)
    assert buf[:6] == [5, 0, 0, 0, 255, 0]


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
    dev = _open(hid_bus, FakeFirmware(model=20))
    buf = hid_op.do_hid_fileop(make_op(action, '', 'profile_9'), dev)
    assert_golden(f'do_hid_fileop_{action}', {'returned': bytes(buf).hex(), 'transcript': hid_bus.transcript})


@pytest.mark.parametrize('status', [1, 2])
def test_error_and_busy_replies_are_ignored(hid_bus: FakeHidBus, tmp_path: Path, status: int) -> None:
    # B9: every write op ignores the reply; ERROR/BUSY is indistinguishable from OK.
    fw = FakeFirmware(model=20)
    fw.status_override = dict.fromkeys((14, 15, 16, 17, 18, 19), status)
    dev = _open(hid_bus, fw)
    (tmp_path / 'k').write_bytes(b'x' * 70)
    hid_op.hid_write_file(make_op('cpf', '', 'k', str(tmp_path)), dev)
    for action in ('rmf', 'rmdir', 'mkdir'):
        hid_op.do_hid_fileop(make_op(action, '', 'p'), dev)
    assert fw.sd.files == {}
    opcodes = [bytes.fromhex(p)[2] for p in hid_bus.writes()]
    assert opcodes == [14, 15, 15, 16, 17, 19, 18]
