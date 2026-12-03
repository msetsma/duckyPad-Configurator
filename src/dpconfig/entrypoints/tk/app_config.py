"""Settings the GUI reads from the environment at startup, and the UI scale helpers.

``AppConfig.from_env`` converts the values exactly as the GUI always has
(``float`` for the scale, ``int`` for the timeout), so a bad value raises the
same ``ValueError`` it did before.
"""

from collections.abc import Mapping
from dataclasses import dataclass


__all__ = [
    'DEFAULT_MSC_TIMEOUT_S',
    'DEFAULT_UI_SCALE',
    'ENV_MSC_MOUNTPOINT',
    'ENV_MSC_TIMEOUT',
    'ENV_UI_SCALE',
    'AppConfig',
    'scale_font_size',
    'scale_px',
]

ENV_UI_SCALE = 'DUCKYPAD_UI_SCALE'
ENV_MSC_MOUNTPOINT = 'DUCKYPAD_MS_MOUNTPOINT'
ENV_MSC_TIMEOUT = 'DUCKYPAD_MS_TIMEOUT'
DEFAULT_UI_SCALE = 1
DEFAULT_MSC_TIMEOUT_S = 20


@dataclass(frozen=True)
class AppConfig:
    """UI scale factor, Pro storage mount point override, and the storage wait in seconds."""

    ui_scale: float
    msc_mountpoint: str | None
    msc_timeout_s: int

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> 'AppConfig':
        """Read the three ``DUCKYPAD_*`` variables; unset ones take today's defaults."""
        return cls(
            ui_scale=float(env.get(ENV_UI_SCALE, DEFAULT_UI_SCALE)),
            msc_mountpoint=env.get(ENV_MSC_MOUNTPOINT),
            msc_timeout_s=int(env.get(ENV_MSC_TIMEOUT, DEFAULT_MSC_TIMEOUT_S)),
        )


def scale_px(size: float, scale: float) -> int:
    """``size`` times ``scale``, truncated toward zero by ``int()`` like the GUI's ``scaled_size``."""
    return int(size * scale)


def scale_font_size(size: int, scale: float) -> int:
    """A Tk font size (points, or pixels when negative) at ``scale``, at least 1: Tk reads 0 as "default size"."""
    scaled = max(1, scale_px(abs(size), scale))
    return scaled if size >= 0 else -scaled
