import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import hid
import psutil

from dpconfig.adapters import hid_transport, win_volume
from dpconfig.adapters.console_log import console
from dpconfig.adapters.hid_common import scan_duckypads
from dpconfig.adapters.hid_transport import (
    HID_COMMAND_CLOSE_FILE,
    HID_COMMAND_CREATE_DIR,
    HID_COMMAND_DELETE_DIR,
    HID_COMMAND_DELETE_FILE,
    HID_COMMAND_OPEN_FILE_FOR_WRITING,
    HID_COMMAND_SW_RESET,
    HID_COMMAND_WRITE_FILE,
    HID_READ_FILE_PATH_SIZE_MAX,
)
from dpconfig.domain.domain_errors import EjectTimeoutError, EjectUnconfirmedError
from dpconfig.domain.file_op import DpFileOp, FileAction


if 'win32' in sys.platform:
    import win32api

__all__ = [
    'EJECT_TIMEOUT_S',
    'do_hid_fileop',
    'duckypad_hid_sw_reset',
    'eject_drive',
    'get_duckypad_drive',
    'get_duckypad_drive_linux',
    'get_duckypad_drive_mac',
    'get_duckypad_drive_windows',
    'hid_write_file',
    'make_hid_file_path',
    'scan_duckypads',
    'split_file_to_chunks',
]

_logger = logging.getLogger(__name__)


def duckypad_hid_sw_reset(dp_dict: dict, reboot_into_usb_msc_mode: bool | int = False) -> None:
    """Reboot the duckyPad with ``dp_dict``'s serial (rescanned: the HID path can change); write only, no reply."""
    _logger.info('duckypad_hid_sw_reset %s', dp_dict)
    dp_list = scan_duckypads()
    if not dp_list:
        return
    matching = [this_dp['hid_path'] for this_dp in dp_list if this_dp['serial'] == dp_dict['serial']]
    if not matching:
        return
    frame = hid_transport.make_frame(HID_COMMAND_SW_RESET, [1] if reboot_into_usb_msc_mode else [])
    myh = hid.device()
    myh.open_path(matching[0])
    try:
        myh.write(frame)
    finally:
        myh.close()


def _volume_label(mountpoint: str) -> str | None:
    """The label of the Windows volume at ``mountpoint``; None when it went away or is not ready (B170)."""
    try:
        return win32api.GetVolumeInformation(mountpoint)[0]
    except win32api.error as e:
        _logger.info('no volume label for %s: %s', mountpoint, e)
        return None


def get_duckypad_drive_windows(vol_str):
    removable_drives = [x for x in psutil.disk_partitions() if ('removable' in x.opts.lower() and 'fat' in x.fstype.lower())]
    if len(removable_drives) == 0:
        return None
    for item in removable_drives:
        console.info('removable drives: %s', item)
    for item in removable_drives:
        vol_label = _volume_label(item.mountpoint)
        if vol_label is not None and vol_str.strip().lower() in vol_label.strip().lower():
            return item.mountpoint
    return None

def get_duckypad_drive_mac(vol_str):
    vol_list = [x for x in psutil.disk_partitions() if vol_str.strip().lower() in x.mountpoint.strip().lower()]
    if len(vol_list) == 0:
        return None
    return vol_list[0].mountpoint

def get_duckypad_drive_linux(vol_str):
    return get_duckypad_drive_mac(vol_str)

def get_duckypad_drive(vol_str):
    if 'win32' in sys.platform:
        return get_duckypad_drive_windows(vol_str)
    elif 'darwin' in sys.platform:
        return get_duckypad_drive_mac(vol_str)
    elif 'linux' in sys.platform:
        return get_duckypad_drive_linux(vol_str)
    return None

# B19
_EJECT_COMMANDS: dict[str, tuple[str, ...]] = {
    'darwin': ('diskutil', 'unmountDisk', 'force'),
    'linux': ('umount', '-l'),
}
_REBOOT_WAIT_S = 1
EJECT_TIMEOUT_S = 30
_EJECT_TIMEOUT_TEXT = (
    'Your profiles were copied, but the drive is still ejecting after {seconds} seconds:\n{path}\n\n'
    'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. It was not restarted.\n\n'
    'Wait a few minutes. If the drive is still listed in your file manager, eject it there. '
    'Then unplug the duckyPad, plug it in again and press Connect.'
)
_EJECT_UNCONFIRMED_TEXT = (
    'Your profiles were copied, but Windows could not confirm that they are all on the SD card:\n{path}\n{error}\n\n'
    'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. It was not restarted.\n\n'
    'Wait a few minutes. If the drive is still listed in your file manager, eject it there. '
    'Then unplug the duckyPad, plug it in again and press Save again: it writes what is missing. '
    'Your edits are still in this window.'
)


def _eject_argv(vol_str: str) -> list[str] | None:
    """The unmount command for this platform, or None (Windows, other platforms, tool not found)."""
    for platform_prefix, command in _EJECT_COMMANDS.items():
        if platform_prefix in sys.platform:
            tool = shutil.which(command[0])
            if tool is None:
                _logger.warning('eject: %s not found', command[0])
                return None
            return [tool, *command[1:], vol_str]
    return None


def _run_eject(argv: list[str]) -> tuple[int, str]:
    """The unmount command's exit code and error text; ``subprocess.TimeoutExpired`` after ``EJECT_TIMEOUT_S``.

    Not ``subprocess.run``: on a timeout that kills the command and then waits for it
    without a limit, and one stuck in the kernel does not die. Here it keeps running, and
    its error text goes to a file, so it has no pipe that could break.
    """
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=errors)
        returncode = process.wait(EJECT_TIMEOUT_S)
        errors.seek(0)
        return returncode, errors.read().decode(errors='replace').strip()


def _eject_windows(vol_str: str) -> None:
    try:
        win_volume.eject(vol_str, EJECT_TIMEOUT_S)
    except (TimeoutError, win_volume.VolumeError) as e:
        raise EjectUnconfirmedError(_EJECT_UNCONFIRMED_TEXT.format(path=vol_str, error=e)) from e


def eject_drive(vol_str: str) -> None:
    """Unmount the Pro's drive; Windows also waits a second before the reboot, as it always did (B76).

    ``EjectTimeoutError`` when that does not end in time: the drive may still be written to.
    On Windows its subclass ``EjectUnconfirmedError``, also when the drive cannot be flushed.
    """
    _logger.info('ejecting %s', vol_str)
    argv = _eject_argv(vol_str)
    if argv is None:
        if 'win32' in sys.platform:
            _eject_windows(vol_str)  # B76
        if not any(prefix in sys.platform for prefix in _EJECT_COMMANDS):
            time.sleep(_REBOOT_WAIT_S)
        return
    try:
        returncode, error_text = _run_eject(argv)
    except subprocess.TimeoutExpired as e:
        raise EjectTimeoutError(_EJECT_TIMEOUT_TEXT.format(seconds=EJECT_TIMEOUT_S, path=vol_str)) from e
    if returncode != 0:  # B174
        _logger.warning('eject failed (%s): %s', returncode, error_text)


def make_hid_file_path(file_op: DpFileOp) -> str:
    """The device path of ``file_op``: '/' + local_dir/source_path, at most 55 characters."""
    result = f'{file_op.local_dir}/{file_op.source_path}'.replace('\\', '/')
    result = '/' + result.lstrip('/')
    if len(result) > HID_READ_FILE_PATH_SIZE_MAX:
        raise OSError(f'HID file path too long: {result}')
    return result


def split_file_to_chunks(path: str | os.PathLike[str], chunk_size: int = 60) -> list[bytes]:
    """The bytes of ``path`` in ``chunk_size`` pieces (none for an empty file)."""
    data = Path(path).read_bytes()
    return [data[i : i + chunk_size] for i in range(0, len(data), chunk_size)]


def hid_write_file(
    file_op: DpFileOp, hid_obj: hid_transport.HidHandle, on_open: Callable[[], None] | None = None
) -> None:
    """Open ``file_op``'s device path for writing (the firmware truncates it), call ``on_open``, send its chunks, close it."""
    file_path = make_hid_file_path(file_op)
    what = f'writing {file_path}'
    opening = hid_transport.make_frame(HID_COMMAND_OPEN_FILE_FOR_WRITING, hid_transport.text_payload(file_path))
    hid_transport.request(hid_obj, opening, what)
    if on_open is not None:
        on_open()
    source = Path(str(file_op.source_parent)) / str(file_op.source_path)
    for this_chunk in split_file_to_chunks(source):
        chunk_frame = hid_transport.make_frame(HID_COMMAND_WRITE_FILE, this_chunk, length=len(this_chunk))
        hid_transport.request(hid_obj, chunk_frame, what)
    hid_transport.request(hid_obj, hid_transport.make_frame(HID_COMMAND_CLOSE_FILE), what)


_PATH_OPCODES: dict[str, tuple[int, str]] = {
    FileAction.DELETE_FILE: (HID_COMMAND_DELETE_FILE, 'deleting'),
    FileAction.RMDIR: (HID_COMMAND_DELETE_DIR, 'deleting folder'),
    FileAction.MKDIR: (HID_COMMAND_CREATE_DIR, 'creating folder'),
}


def do_hid_fileop(
    this_op: DpFileOp, hid_obj: hid_transport.HidHandle, on_open: Callable[[], None] | None = None
) -> None:
    """Run one sync op over HID; a reply other than OK raises ``DeviceReplyError`` (B9, fixed in step 5).

    ``on_open`` is called once the device has opened (and truncated) the file of a copy.
    """
    if this_op.action == FileAction.COPY_FILE:
        hid_write_file(this_op, hid_obj, on_open)
        return
    entry = _PATH_OPCODES.get(this_op.action)
    if entry is None:
        return
    opcode, verb = entry
    file_path = make_hid_file_path(this_op)
    frame = hid_transport.make_frame(opcode, hid_transport.text_payload(file_path))
    hid_transport.request(hid_obj, frame, f'{verb} {file_path}')
