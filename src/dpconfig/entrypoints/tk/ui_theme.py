"""Colours and the monospace font the GUI uses, chosen once at startup.

The caller passes in whether the window is dark, ``sys.platform`` and the UI scale (the font size
follows it, B52); this module never imports ``darkdetect`` or Tk. Dark means the window's own
background: on Windows and Linux Tk does not follow the system's dark mode (B41).
"""

from dataclasses import dataclass

from dpconfig.service_layer.app_config import scale_px
from dpconfig.service_layer.update_label import LabelColors


__all__ = [
    'MONOSPACE_FONT_SIZE',
    'Theme',
    'default_button_color',
    'is_dark_color',
    'label_colors',
    'monospace_font',
    'scale_font_size',
]

MONOSPACE_FONT_SIZE = 10
_FALLBACK_MONOSPACE = 'Courier'
_MAX_CHANNEL = 0xFFFF


@dataclass(frozen=True)
class Theme:
    """``link``: link-style labels; ``ok``: success text; ``text``: plain text that follows the theme.

    ``label_colors``: the "This app" and "Firmware" labels while there is no update to offer.
    """

    link: str
    ok: str
    text: str
    default_button_color: str
    label_colors: LabelColors
    monospace_font: tuple[str, int]

    @classmethod
    def detect(cls, *, is_dark: bool, platform: str, scale: float = 1) -> 'Theme':
        """The theme for a dark or light window on ``platform`` (a ``sys.platform`` value), fonts at ``scale``."""
        return cls(
            link='skyblue1' if is_dark else 'blue',
            ok='palegreen' if is_dark else 'green',
            text='white' if is_dark else 'black',
            default_button_color=default_button_color(platform),
            label_colors=label_colors(is_dark=is_dark, platform=platform),
            monospace_font=monospace_font(platform, scale),
        )


def is_dark_color(rgb: tuple[int, int, int]) -> bool:
    """Whether a Tk colour (``winfo_rgb``: 0 to 65535 per channel) is darker than mid grey."""
    return sum(rgb) < _MAX_CHANNEL * len(rgb) / 2


def label_colors(*, is_dark: bool, platform: str) -> LabelColors:
    """The update labels' normal colours: black on ``default_button_color``, unless that is unreadable.

    In macOS dark mode nothing says that ``SystemButtonFace`` contrasts with black or white, so the labels
    take the two colours Tk gives a plain label there. Linux keeps black: its grey stays grey in a dark window.
    """
    if is_dark and platform == 'darwin':
        return LabelColors(fg='systemTextColor', bg='systemWindowBackgroundColor')
    fg = 'white' if is_dark and platform == 'win32' else 'black'
    return LabelColors(fg=fg, bg=default_button_color(platform))


def default_button_color(platform: str) -> str:
    """Background of an unset button: grey on Linux, the system face colour elsewhere."""
    return 'grey' if 'linux' in platform else 'SystemButtonFace'


def monospace_font(platform: str, scale: float = 1) -> tuple[str, int]:
    """Font of the script and header editors at the UI scale."""
    if platform == 'win32':
        family = 'Consolas'
    elif platform == 'darwin':
        family = 'Menlo'
    elif platform.startswith('linux'):
        family = 'Monospace'
    else:
        family = _FALLBACK_MONOSPACE
    return (family, scale_font_size(MONOSPACE_FONT_SIZE, scale))


def scale_font_size(size: int, scale: float) -> int:
    """A Tk font size (points, or pixels when negative) at ``scale``, at least 1: Tk reads 0 as "default size"."""
    scaled = max(1, scale_px(abs(size), scale))
    return scaled if size >= 0 else -scaled
