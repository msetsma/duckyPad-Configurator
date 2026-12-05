"""One frame builder and one request/reply exchange for every duckyPad HID command (step 5).

Every request is a 64-byte report: ``[0]`` report ID 5, ``[1]`` length byte
(``WRITE_FILE`` only), ``[2]`` opcode, ``[3..63]`` payload. Every reply is 64
bytes with the status at ``[2]`` for the status commands.

Facts from the 2020 firmware source (dekuNukem/duckyPad,
``firmware/evo/Src/hid_task.c``), which this module relies on:

- While a key's macro runs, every command is answered ``BUSY`` (2) and not
  run, so resending it is safe.
- ``OPEN_FILE_FOR_WRITING``, ``WRITE_FILE``, ``CREATE_DIR`` and ``DELETE_DIR``
  answer ``GENERIC_ERROR`` (1) when the SD operation fails;
  ``DELETE_FILE`` always answers OK (a missing file is not an error).
- ``READ_FILE`` puts the chunk length at ``[2]`` and ``DUMP_SD`` puts data
  there, so those replies are read with ``exchange`` (timeout only), never
  with ``request`` (busy retry and status check).

B9 (fixed in step 5): ``request`` raises ``DeviceReplyError`` for any status
but OK. B11, device part (fixed in step 5): every read has a timeout and a
silent device raises ``DeviceTimeoutError`` instead of blocking forever.

B152: only Save's file commands use ``request``, and Save adds its own advice
(``save_errors``); ``exchange`` also serves Connect, so its error carries Connect's.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from dpconfig.domain.domain_errors import DeviceBusyError, DeviceReplyError, DeviceTimeoutError, HidRequestError


__all__ = [
    'DEFAULT_PACING',
    'FRAME_SIZE',
    'HID_COMMAND_CLOSE_FILE',
    'HID_COMMAND_CREATE_DIR',
    'HID_COMMAND_DELETE_DIR',
    'HID_COMMAND_DELETE_FILE',
    'HID_COMMAND_DUMP_SD',
    'HID_COMMAND_GOTO_PROFILE_BY_NAME',
    'HID_COMMAND_OPEN_FILE_FOR_READING',
    'HID_COMMAND_OPEN_FILE_FOR_WRITING',
    'HID_COMMAND_READ_FILE',
    'HID_COMMAND_SW_RESET',
    'HID_COMMAND_WRITE_FILE',
    'HID_READ_FILE_PATH_SIZE_MAX',
    'MAX_PAYLOAD',
    'READ_TIMEOUT_MS',
    'REPORT_ID',
    'STATUS_BUSY',
    'STATUS_INDEX',
    'STATUS_NO_PROFILE',
    'STATUS_OK',
    'HidHandle',
    'Pacing',
    'exchange',
    'make_frame',
    'request',
    'text_payload',
]

REPORT_ID = 5
FRAME_SIZE = 64
PAYLOAD_START = 3
MAX_PAYLOAD = FRAME_SIZE - PAYLOAD_START
STATUS_INDEX = 2
STATUS_OK = 0
STATUS_BUSY = 2
# The firmware's answer until it has loaded its profiles (a Pro in MSC mode never has).
STATUS_NO_PROFILE = 4
# An SD write or recursive folder delete on the 2020 takes this long.
READ_TIMEOUT_MS = 5000
# The device replies BUSY while a macro runs.
BUSY_TIMEOUT_S = 10.0
BUSY_RETRY_DELAY_S = 0.05
_MS_PER_S = 1000

HID_COMMAND_READ_FILE = 11
HID_COMMAND_OPEN_FILE_FOR_WRITING = 14
HID_COMMAND_WRITE_FILE = 15
HID_COMMAND_CLOSE_FILE = 16
HID_COMMAND_DELETE_FILE = 17
HID_COMMAND_CREATE_DIR = 18
HID_COMMAND_DELETE_DIR = 19
HID_COMMAND_SW_RESET = 20
HID_COMMAND_GOTO_PROFILE_BY_NAME = 23
HID_COMMAND_DUMP_SD = 32
HID_COMMAND_OPEN_FILE_FOR_READING = 33
HID_READ_FILE_PATH_SIZE_MAX = 55


class HidHandle(Protocol):
    """The part of an open ``hid.device`` this module uses."""

    def write(self, buff: Sequence[int], /) -> int: ...

    def read(self, max_length: int, timeout_ms: int = 0, /) -> list[int]: ...


@dataclass(frozen=True)
class Pacing:
    """Timeouts and the clock of one exchange; tests pass a fake clock and sleep."""

    timeout_ms: int = READ_TIMEOUT_MS
    busy_timeout_s: float = BUSY_TIMEOUT_S
    retry_delay_s: float = BUSY_RETRY_DELAY_S
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


DEFAULT_PACING = Pacing()


def make_frame(opcode: int, payload: Sequence[int] = (), length: int = 0) -> list[int]:
    """A 64-byte request: report ID, ``length`` byte, ``opcode``, ``payload`` from byte 3, zero padded.

    ``HidRequestError`` when ``payload`` does not fit.
    """
    if len(payload) > MAX_PAYLOAD:
        raise HidRequestError(f'HID payload too long: {len(payload)} > {MAX_PAYLOAD} bytes')
    frame = [0] * FRAME_SIZE
    frame[0] = REPORT_ID
    frame[1] = length
    frame[2] = opcode
    frame[PAYLOAD_START : PAYLOAD_START + len(payload)] = payload
    return frame


def text_payload(text: str) -> list[int]:
    """One ``ord(c)`` per character, as the firmware's C strings expect; the zeroed frame ends the string.

    B74 (fixed): a character above 255 raises ``HidRequestError``, with the text of the ``ValueError``
    hidapi used to raise for it.
    """
    try:
        return list(bytes(ord(char) for char in text))
    except ValueError as e:
        raise HidRequestError(str(e)) from e


def exchange(dev: HidHandle, frame: Sequence[int], what: str, pacing: Pacing = DEFAULT_PACING) -> list[int]:
    """Send ``frame`` and return the reply; ``DeviceTimeoutError`` when none arrives in time."""
    dev.write(frame)
    reply = dev.read(FRAME_SIZE, pacing.timeout_ms)
    if len(reply) <= STATUS_INDEX:
        seconds = pacing.timeout_ms / _MS_PER_S
        raise DeviceTimeoutError(
            f'duckyPad did not answer within {seconds:g} s while {what}.',
            'Check the cable, then press Connect and try again.',
        )
    return list(reply)


def request(dev: HidHandle, frame: Sequence[int], what: str, pacing: Pacing = DEFAULT_PACING) -> list[int]:
    """Send a status command: resend while BUSY, return the OK reply, raise on any other status."""
    deadline = pacing.clock() + pacing.busy_timeout_s
    reply = exchange(dev, frame, what, pacing)
    while reply[STATUS_INDEX] == STATUS_BUSY:
        if pacing.clock() >= deadline:
            raise DeviceBusyError(
                f'duckyPad stayed busy (a macro is running) while {what}.',
                'Wait for the macro to finish, then try again.',
            )
        pacing.sleep(pacing.retry_delay_s)
        reply = exchange(dev, frame, what, pacing)
    status = reply[STATUS_INDEX]
    if status != STATUS_OK:
        raise DeviceReplyError(f'duckyPad reported an error (status {status}) while {what}.')
    return reply
