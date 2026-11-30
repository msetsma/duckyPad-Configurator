"""hid_common info query (opcode 0), scan, buffers, RTC sync, and dp_type defaults."""

import pytest

import hid_common
from device.fake_hid import DP20_PID, FakeFirmware, FakeHidBus
from device.goldens import assert_golden


INFO_REPLY = [4, 0, 0, 3, 10, 0, 24, 0x1A, 0x2B, 0x3C, 0x4D] + [0] * 53


def test_empty_buffer_and_constants() -> None:
    assert hid_common.get_empty_pc_to_duckypad_buf() == [5] + [0] * 63
    assert hid_common.PC_TO_DUCKYPAD_HID_BUF_SIZE == 64
    assert hid_common.DUCKYPAD_TO_PC_HID_BUF_SIZE == 64
    statuses = (hid_common.HID_RESPONSE_OK, hid_common.HID_RESPONSE_ERROR, hid_common.HID_RESPONSE_BUSY)
    assert (*statuses, hid_common.HID_RESPONSE_EOF) == (0, 1, 2, 3)
    assert (hid_common.DP_MODEL_OG_DUCKYPAD, hid_common.DP_MODEL_DUCKYPAD_PRO) == (20, 24)


def test_make_dp_info_dict() -> None:
    info = hid_common.make_dp_info_dict(INFO_REPLY, b'path-a')
    assert info == {
        'fw_version': '3.10.0',
        'dp_model': 24,
        'serial': '1A2B3C4D',
        'hid_path': b'path-a',
        'hid_msg': INFO_REPLY,
    }
    assert info['hid_msg'] is INFO_REPLY


def test_make_dp_info_dict_serial_zero_padded() -> None:
    msg = [4, 0, 0, 3, 0, 1, 20, 0, 0, 0x0A, 0xBC] + [0] * 53
    info = hid_common.make_dp_info_dict(msg, 'p')
    assert info['serial'] == '00000ABC'
    assert info['fw_version'] == '3.0.1'
    assert info['dp_model'] == 20


def test_scan_single_device_packets(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'pro', FakeFirmware())
    result = hid_common.scan_duckypads()
    assert result is not None
    assert [(d['serial'], d['dp_model'], d['fw_version'], d['hid_path']) for d in result] == [
        ('1A2B3C4D', 24, '3.10.0', b'pro')
    ]
    assert_golden('scan_single_device', hid_bus.transcript)


def test_scan_sorts_by_serial_and_takes_model_from_reply(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'b', FakeFirmware(serial=0xFFFF0000))
    # Model comes from the reply byte 6, not from the PID.
    hid_bus.add_device(b'a', FakeFirmware(serial=0x00000002, model=24), pid=DP20_PID)
    hid_bus.add_device(b'c', FakeFirmware(serial=0x00000010, model=20))
    result = hid_common.scan_duckypads()
    assert result is not None
    assert [(d['serial'], d['dp_model']) for d in result] == [('00000002', 24), ('00000010', 20), ('FFFF0000', 24)]


@pytest.mark.parametrize('status', [1, 2, 3])
def test_non_ok_info_reply_is_skipped(hid_bus: FakeHidBus, status: int) -> None:
    hid_bus.add_device(b'busy', FakeFirmware()).status_override[0] = status
    hid_bus.add_device(b'ok', FakeFirmware(serial=7))
    result = hid_common.scan_duckypads()
    assert result is not None
    assert [d['hid_path'] for d in result] == [b'ok']


def test_scan_returns_none_when_any_path_fails(hid_bus: FakeHidBus) -> None:
    # One interface that cannot be opened aborts the whole scan with None; since the B17 fix
    # Connect shows a dialog for it on every platform (tests/device/test_connect_prompts.py).
    hid_bus.add_device(b'ok', FakeFirmware())
    hid_bus.add_interface(b'unopenable')
    assert hid_common.scan_duckypads() is None


def test_scan_returns_none_on_short_reply(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'short', FakeFirmware()).reply_length[0] = 2
    assert hid_common.scan_duckypads() is None


def test_get_all_dp_info_raises_directly(hid_bus: FakeHidBus) -> None:
    with pytest.raises(OSError, match='open failed'):
        hid_common.get_all_dp_info([b'missing'])


def test_hid_txrx_one_write_one_read(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'pro', FakeFirmware())
    dev = hid_bus.device()
    dev.open_path(b'pro')
    reply = hid_common.hid_txrx(hid_common.get_empty_pc_to_duckypad_buf(), dev)
    assert reply[:11] == INFO_REPLY[:11]
    assert hid_bus.transcript[1:] == ['write 05' + '00' * 63, 'read']


@pytest.mark.parametrize(('ts', 'offset'), [(1700000000, -300), (1700000000, 330), (0xFFFFFFFF, 0)])
def test_sync_rtc_packet(hid_bus: FakeHidBus, monkeypatch: pytest.MonkeyPatch, ts: int, offset: int) -> None:
    fw = hid_bus.add_device(b'pro', FakeFirmware())
    monkeypatch.setattr(hid_common, 'get_timestamp_and_utc_offset', lambda: (ts, offset))
    assert hid_common.duckypad_sync_rtc(b'pro') is None
    assert fw.rtc == [(ts, offset)]
    assert_golden(f'sync_rtc_{ts}_{offset}', hid_bus.transcript)


def test_timestamp_and_offset_are_ints() -> None:
    ts, offset = hid_common.get_timestamp_and_utc_offset()
    assert isinstance(ts, int)
    assert isinstance(offset, int)
    assert -24 * 60 < offset < 24 * 60


def test_dp_type_defaults() -> None:
    t = hid_common.dp_type()
    assert (t.dp20, t.dp24, t.local_dir, t.usbmsc, t.hidmsg, t.unknown) == (20, 24, 2, 3, 4, 255)
    assert (t.device_type, t.connection_type, t.info_dict) == (255, 255, None)
    assert str(t) == 'dp_type(\n  device_type=255,\n  connection_type=255,\n  info_dict=None\n)'
