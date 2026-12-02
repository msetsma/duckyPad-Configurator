"""B102, B109: Connect over the real 2020 dump; a failed file read or open ends like every other ``DeviceError``."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import hid
import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, FakeGui, make_connect_run, session_of
from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard
from profile_support import make_setting

from dpconfig.adapters import dp20_dumpsd
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD, DuckyPadDevice


READ_FILE = 11
OPEN_FOR_READING = 33
HIDMSG = 4
OLD_INFO = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'OLD', 'hid_path': b'old'}
DP20_INFO = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'NEW20', 'hid_path': b'dp20', 'fw_version': '3.0.4'}


def _failing_firmware(good_reads: int) -> FakeFirmware:
    """A 2020 whose READ_FILE answers FR_DISK_ERR (1) with no data after ``good_reads`` chunks."""
    fw = FakeFirmware(model=DP_MODEL_OG_DUCKYPAD)
    fw.sd = FakeSdCard({'profile_info.txt': b'1 Main\n', 'profile_Main/key1.txt': b'STRING ' + b'a' * 200})
    original = fw.handle
    reads: list[int] = []

    def handle(packet: Sequence[int]) -> list[int] | None:
        if packet[2] == READ_FILE:
            reads.append(1)
            if len(reads) > good_reads:
                return [4, 1] + [0] * 62
        return original(packet)

    vars(fw)['handle'] = handle
    return fw


def _refusing_firmware(status: int) -> FakeFirmware:
    """A 2020 that answers every open for reading with ``status``."""
    fw = FakeFirmware(model=DP_MODEL_OG_DUCKYPAD)
    fw.sd = FakeSdCard({'profile_info.txt': b'1 Main\n', 'profile_Main/key1.txt': b'STRING ' + b'a' * 200})
    fw.status_override[OPEN_FOR_READING] = status
    return fw


def _previous_device() -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.device_type = DP_MODEL_OG_DUCKYPAD
    device.connection_type = HIDMSG
    device.info_dict = OLD_INFO
    return device


@pytest.mark.parametrize(
    ('make_firmware', 'argument', 'text'),
    [
        (_failing_firmware, 2, 'could not read profile_Main/key1.txt'),
        (_refusing_firmware, 1, 'could not open profile_Main/key1.txt'),
        (_refusing_firmware, 2, 'busy'),
    ],
    ids=['read_error', 'open_error', 'open_busy'],
)
def test_failed_dump_shows_connect_failed_and_restores(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_firmware: Callable[[int], FakeFirmware],
    argument: int,
    text: str,
) -> None:
    bus = FakeHidBus()
    bus.add_device(b'dp20', make_firmware(argument))
    monkeypatch.setattr(hid, 'device', bus.device)
    old_profiles: list[Any] = ['old profiles']
    before = make_session(
        device=_previous_device(), settings=make_setting(), profiles=old_profiles, root_path='old root'
    )
    gui = FakeGui(scan=[DP20_INFO])
    mirror = tmp_path / 'hid_dump'
    run = make_connect_run(tmp_path, gui, before, dump_sd=dp20_dumpsd.dump_sd, hid_dump_path=str(mirror))

    run.connect_button_click()

    state = session_of(run)
    errors = [call for call in gui.calls if call.startswith('error:')]
    assert len(errors) == 1
    assert text in errors[0]
    assert (state.profiles, state.root_path) == (['old profiles'], 'old root')
    assert (state.device.device_type, state.device.connection_type) == (DP_MODEL_OG_DUCKYPAD, HIDMSG)
    assert state.device.info_dict == OLD_INFO
    assert gui.display == OLD_DISPLAY
    assert 'ui_reset' in gui.calls
    assert 'enable_buttons' not in gui.calls
    assert not (mirror / 'profile_Main' / 'key1.txt').exists()
