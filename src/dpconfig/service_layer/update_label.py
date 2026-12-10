"""Text and look of the "This app" and "Firmware" update labels.

Moved from ``ui_text`` in step L5a, so ``fw_gate`` does not import the GUI layer.
A clickable label offers an available update; the UI decides how it looks.
"""

from dataclasses import dataclass

from dpconfig.adapters.check_update import UpdateStatus


__all__ = ['UpdateLabel', 'app_checking_label', 'app_update_label', 'fw_update_label']


@dataclass(frozen=True)
class UpdateLabel:
    """Text of an update label; a clickable one also offers the update page."""

    text: str
    clickable: bool


def app_checking_label(version: str) -> UpdateLabel:
    """The "This app" label until the startup check has ended (step 8.5)."""
    return UpdateLabel(f'This app ({version}): Checking...', clickable=False)


def app_update_label(status: int, version: str) -> UpdateLabel:
    """The "This app" label for a ``check_update.get_pc_app_update_status`` result."""
    prefix = 'This app (' + version + '): '
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(prefix + 'Up to date', clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        return UpdateLabel(prefix + 'Update available! Click me!', clickable=True)
    return UpdateLabel(prefix + 'Unknown', clickable=False)


def fw_update_label(status: int, version: str) -> UpdateLabel:
    """The "Firmware" label for a ``check_update.get_firmware_update_status`` result."""
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(f'Firmware ({version}): Up to date', clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        return UpdateLabel(f'Firmware ({version}): Update available! Click me!', clickable=True)
    return UpdateLabel('Firmware: Unknown', clickable=False)
