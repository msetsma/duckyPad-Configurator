"""Text and colours of the "This app" and "Firmware" update labels, without Tk.

Moved from ``ui_text`` in step L5a, so ``fw_gate`` does not import the GUI layer.
``LabelColors`` (``ui_theme.Theme.label_colors``) are a label's normal colours. An
available update is black on orange in every theme (B41).
"""

from dataclasses import dataclass

from dpconfig.adapters.check_update import UpdateStatus


__all__ = ['CLICK_CURSOR', 'LabelColors', 'UpdateLabel', 'app_checking_label', 'app_update_label', 'fw_update_label']

CLICK_CURSOR = 'hand2'
_UPDATE_AVAILABLE_FG = 'black'
_UPDATE_AVAILABLE_BG = 'orange'


@dataclass(frozen=True)
class LabelColors:
    """Text and background of an update label without an update to offer."""

    fg: str
    bg: str


@dataclass(frozen=True)
class UpdateLabel:
    """Text and colours of an update label; a clickable one also gets ``CLICK_CURSOR``."""

    text: str
    fg: str
    bg: str
    clickable: bool


def app_checking_label(version: str, colors: LabelColors) -> UpdateLabel:
    """The "This app" label until the startup check has ended (step 8.5)."""
    return UpdateLabel(f'This app ({version}): Checking...', colors.fg, colors.bg, clickable=False)


def app_update_label(status: int, version: str, colors: LabelColors) -> UpdateLabel:
    """The "This app" label for a ``check_update.get_pc_app_update_status`` result."""
    prefix = 'This app (' + version + '): '
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(prefix + 'Up to date', colors.fg, colors.bg, clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        return UpdateLabel(
            prefix + 'Update available! Click me!', _UPDATE_AVAILABLE_FG, _UPDATE_AVAILABLE_BG, clickable=True
        )
    return UpdateLabel(prefix + 'Unknown', colors.fg, colors.bg, clickable=False)


def fw_update_label(status: int, version: str, colors: LabelColors) -> UpdateLabel:
    """The "Firmware" label for a ``check_update.get_firmware_update_status`` result."""
    if status == UpdateStatus.NO_UPDATE:
        return UpdateLabel(f'Firmware ({version}): Up to date', colors.fg, colors.bg, clickable=False)
    if status == UpdateStatus.UPDATE_AVAILABLE:
        text = f'Firmware ({version}): Update available! Click me!'
        return UpdateLabel(text, _UPDATE_AVAILABLE_FG, _UPDATE_AVAILABLE_BG, clickable=True)
    return UpdateLabel('Firmware: Unknown', colors.fg, colors.bg, clickable=False)
