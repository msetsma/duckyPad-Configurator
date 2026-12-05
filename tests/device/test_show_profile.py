"""F13: hid_op.show_profile waits for the rebooted duckyPad, matched by serial, and sends opcode 23."""

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus
from dpconfig.adapters import hid_op
from dpconfig.domain.domain_errors import DeviceReplyError, DeviceTimeoutError, HidRequestError


TARGET = {'serial': '1A2B3C4D', 'hid_path': b'stale-path'}
GOTO_WORK = 'write 050017' + b'Work'.hex() + '00' * 57


class FakeClock:
    """``sleep`` advances ``now``; ``on_sleep`` runs at each sleep, as the world changes while Save waits."""

    def __init__(self, on_sleep: object = None) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []
        self.on_sleep = on_sleep

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        if callable(self.on_sleep):
            self.on_sleep()

    def clock(self) -> float:
        return self.now


def _firmware(**kwargs: object) -> FakeFirmware:
    fw = FakeFirmware()
    fw.profile_names = ['Default', 'Work']
    for name, value in kwargs.items():
        setattr(fw, name, value)
    return fw


def _show(clock: FakeClock, name: str = 'Work', timeout_s: float = 2.0) -> None:
    hid_op.show_profile(TARGET, name, timeout_s=timeout_s, sleep=clock.sleep, clock=clock.clock)


def test_switches_the_matching_pad_at_its_new_path(hid_bus: FakeHidBus) -> None:
    fw = hid_bus.add_device(b'new-path', _firmware())
    clock = FakeClock()
    _show(clock)
    assert fw.profile == 2
    assert clock.sleeps == []
    assert GOTO_WORK in hid_bus.transcript


def test_a_non_ascii_name_goes_out_as_utf8(hid_bus: FakeHidBus) -> None:
    fw = hid_bus.add_device(b'pro', _firmware(profile_names=['Default', 'Café']))
    _show(FakeClock(), name='Café')
    assert fw.profile == 2
    assert 'write 050017' + 'Café'.encode().hex() + '00' * 56 in hid_bus.transcript


def test_asks_again_while_the_pad_loads_its_profiles(hid_bus: FakeHidBus) -> None:
    fw = hid_bus.add_device(b'pro', _firmware(loading=2))
    clock = FakeClock()
    _show(clock)
    assert fw.profile == 2
    assert clock.sleeps == [0.5, 0.5]


def test_waits_for_a_pad_that_is_still_rebooting(hid_bus: FakeHidBus) -> None:
    fw = _firmware()
    clock = FakeClock(on_sleep=lambda: hid_bus.add_device(b'back', fw) if len(clock.sleeps) == 3 else None)
    _show(clock)
    assert fw.profile == 2
    assert len(clock.sleeps) == 3


def test_another_pad_is_never_switched(hid_bus: FakeHidBus) -> None:
    other = hid_bus.add_device(b'other', _firmware(serial=1))
    with pytest.raises(DeviceTimeoutError):
        _show(FakeClock())
    assert other.profile == 1
    assert not any(entry.startswith('write 050017') for entry in hid_bus.transcript)


def test_a_name_the_pad_did_not_load_raises_at_once(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'pro', _firmware())
    clock = FakeClock()
    with pytest.raises(DeviceReplyError, match='status 5'):
        _show(clock, name='Gone')
    assert clock.sleeps == []


def test_a_pad_that_never_loads_times_out(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'pro', _firmware(loading=1000))
    clock = FakeClock()
    with pytest.raises(DeviceTimeoutError):
        _show(clock, timeout_s=2.0)
    assert clock.now == pytest.approx(2.0)


def test_a_name_that_does_not_fit_a_frame_sends_nothing(hid_bus: FakeHidBus) -> None:
    hid_bus.add_device(b'pro', _firmware())
    with pytest.raises(HidRequestError):
        _show(FakeClock(), name='x' * 62)
    assert hid_bus.transcript == []
