"""What Connect must put back when it does not finish, without Tk.

``connect_flow.connect_button_click`` resets the device record to "unknown device, local
folder" before it scans, because the local-folder fallback asks which model
the folder is for only while the device type is unknown. Before the data-loss
pass (B6) a cancelled or failed Connect left that reset in place while the old
profiles stayed loaded, so a later Save used the 2020 key layout and a plain
folder sync on a tree that may be a mounted duckyPad Pro, deleting its Pro-only
keys. The GUI now captures a ``ConnectionState`` before the reset and applies
it again on every exit that did not load a new tree.

The root folder path is not part of the state: ``connect_flow.select_root_folder``
changes it only after a tree has loaded, so a Connect that loads nothing keeps it.
One exception since step 7.6: an unexpected error (outside ``grid_errors``) in its
first-profile step propagates after the load; ``connect_flow`` then also puts the
previous root path, profiles, user header and load report back and resets the
grid, so the new tree never stays under the previous device record.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DeviceError


__all__ = [
    'NOT_CONNECTED_TEXT',
    'ConnectionState',
    'DeviceRecord',
    'apply_connection',
    'capture_connection',
    'connected_info',
    'rotary_panel_visible',
]

NOT_CONNECTED_TEXT = 'No duckyPad is connected.\n\nPress Connect, then try again.'


class DeviceRecord(Protocol):
    """The mutable device record the GUI keeps (``device_model.DuckyPadDevice``)."""

    device_type: int
    connection_type: int
    info_dict: Mapping[str, Any] | None


@dataclass(frozen=True)
class ConnectionState:
    """What Save reads about the target, plus the status text, from before Connect was clicked."""

    device_type: int
    connection_type: int
    info_dict: Mapping[str, Any] | None
    root_folder_display: str


def capture_connection(device: DeviceRecord, root_folder_display: str) -> ConnectionState:
    """Snapshot ``device`` and the root folder status text."""
    return ConnectionState(
        device_type=device.device_type,
        connection_type=device.connection_type,
        info_dict=device.info_dict,
        root_folder_display=root_folder_display,
    )


def apply_connection(device: DeviceRecord, state: ConnectionState) -> None:
    """Put ``state``'s device fields back on the GUI's device record.

    The record is the GUI's one shared ``DuckyPadDevice`` object, so it is updated in
    place; the status text is a Tk variable the caller restores.
    """
    device.device_type = state.device_type
    device.connection_type = state.connection_type
    device.info_dict = state.info_dict


def connected_info(device: DeviceRecord) -> Mapping[str, Any]:
    """The info reply of the connected duckyPad; ``DeviceError`` when there is none (B72, B73 and B93, fixed)."""
    if device.info_dict is None:
        raise DeviceError(NOT_CONNECTED_TEXT)
    return device.info_dict


def rotary_panel_visible(device_type: int) -> bool:
    """True when the GUI shows the encoder/expansion panel for ``device_type``.

    Only a 2020 hides it: the panel starts visible, a Pro or a Pro-targeted
    folder shows it, and a 2020 or 2020-targeted folder hides it.
    """
    return device_type != DP_MODEL_OG_DUCKYPAD
