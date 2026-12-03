"""Find the duckyPad of the last Connect again before Save writes to it over HID (B154).

The OS may give a duckyPad another path after a replug or a restart, and its
old path to another one. So each Save asks every duckyPad for its info reply
and takes the one with the serial and model that Connect saw. The info query
and the read of ``profile_info.txt`` change nothing on the card.

The mirror of the card is from Connect. Another firmware version is refused:
Connect checks the version, and an update may come with another card content.
On a new path the card's ``profile_info.txt`` must equal the mirror's. That
finds a swapped card, not an edit of other files.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import hid

from dpconfig.adapters import dp20_dumpsd, hid_common, stopped_save
from dpconfig.adapters.hid_transport import STATUS_BUSY, STATUS_INDEX, STATUS_OK, Pacing
from dpconfig.adapters.progress_report import ProgressCallback, report_progress
from dpconfig.domain.domain_errors import (
    DeviceBusyError,
    DeviceChangedError,
    DeviceError,
    DeviceReplyError,
    DeviceUnreachableError,
)
from dpconfig.domain.dp_constants import profile_info_dot_txt


__all__ = ['FIND_PACING', 'find_connected_path']

_logger = logging.getLogger(__name__)

# A pad that Save just restarted needs a few seconds; one that runs a macro gets as long as in the sync.
FIND_PACING = Pacing(retry_delay_s=0.5)
# The serial ends at byte 10 of the info reply.
_INFO_SIZE = 11
_NOTHING_WRITTEN = 'Nothing was written to the SD card.'


@dataclass(frozen=True)
class _Look:
    """What one path, or one pass over all of them, gave: an info reply, or why there is none."""

    info: Mapping[str, Any] | None
    errors: Sequence[DeviceError] = ()


def _unreachable(error: OSError) -> DeviceUnreachableError:
    return DeviceUnreachableError(f'The computer could not reach the duckyPad ({error}). {_NOTHING_WRITTEN}')


def _ask(path: bytes) -> _Look:
    """The info reply at ``path``; neither it nor an error when the reply is no valid one."""
    try:
        reply = hid_common.query_info(path)
    except OSError as e:
        return _Look(None, (_unreachable(e),))
    except DeviceError as e:
        return _Look(None, (e,))
    if reply[STATUS_INDEX] == STATUS_BUSY:
        text = f'A duckyPad stayed busy (a macro is running) while Save looked for yours. {_NOTHING_WRITTEN}'
        return _Look(None, (DeviceBusyError(text),))
    if reply[STATUS_INDEX] != STATUS_OK or len(reply) < _INFO_SIZE:
        return _Look(None)
    return _Look(hid_common.make_dp_info_dict(reply, path))


def _look(connected: Mapping[str, Any]) -> _Look:
    """Ask each duckyPad, the one at Connect's path first, until the wanted one answers."""
    try:
        paths = hid_common.get_duckypad_path()
    except OSError as e:
        return _Look(None, (_unreachable(e),))
    errors: list[DeviceError] = []
    for path in sorted(paths, key=lambda item: (item != connected['hid_path'], item)):
        answer = _ask(path)
        if answer.info is not None and all(answer.info[key] == connected[key] for key in ('serial', 'dp_model')):
            return answer
        errors.extend(answer.errors)
    return _Look(None, tuple(errors))


def _wait_for(connected: Mapping[str, Any], progress: ProgressCallback | None, pacing: Pacing) -> Mapping[str, Any]:
    deadline = pacing.clock() + pacing.busy_timeout_s
    look = _look(connected)
    if look.info is None:
        report_progress(progress, 'Looking for the duckyPad...')
    while look.info is None:
        if pacing.clock() >= deadline:
            raise next(
                iter(look.errors),
                DeviceUnreachableError(
                    f'Could not find the duckyPad that Connect found (serial {connected["serial"]}). '
                    f'{_NOTHING_WRITTEN} Save does not write to another duckyPad.'
                ),
            )
        pacing.sleep(pacing.retry_delay_s)
        look = _look(connected)
    return look.info


def _read_profile_list(path: bytes) -> bytes:
    """``profile_info.txt`` on the card, with errors that fit Save (the dump's own ones name Connect)."""
    handle = hid.device()
    try:
        handle.open_path(path)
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
    """``DeviceChangedError`` when the card lists other profiles than the mirror.

    The mirror follows every HID op (B119), so only a file that a stopped Save
    was writing (a placeholder), or one that is gone, cannot be compared.
    """
    mirrored = Path(mirror_root) / profile_info_dot_txt
    if not mirrored.is_file() or stopped_save.is_placeholder(mirrored):
        _logger.info('%s is not known; the card is not compared', mirrored)
        return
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
