"""The wait for the duckyPad Pro's USB drive, without Tk (step 7.8; its own module since step 8.4).

The order is as before: status text, ``pump`` (``root.update``), sleep. Every
outside call is injected through ``MscWait``, which ``tk_gui`` and the core
process build per call and ``offload`` wraps so the blocking ones run on the
worker. While a lookup runs, its ``tick`` writes the count each time it changed (B184).
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from dpconfig.adapters.console_log import console
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = ['MSC_POLL_S', 'MscWait', 'msc_disk_label', 'msc_drive_path', 'run_lookup_here']

MSC_POLL_S = 0.5
_COUNT_TEXT = 'duckyPad detected! Waiting for storage... {}'


def run_lookup_here(lookup: Callable[[], str | None], tick: Callable[[], object]) -> str | None:
    """The plain ``MscWait.run_lookup``: ``lookup()`` on the caller's thread, so ``tick`` never runs."""
    del tick
    return lookup()


@dataclass(frozen=True)
class MscWait:
    """What the wait for the duckyPad's USB drive calls; ``tk_gui.msc_wait`` builds it per call.

    ``mountpoint``: the drive label to look for instead of the device's own (``DUCKYPAD_MS_MOUNTPOINT``);
    ``status``: shows a line in the status bar; ``pump``: lets Tk redraw (``root.update``);
    ``run_lookup(lookup, tick)``: runs one drive lookup and calls ``tick`` on this thread while it waits
    (``offload`` runs the lookup on the worker; the default runs it here, without a tick).
    """

    mountpoint: str | None
    timeout_s: float
    get_drive: Callable[[str], str | None]
    sw_reset: Callable[..., object]
    status: Callable[[str], object]
    pump: Callable[[], object]
    sleep: Callable[[float], object]
    clock: Callable[[], float]
    run_lookup: Callable[[Callable[[], str | None], Callable[[], object]], str | None] = run_lookup_here


def msc_disk_label(dp_info_dict: DeviceInfo, mountpoint: str | None) -> str:
    """The drive label the duckyPad Pro mounts as, ``DP<model>_<serial>``, unless a mount point is set."""
    if mountpoint:
        return mountpoint
    hid_msg = dp_info_dict['hid_msg']
    return f'DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}'


def msc_drive_path(dp_info_dict: DeviceInfo, wait: MscWait) -> str | None:
    """The duckyPad's drive path; reboots it into USB storage mode first unless it is already mounted.

    None when the drive did not show up within ``wait.timeout_s``.
    """
    disk_label = msc_disk_label(dp_info_dict, wait.mountpoint)
    console.info('disk label should be %s', disk_label)
    duckypad_drive_path = wait.run_lookup(partial(wait.get_drive, disk_label), wait.pump)
    if duckypad_drive_path is not None:
        return duckypad_drive_path
    wait.sw_reset(dp_info_dict, reboot_into_usb_msc_mode=1)
    return _wait_for_drive(disk_label, wait)


class _Countdown:
    """The wait's count in the status line: the time left when it is written, never below 0 (B184)."""

    __slots__ = ('_entry_time', '_shown', '_wait')

    def __init__(self, wait: MscWait) -> None:
        self._wait = wait
        self._entry_time = wait.clock()
        self._shown = self.time_left()

    def elapsed(self) -> float:
        return self._wait.clock() - self._entry_time

    def time_left(self) -> int:
        return max(0, int(self._wait.timeout_s - self.elapsed()))

    def show(self) -> None:
        self._shown = self.time_left()
        self._wait.status(_COUNT_TEXT.format(self._shown))

    def tick(self) -> None:
        """The pump while a lookup runs: the count when it changed, then ``wait.pump``."""
        if self.time_left() != self._shown:
            self.show()
        self._wait.pump()


def _wait_for_drive(disk_label: str, wait: MscWait) -> str | None:
    countdown = _Countdown(wait)
    lookup = partial(wait.get_drive, disk_label)
    while True:
        # Read before the lookup, which pumps Tk and can take seconds while Windows mounts the drive:
        # time lost in it always gets one more lookup, which finds a drive that showed up meanwhile.
        started_past_timeout = countdown.elapsed() > wait.timeout_s
        duckypad_drive_path = wait.run_lookup(lookup, countdown.tick)  # B184
        if duckypad_drive_path is not None or started_past_timeout:
            break
        countdown.show()
        wait.pump()
        wait.sleep(MSC_POLL_S)
    wait.status('')
    return duckypad_drive_path
