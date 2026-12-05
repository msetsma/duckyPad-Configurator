"""In-memory stand-in for hidapi's ``hid`` module and a scripted duckyPad firmware.

The firmware is not in this repository. The file-command replies follow the
2020 firmware source (dekuNukem/duckyPad ``firmware/evo/Src/hid_task.c``):
DELETE_FILE always answers OK, CREATE_DIR fails on an existing folder, a file
that is missing opens with FatFs status 4 (FR_NO_FILE), or 5 (FR_NO_PATH) when
its folder is missing too, and a busy device
answers BUSY without running the command. Where the real firmware behaviour is
UNCERTAIN the choice made here is stated next to the code.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence


__all__ = [
    'DP20_PID',
    'DPP_PID',
    'DUCKYPAD_VID',
    'DUMP_SD_ACK',
    'DUMP_SD_EOT',
    'FakeFirmware',
    'FakeHidBus',
    'FakeHidDevice',
    'FakeHidHangError',
    'FakeSdCard',
    'eot_record',
    'file_content_record',
    'file_md5_record',
    'new_dir_record',
]

REPORT_SIZE = 64
DUCKYPAD_VID = 0x0483
DP20_PID = 0xD11C
DPP_PID = 0xD11D
DUCKYPAD_USAGE = 58

STATUS_OK = 0
STATUS_ERROR = 1
STATUS_BUSY = 2
STATUS_NO_PROFILE = 4
STATUS_INVALID_ARG = 5
FR_NO_FILE = 4
FR_NO_PATH = 5

OP_INFO = 0
OP_READ_FILE = 11
OP_OPEN_WRITE = 14
OP_WRITE_FILE = 15
OP_CLOSE_FILE = 16
OP_DELETE_FILE = 17
OP_CREATE_DIR = 18
OP_DELETE_DIR = 19
OP_SW_RESET = 20
OP_GOTO_NAME = 23
OP_SET_RTC = 0x1A
OP_DUMP_SD = 32
OP_OPEN_READ = 33

DUMP_SD_ACK = 0
DUMP_SD_NEW_DIR = 1
DUMP_SD_FILE_CONTENT = 2
DUMP_SD_FILE_MD5 = 3
DUMP_SD_EOT = 4

# Assumption: the firmware returns at most 60 bytes per READ_FILE reply.
READ_CHUNK = 60
# Assumption: the reply's report-ID byte; the PC code never reads it.
REPLY_BYTE0 = 4


class FakeHidHangError(Exception):
    """A read with no reply pending; real hidapi would block forever."""


def _pad(values: Sequence[int]) -> list[int]:
    if len(values) > REPORT_SIZE:
        raise ValueError('record longer than one report')
    return list(values) + [0] * (REPORT_SIZE - len(values))


def _cstr(packet: Sequence[int], start: int) -> str:
    tail = list(packet[start:])
    end = tail.index(0) if 0 in tail else len(tail)
    return ''.join(chr(c) for c in tail[:end])


def new_dir_record(name: str) -> list[int]:
    """DUMP_SD record: enter directory ``name``."""
    return _pad([REPLY_BYTE0, DUMP_SD_NEW_DIR, *name.encode('latin-1'), 0])


def file_content_record(name: str, content: bytes) -> list[int]:
    """DUMP_SD record carrying a small file inline (name and content in one report)."""
    raw_name = name.encode('latin-1')
    name_end = 4 + len(raw_name) + 1
    content_end = name_end + len(content)
    head = [REPLY_BYTE0, DUMP_SD_FILE_CONTENT, name_end - 1, content_end - 1]
    return _pad([*head, *raw_name, 0, *content])


def file_md5_record(name: str, content: bytes) -> list[int]:
    """DUMP_SD record carrying the MD5 of a file the PC may already have."""
    digest = hashlib.md5(content, usedforsecurity=False).digest()
    return _pad([REPLY_BYTE0, DUMP_SD_FILE_MD5, *digest, *name.encode('latin-1'), 0])


def eot_record() -> list[int]:
    """DUMP_SD record: end of transfer."""
    return _pad([REPLY_BYTE0, DUMP_SD_EOT])


class FakeSdCard:
    """A flat in-memory SD card; paths use '/' and have no leading slash."""

    def __init__(self, files: Mapping[str, bytes] | None = None) -> None:
        self.files: dict[str, bytes] = {}
        self.dirs: set[str] = set()
        for path, content in (files or {}).items():
            self.put(path, content)

    @staticmethod
    def norm(path: str) -> str:
        """Firmware path to card key: FatFs takes both separators and drops dots and spaces after each name."""
        segments = path.replace('\\', '/').strip('/').split('/')
        return '/'.join(segment.rstrip(' .') for segment in segments)

    def put(self, path: str, content: bytes) -> None:
        key = self.norm(path)
        self.files[key] = bytes(content)
        parent = key.rpartition('/')[0]
        if parent:
            self.dirs.add(parent)

    def remove_file(self, path: str) -> bool:
        return self.files.pop(self.norm(path), None) is not None

    def remove_dir(self, path: str) -> bool:
        """Assumption: DELETE_DIR is recursive (the diff never empties a folder first)."""
        key = self.norm(path)
        if key not in self.dirs:
            return False
        self.dirs.discard(key)
        for name in [f for f in self.files if f.startswith(key + '/')]:
            del self.files[name]
        return True

    def snapshot(self) -> dict[str, object]:
        """Deterministic view for goldens: sorted dirs and hex file contents."""
        return {'dirs': sorted(self.dirs), 'files': {k: self.files[k].hex() for k in sorted(self.files)}}

    def walk_records(self) -> list[list[int]]:
        """DUMP_SD records: each top-level folder, its files inline when they fit, else MD5.

        Assumption: the firmware walks only top-level folders (root files such as
        profile_info.txt are fetched separately by the PC).
        """
        records: list[list[int]] = []
        for folder in sorted(d for d in self.dirs if '/' not in d):
            records.append(new_dir_record(folder))
            prefix = folder + '/'
            for key in sorted(k for k in self.files if k.startswith(prefix) and '/' not in k[len(prefix) :]):
                name, content = key[len(prefix) :], self.files[key]
                fits = 4 + len(name) + 1 + len(content) <= REPORT_SIZE
                records.append(file_content_record(name, content) if fits else file_md5_record(name, content))
        records.append(eot_record())
        return records


class FakeFirmware:
    """Scripted duckyPad firmware: one reply per request, like the real device."""

    def __init__(self, *, model: int = 24, fw: tuple[int, int, int] = (3, 10, 0), serial: int = 0x1A2B3C4D) -> None:
        self.model = model
        self.fw = fw
        self.serial = serial
        self.profile = 1  # The current profile; a 2020 says 0 until it has loaded one (B158).
        self.sd = FakeSdCard()
        self.walk: list[list[int]] | None = None
        self.status_override: dict[int, int] = {}
        self.busy_replies: dict[int, int] = {}
        self.reply_length: dict[int, int] = {}
        self.resets: list[int] = []
        self.rtc: list[tuple[int, int]] = []
        self.profile_names: list[str] = []  # The loaded profiles, in profile_info.txt order (opcode 23).
        self.loading = 0  # How many more requests get NO_PROFILE, as while the firmware boots.
        self._reading: bytes | None = None
        self._writing: tuple[str, bytearray] | None = None
        self._handlers: dict[int, Callable[[Sequence[int]], list[int] | None]] = {
            OP_INFO: self._info,
            OP_READ_FILE: self._read_file,
            OP_OPEN_WRITE: self._open_write,
            OP_WRITE_FILE: self._write_file,
            OP_CLOSE_FILE: self._close_file,
            OP_DELETE_FILE: self._delete_file,
            OP_CREATE_DIR: self._create_dir,
            OP_DELETE_DIR: lambda p: self._status(self.sd.remove_dir(_cstr(p, 3))),
            OP_SW_RESET: self._sw_reset,
            OP_GOTO_NAME: self._goto_name,
            OP_SET_RTC: self._set_rtc,
            OP_DUMP_SD: self._dump_sd,
            OP_OPEN_READ: self._open_read,
        }

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        """Reply to one 64-byte request, or None when the firmware sends nothing."""
        opcode = packet[2]
        if self.busy_replies.get(opcode, 0) > 0:
            self.busy_replies[opcode] -= 1
            return _pad([REPLY_BYTE0, 0, STATUS_BUSY])
        if opcode in self.status_override:
            reply: list[int] | None = _pad([REPLY_BYTE0, 0, self.status_override[opcode]])
        else:
            handler = self._handlers.get(opcode)
            reply = self._status(ok=False) if handler is None else handler(packet)
        if reply is not None and opcode in self.reply_length:
            reply = reply[: self.reply_length[opcode]]
        return reply

    @staticmethod
    def _status(ok: bool) -> list[int]:
        return _pad([REPLY_BYTE0, 0, STATUS_OK if ok else STATUS_ERROR])

    def _info(self, packet: Sequence[int]) -> list[int]:
        return _pad([REPLY_BYTE0, 0, STATUS_OK, *self.fw, self.model, *self.serial.to_bytes(4, 'big'), self.profile])

    def info(self, path: bytes) -> dict[str, object]:
        """The info record Connect keeps for this duckyPad at ``path``."""
        version = '.'.join(str(number) for number in self.fw)
        return {'hid_path': path, 'serial': f'{self.serial:08X}', 'dp_model': self.model, 'fw_version': version}

    def _open_read(self, packet: Sequence[int]) -> list[int]:
        path = self.sd.norm(_cstr(packet, 3))
        self._reading = self.sd.files.get(path)
        folder = path.rpartition('/')[0]
        missing = FR_NO_PATH if folder and folder not in self.sd.dirs else FR_NO_FILE
        return _pad([REPLY_BYTE0, 0, STATUS_OK if self._reading is not None else missing])

    def _read_file(self, packet: Sequence[int]) -> list[int]:
        data = self._reading or b''
        chunk, self._reading = data[:READ_CHUNK], data[READ_CHUNK:]
        return _pad([REPLY_BYTE0, 0, len(chunk), *chunk])

    def _open_write(self, packet: Sequence[int]) -> list[int]:
        path = _cstr(packet, 3)
        folder = self.sd.norm(path).rpartition('/')[0]
        if folder and folder not in self.sd.dirs:
            return self._status(ok=False)  # f_open never creates a folder (FR_NO_PATH).
        self._writing = (path, bytearray())
        return self._status(ok=True)

    def _write_file(self, packet: Sequence[int]) -> list[int]:
        if self._writing is None:
            return self._status(ok=False)
        self._writing[1].extend(packet[3 : 3 + packet[1]])
        return self._status(ok=True)

    def _close_file(self, packet: Sequence[int]) -> list[int]:
        if self._writing is None:
            return self._status(ok=False)
        path, data = self._writing
        self.sd.put(path, bytes(data))
        self._writing = None
        return self._status(ok=True)

    def _delete_file(self, packet: Sequence[int]) -> list[int]:
        # The firmware ignores f_unlink's result: a missing file still answers OK.
        self.sd.remove_file(_cstr(packet, 3))
        return self._status(ok=True)

    def _create_dir(self, packet: Sequence[int]) -> list[int]:
        path = self.sd.norm(_cstr(packet, 3))
        if path in self.sd.dirs:
            return self._status(ok=False)
        self.sd.dirs.add(path)
        return self._status(ok=True)

    def _sw_reset(self, packet: Sequence[int]) -> None:
        self.resets.append(packet[3])

    def _goto_name(self, packet: Sequence[int]) -> list[int]:
        if self.loading > 0:
            self.loading -= 1
            return _pad([REPLY_BYTE0, 0, STATUS_NO_PROFILE])
        tail = bytes(packet[3:])
        name = tail[: tail.index(0) if 0 in tail else len(tail)].decode('utf-8', 'replace')
        if name not in self.profile_names:
            return _pad([REPLY_BYTE0, 0, STATUS_INVALID_ARG])
        self.profile = self.profile_names.index(name) + 1
        return self._status(ok=True)

    def _set_rtc(self, packet: Sequence[int]) -> list[int]:
        ts = int.from_bytes(bytes(packet[3:7]), 'little')
        offset = int.from_bytes(bytes(packet[7:9]), 'little', signed=True)
        self.rtc.append((ts, offset))
        return self._status(ok=True)

    def _dump_sd(self, packet: Sequence[int]) -> list[int]:
        if self.walk is None:
            self.walk = self.sd.walk_records()
        return self.walk.pop(0) if self.walk else eot_record()


class FakeHidDevice:
    """Mimics the ``hid.device`` object from the hidapi binding."""

    def __init__(self, bus: FakeHidBus) -> None:
        self._bus = bus
        self._firmware: FakeFirmware | None = None
        self._pending: list[list[int]] = []
        self.path: bytes | None = None

    def open_path(self, path: bytes) -> None:
        firmware = self._bus.firmware.get(path)
        if firmware is None:
            raise OSError('open failed')
        self.path, self._firmware = path, firmware
        self._bus.log(f'open {path.decode()}')

    def write(self, buff: Sequence[int]) -> int:
        if self._firmware is None:
            raise OSError('not open')
        data = bytes(buff)
        self._bus.log(f'write {data.hex()}')
        reply = self._firmware.handle(list(data))
        if reply is not None:
            self._pending.append(reply)
        return len(data)

    def read(self, max_length: int, timeout_ms: int = 0) -> list[int]:
        if not self._pending:
            if timeout_ms > 0:
                # hidapi returns an empty list when the timeout passes.
                self._bus.log('read timeout')
                return []
            raise FakeHidHangError('read with no reply pending')
        self._bus.log('read')
        return self._pending.pop(0)[:max_length]

    def set_nonblocking(self, v: int) -> int:
        return 0

    def close(self) -> None:
        self._bus.log(f'close {self.path.decode() if self.path else None}')
        self._firmware = None


class FakeHidBus:
    """Replaces ``hid.enumerate`` and ``hid.device``; records every device call."""

    def __init__(self) -> None:
        self.interfaces: list[dict[str, object]] = []
        self.firmware: dict[bytes, FakeFirmware] = {}
        self.transcript: list[str] = []
        self.enumerate_error: Exception | None = None

    def add_interface(
        self, path: bytes, *, pid: int = DPP_PID, usage: int = DUCKYPAD_USAGE, vid: int = DUCKYPAD_VID
    ) -> None:
        """An enumerated HID interface; only paths given firmware can be opened."""
        entry: dict[str, object] = {'path': path, 'vendor_id': vid, 'product_id': pid, 'usage': usage}
        entry |= {'usage_page': 0xFF00, 'interface_number': 0, 'serial_number': '', 'product_string': 'duckyPad'}
        self.interfaces.append(entry)

    def add_device(
        self, path: bytes, firmware: FakeFirmware, *, pid: int = DPP_PID, usage: int = DUCKYPAD_USAGE
    ) -> FakeFirmware:
        self.add_interface(path, pid=pid, usage=usage)
        self.firmware[path] = firmware
        return firmware

    def log(self, entry: str) -> None:
        self.transcript.append(entry)

    def writes(self) -> list[str]:
        """Hex of every request packet, in order."""
        return [e.removeprefix('write ') for e in self.transcript if e.startswith('write ')]

    def enumerate(self, vendor_id: int = 0, product_id: int = 0) -> list[dict[str, object]]:
        if self.enumerate_error is not None:
            raise self.enumerate_error
        return [dict(i) for i in self.interfaces]

    def device(self) -> FakeHidDevice:
        return FakeHidDevice(self)
