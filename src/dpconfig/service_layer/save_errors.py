"""What Save's error dialogs say after the cause, without Tk (B152).

A Save that stopped is finished by pressing Save again: on a duckyPad 2020 the
mirror follows every HID op (B119), a drive or local folder is read again, and
the edits stay in the window. Connect replaces the edits, so a text names it
only where the duckyPad may need it, after the steps that keep them. Connect's
own errors say "press Connect" (the ``advice`` of a ``DeviceError``).
"""

from dpconfig.domain.domain_errors import (
    DeviceBusyError,
    DeviceChangedError,
    DeviceError,
    DeviceReplyError,
    DeviceTimeoutError,
    DeviceUnreachableError,
    DuckypadError,
    FolderTakenError,
    MirrorUpdateError,
    NotConnectedError,
)


__all__ = ['CONNECT_STEPS', 'KEEP_EDITS_TEXT', 'save_failed_text']

KEEP_EDITS_TEXT = (
    'Your edits are still in this window, and the new backup holds everything this Save would write. '
    'Connect replaces your edits.'
)
CONNECT_STEPS = (
    'So first Export the profiles you changed. Then press Connect, remove their old versions, Import yours and Save. '
    'Export leaves out the header ("Edit Headers"): copy its text too if you changed it.'
)
_RESTART = 'unplug the duckyPad, plug it into the same USB port, wait until it has started, then press Save again.'
_SAVE_AGAIN = 'Press Save again when the cause is fixed.'
_UNREACHABLE = (
    f'Check the cable, then {_RESTART}\n\n'
    'If this message comes back, try another cable or USB port. '
    f'Only Connect can change to another duckyPad. {CONNECT_STEPS}'
)
_REFUSED = (
    f'Press Save again. If the same error comes back, {_RESTART}\n\n'
    'If it still comes back, the SD card may be full or damaged, or differ from what the app knows of it. '
    f'Only Connect reads the card again. {CONNECT_STEPS}'
)
_ADVICE: tuple[tuple[type[DuckypadError], str], ...] = (
    (DeviceTimeoutError, f'Check the cable, then press Save again. If it still does not answer, {_RESTART}'),
    (DeviceBusyError, f'Wait for the macro to finish, then press Save again. If it stays busy, {_RESTART}'),
    (DeviceUnreachableError, _UNREACHABLE),
    (DeviceChangedError, f'Only Connect checks the firmware and reads the card again. {CONNECT_STEPS}'),
    (FolderTakenError, 'Give the profile another name, then press Save again. Or move that folder off the SD card.'),
    (DeviceReplyError, _REFUSED),
    (NotConnectedError, f'Only Connect finds it. {CONNECT_STEPS}'),
    (MirrorUpdateError, ''),
)


def save_failed_text(error: DuckypadError | OSError) -> str:
    """The dialog text for an ``error`` that stopped Save after it wrote the new backup."""
    problem = error.problem if isinstance(error, DeviceError) else str(error)
    advice = next((text for kind, text in _ADVICE if isinstance(error, kind)), _SAVE_AGAIN)
    return '\n\n'.join(text for text in (problem, KEEP_EDITS_TEXT, advice) if text)
