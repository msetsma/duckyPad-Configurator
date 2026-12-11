import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import hid
import psutil

from dpconfig.adapters import hid_open, hid_transport, posix_volume, win_volume
from dpconfig.adapters.console_log import console
from dpconfig.adapters.hid_common import scan_duckypads
from dpconfig.adapters.hid_transport import (
    HID_COMMAND_CLOSE_FILE,
    HID_COMMAND_CREATE_DIR,
    HID_COMMAND_DELETE_DIR,
    HID_COMMAND_DELETE_FILE,
    HID_COMMAND_GOTO_PROFILE_BY_NAME,
    HID_COMMAND_OPEN_FILE_FOR_WRITING,
    HID_COMMAND_SW_RESET,
    HID_COMMAND_WRITE_FILE,
    HID_READ_FILE_PATH_SIZE_MAX,
    STATUS_BUSY,
    STATUS_INDEX,
    STATUS_NO_PROFILE,
    STATUS_OK,
)
from dpconfig.domain.domain_errors import DeviceReplyError, DeviceTimeoutError, EjectTimeoutError, EjectUnconfirmedError
from dpconfig.domain.file_op import DpFileOp, FileAction


if 'win32' in sys.platform:
    import win32api

__all__ = [
    'EJECT_TIMEOUT_S',
    'SHOW_PROFILE_TIMEOUT_S',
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
    'show_profile',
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
    hid_open.open_path(myh, matching[0])
    try:
        myh.write(frame)
    finally:
        myh.close()


# A Pro back from MSC mode boots and loads its profiles in about 5 s (not measured); allow for a slow card.
SHOW_PROFILE_TIMEOUT_S = 20.0
_SHOW_PROFILE_RETRY_S = 0.5
# Not there yet, or there but still starting: ask again.
_TRY_AGAIN = (None, STATUS_BUSY, STATUS_NO_PROFILE)


def _try_goto(serial: str, frame: list[int]) -> int | None:
    """The status the duckyPad with ``serial`` answers to ``frame``; None when it is not there or does not answer."""
    try:
        matching = [dp['hid_path'] for dp in scan_duckypads() or () if dp['serial'] == serial]
        if not matching:
            return None
        dev = hid.device()
        hid_open.open_path(dev, matching[0])
    except OSError:
        return None
    try:
        return hid_transport.exchange(dev, frame, 'switching profile')[STATUS_INDEX]
    except (OSError, DeviceTimeoutError):
        return None
    finally:
        dev.close()


def show_profile(
    dp_dict: dict,
    name: str,
    timeout_s: float = SHOW_PROFILE_TIMEOUT_S,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """F13: after Save's reset, wait for the duckyPad with ``dp_dict``'s serial and switch it to profile ``name``.

    Opcode 23 (go to profile by name, both firmwares). The pad is matched by serial, like
    ``duckypad_hid_sw_reset``, since its HID path can change after the reboot. While it is gone, busy or still
    loading its profiles (``NO_PROFILE``) the request is sent again until ``timeout_s``, then
    ``DeviceTimeoutError``; any other status but OK (5 when no loaded profile has that name) raises
    ``DeviceReplyError``. ``HidRequestError`` when ``name`` in UTF-8 does not fit a frame (61 bytes).
    """
    # UTF-8, as the app writes the profile names to the card (B54) and the firmware compares bytes (strcmp).
    frame = hid_transport.make_frame(HID_COMMAND_GOTO_PROFILE_BY_NAME, list(name.encode('utf-8')))
    deadline = clock() + timeout_s
    status = _try_goto(dp_dict['serial'], frame)
    while status in _TRY_AGAIN:
        if clock() >= deadline:
            raise DeviceTimeoutError(f'duckyPad did not come back within {timeout_s:g} s to show profile {name!r}.')
        sleep(_SHOW_PROFILE_RETRY_S)
        status = _try_goto(dp_dict['serial'], frame)
    if status != STATUS_OK:
        raise DeviceReplyError(f'duckyPad could not show profile {name!r} (status {status}).')


def _volume_label(mountpoint: str) -> str | None:
    """The label of the Windows volume at ``mountpoint``; None when it went away or is not ready (B170)."""
    try:
        return win32api.GetVolumeInformation(mountpoint)[0]
    except win32api.error as e:
        _logger.info('no volume label for %s: %s', mountpoint, e)
        return None


def get_duckypad_drive_windows(vol_str: str) -> str | None:
    """The first removable FAT drive whose volume label is ``vol_str``, ignoring case and outer spaces (B190)."""
    removable_drives = [x for x in psutil.disk_partitions() if ('removable' in x.opts.lower() and 'fat' in x.fstype.lower())]
    if len(removable_drives) == 0:
        return None
    for item in removable_drives:
        console.info('removable drives: %s', item)
    for item in removable_drives:
        vol_label = _volume_label(item.mountpoint)
        if vol_label is not None and vol_str.strip().lower() == vol_label.strip().lower():
            return item.mountpoint
    return None


# What macOS (`` 1``) and Linux (``1``) add to a mount name that is already in use.
_MOUNT_NUMBER = re.compile(r' ?\d+')


def _is_numbered_mount(name: str, wanted: str) -> bool:
    """Whether the mount name ``name`` is ``wanted`` with the number the OS adds to a second mount of that name."""
    return name.startswith(wanted) and _MOUNT_NUMBER.fullmatch(name[len(wanted) :]) is not None


def _mount_path(text: str) -> PurePosixPath:
    """``text`` as a path after case folding and outer spaces: a leading ``//`` is one ``/`` (B207).

    ``PurePosixPath`` keeps exactly two leading slashes, as POSIX allows, so ``//media`` is not ``/media``.
    """
    path = text.strip().lower()
    return PurePosixPath('/' + path.lstrip('/') if path.startswith('/') else path)


def get_duckypad_drive_mac(vol_str: str) -> str | None:
    """The mount point named ``vol_str``, ignoring case and outer spaces; None when there is none.

    B190 (fixed): the last part of the mount point must be the label, not just contain it, so a mount such as
    ``/mnt/DP24_XXYY_old`` is never the Pro's drive. An exact name comes first, then the name with a number
    (``/Volumes/DP24_XXYY 1``). A ``vol_str`` with a ``/`` (a ``DUCKYPAD_MS_MOUNTPOINT`` path) must be the whole
    mount point, compared as a path, so a trailing or doubled ``/`` does not matter (B196), a leading one included
    (B207).
    """
    wanted = vol_str.strip().lower()
    mountpoints = [part.mountpoint for part in psutil.disk_partitions()]
    if '/' in wanted:
        return next((m for m in mountpoints if _mount_path(m) == _mount_path(wanted)), None)
    names = [(PurePosixPath(m.strip()).name.lower(), m) for m in mountpoints]
    exact = [m for name, m in names if name == wanted]
    numbered = [m for name, m in names if _is_numbered_mount(name, wanted)]
    found = exact + numbered
    return found[0] if found else None


def get_duckypad_drive_linux(vol_str: str) -> str | None:
    return get_duckypad_drive_mac(vol_str)


def get_duckypad_drive(vol_str: str) -> str | None:
    """The path of the drive labelled ``vol_str`` on this OS; None when there is none or ``vol_str`` is blank (B190)."""
    if not vol_str.strip():
        return None
    if 'win32' in sys.platform:
        return get_duckypad_drive_windows(vol_str)
    if 'darwin' in sys.platform:
        return get_duckypad_drive_mac(vol_str)
    if 'linux' in sys.platform:
        return get_duckypad_drive_linux(vol_str)
    return None

# B19
_EJECT_COMMANDS: dict[str, tuple[str, ...]] = {
    'darwin': ('diskutil', 'unmountDisk', 'force'),
    'linux': ('umount', '-l'),
}
# Without a flush (B174) only a real unmount will do; a lazy one succeeds while another program uses the drive.
_UNFLUSHED_EJECT_COMMANDS: dict[str, tuple[str, ...]] = {**_EJECT_COMMANDS, 'linux': ('umount',)}
_SYSTEM_NAMES = {'darwin': 'macOS', 'linux': 'Linux'}
_REBOOT_WAIT_S = 1
EJECT_TIMEOUT_S = 30
_EJECT_TIMEOUT_TEXT = (
    'Your profiles were copied, but the drive is still ejecting after {seconds} seconds:\n{path}\n\n'
    'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. It was not restarted.\n\n'
    'Wait a few minutes. If the drive is still listed in your file manager, eject it there. '
    'Then unplug the duckyPad, plug it in again and press Connect.'
)
_EJECT_UNCONFIRMED_TEXT = (
    'Your profiles were copied, but {system} could not confirm that they are all on the SD card:\n{path}\n{error}\n\n'
    'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. It was not restarted.\n\n'
    'Wait a few minutes. If the drive is still listed in your file manager, eject it there. '
    'Then unplug the duckyPad, plug it in again and press Save again: it writes what is missing. '
    'Your edits are still in this window.'
)


def _unconfirmed(system: str, path: str, error: object) -> EjectUnconfirmedError:
    return EjectUnconfirmedError(_EJECT_UNCONFIRMED_TEXT.format(system=system, path=path, error=error))


def _eject_argv(command: tuple[str, ...], vol_str: str) -> list[str] | None:
    """``command`` with the path of its tool and the drive, or None when the tool is not found."""
    tool = shutil.which(command[0])
    return None if tool is None else [tool, *command[1:], vol_str]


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
        raise _unconfirmed('Windows', vol_str, e) from e


def _unmount(argv: list[str], vol_str: str) -> str | None:
    """Run the unmount command; what went wrong, or None. ``EjectTimeoutError`` when it does not end in time."""
    try:
        returncode, error_text = _run_eject(argv)
    except subprocess.TimeoutExpired as e:
        raise EjectTimeoutError(_EJECT_TIMEOUT_TEXT.format(seconds=EJECT_TIMEOUT_S, path=vol_str)) from e
    return None if returncode == 0 else f'eject failed ({returncode}): {error_text}'


def _eject_posix(platform: str, vol_str: str) -> None:
    """Flush the drive, then unmount it (B174).

    A flushed drive counts as ejected when the unmount fails: on Linux a normal user may
    often not unmount it. A drive whose flush was refused must really be unmounted.
    """
    system = _SYSTEM_NAMES[platform]
    try:
        is_flushed = posix_volume.flush(vol_str, EJECT_TIMEOUT_S)
    except OSError as e:
        raise _unconfirmed(system, vol_str, e) from e
    command = (_EJECT_COMMANDS if is_flushed else _UNFLUSHED_EJECT_COMMANDS)[platform]
    argv = _eject_argv(command, vol_str)
    try:
        problem = f'eject: {command[0]} not found' if argv is None else _unmount(argv, vol_str)
    except EjectTimeoutError as e:
        if is_flushed:
            raise
        raise _unconfirmed(system, vol_str, f'{command[0]} did not end within {EJECT_TIMEOUT_S} seconds.') from e
    if problem is None:
        return
    _logger.warning('%s', problem)
    if not is_flushed:
        raise _unconfirmed(system, vol_str, problem)


def eject_drive(vol_str: str) -> None:
    """Flush and unmount the Pro's drive; Windows also waits a second before the reboot, as it always did (B76).

    ``EjectTimeoutError`` when the unmount does not end in time: the drive may still be written to.
    Its subclass ``EjectUnconfirmedError`` when the files may not all be on the card: on Windows
    also after a timeout, on macOS and Linux when the flush fails or does not end in time, or is
    refused and the unmount does not succeed either (B174).
    """
    _logger.info('ejecting %s', vol_str)
    for platform in _EJECT_COMMANDS:
        if platform in sys.platform:
            _eject_posix(platform, vol_str)
            return
    if 'win32' in sys.platform:
        _eject_windows(vol_str)  # B76
    time.sleep(_REBOOT_WAIT_S)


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
