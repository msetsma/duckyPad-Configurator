"""Firmware versions this app supports per duckyPad model, plus model names and update pages.

``check`` is pure: the GUI shows the too-old / too-new dialogs itself.
The window must match what the bytecode format supports (see the firmware
compatibility notes in ``docs/duckyscript-compiler.md``).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.version_order import version_key


__all__ = [
    'FW_UPDATE_URLS',
    'FW_WINDOWS',
    'MODEL_NAMES',
    'UNKNOWN_MODEL_NAME',
    'FwStatus',
    'FwWindow',
    'check',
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


def model_name(model: int) -> str:
    """Display name of ``model`` in the device picker; ``'Unknown'`` for any other value."""
    return MODEL_NAMES.get(model, UNKNOWN_MODEL_NAME)


def fw_update_url(model: int) -> str | None:
    """Firmware update page of ``model``, or None (no page is opened) for an unknown model."""
    return FW_UPDATE_URLS.get(model)
