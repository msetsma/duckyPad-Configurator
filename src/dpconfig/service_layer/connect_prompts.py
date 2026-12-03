"""Connect's question about unsaved changes (B142) and its dialog text when the HID scan fails, without Tk.

``hid_common.scan_duckypads()`` returns ``None`` when a duckyPad interface was
found but could not be opened or queried. The GUI asks the platform's question
from here and offers a local folder instead. Before step 2 (B17) Windows and
any other non-mac, non-Linux platform showed nothing and Connect did nothing.
"""

__all__ = ['UNSAVED_TEXT', 'UNSAVED_TITLE', 'scan_failed_asks_yes_no', 'scan_failed_text']

UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = 'Some changes are not saved. Connecting replaces them.\n\nConnect without saving?'

_MAC_TEXT = (
    'duckyPad detected, but I need additional permissions!\n\n'
    'Click Yes for instructions\n\n'
    'Click No to select a folder manually.'
)
_LINUX_TEXT = 'duckyPad detected, but please run me in sudo!\n\nClick OK to select a folder manually.'
_OTHER_TEXT = (
    "duckyPad detected, but I couldn't talk to it!\n\n"
    '* Close other apps using duckyPad\n\n'
    '* Unplug and replug it\n\n'
    '* Try another USB port\n\n'
    'Click OK to select a folder manually.'
)


def scan_failed_asks_yes_no(platform: str) -> bool:
    """True when the dialog is Yes/No (macOS: Yes = instructions, No = folder); else OK/Cancel."""
    return 'darwin' in platform


def scan_failed_text(platform: str) -> str:
    """Dialog text for a failed scan on ``platform`` (a ``sys.platform`` value)."""
    if 'darwin' in platform:
        return _MAC_TEXT
    if 'linux' in platform:
        return _LINUX_TEXT
    return _OTHER_TEXT
