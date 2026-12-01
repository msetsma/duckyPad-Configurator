"""file_sync.duckypad_file_sync_hid end to end against the fake 2020 firmware and SD card."""

from collections.abc import Mapping
from pathlib import Path

import pytest

import file_sync
from device.conftest import UiRecorder
from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard
from device.goldens import assert_golden, normalize_path_packets, split_transactions
from domain_errors import DeviceReplyError, DeviceTimeoutError


DEVICE_TREE = {
    'profile_info.txt': b'1 Main\n2 Old\n',
    'user_header.txt': b'DEFINE X 1\n',
    'notes.md': b'not a duckyPad file',
    'profile_1/config.txt': b'BG 0 0 0\n',
    'profile_1/key1.txt': b'STRING old\n',
    'profile_1/key1.dsb': b'\x01' * 65,
    'profile_1/key2.txt': b'STRING gone\n',
    'profile_1/state.sps': b'\x00\x01',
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
    # One write then one read per request; every reply is OK here (B9 checks them).
    body = hid_bus.transcript[1:-1]
    assert body[1::2] == ['read'] * (len(body) // 2)
    groups = split_transactions(normalize_path_packets(hid_bus.writes()))
    assert_golden(
        'sync_hid_scenario',
        {
            # The plan's op order is the same on every run (step 5).
            'opcode_sequence': [bytes.fromhex(g[0])[2] for g in groups],
            'transactions_sorted': sorted(groups),
            'ui_messages_sorted': sorted(m.replace('\\', '/') for m in ui.messages),
            'sd_after': fw.sd.snapshot(),
        },
    )
    # notes.md is not a duckyPad file, so it survives; state.sps is removed.
    assert fw.sd.files['notes.md'] == b'not a duckyPad file'
    assert 'profile_1/state.sps' not in fw.sd.files
    assert ui.updates == len(ui.messages)


@pytest.mark.parametrize('opcode', [14, 15, 16, 17, 18, 19])
def test_sync_stops_at_the_first_error_reply(hid_bus: FakeHidBus, tmp_path: Path, opcode: int) -> None:
    # B9 (fixed in step 5): an ERROR reply raises DeviceReplyError and stops the
    # sync at that request; the handle is closed. (The real DELETE_FILE never
    # fails, but any status other than OK is treated as an error.)
    fw, device, backup = _setup(hid_bus, tmp_path)
    fw.status_override[opcode] = 1
    with pytest.raises(DeviceReplyError, match='status 1'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'
    assert bytes.fromhex(hid_bus.writes()[-1])[2] == opcode


def test_sync_silent_device_raises_timeout(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    # B11 (device part, fixed in step 5): no reply within the timeout raises instead of hanging.
    fw, device, backup = _setup(hid_bus, tmp_path)
    vars(fw)['handle'] = lambda packet: None
    with pytest.raises(DeviceTimeoutError, match='did not answer within 5 s'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-2:] == ['read timeout', 'close dp20']


def test_sync_open_failure_propagates(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    _, device, backup = _setup(hid_bus, tmp_path)
    with pytest.raises(OSError, match='open failed'):
        file_sync.duckypad_file_sync_hid(b'unplugged', str(device), str(backup))


def test_sync_path_too_long_closes_handle(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    # Step 5: an OSError mid-sync still closes the device (it used to leak).
    fw, device, backup = _setup(hid_bus, tmp_path)
    long_name = 'profile_' + 'x' * 50
    write_tree(backup, {f'{long_name}/key1.txt': b'a'})
    fw.sd = FakeSdCard()
    with pytest.raises(OSError, match='HID file path too long'):
        file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert hid_bus.transcript[-1] == 'close dp20'
