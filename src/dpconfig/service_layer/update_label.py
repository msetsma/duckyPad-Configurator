"""Text and colours of the "This app" and "Firmware" update labels, without Tk.

Moved from ``ui_text`` in step L5a, so ``fw_gate`` does not import the GUI layer.
The labels keep their ``'black'`` / ``'orange'`` literals in both themes (B41 is
open).
"""

from dataclasses import dataclass

from dpconfig.adapters.check_update import UpdateStatus


__all__ = ['CLICK_CURSOR', 'UpdateLabel', 'app_checking_label', 'app_update_label', 'fw_update_label']

CLICK_CURSOR = 'hand2'
_UPDATE_LABEL_FG = 'black'  # B41
_UPDATE_AVAILABLE_BG = 'orange'


@dataclass(frozen=True)
class UpdateLabel:
    """Text and colours of an update label; a clickable one also gets ``CLICK_CURSOR``."""

    text: str
    fg: str
    bg: str
    clickable: bool


def app_checking_label(version: str, default_bg: str) -> UpdateLabel:
    """The "This app" label until the startup check has ended (step 8.5)."""
    return UpdateLabel(f'This app ({version}): Checking...', _UPDATE_LABEL_FG, default_bg, clickable=False)


def app_update_label(status: int, version: str, default_bg: str) -> UpdateLabel:
    """The "This app" label for a ``check_update.get_pc_app_update_status`` result."""
    prefix = 'This app (' + version + '): '
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(prefix + 'Up to date', _UPDATE_LABEL_FG, default_bg, clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        return UpdateLabel(
            prefix + 'Update available! Click me!', _UPDATE_LABEL_FG, _UPDATE_AVAILABLE_BG, clickable=True
        )
    return UpdateLabel(prefix + 'Unknown', _UPDATE_LABEL_FG, default_bg, clickable=False)


def fw_update_label(status: int, version: str, default_bg: str) -> UpdateLabel:
    """The "Firmware" label for a ``check_update.get_firmware_update_status`` result."""
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(f'Firmware ({version}): Up to date', _UPDATE_LABEL_FG, default_bg, clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        text = f'Firmware ({version}): Update available! Click me!'
        return UpdateLabel(text, _UPDATE_LABEL_FG, _UPDATE_AVAILABLE_BG, clickable=True)
    return UpdateLabel('Firmware: Unknown', _UPDATE_LABEL_FG, default_bg, clickable=False)
