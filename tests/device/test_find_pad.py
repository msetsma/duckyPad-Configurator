"""B154: before a HID sync, Save finds the duckyPad of the last Connect again, by its info reply.

``file_sync.apply_sync`` runs against the fake bus and the 2020 firmware model;
a fake clock replaces the wait for a pad that restarts.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from sync.abort_cases import CASES, INFO, read_tree, reset_tree, write_tree

from device.fake_hid import FakeFirmware, FakeHidBus
from device.test_save_abort import SavingFirmware
from dpconfig.adapters import hid_common, hid_find, stopped_save
from dpconfig.adapters.hid_transport import Pacing
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import (
    DeviceBusyError,
    DeviceChangedError,
    DeviceError,
    DeviceReplyError,
    DeviceTimeoutError,
    DeviceUnreachableError,
)
from dpconfig.service_layer import file_sync
from dpconfig.service_layer.save_errors import KEEP_EDITS_TEXT, save_failed_text


SERIAL = 0x1A2B3C4D
OLD, NEW = CASES['edit_two']
OPEN_READ = 33
HARMLESS = {0, 11, OPEN_READ}


@dataclass  # gate: mutable: a clock that runs
class FakeClock:
    """``sleep`` advances the clock and runs the next planned event."""

    now: float = 0.0
    events: list[Callable[[], object]] = field(default_factory=list)
    sleeps: list[float] = field(default_factory=list)

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.sleeps.append(seconds)
        if self.events:
            self.events.pop(0)()

    def pacing(self) -> Pacing:
        return Pacing(busy_timeout_s=10, retry_delay_s=0.5, sleep=self.sleep, clock=lambda: self.now)


def _pad(
    files: Mapping[str, bytes] = OLD, *, serial: int = SERIAL, model: int = DP_MODEL_OG_DUCKYPAD
) -> SavingFirmware:
    fw = SavingFirmware(files)
    fw.serial, fw.model, fw.fw = serial, model, (3, 0, 4)
    return fw


def _connected(path: bytes = b'old') -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.device_type, device.connection_type = device.dp20, device.hidmsg
    device.info_dict = {
        'hid_path': path,
        'serial': f'{SERIAL:08X}',
        'dp_model': DP_MODEL_OG_DUCKYPAD,
        'fw_version': '3.0.4',
    }
    return device


@dataclass(frozen=True)
class Saving:
    """A mirror of ``OLD`` and a backup of ``NEW``."""

    root: Path
    device: DuckyPadDevice = field(default_factory=_connected)
    clock: FakeClock = field(default_factory=FakeClock)
    texts: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        write_tree(self.mirror, OLD)
        write_tree(self.root / 'backup', NEW)

    @property
    def mirror(self) -> Path:
        return self.root / 'mirror'

    def run(self) -> None:
        plan = file_sync.plan_sync(str(self.mirror), str(self.root / 'backup'))
        file_sync.apply_sync(plan, self.device, self.texts.append, pacing=self.clock.pacing())

    def fails(self, kind: type[DeviceError], bus: FakeHidBus) -> str:
        """The error's Save dialog; nothing was written to any pad, and the mirror is as it was."""
        before = read_tree(self.mirror)
        with pytest.raises(DeviceError) as caught:
            self.run()
        assert type(caught.value) is kind
        assert _opcodes(bus) <= HARMLESS
        assert read_tree(self.mirror) == before
        text = save_failed_text(caught.value)
        assert KEEP_EDITS_TEXT in text
        assert 'press Connect and try again' not in text
        return text


def _opcodes(bus: FakeHidBus) -> set[int]:
    return {bytes.fromhex(packet)[2] for packet in bus.writes()}


@pytest.fixture
def saving(tmp_path: Path) -> Saving:
    return Saving(tmp_path)


def test_same_path_syncs_without_reading_the_card(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = hid_bus.add_device(b'old', _pad())
    saving.run()
    assert fw.sd.files == NEW
    assert OPEN_READ not in _opcodes(hid_bus)
    assert saving.clock.sleeps == []


def test_pad_with_a_new_path_is_found_and_the_record_stays(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = hid_bus.add_device(b'new', _pad())
    before = dict(saving.device.info_dict or {})
    saving.run()
    assert fw.sd.files == NEW
    assert dict(saving.device.info_dict or {}) == before


def test_another_pad_on_the_old_path_is_not_written(hid_bus: FakeHidBus, saving: Saving) -> None:
    """Before the fix it was: the OS may give the freed path to any pad."""
    other = hid_bus.add_device(b'old', _pad(serial=7))
    mine = hid_bus.add_device(b'new', _pad())
    saving.run()
    assert (other.sd.files, mine.sd.files) == (dict(OLD), NEW)


@pytest.mark.parametrize('other', [_pad(serial=7), _pad(model=DP_MODEL_DUCKYPAD_PRO)], ids=['serial', 'model'])
def test_only_another_pad_is_an_error(hid_bus: FakeHidBus, saving: Saving, other: SavingFirmware) -> None:
    hid_bus.add_device(b'old', other)
    text = saving.fails(DeviceUnreachableError, hid_bus)
    assert '1A2B3C4D' in text
    assert 'Nothing was written' in text


def test_no_pad_waits_a_bounded_time(hid_bus: FakeHidBus, saving: Saving) -> None:
    saving.fails(DeviceUnreachableError, hid_bus)
    assert saving.clock.now == 10
    assert len(saving.texts) == 1


def test_pad_that_restarts_is_waited_for(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = _pad()
    saving.clock.events += [lambda: None, lambda: hid_bus.add_device(b'new', fw)]
    saving.run()
    assert fw.sd.files == NEW
    assert saving.clock.now == 6


def test_pad_that_is_busy_again_after_the_start_wait_is_waited_for(hid_bus: FakeHidBus, saving: Saving) -> None:
    """One macro at the press of Save and another one 5 s later must not refuse the Save."""
    fw = _pad()
    hid_bus.add_device(b'old', fw)
    fw.busy_replies[0] = 1
    saving.clock.events += [lambda: None, lambda: fw.busy_replies.update({0: 1})]
    saving.run()
    assert fw.sd.files == NEW
    assert saving.clock.sleeps == [0.5, 5.0, 0.5]


def test_path_that_cannot_be_opened_does_not_hide_the_pad(hid_bus: FakeHidBus, saving: Saving) -> None:
    hid_bus.add_interface(b'a-locked-one')
    fw = hid_bus.add_device(b'new', _pad())
    saving.run()
    assert fw.sd.files == NEW


def test_pad_that_cannot_be_opened(hid_bus: FakeHidBus, saving: Saving) -> None:
    hid_bus.add_interface(b'old')
    assert 'open failed' in saving.fails(DeviceUnreachableError, hid_bus)


def test_failed_enumeration(hid_bus: FakeHidBus, saving: Saving) -> None:
    hid_bus.enumerate_error = OSError('no bus')
    assert 'no bus' in saving.fails(DeviceUnreachableError, hid_bus)


def test_silent_pad_is_a_timeout(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = _pad()
    hid_bus.add_device(b'old', fw)
    fw.budget = 0
    saving.fails(DeviceTimeoutError, hid_bus)


def test_short_info_reply_is_no_match(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = hid_bus.add_device(b'old', _pad())
    fw.reply_length[0] = 5
    saving.fails(DeviceUnreachableError, hid_bus)


def test_busy_pad_is_waited_for(hid_bus: FakeHidBus, saving: Saving) -> None:
    """A macro may run after a restart; the sync itself waits as long for it."""
    fw = hid_bus.add_device(b'old', _pad())
    fw.busy_replies[0] = 3
    saving.run()
    assert fw.sd.files == NEW


def test_pad_that_stays_busy(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = hid_bus.add_device(b'old', _pad())
    fw.busy_replies[0] = 1000
    saving.fails(DeviceBusyError, hid_bus)


@pytest.mark.parametrize('path', [b'old', b'new'])
def test_other_firmware_is_refused(hid_bus: FakeHidBus, saving: Saving, path: bytes) -> None:
    fw = hid_bus.add_device(path, _pad())
    fw.fw = (3, 0, 5)
    text = saving.fails(DeviceChangedError, hid_bus)
    assert '3.0.4' in text
    assert '3.0.5' in text
    assert text.index('Export the profiles') < text.index('press Connect')
    assert 0.5 not in saving.clock.sleeps


def test_other_profile_list_after_a_new_path_is_refused(hid_bus: FakeHidBus, saving: Saving) -> None:
    """The card was swapped or edited; before the fix a Save to a new path always failed."""
    hid_bus.add_device(b'new', _pad({**OLD, INFO: b'1 One\n2 Mine\n'}))
    saving.fails(DeviceChangedError, hid_bus)


@pytest.mark.parametrize('status', [2, 4, 1], ids=['busy', 'no_file', 'card_error'])
def test_profile_list_that_cannot_be_read_is_refused(hid_bus: FakeHidBus, saving: Saving, status: int) -> None:
    fw = hid_bus.add_device(b'new', _pad())
    fw.status_override[OPEN_READ] = status
    text = saving.fails(DeviceBusyError if status == 2 else DeviceReplyError, hid_bus)
    assert 'No profiles were loaded' not in text


class UnpluggedAtOpen(SavingFirmware):
    """The cable is pulled when the card is read."""

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        if packet[2] == OPEN_READ:
            raise OSError('read error')
        return super().handle(packet)


def test_pad_unplugged_while_its_profile_list_is_read(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = UnpluggedAtOpen(OLD)
    fw.serial, fw.model, fw.fw = SERIAL, DP_MODEL_OG_DUCKYPAD, (3, 0, 4)
    hid_bus.add_device(b'new', fw)
    saving.fails(DeviceUnreachableError, hid_bus)


def _stops_then_finishes(hid_bus: FakeHidBus, root: Path, budget: int, *, is_last_run: bool) -> bool:
    """Stop a Save at request ``budget``, replug on another path, save again (B119); False when it needed fewer."""
    old, new = CASES['rename_and_edit']
    saving = Saving(root)
    reset_tree(saving.mirror, old)
    reset_tree(root / 'backup', new)
    fw = _pad(old)
    hid_bus.interfaces.clear()
    hid_bus.firmware.clear()
    hid_bus.add_device(b'old', fw)
    fw.budget, fw.is_last_run = budget, is_last_run
    try:
        saving.run()
    except DeviceError:
        hid_bus.interfaces.clear()
        hid_bus.firmware.clear()
        hid_bus.add_device(b'new', fw)
        fw.restart()
        if stopped_save.is_placeholder(saving.mirror / INFO):
            with pytest.raises(DeviceChangedError):
                saving.run()
            hid_bus.interfaces.clear()
            hid_bus.add_device(b'old', fw)
        saving.run()
        assert fw.sd.files == new
        return True
    return False


@pytest.mark.parametrize('is_last_run', [False, True], ids=['not_run', 'answer_lost'])
@pytest.mark.parametrize('budget', [5, 15])
def test_stopped_save_is_finished_on_a_new_path(
    hid_bus: FakeHidBus, tmp_path: Path, budget: int, is_last_run: bool
) -> None:
    """The card check refuses only an unknown list."""
    assert _stops_then_finishes(hid_bus, tmp_path, budget, is_last_run=is_last_run)


@pytest.mark.slow
def test_save_stopped_at_any_request_is_finished_on_a_new_path(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    for budget in range(1, 200):
        for is_last_run in (False, True):
            if not _stops_then_finishes(hid_bus, tmp_path, budget, is_last_run=is_last_run):
                assert budget > 20
                return
    pytest.fail('the Save never finished')


@pytest.mark.parametrize('is_missing', [True, False], ids=['missing', 'placeholder'])
def test_card_that_cannot_be_compared_is_refused_on_a_new_path(
    hid_bus: FakeHidBus, saving: Saving, is_missing: bool
) -> None:
    """A Save that stopped at ``profile_info.txt``, then maybe another card: nothing shows that it is the same one."""
    info = saving.mirror / INFO
    if is_missing:
        info.unlink()
    else:
        stopped_save.mark_unknown(info)
    fw = _pad()
    hid_bus.add_device(b'new', fw)
    text = saving.fails(DeviceChangedError, hid_bus)
    assert 'USB port' in text
    hid_bus.interfaces.clear()
    hid_bus.add_device(b'old', fw)
    saving.run()
    assert fw.sd.files == NEW


class BootingFirmware(SavingFirmware):
    """Answers the info query at once, but its card is not free before ``ready_at`` (firmware 3.0.4 ``main``)."""

    def __init__(self, clock: FakeClock, ready_at: float) -> None:
        super().__init__(OLD)
        self.clock, self.ready_at = clock, ready_at
        self.serial, self.model, self.fw = SERIAL, DP_MODEL_OG_DUCKYPAD, (3, 0, 4)

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        is_ready = self.clock.now >= self.ready_at
        assert packet[2] == 0 or is_ready, 'file command while the duckyPad starts'
        self.profile = 1 if is_ready else 0
        return super().handle(packet)


@pytest.mark.parametrize('path', [b'old', b'new'])
def test_pad_that_came_back_gets_time_to_start(hid_bus: FakeHidBus, saving: Saving, path: bytes) -> None:
    fw = BootingFirmware(saving.clock, ready_at=4)
    saving.clock.events.append(lambda: hid_bus.add_device(path, fw))
    saving.run()
    assert fw.sd.files == NEW


def test_pad_on_a_new_path_at_once_gets_time_to_start(hid_bus: FakeHidBus, saving: Saving) -> None:
    fw = BootingFirmware(saving.clock, ready_at=4)
    hid_bus.add_device(b'new', fw)
    saving.run()
    assert fw.sd.files == NEW


def test_pad_that_starts_on_its_old_path_gets_time_to_start(hid_bus: FakeHidBus, saving: Saving) -> None:
    """B158: it answers at once, so only its current profile (0 until it has loaded one) shows the restart."""
    fw = BootingFirmware(saving.clock, ready_at=4)
    hid_bus.add_device(b'old', fw)
    saving.run()
    assert fw.sd.files == NEW
    assert saving.clock.sleeps == [5.0]
    assert saving.texts[0] == 'Looking for the duckyPad...'


def test_card_with_a_profile_number_0_waits_once(hid_bus: FakeHidBus, saving: Saving) -> None:
    """Such a card looks like a start for ever; Save must still work, and numbers its profiles from 1."""
    fw = hid_bus.add_device(b'old', _pad())
    fw.profile = 0
    saving.run()
    assert fw.sd.files == NEW
    assert saving.clock.sleeps == [5.0]


def test_starting_pad_on_its_old_path_that_goes_away_is_not_written(hid_bus: FakeHidBus, saving: Saving) -> None:
    hid_bus.add_device(b'old', BootingFirmware(saving.clock, ready_at=4))
    saving.clock.events.append(hid_bus.interfaces.clear)
    saving.fails(DeviceUnreachableError, hid_bus)


@pytest.mark.parametrize(('ready_at', 'sleeps'), [(4, [5.0]), (0, [])], ids=['starting', 'started'])
def test_connect_waits_for_a_pad_that_starts(
    hid_bus: FakeHidBus, saving: Saving, ready_at: float, sleeps: list[float]
) -> None:
    """B158: ``DUMP_SD`` before the profile list is read stops the firmware with "Fatal Error:10"."""
    hid_bus.add_device(b'old', BootingFirmware(saving.clock, ready_at))
    (info,) = hid_common.scan_duckypads()
    hid_find.wait_for_start(info, saving.texts.append, saving.clock.pacing())
    assert saving.clock.sleeps == sleeps
    assert len(saving.texts) == len(sleeps)


def test_pad_that_goes_away_while_it_starts(hid_bus: FakeHidBus, saving: Saving) -> None:
    hid_bus.add_device(b'new', _pad())
    saving.clock.events.append(hid_bus.interfaces.clear)
    assert '1A2B3C4D' in saving.fails(DeviceUnreachableError, hid_bus)


@pytest.mark.parametrize('fault', ['silent', 'busy', 'locked'])
def test_fault_of_another_path_does_not_hide_that_the_pad_is_missing(
    hid_bus: FakeHidBus, saving: Saving, fault: str
) -> None:
    hid_bus.add_device(b'old', _pad(serial=8))
    hid_bus.add_interface(b'other')
    if fault != 'locked':
        other = _pad(serial=7)
        hid_bus.firmware[b'other'] = other
        other.budget = 0 if fault == 'silent' else None
        other.busy_replies[0] = 1000
    text = saving.fails(DeviceUnreachableError, hid_bus)
    assert '1A2B3C4D' in text
    assert 'Nothing was written' in text
    assert {'silent': 'did not answer', 'busy': 'busy', 'locked': 'open failed'}[fault] in text


def test_empty_plan_neither_scans_nor_waits(monkeypatch: pytest.MonkeyPatch, saving: Saving) -> None:
    def no_scan() -> Any:
        raise AssertionError('an empty plan must not scan')

    monkeypatch.setattr('hid.enumerate', no_scan)
    plan = file_sync.plan_sync(str(saving.mirror), str(saving.mirror))
    assert plan.ops == ()
    file_sync.apply_sync(plan, saving.device, pacing=saving.clock.pacing())


def test_duplicate_interfaces_use_the_connect_path(
    hid_bus: FakeHidBus, saving: Saving, platform: Callable[[str], None]
) -> None:
    """macOS and Linux do not filter by usage: one pad may show up twice."""
    platform('linux')
    twin = hid_bus.add_device(b'a-first', FakeFirmware(model=DP_MODEL_OG_DUCKYPAD, fw=(3, 0, 4)))
    fw = hid_bus.add_device(b'old', _pad(), usage=6)
    saving.run()
    assert fw.sd.files == NEW
    assert twin.sd.files == {}
