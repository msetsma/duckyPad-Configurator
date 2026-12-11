"""Firmware versions this app supports per duckyPad model, plus model names and update pages.

``check`` is pure: the GUI shows the too-old / too-new dialogs itself.
The window must match what the bytecode format supports.

A build of the owner's firmware forks numbers its versions on its own (owner decision
2026-12-10), so its version is not compared with the window. It says it is a fork in
the info reply's fork API byte (``hid_common.INFO_FORK_API_BYTE``, 0 on stock firmware),
and ``check_device`` places a fork build by that API version instead (B187).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType
from typing import Any

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.version_order import version_key


__all__ = [
    'FORK_API_MAX',
    'FW_UPDATE_URLS',
    'FW_WINDOWS',
    'MODEL_NAMES',
    'STOCK_FORK_API',
    'UNKNOWN_MODEL_NAME',
    'FwStatus',
    'FwWindow',
    'check',
    'check_device',
    'fork_api_of',
    'fw_update_url',
    'model_name',
    'window_for',
]


class FwStatus(IntEnum):
    """Result of a firmware check; the values are the GUI's old ``FW_*`` ints."""

    OK = 0
    TOO_LOW = 1
    TOO_HIGH = 2
    UNKNOWN = 3


@dataclass(frozen=True)
class FwWindow:
    """Lowest and highest supported firmware version, both inclusive."""

    min_version: str
    max_version: str


FW_WINDOWS: Mapping[int, FwWindow] = MappingProxyType(
    {
        DP_MODEL_DUCKYPAD_PRO: FwWindow(min_version='3.0.0', max_version='3.10.0'),
        DP_MODEL_OG_DUCKYPAD: FwWindow(min_version='3.0.0', max_version='3.10.0'),
    }
)

MODEL_NAMES: Mapping[int, str] = MappingProxyType(
    {DP_MODEL_OG_DUCKYPAD: 'duckyPad(2020)', DP_MODEL_DUCKYPAD_PRO: 'duckyPad Pro'}
)
UNKNOWN_MODEL_NAME = 'Unknown'

# The fork API byte of stock firmware, and the newest fork API this app speaks.
STOCK_FORK_API = 0
FORK_API_MAX = 1

FW_UPDATE_URLS: Mapping[int, str] = MappingProxyType(
    {
        DP_MODEL_OG_DUCKYPAD: 'https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html',
        DP_MODEL_DUCKYPAD_PRO: 'https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html',
    }
)


def window_for(model: int) -> FwWindow | None:
    """The supported window of ``model``, or None for a model this app does not know."""
    return FW_WINDOWS.get(model)


def check(model: int, version: str) -> FwStatus:
    """Where ``version`` falls against ``model``'s window.

    An unknown model is UNKNOWN before ``version`` is parsed. A known model
    with a malformed version raises ``ValueError`` from ``version_key``; a
    pre-release (``3.10.0-beta``) sorts below its release (B44).
    """
    window = window_for(model)
    if window is None:
        return FwStatus.UNKNOWN
    if version_key(version) < version_key(window.min_version):
        return FwStatus.TOO_LOW
    if version_key(version) > version_key(window.max_version):
        return FwStatus.TOO_HIGH
    return FwStatus.OK


def fork_api_of(info: Mapping[str, Any]) -> int:
    """The fork API version a scan entry reports; ``STOCK_FORK_API`` when it has none (stock firmware)."""
    value = info.get('fork_api', STOCK_FORK_API)
    return value if isinstance(value, int) else STOCK_FORK_API


def check_device(info: Mapping[str, Any]) -> FwStatus:
    """Where a scanned pad (``dp_model``, ``fw_version``, ``fork_api``) falls.

    Stock firmware is placed by ``check``. A fork build is placed by its fork API version
    only: OK up to ``FORK_API_MAX``, TOO_HIGH above it, whatever its own version number.
    An unknown model is UNKNOWN for both.
    """
    model = info['dp_model']
    fork_api = fork_api_of(info)
    if fork_api == STOCK_FORK_API or window_for(model) is None:
        return check(model, info['fw_version'])
    return FwStatus.TOO_HIGH if fork_api > FORK_API_MAX else FwStatus.OK


def model_name(model: int) -> str:
    """Display name of ``model`` in the device picker; ``'Unknown'`` for any other value."""
    return MODEL_NAMES.get(model, UNKNOWN_MODEL_NAME)


def fw_update_url(model: int) -> str | None:
    """Firmware update page of ``model``, or None (no page is opened) for an unknown model."""
    return FW_UPDATE_URLS.get(model)
