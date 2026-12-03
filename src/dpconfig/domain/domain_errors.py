"""Domain errors of the Tk-free services (compile, save, import, network).

``str(error)`` is exactly the text the GUI shows in its error dialog, so the GUI
only catches the error and displays it.
"""

__all__ = [
    'CompileError',
    'DeviceBackupError',
    'DeviceBusyError',
    'DeviceError',
    'DeviceReplyError',
    'DeviceTimeoutError',
    'DuckypadError',
    'EjectTimeoutError',
    'HidRequestError',
    'MirrorUpdateError',
    'NetworkError',
    'ProfileImportError',
    'ProfileLoadError',
    'SaveError',
    'ScriptTooLargeError',
    'SyncDeleteError',
]


class DuckypadError(Exception):
    """Base class of every domain error raised by the configurator services."""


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
    """A duckyPad did not answer a HID request, or answered it with an error (B9, B11)."""


class DeviceTimeoutError(DeviceError):
    """No HID reply arrived within the read timeout."""


class DeviceBusyError(DeviceError):
    """The duckyPad kept replying BUSY (it runs a macro) until the busy deadline passed."""


class DeviceReplyError(DeviceError):
    """The duckyPad replied to a HID request with a status other than OK."""


class HidRequestError(DuckypadError):
    """A HID request that cannot be built (text above one byte per character, or too long); nothing was sent (B74)."""


class MirrorUpdateError(DuckypadError):
    """The local mirror of a duckyPad 2020's card could not follow a HID op; the sync stopped there (B119)."""


class SyncDeleteError(DuckypadError):
    """A planned delete on a mounted duckyPad Pro drive or a local folder failed; the sync stopped there (B56)."""


class EjectTimeoutError(DuckypadError):
    """The unmount command of a synced Pro drive did not end in time; it was left running (step 8.4)."""


class NetworkError(DuckypadError):
    """An HTTP request failed: no connection, a timeout or an HTTP error status (``http_fetch``)."""
