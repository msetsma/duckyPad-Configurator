"""hid_op.duckypad_hid_sw_reset: rescan, match by serial, write opcode 20 without reading."""

from collections.abc import Callable

import pytest

import hid_op
from device.fake_hid import FakeFirmware, FakeHidBus
from device.goldens import assert_golden


TARGET = {'serial': '1A2B3C4D', 'hid_path': b'stale-path'}


@pytest.mark.parametrize('msc', [False, True, 0, 1])
def test_reset_packets(hid_bus: FakeHidBus, msc: bool | int) -> None:
    fw = hid_bus.add_device(b'new-path', FakeFirmware())
    hid_op.duckypad_hid_sw_reset(TARGET, reboot_into_usb_msc_mode=msc)
    # The rescan finds the device under its new HID path.
    assert fw.resets == [1 if msc else 0]
    assert_golden(f'sw_reset_msc_{int(msc)}', hid_bus.transcript)


def test_reset_default_is_normal_reboot(hid_bus: FakeHidBus) -> None:
    fw = hid_bus.add_device(b'pro', FakeFirmware())
    hid_op.duckypad_hid_sw_reset(TARGET)
    assert fw.resets == [0]
    # Write only: the reset packet is never followed by a read.
    assert hid_bus.transcript[-2:] == ['write 050014' + '00' * 61, 'close pro']


def test_reset_serial_not_found_sends_nothing(hid_bus: FakeHidBus) -> None:
    fw = hid_bus.add_device(b'pro', FakeFirmware(serial=1))
    hid_op.duckypad_hid_sw_reset(TARGET, reboot_into_usb_msc_mode=True)
    assert fw.resets == []
    assert [e for e in hid_bus.transcript if e.startswith('write')] == ['write 05' + '00' * 63]


def test_reset_no_device_returns_silently(hid_bus: FakeHidBus) -> None:
    assert hid_op.duckypad_hid_sw_reset(TARGET) is None
    assert hid_bus.transcript == []


def test_reset_scan_failure_returns_silently(hid_bus: FakeHidBus) -> None:
    hid_bus.add_interface(b'unopenable')
    assert hid_op.duckypad_hid_sw_reset(TARGET) is None
    assert not any(e.startswith('write') for e in hid_bus.transcript)


def test_reset_uses_only_first_matching_path(hid_bus: FakeHidBus, platform: Callable[[str], None]) -> None:
    # On macOS/Linux usage is not filtered, so one device can show up twice.
    platform('linux')
    first = hid_bus.add_device(b'if0', FakeFirmware(), usage=6)
    second = hid_bus.add_device(b'if1', FakeFirmware())
    hid_op.duckypad_hid_sw_reset(TARGET, reboot_into_usb_msc_mode=True)
    assert sorted([first.resets, second.resets]) == [[], [1]]
