"""The firmware update label of the connected duckyPad, and the device picker's rows (F2 slice 4.9).

The label shows "Firmware: Unknown" until Connect, then the firmware check's result
(``fw_gate.print_fw_update_label``, D8). The core ties the
label to the duckyPad it was made for: ``DeviceLabel`` holds the info reply the gate checked
(by identity, as ``connect_state`` puts the same object back), and ``fw_update_view`` shows it
only while that duckyPad is the connected target. So a duckyPad the gate refused never shows its
label, and a local folder shows "Firmware: Unknown" (DV-10, DV-19).

``UNKNOWN_MODEL_TEXT`` is the message the core adds when the gate stops Connect for a model this
app does not know, so Connect never stops silently (DV-9, owner decision 6.10).
"""

from dataclasses import dataclass

from dpconfig.domain import fw_window
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.fw_window import FwStatus
from dpconfig.entrypoints.core_process.protocol import DeviceChoice, FirmwareUpdate
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = [
    'FW_UNKNOWN',
    'UNKNOWN_MODEL_TEXT',
    'UNKNOWN_MODEL_TITLE',
    'DeviceLabel',
    'device_choice',
    'fw_update_view',
    'is_unknown_model',
    'kept_label',
    'update_url',
]

FW_UNKNOWN = FirmwareUpdate(text='Firmware: Unknown', update_available=False)
UNKNOWN_MODEL_TITLE = 'Unknown duckyPad'
UNKNOWN_MODEL_TEXT = (
    'This duckyPad reports a model this app does not know (firmware {firmware}).\n\n'
    'Connect stopped and loaded nothing. A newer version of this app may support it.'
)


@dataclass(frozen=True)
class DeviceLabel:
    """The firmware label made for one duckyPad, and the info reply of that duckyPad (compared by identity)."""

    info: DeviceInfo
    label: FirmwareUpdate


def _same_pad(a: DeviceInfo, b: DeviceInfo) -> bool:
    """Whether two scans' records are the same duckyPad (a rescan makes a new record)."""
    return a is b or (
        a.get('serial') is not None and (a.get('dp_model'), a.get('serial')) == (b.get('dp_model'), b.get('serial'))
    )


def fw_update_view(held: DeviceLabel | None, device: DuckyPadDevice, pad: DeviceInfo | None = None) -> FirmwareUpdate:
    """``State.fw_update``: the held label while its duckyPad is the connected target, or the open pad copy's
    pad (``pad``, F8: ``Session.pad``), else "Firmware: Unknown".

    The copy's pad is matched by model and serial: Deploy scans again, so its info is a new record of the same pad.
    """
    if held is not None and pad is not None and _same_pad(pad, held.info):
        return held.label
    on_device = device.connection_type in {device.usbmsc, device.hidmsg}
    if held is None or not on_device or device.info_dict is not held.info:
        return FW_UNKNOWN
    return held.label


def kept_label(
    before: DeviceLabel | None, after: DeviceLabel | None, device: DuckyPadDevice, pad: DeviceInfo | None = None
) -> DeviceLabel | None:
    """The label to hold after a Connect: the new one when its duckyPad is the target, or the open copy's pad
    (``pad``, F8), now, else the one before.

    A Connect that loads nothing puts the previous target back (B6), so its label comes back too.
    """
    if after is not None and (device.info_dict is after.info or pad is after.info):
        return after
    return before


def update_url(held: DeviceLabel | None, device: DuckyPadDevice, pad: DeviceInfo | None = None) -> str | None:
    """The page the label's click opens, only while the label offers an update."""
    if held is None or not fw_update_view(held, device, pad).update_available:
        return None
    return fw_window.fw_update_url(held.info['dp_model'])


def is_unknown_model(info: DeviceInfo) -> bool:
    """The gate refused ``info`` without a dialog: a model byte this app does not know (``FwStatus.UNKNOWN``)."""
    return fw_window.check_device(info) == FwStatus.UNKNOWN


def device_choice(info: DeviceInfo) -> DeviceChoice:
    """One row of the device picker as columns: the model's name, the serial and the firmware (``ui_text.dp_info_str``)."""
    model = info.get('dp_model')
    name = fw_window.model_name(model) if isinstance(model, int) else fw_window.model_name(-1)
    return DeviceChoice(model=name, serial=str(info['serial']), firmware=str(info['fw_version']))
