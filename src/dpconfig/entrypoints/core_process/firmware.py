"""F17's button in the new app: ``flash_firmware`` runs ``flash.flash`` with the dialog bridge as its UI.

The same checks and writes as the CLI's ``flash``, with these
differences: the questions go to the user (``askyesno_warning``; no answer is No, which writes nothing),
a Pro gets ``flash.CONFIRM_TITLE`` before its first write (after ``UNSAVED_TITLE`` when the flash would
change the connected duckyPad while the model has unsaved changes, or while a pad copy with unsaved edits is
open, F8 owner decision 2026-12-16), and the result is one message. The
core holds the one-core lock for its whole life, so its flash gets ``flash.HeldByCaller`` and never opens
a second lock on the same file (which would fail, also in the same process). The operation gate keeps
every other command out while it runs.
"""

from collections.abc import Callable
from typing import Protocol

from dpconfig.adapters.console_log import console
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.entrypoints.core_process.protocol import FlashFirmware
from dpconfig.service_layer.flash import MODELS, FlashAdapters, FlashError, FlashOutcome, FlashRequest, FlashUi, flash
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import GRID_ERRORS, DeviceInfo


__all__ = [
    'COPY_UNSAVED_TEXT',
    'FILE_TITLE',
    'FLASH_TITLE',
    'MANY_HINT',
    'NO_PAD_TEXT',
    'RECONNECT_TEXT',
    'UNSAVED_TEXT',
    'UNSAVED_TITLE',
    'FlashDialogs',
    'connected_info',
    'flash_firmware',
    'not_found_text',
    'request_for',
]

FLASH_TITLE = 'Firmware update'
FILE_TITLE = 'Select a firmware file'
# The refusals that name no pad or more than one (the CLI names --model and --serial there).
NO_PAD_TEXT = 'no duckyPad found. Plug in the duckyPad to update, or Connect it first'
MANY_HINT = '. Plug in only the duckyPad to update, or Connect it first'
# Asked before the first write to the connected duckyPad while the model has unsaved changes: after that
# write Save is off until the next Connect, which loads the duckyPad again (``Operations.flash_firmware``).
UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = (
    'Some changes are not saved. After a firmware update, Save is off until you press Connect, '
    'which loads the duckyPad again and replaces them.\n\nUpdate the firmware without saving?'
)
# F8: asked before the first write while a pad copy with unsaved edits is open (owner decision 2026-12-16).
# The flash leaves the copy as it is; the question is the one every flow that leaves unsaved edits asks.
COPY_UNSAVED_TEXT = 'Some changes are not saved.\n\nUpdate the firmware without saving?'
RECONNECT_TEXT = 'Save is off until you press Connect again.'
_MODEL_NAMES = {model: name for name, model in MODELS.items()}
_MODEL_TITLES = {DP_MODEL_DUCKYPAD_PRO: 'duckyPad Pro', DP_MODEL_OG_DUCKYPAD: 'duckyPad 2020'}


class FlashDialogs(Protocol):
    """The dialogs ``flash_firmware`` opens (``bridge.BridgeDialogs``)."""

    def askyesno_warning(self, title: str, message: str) -> bool: ...

    def askopenfilename(self, title: str) -> str: ...

    def showinfo(self, title: str | None = None, message: str | None = None) -> None: ...

    def showerror(self, title: str | None = None, message: str | None = None) -> None: ...


def connected_info(device: DuckyPadDevice) -> DeviceInfo | None:
    """The info of the connected duckyPad (a Pro's drive or a 2020's HID mirror); None for a local folder or none."""
    return device.info_dict if device.connection_type in {device.usbmsc, device.hidmsg} else None


def request_for(command: FlashFirmware, device: DuckyPadDevice, path: str | None) -> FlashRequest:
    """The flash of ``command``: the connected duckyPad (by model and serial) while one is connected, else any one."""
    info = connected_info(device)
    model = _MODEL_NAMES.get(info.get('dp_model')) if info else None
    serial = str(info['serial']) if info and 'serial' in info else None
    latest = command.source == 'latest'
    return FlashRequest(file=None if latest else path, latest=latest, model=model, serial=serial)


def not_found_text(info: DeviceInfo | None) -> str:
    """The refusal when the scan finds no duckyPad to update; ``info`` is the connected one's."""
    if info is None:
        return NO_PAD_TEXT
    model = _MODEL_TITLES.get(info.get('dp_model'), 'duckyPad')
    return (
        f'the connected {model} {info.get("serial")} was not found. '
        'Plug it in, or press Connect to pick another duckyPad'
    )


def _sentence(status: str) -> str:
    return f'{status[:1].upper()}{status[1:]}.'


def _show(dialogs: FlashDialogs, outcome: FlashOutcome, reconnect: bool) -> None:
    """The one message at the end; none when the user answered a question No."""
    if outcome.manual:
        steps = '\n'.join(outcome.manual)
        dialogs.showinfo(
            FLASH_TITLE,
            'The firmware file checked out. A duckyPad 2020 updates over USB DFU, which this app does not write: '
            f'update it by hand.\n\n{steps}',
        )
    elif outcome.ok:
        after = (
            f'Press Connect to see its firmware here. {RECONNECT_TEXT}'
            if reconnect
            else ('Press Connect to see its firmware here.')
        )
        dialogs.showinfo(FLASH_TITLE, f'{_sentence(outcome.status)}\n\n{after}')
    elif not outcome.refused:
        after = f'\n\n{RECONNECT_TEXT}' if reconnect else ''
        dialogs.showerror(FLASH_TITLE, f'{_sentence(outcome.status)}{after}')


def _logged(ask: Callable[[str, str], bool]) -> Callable[[str, str], bool]:
    """``ask`` with each question and its answer in the core's log."""

    def logged(title: str, message: str) -> bool:
        console.warning('flash: %s: %s', title, ' '.join(message.split()))
        answer = ask(title, message)
        console.info('flash: %s: %s', title, 'answered Yes' if answer else 'refused')
        return answer

    return logged


def _has_unsaved(session: Session) -> bool:
    """``Session.has_unsaved_changes``; a check that fails counts as unsaved, as Connect's does (B142)."""
    try:
        return session.has_unsaved_changes()
    except GRID_ERRORS as e:
        console.exception('has_unsaved_changes: %s', e)
        return True


def _ui(dialogs: FlashDialogs, progress: Callable[[str], object], session: Session) -> FlashUi:
    connected = connected_info(session.device)

    def write_question(info: DeviceInfo) -> tuple[str, str] | None:
        """``UNSAVED_TITLE`` before the first write to the connected duckyPad, or with a pad copy open, while the
        model has unsaved changes."""
        if session.pad_copy is not None:
            return (UNSAVED_TITLE, COPY_UNSAVED_TEXT) if _has_unsaved(session) else None
        is_connected = connected is not None and info.get('serial') == connected.get('serial')
        return (UNSAVED_TITLE, UNSAVED_TEXT) if is_connected and _has_unsaved(session) else None

    return FlashUi(
        ask=_logged(dialogs.askyesno_warning),
        progress=progress,
        write_question=write_question,
        confirm_write=True,
        refused_hint='',
        not_found=not_found_text(connected),
        many_hint=MANY_HINT,
    )


def flash_firmware(
    command: FlashFirmware,
    session: Session,
    dialogs: FlashDialogs,
    progress: Callable[[str], object],
    adapters: FlashAdapters,
) -> FlashOutcome | None:
    """Run ``command`` (see ``protocol.FlashFirmware``) on ``session``'s duckyPad; None when no flash ran.

    The end message says Save is off until the next Connect when the flash changed the connected duckyPad
    (``FlashOutcome.pad_changed``); the caller turns Save off (``Operations.flash_firmware``).
    """
    path = command.path
    if command.source == 'file' and path is None:
        path = dialogs.askopenfilename(FILE_TITLE)
        if not path:
            return None
    connected = connected_info(session.device) is not None
    try:
        outcome = flash(request_for(command, session.device, path), adapters, _ui(dialogs, progress, session))
    except FlashError as e:
        dialogs.showerror(FLASH_TITLE, f'{_sentence(str(e))}\n\nNothing was written.')
        return None
    _show(dialogs, outcome, reconnect=connected and outcome.pad_changed)
    return outcome
