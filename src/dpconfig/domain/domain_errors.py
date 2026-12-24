"""Domain errors of the services (compile, save, import, network).

``str(error)`` is exactly the text the GUI shows in its error dialog, so the GUI
only catches the error and displays it. Only Save adds to it, and replaces a
``DeviceError``'s advice, which is for Connect (``save_errors``, B152).
"""

__all__ = [
    'CompileError',
    'DeviceBackupError',
    'DeviceBusyError',
    'DeviceChangedError',
    'DeviceError',
    'DeviceReplyError',
    'DeviceTimeoutError',
    'DeviceUnreachableError',
    'DuckypadError',
    'EjectTimeoutError',
    'EjectUnconfirmedError',
    'FolderTakenError',
    'GitError',
    'GitLockedError',
    'HidRequestError',
    'MirrorUpdateError',
    'NameTakenError',
    'NetworkError',
    'NotConnectedError',
    'PadCopyError',
    'ProfileImportError',
    'ProfileLoadError',
    'SaveError',
    'ScriptTooLargeError',
    'SyncDeleteError',
]


class DuckypadError(Exception):
    """Base class of every domain error raised by the configurator services."""


class GitError(DuckypadError):
    """Git refused or could not run; the text is what Git said."""


class GitLockedError(GitError):
    """Git failed, and the lock file ``lock`` stops every later change; ``reason`` is what Git said."""

    def __init__(self, reason: str, lock: str) -> None:
        self.reason, self.lock = reason, lock
        super().__init__(f'{reason}\n\nIf no other Git program is running, delete this file, then try again:\n{lock}')


class CompileError(DuckypadError):
    """A key script failed to compile during Save."""


class ScriptTooLargeError(CompileError):
    """A compiled ``.dsb`` reached ``MAX_BIN_SIZE``."""


class SaveError(DuckypadError):
    """Writing the profile tree failed part way."""


class ProfileImportError(DuckypadError):
    """A profile ``.zip`` could not be imported."""


class ProfileLoadError(DuckypadError):
    """A profile tree cannot be loaded as it stands (B65: ``profile_info.txt`` is a folder)."""


class DeviceBackupError(DuckypadError):
    """Copying the device's current tree into app data before a sync failed; Save stops there."""


class DeviceError(DuckypadError):
    """A duckyPad did not answer a HID request, or answered it with an error (B9, B11).

    ``problem`` is what happened; ``advice`` is what a user who pressed Connect does next.
    """

    def __init__(self, problem: str, advice: str = '') -> None:
        super().__init__(f'{problem}\n\n{advice}' if advice else problem)
        self.problem = problem


class DeviceTimeoutError(DeviceError):
    """No HID reply arrived within the read timeout."""


class DeviceBusyError(DeviceError):
    """The duckyPad kept replying BUSY (it runs a macro) until the busy deadline passed."""


class DeviceReplyError(DeviceError):
    """The duckyPad replied to a HID request with a status other than OK."""


class FolderTakenError(DeviceReplyError):
    """The folder of a new profile is on the card already, with other files in it (B113)."""


class DeviceUnreachableError(DeviceError):
    """The OS could not open the duckyPad, or read from or write to it: it was unplugged or restarted. Or Save did not find it (B154)."""


class DeviceChangedError(DeviceError):
    """Save found the duckyPad of the last Connect with another firmware or another profile list on its card (B154)."""


class NotConnectedError(DeviceError):
    """Save needs the info reply of a duckyPad, and no Connect got one (B72, B73, B93)."""


class PadCopyError(DuckypadError):
    """F8: a pad copy in the library could not be made, linked, renamed or recorded."""


class HidRequestError(DuckypadError):
    """A HID request that cannot be built (text above one byte per character, or too long); nothing was sent (B74)."""


class MirrorUpdateError(DuckypadError):
    """The local mirror of a duckyPad 2020's card could not follow a HID op; the sync stopped there (B119)."""


class NameTakenError(DuckypadError):
    """A folder is where the sync writes a file, or a file where it needs a folder; neither is changed (dpc-vnk)."""


class SyncDeleteError(DuckypadError):
    """A planned delete on a mounted duckyPad Pro drive or a local folder failed; the sync stopped there (B56)."""


class EjectTimeoutError(DuckypadError):
    """The eject of a synced Pro drive did not end in time; it was left running (step 8.4)."""


class EjectUnconfirmedError(EjectTimeoutError):
    """The OS could not flush a synced Pro drive, or not in time, so files may be missing on the card (B76, B174)."""


class NetworkError(DuckypadError):
    """An HTTP request failed: no connection, a timeout or an HTTP error status (``http_fetch``)."""
