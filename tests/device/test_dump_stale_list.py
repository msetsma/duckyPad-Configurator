"""B112: Connect after an aborted Save refuses a 2020 that still works from its old profile list.

The firmware reads ``profile_info.txt`` only at start (``scan_profiles``), so a
new or renamed profile has no ``NEW_DIR`` until the device restarts.
"""

from collections.abc import Mapping
from pathlib import Path

import pytest

from device.fake_hid import FakeHidBus
from device.goldens import local_tree
from device.test_dump_resumed_walk import WalkingFirmware
from dpconfig.adapters import dp20_dumpsd
from dpconfig.domain.domain_errors import DeviceBusyError, DeviceError, DeviceReplyError


OPEN_FOR_READING = 33
CONFIG = b'BG 0 0 0\n'
MAIN = {'user_header.txt': b'DEFINE X 1\n', 'profile_Main/config.txt': CONFIG}


def _card(profile_info: bytes, *folders: str) -> dict[str, bytes]:
    return {**MAIN, 'profile_info.txt': profile_info, **{f'profile_{name}/config.txt': CONFIG for name in folders}}


def _device(hid_bus: FakeHidBus, files: Mapping[str, bytes], *walked: str) -> WalkingFirmware:
    fw = WalkingFirmware(files, [f'profile_{name}' for name in walked])
    hid_bus.add_device(b'dp20', fw)
    return fw


def _dump(tmp_path: Path) -> bool:
    return dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'hid_dump'), str(tmp_path / 'backups'))


def test_profile_the_firmware_does_not_know_yet_is_refused(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    files = _card(b'1 Main\n2 New\n', 'New')
    fw = _device(hid_bus, files, 'Main')
    with pytest.raises(
        DeviceError, match=r'has not loaded the profile "New"(?s:.*)Unplug the duckyPad(?s:.*)newest backup'
    ):
        _dump(tmp_path)
    assert fw.walks_ended == 2
    assert hid_bus.transcript[-1] == 'close dp20'


def test_dump_works_after_the_restart(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    files = _card(b'1 Main\n2 New\n', 'New')
    _device(hid_bus, files, 'Main', 'New')
    assert _dump(tmp_path) is True
    assert local_tree(tmp_path / 'hid_dump') == {path: content.hex() for path, content in files.items()}


@pytest.mark.parametrize(
    ('profile_info', 'on_card', 'walked'),
    [
        (b'1 Main\n2 Old\n2 New\n', ('Old', 'New'), ('Main', 'New')),
        (b'1 Main\n2 ABCDEFGHIJKLMNOP\n', ('ABCDEFGHIJKLMNOP',), ('Main',)),
        (b'1 Main\n40 Far\n', ('Far',), ('Main',)),
        (b'1 Main\n2 Gone\n', (), ('Main',)),
        (b'1 Main\n 2 New\n', ('New',), ('Main',)),
    ],
    ids=['number_used_twice', 'name_of_16_bytes', 'number_over_31', 'no_config', 'line_starts_with_space'],
)
def test_profile_a_restart_would_not_add_is_not_refused(
    hid_bus: FakeHidBus, tmp_path: Path, profile_info: bytes, on_card: tuple[str, ...], walked: tuple[str, ...]
) -> None:
    _device(hid_bus, _card(profile_info, *on_card), *walked)
    assert _dump(tmp_path) is True


@pytest.mark.parametrize('line', [b'1 Main \r\n', b'1  Main\n', b'1 Main.\n'], ids=['after', 'before', 'dot'])
def test_spaces_and_dots_around_a_name_do_not_count(hid_bus: FakeHidBus, tmp_path: Path, line: bytes) -> None:
    fw = _device(hid_bus, _card(line), 'Main')
    assert _dump(tmp_path) is True
    assert fw.walks_ended == 1


def _answer_check(fw: WalkingFirmware, status: int) -> None:
    original = fw.handle

    def handle(packet: list[int]) -> list[int] | None:
        if packet[2] == OPEN_FOR_READING and b'/profile_New/config.txt' in bytes(packet):
            return [4, 0, status] + [0] * 61
        return original(packet)

    vars(fw)['handle'] = handle


@pytest.mark.parametrize('status', [6, 11], ids=['invalid_name', 'invalid_drive'])
def test_name_fatfs_rejects_is_not_refused(hid_bus: FakeHidBus, tmp_path: Path, status: int) -> None:
    fw = _device(hid_bus, _card(b'1 Main\n2 New\n', 'New'), 'Main')
    _answer_check(fw, status)
    assert _dump(tmp_path) is True


@pytest.mark.parametrize(('status', 'error'), [(1, DeviceReplyError), (2, DeviceBusyError)], ids=['disk', 'busy'])
def test_failed_check_of_the_card_ends_the_dump(
    hid_bus: FakeHidBus, tmp_path: Path, status: int, error: type[DeviceError]
) -> None:
    fw = _device(hid_bus, _card(b'1 Main\n2 New\n', 'New'), 'Main')
    _answer_check(fw, status)
    with pytest.raises(error, match=r'/profile_New/config\.txt'):
        _dump(tmp_path)
