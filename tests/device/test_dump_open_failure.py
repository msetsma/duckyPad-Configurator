"""B109: an open reply that reports a failure ends the 2020 dump with a ``DeviceError``, which Connect shows.

Reply byte 2 is the FatFs ``f_open`` result, or BUSY (2) while a macro runs.
"""

from pathlib import Path

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard
from device.goldens import local_tree
from dpconfig.adapters import dp20_dumpsd
from dpconfig.domain.domain_errors import DeviceBusyError, DeviceError, DeviceReplyError


OPEN_FOR_READING = 33
FR_DISK_ERR = 1
BUSY = 2
FR_NO_FILE = 4


@pytest.fixture
def dp20(hid_bus: FakeHidBus) -> FakeFirmware:
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard({'profile_info.txt': b'1 Main\n', 'profile_Main/key1.dsb': bytes(150)})
    return fw


@pytest.mark.parametrize(
    ('status', 'error', 'text'),
    [
        (FR_DISK_ERR, DeviceReplyError, r'could not open profile_Main/key1\.dsb .*\(error 1\)'),
        (FR_NO_FILE, DeviceReplyError, r'could not open profile_Main/key1\.dsb .*\(error 4\)'),
        (BUSY, DeviceBusyError, r'busy .* opening profile_Main/key1\.dsb'),
    ],
    ids=['disk_error', 'no_file', 'busy'],
)
def test_failed_open_raises_device_error(
    hid_bus: FakeHidBus, dp20: FakeFirmware, status: int, error: type[DeviceError], text: str
) -> None:
    dp20.status_override[OPEN_FOR_READING] = status
    dev = hid_bus.device()
    dev.open_path(b'dp20')
    with pytest.raises(error, match=text):
        dp20_dumpsd.hid_dump_file('profile_Main/key1.dsb', dev)


def test_missing_profile_info_is_an_error(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    """Only ``user_header.txt`` is optional (B15)."""
    dp20.sd = FakeSdCard({})
    with pytest.raises(DeviceReplyError, match=r'could not open /profile_info\.txt'):
        dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'hid_dump'), str(tmp_path / 'backups'))
    assert local_tree(tmp_path / 'hid_dump') == {}
    assert hid_bus.transcript[-1] == 'close dp20'
