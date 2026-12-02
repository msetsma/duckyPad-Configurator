import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import hid
import psutil

import hid_transport
from file_op import DpFileOp
from hid_common import scan_duckypads
from hid_transport import (
    HID_COMMAND_CLOSE_FILE,
    HID_COMMAND_CREATE_DIR,
    HID_COMMAND_DELETE_DIR,
    HID_COMMAND_DELETE_FILE,
    HID_COMMAND_OPEN_FILE_FOR_WRITING,
    HID_COMMAND_SW_RESET,
    HID_COMMAND_WRITE_FILE,
    HID_READ_FILE_PATH_SIZE_MAX,
)


if 'win32' in sys.platform:
    import win32api

_logger = logging.getLogger(__name__)


def duckypad_hid_sw_reset(dp_dict: dict, reboot_into_usb_msc_mode: bool | int = False) -> None:
    """Reboot the duckyPad with ``dp_dict``'s serial (rescanned: the HID path can change); write only, no reply."""
    _logger.info('duckypad_hid_sw_reset %s', dp_dict)
    dp_list = scan_duckypads()  # scan again because HID path might have changed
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


def get_duckypad_drive_windows(vol_str):
    removable_drives = [x for x in psutil.disk_partitions() if ('removable' in x.opts.lower() and 'fat' in x.fstype.lower())]
    if len(removable_drives) == 0:
        return None
    for item in removable_drives:
        print("removable drives:", item)
    for item in removable_drives:
        vol_label = win32api.GetVolumeInformation(item.mountpoint)[0]
        if vol_str.strip().lower() in vol_label.strip().lower():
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

# B19 (fixed in step 5): the unmount tools get the mount path as one argument,
# never through a shell, so spaces and shell metacharacters stay part of it.
_EJECT_COMMANDS: dict[str, tuple[str, ...]] = {
    'darwin': ('diskutil', 'unmountDisk', 'force'),
    'linux': ('umount', '-l'),
}
_WINDOWS_EJECT_WAIT_S = 1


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


def eject_drive(vol_str: str) -> None:
    """Unmount the Pro's drive (macOS, Linux); Windows only waits a second before the reboot."""
    _logger.info('ejecting %s', vol_str)
    argv = _eject_argv(vol_str)
    if argv is None:
        if not any(prefix in sys.platform for prefix in _EJECT_COMMANDS):
            time.sleep(_WINDOWS_EJECT_WAIT_S)  # well, good enough for windows
        return
    result = subprocess.run(argv, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        _logger.warning('eject failed (%s): %s', result.returncode, result.stderr.strip())


def make_hid_file_path(file_op: DpFileOp) -> str:
    """The device path of ``file_op``: '/' + local_dir/source_path, at most 55 characters."""
    # B47 (fixed in step 5): the device gets '/' separators on every OS. FAT
    # names cannot hold a backslash, so every backslash here is a separator.
    result = f'{file_op.local_dir}/{file_op.source_path}'.replace('\\', '/')
    result = '/' + result.lstrip('/')
    if len(result) > HID_READ_FILE_PATH_SIZE_MAX:
        raise OSError(f'HID file path too long: {result}')
    return result


def split_file_to_chunks(path: str | os.PathLike[str], chunk_size: int = 60) -> list[bytes]:
    """The bytes of ``path`` in ``chunk_size`` pieces (none for an empty file)."""
    data = Path(path).read_bytes()
    return [data[i : i + chunk_size] for i in range(0, len(data), chunk_size)]


def hid_write_file(file_op: DpFileOp, hid_obj: hid_transport.HidHandle) -> None:
    """Open ``file_op``'s device path for writing (the firmware truncates it), send its chunks, close it."""
    file_path = make_hid_file_path(file_op)
    what = f'writing {file_path}'
    opening = hid_transport.make_frame(HID_COMMAND_OPEN_FILE_FOR_WRITING, hid_transport.text_payload(file_path))
    hid_transport.request(hid_obj, opening, what)
    source = Path(str(file_op.source_parent)) / str(file_op.source_path)
    for this_chunk in split_file_to_chunks(source):
        chunk_frame = hid_transport.make_frame(HID_COMMAND_WRITE_FILE, this_chunk, length=len(this_chunk))
        hid_transport.request(hid_obj, chunk_frame, what)
    hid_transport.request(hid_obj, hid_transport.make_frame(HID_COMMAND_CLOSE_FILE), what)


_PATH_OPCODES = {
    'rmf': (HID_COMMAND_DELETE_FILE, 'deleting'),
    'rmdir': (HID_COMMAND_DELETE_DIR, 'deleting folder'),
    'mkdir': (HID_COMMAND_CREATE_DIR, 'creating folder'),
}


def do_hid_fileop(this_op: DpFileOp, hid_obj: hid_transport.HidHandle) -> None:
    """Run one sync op over HID; a reply other than OK raises ``DeviceReplyError`` (B9, fixed in step 5)."""
    if this_op.action == this_op.copy_file:
        hid_write_file(this_op, hid_obj)
        return
    entry = _PATH_OPCODES.get(str(this_op.action))
    if entry is None:
        return
    opcode, verb = entry
    file_path = make_hid_file_path(this_op)
    frame = hid_transport.make_frame(opcode, hid_transport.text_payload(file_path))
    hid_transport.request(hid_obj, frame, f'{verb} {file_path}')

# duckypad_file_sync_hid (plan + run over HID) moved in S3: planning to sync_plan,
# the HID executor to sync_exec.apply_ops_hid, the wrapper to file_sync.

# sd_path = "./dump"
# modified_path = "./to_write_back"

# dp_list = scan_duckypads()
# if dp_list is None or len(dp_list) == 0:
#     print("no duckypad found")
#     exit()

# dp_path = dp_list[0]['hid_path']
# duckypad_file_sync_hid(dp_path, sd_path, modified_path)


# print(make_hid_file_path("/Users/allen/AppData/Roaming/dekuNukem/duckypad_config/hid_dump/profile_info.txt"))
