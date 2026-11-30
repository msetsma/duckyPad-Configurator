"""Edge cases of the HID layer not covered by the per-command modules.

RTC replies and clock reading, duplicate interfaces on macOS/Linux, empty
files in the 2020 dump, and the dump's behaviour when the device cannot be opened.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

import dp20_dumpsd
import hid_common
from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard, eot_record, file_content_record, new_dir_record
from device.goldens import local_tree


FIXED_UTC = datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)  # unix 1700000000


def _fixed_clock(offset_minutes: int) -> type:
    """A stand-in for hid_common.datetime whose now() is FIXED_UTC in a given zone."""
    zone = timezone(timedelta(minutes=offset_minutes))

    class _Clock:
        @staticmethod
        def now() -> '_Aware':
            return _Aware(FIXED_UTC.astimezone(zone))

    return _Clock


class _Aware:
    """Wraps an aware datetime; astimezone() with no argument keeps the fixed zone."""

    def __init__(self, moment: datetime) -> None:
        self._moment = moment

    def astimezone(self) -> datetime:
        return self._moment


@pytest.mark.parametrize('offset', [0, -300, 330, 345, -570, 840, -720])
def test_timestamp_and_offset_from_clock(monkeypatch: pytest.MonkeyPatch, offset: int) -> None:
    monkeypatch.setattr(hid_common, 'datetime', _fixed_clock(offset))
    assert hid_common.get_timestamp_and_utc_offset() == (1700000000, offset)


@pytest.mark.parametrize('status', [1, 2, 3])
def test_sync_rtc_ignores_error_reply(hid_bus: FakeHidBus, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    # B9: the RTC reply is read but never checked; the handle is still closed.
    fw = hid_bus.add_device(b'pro', FakeFirmware())
    fw.status_override[0x1A] = status
    monkeypatch.setattr(hid_common, 'get_timestamp_and_utc_offset', lambda: (1, 0))
    assert hid_common.duckypad_sync_rtc(b'pro') is None
    assert hid_bus.transcript[-2:] == ['read', 'close pro']


def test_sync_rtc_open_failure_propagates(hid_bus: FakeHidBus) -> None:
    with pytest.raises(OSError, match='open failed'):
        hid_common.duckypad_sync_rtc(b'unplugged')


def test_posix_scan_lists_one_device_per_interface(hid_bus: FakeHidBus, platform: Callable[[str], None]) -> None:
    # Without the usage filter, one device that answers on two interfaces is listed twice.
    platform('linux')
    fw = FakeFirmware()
    hid_bus.add_device(b'if0', fw, usage=6)
    hid_bus.add_device(b'if1', fw)
    result = hid_common.scan_duckypads()
    assert result is not None
    assert sorted((d['serial'], d['hid_path']) for d in result) == [('1A2B3C4D', b'if0'), ('1A2B3C4D', b'if1')]


def test_windows_scan_ignores_other_usages(hid_bus: FakeHidBus, platform: Callable[[str], None]) -> None:
    platform('win32')
    fw = FakeFirmware()
    hid_bus.add_device(b'if0', fw, usage=6)
    hid_bus.add_device(b'if1', fw)
    result = hid_common.scan_duckypads()
    assert result is not None
    assert [d['hid_path'] for d in result] == [b'if1']
    assert 'open if0' not in hid_bus.transcript


@pytest.fixture
def dp20(hid_bus: FakeHidBus) -> FakeFirmware:
    fw = hid_bus.add_device(b'dp20', FakeFirmware(model=20))
    fw.sd = FakeSdCard({'profile_info.txt': b'1 Main\n'})
    return fw


def test_hid_dump_file_empty_file(hid_bus: FakeHidBus, dp20: FakeFirmware) -> None:
    dp20.sd.put('profile_1/empty.txt', b'')
    dev = hid_bus.device()
    dev.open_path(b'dp20')
    assert dp20_dumpsd.hid_dump_file('profile_1/empty.txt', dev) == b''
    opcodes = [bytes.fromhex(p)[2] for p in hid_bus.writes()]
    assert opcodes == [33, 11]


def test_dump_saves_empty_inline_file(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    dp20.walk = [new_dir_record('profile_1'), file_content_record('key1.txt', b''), eot_record()]
    assert dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'dump'), str(tmp_path / 'b')) is True
    assert local_tree(tmp_path / 'dump') == {'profile_1/key1.txt': '', 'profile_info.txt': b'1 Main\n'.hex()}


def test_dump_open_failure_after_wipe(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    # The dump folder is deleted and the backup folder created before the device is opened.
    dump = tmp_path / 'dump'
    (dump / 'profile_1').mkdir(parents=True)
    (dump / 'profile_1' / 'key1.txt').write_bytes(b'kept?')
    backups = tmp_path / 'backups'
    with pytest.raises(OSError, match='open failed'):
        dp20_dumpsd.dump_sd(b'unplugged', str(dump), str(backups))
    assert not dump.exists()
    assert backups.is_dir()
    assert hid_bus.transcript == []


def test_dump_later_dir_record_switches_folder(hid_bus: FakeHidBus, dp20: FakeFirmware, tmp_path: Path) -> None:
    # Each NEW_DIR record replaces current_dir; files are not nested under the previous folder.
    dp20.walk = [
        new_dir_record('profile_1'),
        file_content_record('a.txt', b'1'),
        new_dir_record('profile_2'),
        file_content_record('a.txt', b'2'),
        eot_record(),
    ]
    assert dp20_dumpsd.dump_sd(b'dp20', str(tmp_path / 'dump'), str(tmp_path / 'b')) is True
    tree = local_tree(tmp_path / 'dump')
    assert tree == {'profile_1/a.txt': '31', 'profile_2/a.txt': '32', 'profile_info.txt': b'1 Main\n'.hex()}
