"""hid_transport: the one frame builder, reply timeout (B11) and status checks with BUSY retry (B9)."""

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus, FakeHidDevice
from dpconfig.adapters import hid_transport
from dpconfig.domain.domain_errors import DeviceBusyError, DeviceReplyError, DeviceTimeoutError, HidRequestError


DELETE_FILE = 17
CREATE_DIR = 18


class FakeClock:
    """A clock that moves one second per sleep, so the busy deadline is reached without waiting."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += 1.0

    def pacing(self) -> hid_transport.Pacing:
        return hid_transport.Pacing(busy_timeout_s=3.0, sleep=self.sleep, clock=lambda: self.now)


def _device(bus: FakeHidBus, fw: FakeFirmware) -> FakeHidDevice:
    bus.add_device(b'dp20', fw)
    dev = bus.device()
    dev.open_path(b'dp20')
    return dev


def test_make_frame_layout() -> None:
    frame = hid_transport.make_frame(15, [1, 2, 3], length=3)
    assert frame[:7] == [5, 3, 15, 1, 2, 3, 0]
    assert len(frame) == 64
    assert hid_transport.make_frame(0) == [5] + [0] * 63


def test_make_frame_payload_limit() -> None:
    assert hid_transport.make_frame(14, [1] * 61)[-1] == 1
    with pytest.raises(HidRequestError, match=r'^HID payload too long: 62 > 61 bytes$'):
        hid_transport.make_frame(14, [1] * 62)


def test_text_payload_is_one_byte_per_char() -> None:
    assert hid_transport.text_payload('/a\xe9') == [0x2F, 0x61, 0xE9]


def test_b74_text_payload_refuses_a_character_above_one_byte() -> None:
    """B74 (fixed): hidapi raised a bare ``ValueError`` for it at the write; the text is the same."""
    assert hid_transport.text_payload('\xff') == [0xFF]
    with pytest.raises(HidRequestError, match=r'^bytes must be in range\(0, 256\)$'):
        hid_transport.text_payload('/\u0100')


def test_request_returns_ok_reply(hid_bus: FakeHidBus) -> None:
    dev = _device(hid_bus, FakeFirmware(model=20))
    reply = hid_transport.request(dev, hid_transport.make_frame(DELETE_FILE, [47]), 'deleting /')
    assert reply[2] == 0
    assert hid_bus.transcript[1:] == [f'write {bytes(hid_transport.make_frame(DELETE_FILE, [47])).hex()}', 'read']


@pytest.mark.parametrize('status', [1, 3, 6])
def test_request_raises_on_any_status_but_ok(hid_bus: FakeHidBus, status: int) -> None:
    fw = FakeFirmware(model=20)
    fw.status_override[CREATE_DIR] = status
    dev = _device(hid_bus, fw)
    with pytest.raises(DeviceReplyError, match=rf'status {status}\) while creating folder /p'):
        hid_transport.request(dev, hid_transport.make_frame(CREATE_DIR, [47, 112]), 'creating folder /p')


def test_request_resends_while_busy(hid_bus: FakeHidBus) -> None:
    fw = FakeFirmware(model=20)
    fw.busy_replies[DELETE_FILE] = 2
    dev = _device(hid_bus, fw)
    clock = FakeClock()
    hid_transport.request(dev, hid_transport.make_frame(DELETE_FILE, [47]), 'deleting /', clock.pacing())
    assert [entry.split()[0] for entry in hid_bus.transcript[1:]] == ['write', 'read'] * 3
    assert clock.sleeps == [hid_transport.Pacing().retry_delay_s] * 2


def test_request_gives_up_after_the_busy_deadline(hid_bus: FakeHidBus) -> None:
    fw = FakeFirmware(model=20)
    fw.status_override[DELETE_FILE] = hid_transport.STATUS_BUSY
    dev = _device(hid_bus, fw)
    clock = FakeClock()
    with pytest.raises(DeviceBusyError, match='stayed busy'):
        hid_transport.request(dev, hid_transport.make_frame(DELETE_FILE, [47]), 'deleting /', clock.pacing())
    assert len(clock.sleeps) == 3


def test_exchange_raises_when_no_reply_arrives(hid_bus: FakeHidBus) -> None:
    fw = FakeFirmware(model=20)
    vars(fw)['handle'] = lambda packet: None
    dev = _device(hid_bus, fw)
    with pytest.raises(DeviceTimeoutError, match='did not answer within 5 s while reading /x'):
        hid_transport.exchange(dev, hid_transport.make_frame(11), 'reading /x')
    assert hid_bus.transcript[-1] == 'read timeout'


def test_exchange_does_not_check_the_status_byte(hid_bus: FakeHidBus) -> None:
    # READ_FILE puts the chunk length at [2]; exchange must not read it as a status.
    fw = FakeFirmware(model=20)
    fw.sd.put('x', b'ab')
    dev = _device(hid_bus, fw)
    hid_transport.exchange(dev, hid_transport.make_frame(33, hid_transport.text_payload('x')), 'opening x')
    assert hid_transport.exchange(dev, hid_transport.make_frame(11), 'reading x')[2:5] == [2, 0x61, 0x62]


def test_errors_are_domain_errors() -> None:
    from dpconfig.domain.domain_errors import DeviceError, DuckypadError

    for error in (DeviceBusyError, DeviceReplyError, DeviceTimeoutError):
        assert issubclass(error, DeviceError)
    assert issubclass(DeviceError, DuckypadError)
