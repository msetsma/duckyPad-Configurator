"""F17 ``flash``'s real adapters: the app's HID, drive and file calls behind ``flash.FlashAdapters``.

Shared by the command line (which takes the one-core lock for the run) and the core process (which holds it
for its whole life, so it passes ``flash.HeldByCaller``).

``PadWriter`` is the write port. ``open_card`` is Save's drive wait (``drive_wait.msc_drive_path``: reboot
into USB storage unless mounted). ``copy`` writes ``<name>.part``, syncs it and renames it, so the Pro
never sees a half-written ``DPP_FW_*.bin``. ``eject`` and ``reboot`` are Save's. ``wait_for_pad`` first
waits for the pad to drop off the bus (a Pro in USB storage still answers the info request with its old
version), then for it to answer again; a pad that never drops off is ``PadStayed``, never ``PadBack``.
"""

import os
import shutil
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from dpconfig.adapters import firmware_fetch, hid_op, session_lock
from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common import device_wiring
from dpconfig.service_layer import drive_wait
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.flash import PART_SUFFIX, FlashAdapters, HeldLock, PadBack, PadSilent, PadStayed, PadWait
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = ['GONE_TIMEOUT_S', 'POLL_S', 'PadWriter', 'card_names', 'core_lock', 'real_adapters', 'write_file']

POLL_S = 1.0
GONE_TIMEOUT_S = 15.0  # a reboot drops the pad off USB within a few seconds


def write_file(folder: Path, name: str, data: bytes, fsync: Callable[[int], object] = os.fsync) -> None:
    """``data`` as ``folder / name``, written to ``<name>.part``, synced with ``fsync``, then renamed over any old file."""
    part = folder / (name + PART_SUFFIX)
    with part.open('wb') as file:
        file.write(data)
        file.flush()
        fsync(file.fileno())
    part.replace(folder / name)


def card_names(card: str) -> Sequence[str]:
    """The names of the files at the root of ``card``."""
    return sorted(path.name for path in Path(card).iterdir() if path.is_file())


@dataclass(frozen=True)
class PadWriter:
    """``flash.CardWriter`` over the app's adapters; every outside call is a field, so tests pass fakes."""

    msc_wait: drive_wait.MscWait
    eject_drive: Callable[[str], None]
    sw_reset: Callable[..., object]
    scan: Callable[[], Sequence[DeviceInfo] | None]
    sleep: Callable[[float], object]
    clock: Callable[[], float]
    fsync: Callable[[int], object]

    def open_card(self, info: DeviceInfo) -> str | None:
        return drive_wait.msc_drive_path(info, self.msc_wait)

    def copy(self, data: bytes, card: str, name: str) -> None:
        write_file(Path(card), name, data, self.fsync)

    def eject(self, card: str) -> None:
        self.eject_drive(card)

    def reboot(self, info: DeviceInfo) -> None:
        self.sw_reset(info)

    def _find(self, serial: str) -> DeviceInfo | None:
        found = self.scan() or []
        return next((info for info in found if info['serial'] == serial), None)

    def _poll(self, until: float, done: Callable[[], bool]) -> bool:
        while not done():
            if self.clock() >= until:
                return False
            self.sleep(POLL_S)
        return True

    def wait_for_pad(self, serial: str, timeout_s: float) -> PadWait:
        start = self.clock()
        if not self._poll(start + GONE_TIMEOUT_S, lambda: self._find(serial) is None):
            # what still answers is the old firmware: it never counts as the pad coming back
            console.warning('flash: duckyPad %s still answers %d s after the restart', serial, int(GONE_TIMEOUT_S))
            return PadStayed()
        back: list[DeviceInfo] = []

        def answers() -> bool:
            info = self._find(serial)
            if info is not None:
                back.append(info)
            return info is not None

        return PadBack(back[-1]) if self._poll(start + timeout_s, answers) else PadSilent()


def _find_drive(config: AppConfig, info: DeviceInfo) -> str | None:
    return hid_op.get_duckypad_drive(drive_wait.msc_disk_label(info, config.msc_mountpoint))


def _status(text: str) -> None:
    if text:
        console.info('  %s', text)


def _free_bytes(card: str) -> int:
    return shutil.disk_usage(card).free


def core_lock(app_data: Path) -> Callable[[], HeldLock]:
    """The one-core lock in ``app_data``, opened for one push or one flash (the command line's)."""
    return lambda: session_lock.SessionLock(app_data / session_lock.LOCK_NAME)


def real_adapters(
    config: AppConfig, lock: Callable[[], HeldLock], status: Callable[[str], object] = _status
) -> FlashAdapters:
    """``flash``'s adapters over the app's HID, drive, network calls and ``lock``; ``status`` shows the drive wait."""
    writer = PadWriter(
        msc_wait=device_wiring.msc_wait(config, status, lambda: None),
        eject_drive=hid_op.eject_drive,
        sw_reset=hid_op.duckypad_hid_sw_reset,
        scan=hid_op.scan_duckypads,
        sleep=time.sleep,
        clock=time.monotonic,
        fsync=os.fsync,
    )
    return FlashAdapters(
        scan=hid_op.scan_duckypads,
        find_drive=partial(_find_drive, config),
        writer=writer,
        card_names=card_names,
        free_bytes=_free_bytes,
        read_local=firmware_fetch.read_local,
        newest=firmware_fetch.newest_release,
        download=firmware_fetch.download,
        lock=lock,
    )
