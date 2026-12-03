"""Connect's firmware gate and the firmware update label, without Tk (step 7.7).

Moved from ``duckypad_config.py`` with its behaviour unchanged. Step 7.3 put the
supported window and the verdict in ``fw_window``; the dialogs, the routing to
the update pages and the label live here, over ``ui_ports.FwGatePorts``, which
the GUI (``tk_gui.fw_gate_ports``) builds per call. The GUI keeps
``dpp_is_fw_compatible`` as the callable Connect gets as ``fw_compatible``.
"""

from collections.abc import Callable
from functools import partial

from dpconfig.domain import fw_window
from dpconfig.domain.fw_window import FwStatus
from dpconfig.service_layer import update_label
from dpconfig.service_layer.ui_ports import DeviceInfo, FwGatePorts, UpdateLabelView


__all__ = ['dpp_is_fw_compatible', 'fw_update_click', 'is_dp_fw_valid', 'print_fw_update_label', 'show_update_label']


def fw_update_click(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> None:
    """Open the firmware update page of the device's model (nothing for an unknown model)."""
    url = fw_window.fw_update_url(dp_info_dict['dp_model'])
    if url is not None:
        ports.open_url(url)


def show_update_label(label: UpdateLabelView, style: update_label.UpdateLabel, on_click: Callable[[], object]) -> None:
    """Show an update label; only a clickable one gets ``on_click``."""
    label.show(style, on_click if style.clickable else None)


def print_fw_update_label(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> str:
    """Check for a firmware update and show the result on the firmware label; the device's version."""
    this_version = dp_info_dict['fw_version']
    fw_result = ports.fw_status(dp_info_dict)
    style = update_label.fw_update_label(fw_result, this_version, ports.label_colors)
    show_update_label(ports.label, style, partial(fw_update_click, ports, dp_info_dict))
    return this_version


def is_dp_fw_valid(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> FwStatus:
    """Check the firmware against the supported window; offer the update page when it is outside."""
    current_fw_str = dp_info_dict['fw_version']
    model = dp_info_dict['dp_model']
    status = fw_window.check(model, current_fw_str)
    window = fw_window.window_for(model)
    if window is None:
        return status
    supported = f'Current: {current_fw_str}\nSupported: Between {window.min_version} and {window.max_version}.'
    if status == FwStatus.TOO_LOW and ports.dialogs.askokcancel(
        'Info', f'duckyPad firmware too old!\n\n{supported}\n\nSee how to update it?'
    ):
        fw_update_click(ports, dp_info_dict)
    elif status == FwStatus.TOO_HIGH and ports.dialogs.askokcancel(
        'Info', f'duckyPad firmware too new!\n\n{supported}\n\nSee how to update this app?'
    ):
        ports.app_update_click()
    return status


def dpp_is_fw_compatible(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> bool:
    """Connect's gate: refresh the firmware label, then True only for a firmware inside the window."""
    print_fw_update_label(ports, dp_info_dict)
    return is_dp_fw_valid(ports, dp_info_dict) == FwStatus.OK
