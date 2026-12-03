"""Colours and the monospace font the GUI uses, chosen once at startup.

The caller passes in one dark-mode result, ``sys.platform`` and the UI scale (the font size follows it, B52); this module
never imports ``darkdetect`` or Tk. Several labels still hard-code
``fg='black'`` (B41 is open), so ``text`` is not used everywhere yet.
"""

from dataclasses import dataclass

from dpconfig.entrypoints.tk.app_config import scale_font_size


__all__ = ['MONOSPACE_FONT_SIZE', 'Theme', 'default_button_color', 'monospace_font']

MONOSPACE_FONT_SIZE = 10
_FALLBACK_MONOSPACE = 'Courier'


@dataclass(frozen=True)
class Theme:
    """``link``: link-style labels; ``ok``: success text; ``text``: plain text that follows the theme."""

    link: str
    ok: str
    text: str
    default_button_color: str
    monospace_font: tuple[str, int]

    @classmethod
    def detect(cls, *, is_dark: bool, platform: str, scale: float = 1) -> 'Theme':
        """The theme for one ``darkdetect.isDark()`` result on ``platform`` (a ``sys.platform`` value), fonts at ``scale``."""
        return cls(
            link='skyblue1' if is_dark else 'blue',
            ok='palegreen' if is_dark else 'green',
            text='white' if is_dark else 'black',
            default_button_color=default_button_color(platform),
            monospace_font=monospace_font(platform, scale),
        )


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
