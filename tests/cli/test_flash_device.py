"""F17 ``flash_device``: the real write port over fake device calls, and the real adapters built without a device."""

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest

from cli.push_fakes import pad_info
from dpconfig.entrypoints.cli import flash_device
from dpconfig.entrypoints.cli.flash_device import PadWriter
from dpconfig.service_layer import drive_wait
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
    calls: list[str], scans: Iterator[Sequence[DeviceInfo] | None] | None = None, drive: str | None = None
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
    )
    return writer, clock


def test_copy_writes_a_part_file_then_renames_it_over_an_old_one(tmp_path: Path) -> None:
    (tmp_path / 'DPP_FW_3.3.6_1.bin').write_bytes(b'half')
    writer, _clock = _writer([])

    writer.copy(b'whole file', str(tmp_path), 'DPP_FW_3.3.6_1.bin')

    assert sorted(path.name for path in tmp_path.iterdir()) == ['DPP_FW_3.3.6_1.bin']
    assert (tmp_path / 'DPP_FW_3.3.6_1.bin').read_bytes() == b'whole file'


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


def test_eject_and_reboot_are_saves_calls() -> None:
    calls: list[str] = []
    writer, _clock = _writer(calls)
    writer.eject('E:\\')
    writer.reboot(pad_info())
    assert calls == ['eject:E:\\', 'reset:AB12:0']


def test_wait_skips_the_old_firmware_still_answering_before_the_restart() -> None:
    old, new = pad_info(fw='3.3.5'), pad_info(fw='3.3.6')
    scans = iter([[old], [old], None, [], [new]])
    writer, clock = _writer([], scans)

    assert writer.wait_for_pad('AB12', 300) == new
    assert clock.now == 3 * flash_device.POLL_S


def test_wait_gives_up_after_the_timeout() -> None:
    scans = iter([[]] * 1000)
    writer, clock = _writer([], scans)
    assert writer.wait_for_pad('AB12', 10) is None
    assert clock.now == pytest.approx(10)


def test_wait_goes_on_when_the_pad_never_drops_off() -> None:
    scans = iter([[pad_info(fw='3.3.5')]] * 1000)
    writer, clock = _writer([], scans)
    assert writer.wait_for_pad('AB12', 300) == pad_info(fw='3.3.5')
    assert clock.now == pytest.approx(flash_device.GONE_TIMEOUT_S)


def test_the_real_adapters_build_without_a_device(tmp_path: Path) -> None:
    adapters = flash_device.real_adapters(AppConfig.from_env({}), tmp_path)
    (tmp_path / 'a.txt').write_text('x', encoding='utf-8')
    (tmp_path / 'sub').mkdir()
    assert adapters.card_names(str(tmp_path)) == ['a.txt']
    assert adapters.free_bytes(str(tmp_path)) > 0
    assert isinstance(adapters.writer, PadWriter)
