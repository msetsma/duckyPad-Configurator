"""Settings the GUI reads from the environment at startup, and the UI scale helpers.

``AppConfig.from_env`` converts the values exactly as the GUI always has
(``float`` for the scale, ``int`` for the timeout), so a bad value raises the
same ``ValueError`` it did before. F10: ``DUCKYPAD_BACKUP_KEEP``, how many
Save backups to keep, falls back to its default (logged) when it is not a
whole number of at least 1, so a typo never stops the app from starting.
F8: ``library_root``, the folder of the pad copies (Settings "Profile library
folder"), defaults to ``~/.duckypad_config`` (``default_library_root``); the
page gives the core the stored folder at every start, not the environment.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dpconfig.adapters.console_log import console


__all__ = [
    'DEFAULT_BACKUP_KEEP',
    'DEFAULT_LIBRARY_FOLDER',
    'DEFAULT_MSC_TIMEOUT_S',
    'DEFAULT_UI_SCALE',
    'ENV_BACKUP_KEEP',
    'ENV_MSC_MOUNTPOINT',
    'ENV_MSC_TIMEOUT',
    'ENV_UI_SCALE',
    'AppConfig',
    'default_library_root',
    'parse_backup_keep',
    'scale_px',
]

ENV_UI_SCALE = 'DUCKYPAD_UI_SCALE'
ENV_MSC_MOUNTPOINT = 'DUCKYPAD_MS_MOUNTPOINT'
ENV_MSC_TIMEOUT = 'DUCKYPAD_MS_TIMEOUT'
ENV_BACKUP_KEEP = 'DUCKYPAD_BACKUP_KEEP'
DEFAULT_UI_SCALE = 1
DEFAULT_MSC_TIMEOUT_S = 20
DEFAULT_BACKUP_KEEP = 20
DEFAULT_LIBRARY_FOLDER = '.duckypad_config'  # F8: under the home folder, not the app-data folder


def default_library_root() -> Path:
    """F8: the pad copy library's default folder, ``~/.duckypad_config`` on every OS."""
    return Path.home() / DEFAULT_LIBRARY_FOLDER


@dataclass(frozen=True)
class AppConfig:
    """UI scale factor, Pro storage mount point override, the storage wait in seconds, the backups Save keeps, the pad copies' folder."""

    ui_scale: float
    msc_mountpoint: str | None
    msc_timeout_s: int
    backup_keep: int = DEFAULT_BACKUP_KEEP
    library_root: Path = field(default_factory=default_library_root)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> 'AppConfig':
        """Read the four ``DUCKYPAD_*`` variables; unset ones take today's defaults."""
        return cls(
            ui_scale=float(env.get(ENV_UI_SCALE, DEFAULT_UI_SCALE)),
            msc_mountpoint=env.get(ENV_MSC_MOUNTPOINT),
            msc_timeout_s=int(env.get(ENV_MSC_TIMEOUT, DEFAULT_MSC_TIMEOUT_S)),
            backup_keep=parse_backup_keep(env.get(ENV_BACKUP_KEEP)),
        )


def parse_backup_keep(text: str | None) -> int:
    """F10: the number of model backups Save keeps; the default when ``text`` is unset or not a whole number >= 1."""
    if text is None:
        return DEFAULT_BACKUP_KEEP
    try:
        keep = int(text)
    except ValueError:
        keep = 0
    if keep < 1:
        console.warning('%s=%r is not a whole number >= 1; keeping %d', ENV_BACKUP_KEEP, text, DEFAULT_BACKUP_KEEP)
        return DEFAULT_BACKUP_KEEP
    return keep


def scale_px(size: float, scale: float) -> int:
    """``size`` times ``scale``, truncated toward zero by ``int()`` like the GUI's ``scaled_size``."""
    return int(size * scale)
