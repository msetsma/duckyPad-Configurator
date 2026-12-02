"""Read a duckyPad 2020's SD card over HID into a local mirror folder (``hid_dump``).

The firmware walks only the ``/profile_*`` folders of the profiles it loaded
(``sd_walk`` in dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``) and always
sends ``NEW_DIR`` before a folder's files. Root files are never walked, so
``profile_info.txt`` and ``user_header.txt`` are fetched by name afterwards.

Step 5: every read has a timeout (B11, device part), the handle is closed when
a read fails, ``user_header.txt`` is fetched too (B15), skipped when the card
has none, and a file record before any folder raises ``OSError`` (B49).
"""

import logging
import os
import shutil
from collections.abc import Sequence

import hid

from dpconfig.adapters import hid_transport, scan_md5
from dpconfig.adapters.hid_common import DUCKYPAD_TO_PC_HID_BUF_SIZE
from dpconfig.adapters.hid_transport import (
    HID_COMMAND_DUMP_SD,
    HID_COMMAND_OPEN_FILE_FOR_READING,
    HID_COMMAND_READ_FILE,
    HID_READ_FILE_PATH_SIZE_MAX,
)
from dpconfig.adapters.progress_report import ProgressCallback, report_progress
from dpconfig.domain.domain_errors import DeviceBusyError, DeviceError, DeviceReplyError
from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt


_logger = logging.getLogger(__name__)

SD_WALK_OP_TYPE_INDEX = 1

SD_WALK_OP_ACK = 0
SD_WALK_OP_NEW_DIR = 1
SD_WALK_OP_FILE_CONTENT = 2
SD_WALK_OP_FILE_MD5 = 3
SD_WALK_OP_EOT = 4

_MD5_START = 2
_MD5_END = 18
# FatFs results: f_open's in byte 2 of the open reply, f_read's in byte 1 of the read reply.
_FR_OK = 0
_FR_NO_FILE = 4
_FR_NO_PATH = 5
_MISSING = frozenset({_FR_NO_FILE, _FR_NO_PATH})
# STATUS_BUSY (2) in the length byte, over a zeroed report.
_BUSY_AS_CHUNK = bytes(hid_transport.STATUS_BUSY)

MissList = list[tuple[str, str]]


def read_binary_file(file_path: str | os.PathLike[str]) -> bytes:
    with open(file_path, 'rb') as file:
        return file.read()


def save_to_file(sd_path: str, pc_dump_dir_path: str, file_name: str, file_content: bytes) -> None:
    sd_path = sd_path.lstrip('\\/')
    script_dir = os.path.dirname(os.path.abspath(__file__))
    full_dir_path = os.path.join(script_dir, pc_dump_dir_path, sd_path)
    full_file_path = os.path.join(full_dir_path, file_name)
    os.makedirs(full_dir_path, exist_ok=True)
    with open(full_file_path, 'wb') as file:
        file.write(file_content)


def _open_for_reading(sd_file_path: str, hid_obj: hid_transport.HidHandle) -> int:
    """Open ``sd_file_path`` on the card; the FatFs result (0 = opened)."""
    if len(sd_file_path) > HID_READ_FILE_PATH_SIZE_MAX:
        raise OSError('SD file path too long')
    frame = hid_transport.make_frame(HID_COMMAND_OPEN_FILE_FOR_READING, hid_transport.text_payload(sd_file_path))
    return hid_transport.exchange(hid_obj, frame, f'opening {sd_file_path}')[2]


def _open_error(sd_file_path: str, result: int) -> DeviceError:
    """The error for an open reply other than 0 (B109). BUSY shares the value 2 with FatFs ``FR_INT_ERR``."""
    if result == hid_transport.STATUS_BUSY:
        return DeviceBusyError(
            f'duckyPad was busy (a macro is running) while opening {sd_file_path}.\n\n'
            'Wait for the macro to finish, then press Connect and try again. '
            'If no macro is running, check the SD card.'
        )
    return DeviceReplyError(
        f'duckyPad could not open {sd_file_path} on its SD card (error {result}).\n\n'
        'No profiles were loaded. Check the SD card, then press Connect and try again.'
    )


def _read_chunk(sd_file_path: str, hid_obj: hid_transport.HidHandle) -> bytes:
    """One ``READ_FILE``: reply byte 1 is the FatFs ``f_read`` result, byte 2 the chunk length (0 = end of file)."""
    frame = hid_transport.make_frame(HID_COMMAND_READ_FILE)
    reply = hid_transport.exchange(hid_obj, frame, f'reading {sd_file_path}')
    result, chunk_size = reply[1:3]
    if result != _FR_OK:
        raise DeviceReplyError(
            f'duckyPad could not read {sd_file_path} from its SD card (error {result}).\n\n'
            'No profiles were loaded. Check the SD card, then press Connect and try again.'
        )
    chunk = bytes(reply[3 : 3 + chunk_size])
    if len(chunk) != chunk_size:
        raise DeviceReplyError(
            f'duckyPad sent an incomplete reply while reading {sd_file_path}.\n\n'
            'No profiles were loaded. Check the cable, then press Connect and try again.'
        )
    return chunk


def _shows_busy(previous: bytes, chunk: bytes) -> bool:
    """Whether one of two successive chunks must be a BUSY reply, which is the same report as two NUL bytes of data.

    The firmware fills every chunk but the last, so no data follows a real
    two-byte chunk, and a real one only follows a full chunk.
    """
    return previous == _BUSY_AS_CHUNK or (chunk == _BUSY_AS_CHUNK and len(previous) < hid_transport.MAX_PAYLOAD)


def _read_open_file(sd_file_path: str, hid_obj: hid_transport.HidHandle) -> bytes:
    """``READ_FILE`` until the end of the file; a ``DeviceError`` when a read fails (B102)."""
    chunks: list[bytes] = []
    while chunk := _read_chunk(sd_file_path, hid_obj):
        if chunks and _shows_busy(chunks[-1], chunk):
            raise DeviceBusyError(
                f'duckyPad was busy (a macro is running) while reading {sd_file_path}.\n\n'
                'Wait for the macro to finish, then press Connect and try again.'
            )
        chunks.append(chunk)
    return b''.join(chunks)


def hid_dump_file(sd_file_path: str, hid_obj: hid_transport.HidHandle) -> bytes:
    """The whole file at ``sd_file_path``; a ``DeviceError`` when the card cannot open (B109) or read it."""
    _logger.debug('Reading file: %s', sd_file_path)
    result = _open_for_reading(sd_file_path, hid_obj)
    if result != _FR_OK:
        raise _open_error(sd_file_path, result)
    return _read_open_file(sd_file_path, hid_obj)


def _dump_optional_file(sd_dir: str, sd_file_name: str, dump_dir_path: str, hid_obj: hid_transport.HidHandle) -> None:
    """Copy one file into the mirror, or nothing when the card does not have it (B15)."""
    sd_file_path = f'{sd_dir}/{sd_file_name}'
    result = _open_for_reading(sd_file_path, hid_obj)
    if result in _MISSING:
        return
    if result != _FR_OK:
        raise _open_error(sd_file_path, result)
    save_to_file(sd_dir, dump_dir_path, sd_file_name, _read_open_file(sd_file_path, hid_obj))


def _decode_name(raw: Sequence[int]) -> str:
    """A NUL-terminated name, one ``chr`` per byte (``ValueError`` without a NUL)."""
    raw_list = list(raw)
    return ''.join(chr(c) for c in raw_list[: raw_list.index(0)])


class _Walk:
    """State of one SD walk: the current folder and the files still to read by name."""

    def __init__(self, dump_dir_path: str, backup_md5_dict: dict[str, str], progress: ProgressCallback | None) -> None:
        self.dump_dir_path = dump_dir_path
        self.backup_md5_dict = backup_md5_dict
        self.progress = progress
        self.current_dir: str | None = None
        self.misses: MissList = []

    def folder(self) -> str:
        """The folder of the file records that follow its NEW_DIR."""
        if self.current_dir is None:
            raise OSError('SD walk sent a file before its folder')
        return self.current_dir

    def new_dir(self, reply: Sequence[int]) -> None:
        self.current_dir = _decode_name(reply[2:])

    def file_md5(self, reply: Sequence[int]) -> None:
        folder = self.folder()
        this_file_name = _decode_name(reply[_MD5_END:])
        md5_string = ''.join(f'{x:02x}' for x in reply[_MD5_START:_MD5_END])
        report_progress(self.progress, f'Loading {folder}/{this_file_name}')
        if md5_string in self.backup_md5_dict:
            content = read_binary_file(self.backup_md5_dict[md5_string])
            save_to_file(folder, self.dump_dir_path, this_file_name, content)
        else:
            self.misses.append((folder, this_file_name))

    def file_content(self, reply: Sequence[int]) -> None:
        folder = self.folder()
        file_name_end = reply[2] + 1
        file_content_end = reply[3] + 1
        this_file_name = _decode_name(reply[4:file_name_end])
        report_progress(self.progress, f'Loading {folder}/{this_file_name}')
        content = bytes(reply[file_name_end:file_content_end])
        save_to_file(folder, self.dump_dir_path, this_file_name, content)


def _walk_sd(dp20_h: hid_transport.HidHandle, walk: _Walk) -> bool:
    """Send ``DUMP_SD`` until ``EOT``; False on a short or missing reply (timeout, B11)."""
    frame = hid_transport.make_frame(HID_COMMAND_DUMP_SD)
    handlers = {
        SD_WALK_OP_NEW_DIR: walk.new_dir,
        SD_WALK_OP_FILE_MD5: walk.file_md5,
        SD_WALK_OP_FILE_CONTENT: walk.file_content,
    }
    while True:
        dp20_h.write(frame)
        reply = dp20_h.read(DUCKYPAD_TO_PC_HID_BUF_SIZE, hid_transport.READ_TIMEOUT_MS)
        if len(reply) != DUCKYPAD_TO_PC_HID_BUF_SIZE:
            return False
        op_type = reply[SD_WALK_OP_TYPE_INDEX]
        if op_type == SD_WALK_OP_EOT:
            return True
        handler = handlers.get(op_type)
        if handler is not None:
            handler(reply)


def _read_misses(dp20_h: hid_transport.HidHandle, walk: _Walk) -> None:
    """Read every file the MD5 cache missed, then the root files the walk never covers."""
    for sd_dir, sd_file_name in [*walk.misses, ('', profile_info_dot_txt)]:
        report_progress(walk.progress, f'Loading {sd_dir}/{sd_file_name}')
        raw_bytes = hid_dump_file(f'{sd_dir}/{sd_file_name}', dp20_h)
        save_to_file(sd_dir, walk.dump_dir_path, sd_file_name, raw_bytes)
    report_progress(walk.progress, f'Loading /{user_header_dot_txt}')
    _dump_optional_file('', user_header_dot_txt, walk.dump_dir_path, dp20_h)


def dump_sd(dp_path: bytes, dump_dir_path: str, backup_dir_path: str, progress: ProgressCallback | None = None) -> bool:
    """Mirror the card at ``dp_path`` into ``dump_dir_path``; False when the device stops answering the walk."""
    shutil.rmtree(dump_dir_path, ignore_errors=True)
    walk = _Walk(dump_dir_path, scan_md5.get_md5_dict(backup_dir_path), progress)
    dp20_h = hid.device()
    dp20_h.open_path(dp_path)
    try:
        if not _walk_sd(dp20_h, walk):
            return False
        _read_misses(dp20_h, walk)
    finally:
        dp20_h.close()
    return True
