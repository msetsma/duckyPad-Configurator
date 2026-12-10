"""The wait for the duckyPad Pro's USB drive, without Tk (step 7.8; its own module since step 8.4).

The order is as before: status text, ``pump`` (``root.update``), sleep. Every
outside call is injected through ``MscWait``, which ``tk_gui`` builds per call
and ``offload`` wraps so the blocking ones run on the worker.
"""

from collections.abc import Callable
from dataclasses import dataclass

from dpconfig.adapters.console_log import console
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = ['MSC_POLL_S', 'MscWait', 'msc_disk_label', 'msc_drive_path']

MSC_POLL_S = 0.5


@dataclass(frozen=True)
class MscWait:
    """What the wait for the duckyPad's USB drive calls; ``tk_gui.msc_wait`` builds it per call.

    ``mountpoint``: the drive label to look for instead of the device's own (``DUCKYPAD_MS_MOUNTPOINT``);
    ``status``: shows a line in the status bar; ``pump``: lets Tk redraw (``root.update``).
    """

    mountpoint: str | None
    timeout_s: float
    get_drive: Callable[[str], str | None]
    sw_reset: Callable[..., object]
    status: Callable[[str], object]
    pump: Callable[[], object]
    sleep: Callable[[float], object]
    clock: Callable[[], float]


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
    duckypad_drive_path = wait.get_drive(disk_label)
    if duckypad_drive_path is not None:
        return duckypad_drive_path
    wait.sw_reset(dp_info_dict, reboot_into_usb_msc_mode=1)
    return _wait_for_drive(disk_label, wait)


def _wait_for_drive(disk_label: str, wait: MscWait) -> str | None:
    entry_time = wait.clock()
    while True:
        # Read before the lookup, which pumps Tk and can take seconds while Windows mounts the drive:
        # time lost in it always gets one more lookup, which finds a drive that showed up meanwhile.
        started_past_timeout = wait.clock() - entry_time > wait.timeout_s
        duckypad_drive_path = wait.get_drive(disk_label)  # B184
        if duckypad_drive_path is not None or started_past_timeout:
            break
        # Read again for the count, so it shows the time left when it is written.
        time_left = max(0, int(wait.timeout_s - (wait.clock() - entry_time)))
        wait.status(f'duckyPad detected! Waiting for storage... {time_left}')
        wait.pump()
        wait.sleep(MSC_POLL_S)
    wait.status('')
    return duckypad_drive_path
