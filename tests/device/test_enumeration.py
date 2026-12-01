"""hid_common enumeration: VID/PID filter, usage 58 on Windows only, de-duplication."""

from collections.abc import Callable

import pytest

import hid_common
from device.fake_hid import DP20_PID, DPP_PID, FakeHidBus


def _populate(bus: FakeHidBus) -> None:
    bus.add_interface(b'pro-vendor', pid=DPP_PID, usage=58)
    bus.add_interface(b'pro-keyboard', pid=DPP_PID, usage=6)
    bus.add_interface(b'dp20-vendor', pid=DP20_PID, usage=58)
    bus.add_interface(b'dp20-vendor', pid=DP20_PID, usage=58)  # duplicate path
    bus.add_interface(b'other-pid', pid=0xD11E, usage=58)
    bus.add_interface(b'other-vid', vid=0x1234, pid=DPP_PID, usage=58)


def test_windows_keeps_only_usage_58(hid_bus: FakeHidBus, platform: Callable[[str], None]) -> None:
    _populate(hid_bus)
    platform('win32')
    assert sorted(hid_common.get_duckypad_path()) == [b'dp20-vendor', b'pro-vendor']


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_posix_ignores_usage(hid_bus: FakeHidBus, platform: Callable[[str], None], name: str) -> None:
    _populate(hid_bus)
    platform(name)
    # Every interface with a matching VID/PID, including the keyboard one.
    assert sorted(hid_common.get_duckypad_path()) == [b'dp20-vendor', b'pro-keyboard', b'pro-vendor']


def test_no_devices_returns_empty_list(hid_bus: FakeHidBus) -> None:
    assert hid_common.get_duckypad_path() == []
    assert hid_common.scan_duckypads() == []
    assert hid_bus.transcript == []


def test_enumerate_error_propagates(hid_bus: FakeHidBus) -> None:
    # get_duckypad_path is outside scan_duckypads' try block.
    hid_bus.enumerate_error = OSError('hidapi failure')
    with pytest.raises(OSError, match='hidapi failure'):
        hid_common.scan_duckypads()
