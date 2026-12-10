"""F17's button in the new app: ``flash_firmware`` runs ``flash.flash`` with the dialog bridge as its UI.

The same checks and writes as the CLI's ``flash`` (docs/firmware-update.md section 3), with three
differences: the questions go to the user (``askyesno_warning``; no answer is No, which writes nothing),
a Pro gets ``flash.CONFIRM_TITLE`` before its first write, and the result is one message. The core holds
the one-core lock for its whole life, so its flash gets ``flash.HeldByCaller`` and never opens a second
lock on the same file (which would fail, also in the same process). The operation gate keeps every
other command out while it runs.
"""

from collections.abc import Callable
from typing import Protocol

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.entrypoints.core_process.protocol import FlashFirmware
from dpconfig.service_layer.flash import MODELS, FlashAdapters, FlashError, FlashOutcome, FlashRequest, FlashUi, flash


__all__ = ['FILE_TITLE', 'FLASH_TITLE', 'PICK_HINT', 'FlashDialogs', 'flash_firmware', 'request_for']

FLASH_TITLE = 'Firmware update'
FILE_TITLE = 'Select a firmware file'
# Ends "no duckyPad found" and "more than one duckyPad matches: ..." (the CLI names --model and --serial there).
PICK_HINT = '. Plug in only the duckyPad to update, or Connect it first'
_MODEL_NAMES = {model: name for name, model in MODELS.items()}


class FlashDialogs(Protocol):
    """The dialogs ``flash_firmware`` opens (``bridge.BridgeDialogs``)."""

    def askyesno_warning(self, title: str, message: str) -> bool: ...

    def askopenfilename(self, title: str) -> str: ...

    def showinfo(self, title: str | None = None, message: str | None = None) -> None: ...

    def showerror(self, title: str | None = None, message: str | None = None) -> None: ...


def request_for(command: FlashFirmware, device: DuckyPadDevice, path: str | None) -> FlashRequest:
    """The flash of ``command``: the connected duckyPad (by model and serial) while one is connected, else any one."""
    info = device.info_dict if device.connection_type in {device.usbmsc, device.hidmsg} else None
    model = _MODEL_NAMES.get(info.get('dp_model')) if info else None
    serial = str(info['serial']) if info and 'serial' in info else None
    latest = command.source == 'latest'
    return FlashRequest(file=None if latest else path, latest=latest, model=model, serial=serial)


def _sentence(status: str) -> str:
    return f'{status[:1].upper()}{status[1:]}.'


def _show(dialogs: FlashDialogs, outcome: FlashOutcome) -> None:
    """The one message at the end; none when the user answered a question No."""
    if outcome.manual:
        steps = '\n'.join(outcome.manual)
        dialogs.showinfo(
            FLASH_TITLE,
            'The firmware file checked out. A duckyPad 2020 updates over USB DFU, which this app does not write: '
            f'update it by hand.\n\n{steps}',
        )
    elif outcome.ok:
        dialogs.showinfo(FLASH_TITLE, f'{_sentence(outcome.status)}\n\nPress Connect to see its firmware here.')
    elif not outcome.refused:
        dialogs.showerror(FLASH_TITLE, _sentence(outcome.status))


def flash_firmware(
    command: FlashFirmware,
    device: DuckyPadDevice,
    dialogs: FlashDialogs,
    progress: Callable[[str], object],
    adapters: FlashAdapters,
) -> bool:
    """Run ``command`` (see ``protocol.FlashFirmware``); True when a duckyPad answered with the new firmware."""
    path = command.path
    if command.source == 'file' and path is None:
        path = dialogs.askopenfilename(FILE_TITLE)
        if not path:
            return False
    ui = FlashUi(
        ask=dialogs.askyesno_warning, progress=progress, confirm_write=True, refused_hint='', pick_hint=PICK_HINT
    )
    try:
        outcome = flash(request_for(command, device, path), adapters, ui)
    except FlashError as e:
        dialogs.showerror(FLASH_TITLE, f'{_sentence(str(e))}\n\nNothing was written.')
        return False
    _show(dialogs, outcome)
    return outcome.ok
