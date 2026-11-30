"""Domain errors of the Tk-free services (compile, save, import).

``str(error)`` is exactly the text the GUI shows in its error dialog, so the GUI
only catches the error and displays it.
"""

__all__ = [
    'CompileError',
    'DeviceBackupError',
    'DuckypadError',
    'ProfileImportError',
    'SaveError',
    'ScriptTooLargeError',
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


class DeviceBackupError(DuckypadError):
    """Copying the device's current tree into app data before a sync failed; Save stops there."""
