"""Find the duckyPad of the last Connect again before Save writes to it over HID (B154).

The OS may give a duckyPad another path after a replug or a restart, and its
old path to another one. So each Save asks every duckyPad for its info reply
and takes the one with the serial and model that Connect saw. The info query
and the read of ``profile_info.txt`` change nothing on the card.

The mirror of the card is from Connect. Another firmware version is refused:
Connect checks the version, and an update may come with another card content.
On a new path the card's ``profile_info.txt`` must equal the mirror's. That
finds most swapped cards, not an edit of other files.

A 2020 answers the info query before it has read its card at start, and file
commands then run in between (firmware 3.0.4: USB starts first in ``main``, the
commands run in the USB interrupt). So a pad that was away, or has a new path,
gets ``_START_S`` before any file command. So does one whose info reply names
profile 0 (B158): firmware 3.0.0 to 3.0.4 says 0 until it has loaded its first
profile, and the app numbers profiles from 1. Not seen: the last moment of a
start, after that number is set, when the firmware writes ``dpp_config.txt``.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import hid

from dpconfig.adapters import dp20_dumpsd, hid_common, hid_open, stopped_save
from dpconfig.adapters.hid_transport import STATUS_BUSY, STATUS_INDEX, STATUS_OK, Pacing
from dpconfig.adapters.progress_report import ProgressCallback, report_progress
from dpconfig.domain.domain_errors import (
    DeviceBusyError,
    DeviceChangedError,
    DeviceError,
    DeviceReplyError,
    DeviceTimeoutError,
    DeviceUnreachableError,
)
from dpconfig.domain.dp_constants import profile_info_dot_txt


__all__ = ['FIND_PACING', 'find_connected_path', 'wait_for_start']

_logger = logging.getLogger(__name__)

# A pad that Save just restarted needs a few seconds; one that runs a macro gets as long as in the sync.
FIND_PACING = Pacing(retry_delay_s=0.5)
# The serial ends at byte 10 of the info reply.
_INFO_SIZE = 11
_CURRENT_PROFILE_INDEX = 11
# Not measured on a device.
_START_S = 5.0
_NOTHING_WRITTEN = 'Nothing was written to the SD card.'
_LOOKING_STATUS = 'Looking for the duckyPad...'


@dataclass(frozen=True)
class _Look:
    """What one path, or one pass over all of them, gave: an info reply, or why there is none."""

    info: Mapping[str, Any] | None
    error: DeviceError | None = None


def _may_be_starting(info: Mapping[str, Any]) -> bool:
    """The 2020 has no current profile yet, or is on a profile number 0, which this app never writes."""
    return list(info['hid_msg'][_CURRENT_PROFILE_INDEX : _CURRENT_PROFILE_INDEX + 1]) == [0]


def wait_for_start(
    info: Mapping[str, Any], progress: ProgressCallback | None = None, pacing: Pacing = FIND_PACING
) -> None:
    """Give a 2020 time to start when its info reply says that it may be starting (B158); sends nothing."""
    if _may_be_starting(info):
        report_progress(progress, _LOOKING_STATUS)
        pacing.sleep(_START_S)


def _unreachable(error: OSError) -> DeviceUnreachableError:
    return DeviceUnreachableError(f'The computer could not reach the duckyPad ({error}). {_NOTHING_WRITTEN}')


def _ask(path: bytes) -> _Look:
    """The info reply at ``path``; neither it nor an error when the reply is no valid one."""
    try:
        reply = hid_common.query_info(path)
    except OSError as e:
        return _Look(None, _unreachable(e))
    except DeviceTimeoutError as e:
        return _Look(None, DeviceTimeoutError(f'{e.problem} {_NOTHING_WRITTEN}'))
    if reply[STATUS_INDEX] == STATUS_BUSY:
        text = f'duckyPad stayed busy (a macro is running) while Save looked for it. {_NOTHING_WRITTEN}'
        return _Look(None, DeviceBusyError(text))
    if reply[STATUS_INDEX] != STATUS_OK or len(reply) < _INFO_SIZE:
        return _Look(None)
    return _Look(hid_common.make_dp_info_dict(reply, path))


def _not_found(connected: Mapping[str, Any], other: DeviceError | None) -> DeviceUnreachableError:
    """``other`` is why another path gave no reply: another duckyPad, or the wanted one at a new path."""
    text = (
        f'Could not find the duckyPad that Connect found (serial {connected["serial"]}). '
        f'{_NOTHING_WRITTEN} Save does not write to another duckyPad.'
    )
    if other is not None:
        text += f'\n\nAnother duckyPad, or yours at a new address, gave no information: {other.problem}'
    return DeviceUnreachableError(text)


def _look(connected: Mapping[str, Any]) -> _Look:
    """Ask each duckyPad, the one at Connect's path first, until the wanted one answers."""
    try:
        paths = hid_common.get_duckypad_path()
    except OSError as e:
        return _Look(None, _unreachable(e))
    own: DeviceError | None = None  # at Connect's path, so most likely the wanted duckyPad's
    other: DeviceError | None = None
    for path in sorted(paths, key=lambda item: (item != connected['hid_path'], item)):
        answer = _ask(path)
        if answer.info is not None and all(answer.info[key] == connected[key] for key in ('serial', 'dp_model')):
            return answer
        if answer.error is not None and path == connected['hid_path']:
            own = answer.error
        other = other or answer.error
    return _Look(None, own or _not_found(connected, other))


def _wait_for(connected: Mapping[str, Any], progress: ProgressCallback | None, pacing: Pacing) -> Mapping[str, Any]:
    """The info reply of the wanted duckyPad, which has had time to start unless it was there, and started, at once."""
    deadline = pacing.clock() + pacing.busy_timeout_s
    look = _look(connected)
    if look.info is not None and look.info['hid_path'] == connected['hid_path'] and not _may_be_starting(look.info):
        return look.info
    report_progress(progress, _LOOKING_STATUS)
    while look.info is None and pacing.clock() < deadline:
        pacing.sleep(pacing.retry_delay_s)
        look = _look(connected)
    if look.info is not None:
        pacing.sleep(_START_S)
        look = _look(connected)
        # Only BUSY: after any other fault it may have restarted, and would need another start wait.
        deadline = pacing.clock() + pacing.busy_timeout_s
        while isinstance(look.error, DeviceBusyError) and pacing.clock() < deadline:
            pacing.sleep(pacing.retry_delay_s)
            look = _look(connected)
    if look.info is None:
        raise look.error or _not_found(connected, None)
    return look.info


def _read_profile_list(path: bytes) -> bytes:
    """``profile_info.txt`` on the card, with errors that fit Save (the dump's own ones name Connect)."""
    handle = hid.device()
    try:
        hid_open.open_path(handle, path)
        try:
            return dp20_dumpsd.hid_dump_file(f'/{profile_info_dot_txt}', handle)
        finally:
            handle.close()
    except OSError as e:
        raise _unreachable(e) from e
    except DeviceBusyError as e:
        raise DeviceBusyError(
            f'duckyPad was busy (a macro is running) while Save read {profile_info_dot_txt}. {_NOTHING_WRITTEN}'
        ) from e
    except DeviceReplyError as e:
        raise DeviceReplyError(
            f'duckyPad could not read {profile_info_dot_txt} from its SD card. {_NOTHING_WRITTEN}'
        ) from e


def _require_same_profile_list(path: bytes, mirror_root: str) -> None:
    """``DeviceChangedError`` unless the card lists the same profiles as the mirror.

    The mirror follows every HID op (B119). When a Save stopped at this very file,
    it holds a placeholder, and nothing shows that the card is the same one.
    """
    mirrored = Path(mirror_root) / profile_info_dot_txt
    if not mirrored.is_file() or stopped_save.is_placeholder(mirrored):
        raise DeviceChangedError(
            'The duckyPad has a new address, and the app cannot tell whether its SD card is still the same one, '
            f'because a Save stopped while it wrote the list of profiles. {_NOTHING_WRITTEN}\n\n'
            'If it is the same card, plug the duckyPad into the USB port it had when you pressed Connect, '
            'wait until it has started, then press Save again.'
        )
    if _read_profile_list(path) != mirrored.read_bytes():
        raise DeviceChangedError(
            'The SD card does not have the list of profiles that the app knows. '
            f'It may be another card, or it was changed outside the app. {_NOTHING_WRITTEN}'
        )


def find_connected_path(
    connected: Mapping[str, Any],
    mirror_root: str,
    progress: ProgressCallback | None = None,
    pacing: Pacing = FIND_PACING,
) -> bytes:
    """The current HID path of the 2020 whose info reply at Connect was ``connected``; changes nothing.

    Waits up to ``pacing.busy_timeout_s`` for one that restarts or is busy. A
    ``DeviceError`` when it is not found, does not answer, or is not as Connect saw it.
    """
    info = _wait_for(connected, progress, pacing)
    if info['fw_version'] != connected['fw_version']:
        raise DeviceChangedError(
            f'The duckyPad has firmware {info["fw_version"]} now; it had {connected["fw_version"]} when you '
            f'pressed Connect. {_NOTHING_WRITTEN}'
        )
    path = info['hid_path']
    if path != connected['hid_path']:
        _logger.info('the duckyPad moved from %s to %s', connected['hid_path'], path)
        _require_same_profile_list(path, mirror_root)
    return path
