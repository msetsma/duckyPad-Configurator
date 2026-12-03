"""file_sync.duckypad_file_sync_hid end to end against the fake 2020 firmware and SD card."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from device.conftest import UiRecorder
from device.fake_hid import FakeFirmware, FakeHidBus, FakeHidDevice, FakeSdCard
from device.goldens import assert_golden, normalize_path_packets, split_transactions
from dpconfig.domain.domain_errors import DeviceReplyError, DeviceTimeoutError, DeviceUnreachableError, HidRequestError
from dpconfig.service_layer import file_sync


CREATE_DIR = 18
DELETE_DIR = 19
OPEN_FOR_READING = 33
DEVICE_TREE = {
    'profile_info.txt': b'1 Main\n2 Old\n',
    'user_header.txt': b'DEFINE X 1\n',
    'notes.md': b'not a duckyPad file',
    'profile_1/config.txt': b'BG 0 0 0\n',
    'profile_1/key1.txt': b'STRING old\n',
    'profile_1/key1.dsb': b'\x01' * 65,
    'profile_1/key2.txt': b'STRING gone\n',
    'profile_1/state_dpp.sps': b'\x00\x01',
    'profile_2_Old/key1.txt': b'STRING x\n',
}
BACKUP_TREE = {
    'profile_info.txt': b'1 Main\n3 New\n',
    'user_header.txt': b'DEFINE X 1\n',
    'profile_1/config.txt': b'BG 0 0 0\n',
    'profile_1/key1.txt': b'STRING new\n',
    'profile_1/key1.dsb': bytes(range(125)),
    'profile_1/key3.txt': b'',
    'profile_3_New/config.txt': b'BG 1 1 1\n',
    'profile_3_New/key1.txt': b'STRING hi\n',
}


def write_tree(root: Path, tree: Mapping[str, bytes]) -> Path:
    for rel, content in tree.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return root


def _setup(bus: FakeHidBus, tmp_path: Path) -> tuple[FakeFirmware, Path, Path]:
    fw = bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard(DEVICE_TREE)
    return fw, write_tree(tmp_path / 'device', DEVICE_TREE), write_tree(tmp_path / 'backup', BACKUP_TREE)


def test_no_ops_returns_zero_without_opening(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    same = write_tree(tmp_path / 'a', BACKUP_TREE)
    other = write_tree(tmp_path / 'b', BACKUP_TREE)
    assert file_sync.duckypad_file_sync_hid(b'dp20', str(same), str(other)) == 0
    assert hid_bus.transcript == []


def test_sync_scenario(hid_bus: FakeHidBus, tmp_path: Path, ui: UiRecorder) -> None:
    fw, device, backup = _setup(hid_bus, tmp_path)
    result = file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup), ui.progress)
    assert result is None
    assert hid_bus.transcript[0] == 'open dp20'
    assert hid_bus.transcript[-1] == 'close dp20'
    body = hid_bus.transcript[1:-1]
    assert body[1::2] == ['read'] * (len(body) // 2)
    groups = split_transactions(normalize_path_packets(hid_bus.writes()))
    assert_golden(
        'sync_hid_scenario',
        {
            'opcode_sequence': [bytes.fromhex(g[0])[2] for g in groups],
            'transactions_sorted': sorted(groups),
            'ui_messages_sorted': sorted(m.replace('\\', '/') for m in ui.messages),
            'sd_after': fw.sd.snapshot(),
        },
    )
    assert fw.sd.files['notes.md'] == b'not a duckyPad file'
    assert 'profile_1/state_dpp.sps' not in fw.sd.files
    assert ui.updates == len(ui.messages)


@pytest.mark.parametrize('opcode', [14, 15, 16, 17, 18, 19])
def test_sync_stops_at_the_first_error_reply(hid_bus: FakeHidBus, tmp_path: Path, opcode: int) -> None:
    fw, device, backup = _setup(hid_bus, tmp_path)
    fw.status_override[opcode] = 1
    with pytest.raises(DeviceReplyError, match='status 1'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'
    sent = [bytes.fromhex(packet)[2] for packet in hid_bus.writes()]
    if opcode in {CREATE_DIR, DELETE_DIR}:
        assert sent.pop() == OPEN_FOR_READING  # B113: is the folder on the card already? B119: is it gone?
    assert sent[-1] == opcode


def test_sync_silent_device_raises_timeout(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    # B11
    fw, device, backup = _setup(hid_bus, tmp_path)
    vars(fw)['handle'] = lambda packet: None
    with pytest.raises(DeviceTimeoutError, match='did not answer within 5 s'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-2:] == ['read timeout', 'close dp20']


def test_sync_open_failure_is_a_device_error(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    _, device, backup = _setup(hid_bus, tmp_path)
    with pytest.raises(DeviceUnreachableError, match=r'lost the connection to the duckyPad \(open failed\)'):
        file_sync.duckypad_file_sync_hid(b'unplugged', str(device), str(backup))


def test_unplugged_device_is_a_device_error(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """B152: hidapi raises a bare ``OSError('read error')`` when the cable is pulled during a Save."""
    fw, device, backup = _setup(hid_bus, tmp_path)

    def unplugged(packet: object) -> None:
        del packet
        raise OSError('read error')

    vars(fw)['handle'] = unplugged
    with pytest.raises(DeviceUnreachableError, match='read error'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'


def test_unplugged_while_reading_the_reply_is_a_device_error(
    hid_bus: FakeHidBus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B152: the packet went out and the cable is pulled before the answer."""
    _, device, backup = _setup(hid_bus, tmp_path)

    def unplugged(*_args: object) -> list[int]:
        raise OSError('read error')

    monkeypatch.setattr(FakeHidDevice, 'read', unplugged)
    with pytest.raises(DeviceUnreachableError, match='read error'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert len(hid_bus.writes()) == 1
    assert hid_bus.transcript[-1] == 'close dp20'


def test_sync_path_too_long_closes_handle(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw, device, backup = _setup(hid_bus, tmp_path)
    long_name = 'profile_' + 'x' * 50
    write_tree(backup, {f'{long_name}/key1.txt': b'a'})
    fw.sd = FakeSdCard()
    with pytest.raises(OSError, match='HID file path too long'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'


def test_b74_a_name_above_one_byte_stops_the_sync_before_its_op_is_sent(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    device = write_tree(tmp_path / 'device', {'profile_A/key1.txt': b'a'})
    backup = write_tree(tmp_path / 'backup', {'profile_A/key1.txt': b'a', 'profile_\u0416/key1.txt': b'a'})
    hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    with pytest.raises(HidRequestError, match=r'^bytes must be in range\(0, 256\)$'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'
    assert hid_bus.writes() == []
