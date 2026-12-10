"""F17 ``flash_device``: the real write port over fake device calls, and the real adapters built without a device."""

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest

from cli.push_fakes import pad_info
from dpconfig.adapters import session_lock
from dpconfig.entrypoints.common import flash_device
from dpconfig.entrypoints.common.flash_device import PadWriter
from dpconfig.service_layer import drive_wait
from dpconfig.service_layer.flash import PadBack, PadSilent, PadStayed
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.ui_ports import DeviceInfo


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _writer(
    calls: list[str],
    scans: Iterator[Sequence[DeviceInfo] | None] | None = None,
    drive: str | None = None,
    fsync: Callable[[int], object] = lambda fd: None,
) -> tuple[PadWriter, _Clock]:
    clock = _Clock()

    def get_drive(label: str) -> str | None:
        calls.append(f'get_drive:{label}')
        return drive

    def sw_reset(info: DeviceInfo, reboot_into_usb_msc_mode: int = 0) -> None:
        calls.append(f'reset:{info["serial"]}:{reboot_into_usb_msc_mode}')

    wait = drive_wait.MscWait(
        mountpoint=None,
        timeout_s=1,
        get_drive=get_drive,
        sw_reset=sw_reset,
        status=lambda text: None,
        pump=lambda: None,
        sleep=clock.sleep,
        clock=clock.time,
    )
    scan: Callable[[], Sequence[DeviceInfo] | None] = (lambda: next(scans)) if scans is not None else list
    writer = PadWriter(
        msc_wait=wait,
        eject_drive=lambda card: calls.append(f'eject:{card}'),
        sw_reset=sw_reset,
        scan=scan,
        sleep=clock.sleep,
        clock=clock.time,
        fsync=fsync,
    )
    return writer, clock


def test_copy_writes_a_part_file_then_renames_it_over_an_old_one(tmp_path: Path) -> None:
    name = 'DPP_FW_3.3.6_1.bin'
    (tmp_path / name).write_bytes(b'half')
    during: list[dict[str, bytes]] = []

    def fsync(fd: int) -> None:
        # the moment the bytes are on the card: the firmware name must still hold the old file
        del fd
        during.append({path.name: path.read_bytes() for path in sorted(tmp_path.iterdir())})

    writer, _clock = _writer([], fsync=fsync)
    writer.copy(b'whole file', str(tmp_path), name)

    assert during == [{name: b'half', f'{name}.part': b'whole file'}]
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == {name: b'whole file'}


def test_open_card_is_saves_drive_wait(tmp_path: Path) -> None:
    calls: list[str] = []
    writer, _clock = _writer(calls, drive=str(tmp_path))
    assert writer.open_card(pad_info()) == str(tmp_path)
    assert calls == ['get_drive:DP24_AB12']


def test_open_card_reboots_into_usb_storage_when_not_mounted() -> None:
    calls: list[str] = []
    writer, _clock = _writer(calls)
    assert writer.open_card(pad_info()) is None
    assert 'reset:AB12:1' in calls


def test_reboot_restarts_the_pad_out_of_usb_storage() -> None:
    # a restart back into USB storage would never boot the firmware that installs the file
    calls: list[str] = []
    writer, _clock = _writer(calls)
    writer.reboot(pad_info())
    assert calls == ['reset:AB12:0']


def test_wait_skips_the_old_firmware_still_answering_before_the_restart() -> None:
    old, new = pad_info(fw='3.3.5'), pad_info(fw='3.3.6')
    scans = iter([[old], [old], None, [], [new]])
    writer, clock = _writer([], scans)

    assert writer.wait_for_pad('AB12', 300) == PadBack(new)
    assert clock.now == 3 * flash_device.POLL_S


def test_wait_gives_up_after_the_timeout() -> None:
    scans = iter([[]] * 1000)
    writer, clock = _writer([], scans)
    assert writer.wait_for_pad('AB12', 10) == PadSilent()
    assert clock.now == pytest.approx(10)


def test_wait_reports_a_pad_that_never_drops_off_as_not_restarted() -> None:
    # the pad still answering is the old firmware: it must never count as back
    scans = iter([[pad_info(fw='3.3.5')]] * 1000)
    writer, clock = _writer([], scans)
    assert writer.wait_for_pad('AB12', 300) == PadStayed()
    assert clock.now == pytest.approx(flash_device.GONE_TIMEOUT_S)


def test_the_real_adapters_build_without_a_device(tmp_path: Path) -> None:
    card = tmp_path / 'card'
    card.mkdir()
    adapters = flash_device.real_adapters(AppConfig.from_env({}), flash_device.core_lock(tmp_path))
    (card / 'a.txt').write_text('x', encoding='utf-8')
    (card / 'sub').mkdir()
    assert adapters.card_names(str(card)) == ['a.txt']
    assert adapters.free_bytes(str(card)) > 0
    assert isinstance(adapters.writer, PadWriter)


def test_the_command_lines_lock_is_the_one_core_lock_in_app_data(tmp_path: Path) -> None:
    lock = flash_device.core_lock(tmp_path)()
    assert isinstance(lock, session_lock.SessionLock)
    assert lock.try_acquire()
    try:
        assert (tmp_path / session_lock.LOCK_NAME).is_file()
    finally:
        lock.release()
