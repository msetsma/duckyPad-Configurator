"""Text and colours the GUI derives from model data, without Tk.

Each helper keeps today's output byte for byte, quirks included: the update
labels keep their ``'black'`` / ``'orange'`` literals in both themes (B41 is
open).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from dp_constants import KEY_NAME_MAX_CHAR_PER_LINE
from duck_objs import dp_key
from fw_window import model_name
from profile_codec import Rgb
from profile_store import clean_input


__all__ = [
    'CLICK_CURSOR',
    'DARK_TEXT_LUMA_THRESHOLD',
    'UpdateLabel',
    'adapt_color',
    'app_update_label',
    'clean_key_name_2lines',
    'dp_info_str',
    'edit_header_button_name',
    'fw_update_label',
    'key_button_text',
    'key_name_text',
    'rgb_to_hex',
    'script_text_for',
]

# Above this perceived brightness (ITU-R BT.601 weights) a key's text is black.
DARK_TEXT_LUMA_THRESHOLD = 145
CLICK_CURSOR = 'hand2'
_UPDATE_LABEL_FG = 'black'  # B41: not themed
_UPDATE_AVAILABLE_BG = 'orange'
# check_update.UpdateStatus values.
_NO_UPDATE = 0
_UPDATE_AVAILABLE = 1
# The Dashboard button that opens the header editor; error texts name it.
edit_header_button_name = 'Edit Headers'


def rgb_to_hex(rgb_tuple: Rgb) -> str:
    """``'#rrggbb'`` for an RGB tuple (B70: a malformed one raises ``ValueError``)."""
    red, green, blue = rgb_tuple
    return f'#{red:02x}{green:02x}{blue:02x}'


def _clean_key_line(line: str) -> str:
    return clean_input(line, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)


def clean_key_name_2lines(user_text: str) -> tuple[str, str]:
    """The first two lines of the key name box, each cleaned and cut to the per-line limit.

    A missing second line is ``''``.
    """
    lines = user_text.replace('\r', '').split('\n')[:2]
    line2 = _clean_key_line(lines[1]) if len(lines) > 1 else ''
    return _clean_key_line(lines[0]), line2


def key_button_text(line1: str | None, line2: str | None) -> str:
    """Text on a key button: line 1, plus ``"\\n"`` and line 2 when line 2 is not empty."""
    if line1 is None:
        return ''
    if line2 is None or len(line2) == 0:
        return _clean_key_line(line1)
    return _clean_key_line(line1) + '\n' + _clean_key_line(line2)


def key_name_text(name: str | None) -> str:
    """A key's raw name for a dialog title or an encoder label; ``''`` for a key with no name.

    B68: a ``config.txt`` without a ``z<N>`` line for a key loads its name as None.
    """
    return '' if name is None else name


def adapt_color(rgb: Sequence[int]) -> str:
    """``'black'`` text on a bright key colour, ``'white'`` on a dark one."""
    if (rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114) > DARK_TEXT_LUMA_THRESHOLD:
        return 'black'
    return 'white'


def dp_info_str(dp_info: Mapping[str, object]) -> str:
    """One row of the device picker: model, serial and firmware in fixed-width columns.

    A missing or unknown ``'dp_model'`` shows ``'Unknown'``; a missing serial or
    firmware version raises ``KeyError`` as before.
    """
    model = dp_info.get('dp_model')
    name = model_name(model) if isinstance(model, int) else model_name(-1)
    return f' {name:<18}{dp_info["serial"]:<12}{dp_info["fw_version"]}'


def script_text_for(key: dp_key, *, on_release: bool) -> str:
    """The script the editor shows for ``key``: leading blanks and trailing line breaks removed."""
    script = key.script_on_release if on_release else key.script
    return script.lstrip(' \t').rstrip('\r\n')


@dataclass(frozen=True)
class UpdateLabel:
    """Text and colours of an update label; a clickable one also gets ``CLICK_CURSOR``."""

    text: str
    fg: str
    bg: str
    clickable: bool


def app_update_label(status: int, version: str, default_bg: str) -> UpdateLabel:
    """The "This app" label for a ``check_update.get_pc_app_update_status`` result."""
    prefix = 'This app (' + version + '): '
    if status == _NO_UPDATE:
        return UpdateLabel(prefix + 'Up to date', _UPDATE_LABEL_FG, default_bg, clickable=False)
    if status == _UPDATE_AVAILABLE:
        return UpdateLabel(
            prefix + 'Update available! Click me!', _UPDATE_LABEL_FG, _UPDATE_AVAILABLE_BG, clickable=True
        )
    return UpdateLabel(prefix + 'Unknown', _UPDATE_LABEL_FG, default_bg, clickable=False)


def fw_update_label(status: int, version: str, default_bg: str) -> UpdateLabel:
    """The "Firmware" label for a ``check_update.get_firmware_update_status`` result."""
    if status == _NO_UPDATE:
        return UpdateLabel(f'Firmware ({version}): Up to date', _UPDATE_LABEL_FG, default_bg, clickable=False)
    if status == _UPDATE_AVAILABLE:
        text = f'Firmware ({version}): Update available! Click me!'
        return UpdateLabel(text, _UPDATE_LABEL_FG, _UPDATE_AVAILABLE_BG, clickable=True)
    return UpdateLabel('Firmware: Unknown', _UPDATE_LABEL_FG, default_bg, clickable=False)
