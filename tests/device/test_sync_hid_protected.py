"""B4 over HID: the 2020 sync sends no delete for a protected path (fake firmware and SD card).

B4 (fixed in the data-loss pass): the planner drops deletes of the paths the
load left out, so the HID transcript holds no DELETE_FILE / DELETE_DIR for
them and the card keeps them byte for byte. The local ``hid_dump`` mirror is
the planner's device tree, as in the GUI.
"""

from pathlib import Path

import file_sync
from device.fake_hid import OP_DELETE_DIR, OP_DELETE_FILE, FakeFirmware, FakeHidBus, FakeSdCard
from device.goldens import assert_golden, normalize_path_packets, split_transactions
from device.test_sync_hid import write_tree


DEVICE_TREE = {
    'profile_info.txt': b'1 Main\n',
    'config.txt': b'stray\n',
    'profile_Main/config.txt': b'z1 One\n',
    'profile_Main/key1.txt': b'STRING old\n',
    'profile_Main/key3.txt': b'STRING orphan\n',
    'profile_Main/key3.dsb': b'\x03',
    'profile_Main/state.sps': b'\x00',
    'profile_Extra/config.txt': b'z1 Extra\n',
    'profile_Extra/key1.txt': b'STRING extra\n',
    'profile_Gone/config.txt': b'z1 Gone\n',
    'profile_Gone/key1.txt': b'STRING gone\n',
    'profile_Gone/key9.txt': b'STRING kept\n',
}
BACKUP_TREE = {
    'profile_info.txt': b'1 Main\n',
    'profile_Main/config.txt': b'z1 One\n',
    'profile_Main/key1.txt': b'STRING new\n',
}
PROTECTED = frozenset(
    {'config.txt', 'profile_Main/key3.txt', 'profile_Main/key3.dsb', 'profile_Extra', 'profile_Gone/key9.txt'}
)
DELETE_OPCODES = {OP_DELETE_FILE, OP_DELETE_DIR}


def _deleted_paths(bus: FakeHidBus) -> list[str]:
    paths = []
    for group in split_transactions(normalize_path_packets(bus.writes())):
        packet = bytes.fromhex(group[0])
        if packet[2] in DELETE_OPCODES:
            paths.append(packet[3:].split(b'\x00', 1)[0].decode('ascii'))
    return sorted(paths)


def test_hid_sync_sends_no_delete_for_protected(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard(DEVICE_TREE)
    device = write_tree(tmp_path / 'hid_dump', DEVICE_TREE)
    backup = write_tree(tmp_path / 'backup', BACKUP_TREE)
    file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup), protected=PROTECTED)
    deleted = _deleted_paths(hid_bus)
    # profile_Gone is emptied around key9.txt; key1.txt is B10's delete-then-copy;
    # state.sps goes once per op folder (twice for profile_Main: device and backup parents, B14).
    assert deleted == [
        '/profile_Gone/config.txt',
        '/profile_Gone/key1.txt',
        '/profile_Gone/state.sps',
        '/profile_Main/key1.txt',
        '/profile_Main/state.sps',
        '/profile_Main/state.sps',
    ]
    for rel, content in DEVICE_TREE.items():
        if any(rel == p or rel.startswith(p + '/') for p in PROTECTED):
            assert fw.sd.files[rel] == content
    assert fw.sd.files['profile_Main/key1.txt'] == b'STRING new\n'
    assert_golden('sync_hid_protected', {'deleted': deleted, 'sd_after': fw.sd.snapshot()})


def test_hid_sync_without_protected_deletes_them(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """The bug B4 fixed: with no protected paths the same sync removes every one of them."""
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard(DEVICE_TREE)
    device = write_tree(tmp_path / 'hid_dump', DEVICE_TREE)
    backup = write_tree(tmp_path / 'backup', BACKUP_TREE)
    file_sync.duckypad_file_sync_hid(b'dp20', str(device), str(backup))
    assert {'/config.txt', '/profile_Extra', '/profile_Gone', '/profile_Main/key3.txt'} <= set(_deleted_paths(hid_bus))
    assert 'config.txt' not in fw.sd.files
