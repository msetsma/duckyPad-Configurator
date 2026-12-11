"""Connect's firmware gate and the firmware update label (step 7.7).

Step 7.3 put the supported window and the verdict in ``fw_window``; the
dialogs, the routing to the update pages and the label live here, over
``ui_ports.FwGatePorts``, which the core process and the CLI ``push`` build per
call. They pass ``dpp_is_fw_compatible`` as the callable Connect gets as
``fw_compatible``.
"""

from dpconfig.domain import fw_window
from dpconfig.domain.fw_window import FwStatus
from dpconfig.service_layer import update_label
from dpconfig.service_layer.ui_ports import Buttons, DeviceInfo, FwGatePorts


__all__ = ['dpp_is_fw_compatible', 'fw_update_click', 'is_dp_fw_valid', 'print_fw_update_label']

_TOO_LOW_BUTTONS = Buttons(yes='Open update guide', no='Close')
_TOO_HIGH_BUTTONS = Buttons(yes='Open app updates', no='Close')


def fw_update_click(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> None:
    """Open the firmware update page of the device's model (nothing for an unknown model)."""
    url = fw_window.fw_update_url(dp_info_dict['dp_model'])
    if url is not None:
        ports.open_url(url)


def print_fw_update_label(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> str:
    """Check for a firmware update and show the result on the firmware label; the device's version."""
    this_version = dp_info_dict['fw_version']
    fw_result = ports.fw_status(dp_info_dict)
    ports.label.show(update_label.fw_update_label(fw_result, this_version))
    return this_version


def _supported_text(dp_info_dict: DeviceInfo, window: fw_window.FwWindow) -> str:
    """What the pad runs and what this app supports: the version window, or the fork API for a fork build."""
    current = dp_info_dict['fw_version']
    fork_api = fw_window.fork_api_of(dp_info_dict)
    if fork_api != fw_window.STOCK_FORK_API:
        return f'Current: {current} (fork API {fork_api})\nSupported: fork API up to {fw_window.FORK_API_MAX}.'
    return f'Current: {current}\nSupported: Between {window.min_version} and {window.max_version}.'


def is_dp_fw_valid(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> FwStatus:
    """Check the firmware against the supported window (a fork build: its fork API); offer the update page when outside."""
    status = fw_window.check_device(dp_info_dict)
    window = fw_window.window_for(dp_info_dict['dp_model'])
    if window is None:
        return status
    supported = _supported_text(dp_info_dict, window)
    if status == FwStatus.TOO_LOW and ports.dialogs.askokcancel(
        'Info', f'duckyPad firmware too old!\n\n{supported}\n\nSee how to update it?', buttons=_TOO_LOW_BUTTONS
    ):
        fw_update_click(ports, dp_info_dict)
    elif status == FwStatus.TOO_HIGH and ports.dialogs.askokcancel(
        'Info', f'duckyPad firmware too new!\n\n{supported}\n\nSee how to update this app?', buttons=_TOO_HIGH_BUTTONS
    ):
        ports.app_update_click()
    return status


def dpp_is_fw_compatible(ports: FwGatePorts, dp_info_dict: DeviceInfo) -> bool:
    """Connect's gate: refresh the firmware label, then True only for a firmware inside the window."""
    print_fw_update_label(ports, dp_info_dict)
    return is_dp_fw_valid(ports, dp_info_dict) == FwStatus.OK
