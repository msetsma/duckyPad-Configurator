"""Connect's question about unsaved changes (B142) and its dialog text when the HID scan fails.

``hid_common.scan_duckypads()`` returns ``None`` when a duckyPad interface was
found but could not be opened or queried. The GUI asks the platform's question
from here and offers a local folder instead. Before step 2 (B17) Windows and
any other non-mac, non-Linux platform showed nothing and Connect did nothing.

F6: on macOS the open is non-exclusive (``hid_open``), which a normal user may do
once the app has the Input Monitoring permission. Without it the open fails with
the same ``OSError: open failed`` as any other failed open, so a failed open on
macOS gets ``open_failed_hint``. On Linux a normal user may open the pads once the
udev rule ``tools/hw/41-duckypad.rules`` applies, which the new app's .deb and .rpm
install as ``UDEV_RULE_PATH``, so a failed open there gets the udev rule hint. The
core process passes the hint in ``ConnectDeps`` and asks ``open_failed_text``
instead of the platform's question; a caller that passes no hint (the CLI ``push``)
gets the platform's question, "run me in sudo" on Linux included.

F18 R8: ``scan_hint`` is what a scan that loaded nothing means, as a title and what to try. The
new app shows it in its empty state, so the hint stays in view after the question is gone. The
questions use the same texts.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from dpconfig.service_layer.ui_ports import Buttons, DeviceInfo


__all__ = [
    'INPUT_MONITORING_HINT',
    'MAC_SCAN_FAILED_BUTTONS',
    'NOT_FOUND_TEXT',
    'OPEN_FOLDER',
    'UDEV_RULE_HINT',
    'UDEV_RULE_PATH',
    'UNSAVED_BUTTONS',
    'UNSAVED_TEXT',
    'UNSAVED_TITLE',
    'ScanHint',
    'open_failed_hint',
    'open_failed_text',
    'scan_failed_asks_yes_no',
    'scan_failed_text',
    'scan_hint',
]


@dataclass(frozen=True)
class ScanHint:
    """Why a scan loaded nothing (``title``) and what to try (``text``)."""

    title: str
    text: str


UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = 'Some changes are not saved. Connecting replaces them.\n\nConnect without saving?'
UNSAVED_BUTTONS = Buttons(yes='Discard changes', no='Cancel', danger=True)
# The OK/Cancel fallbacks of a scan that found nothing or could not open the duckyPad.
OPEN_FOLDER = Buttons(yes='Open folder', no='Cancel')
MAC_SCAN_FAILED_BUTTONS = Buttons(yes='Show instructions', no='Open folder')
_OR_FOLDER = 'Or open a local folder.'

_MAC_TEXT = f'duckyPad detected, but I need additional permissions!\n\n{_OR_FOLDER}'
_LINUX_TEXT = f'duckyPad detected, but please run me in sudo!\n\n{_OR_FOLDER}'
_NOT_FOUND_HINT = ScanHint(
    'duckyPad not found!',
    '* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n* Try Another Cable\n\n* Try an USB Hub',
)
NOT_FOUND_TEXT = f'{_NOT_FOUND_HINT.title}\n\n{_NOT_FOUND_HINT.text}\n\n{_OR_FOLDER}'
_OTHER_HINT = ScanHint(
    "duckyPad detected, but I couldn't talk to it!",
    '* Close other apps using duckyPad\n\n* Unplug and replug it\n\n* Try another USB port',
)
_OTHER_TEXT = f'{_OTHER_HINT.title}\n\n{_OTHER_HINT.text}\n\n{_OR_FOLDER}'
_OPEN_FAILED_TITLE = "duckyPad detected, but I couldn't open it."

INPUT_MONITORING_HINT = (
    'macOS lets an app talk to duckyPad only with the Input Monitoring permission. '
    'Allow this app in System Settings, Privacy & Security, Input Monitoring, then Connect again.\n\n'
    'After an update of the app, select its entry there, remove it with the - button, and allow the app again. '
    'Switching the entry off and on is not enough.'
)

# Where the new app's .deb and .rpm install the rule (app/src-tauri/release.conf.json).
UDEV_RULE_PATH = '/usr/lib/udev/rules.d/41-duckypad.rules'

UDEV_RULE_HINT = (
    'Linux lets a normal user open duckyPad only through its udev rule. '
    f'The .deb and .rpm packages of this app install it as {UDEV_RULE_PATH}. '
    'Unplug the duckyPad, plug it back in, then Connect again.\n\n'
    'Running the app from source? Copy tools/hw/41-duckypad.rules to /etc/udev/rules.d/, '
    'run "sudo udevadm control --reload-rules" and "sudo udevadm trigger", then replug the duckyPad.'
)


def open_failed_hint(platform: str) -> str | None:
    """What to do when a duckyPad was found but could not be opened on ``platform``; None where no hint applies."""
    if 'darwin' in platform:
        return INPUT_MONITORING_HINT
    if 'linux' in platform:
        return UDEV_RULE_HINT
    return None


def open_failed_text(hint: str) -> str:
    """The OK/Cancel question with ``hint`` when a duckyPad was found but could not be opened."""
    return f'{_OPEN_FAILED_TITLE}\n\n{hint}\n\n{_OR_FOLDER}'


def scan_hint(found: Sequence[DeviceInfo] | None, open_failed_hint: str | None) -> ScanHint | None:
    """What a scan that found ``found`` (None: found but not opened) means; None when it found a duckyPad.

    ``open_failed_hint`` is the hint the scan's caller passes (``ConnectDeps.open_failed_hint``).
    """
    if found is None:
        return _OTHER_HINT if open_failed_hint is None else ScanHint(_OPEN_FAILED_TITLE, open_failed_hint)
    return None if found else _NOT_FOUND_HINT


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
