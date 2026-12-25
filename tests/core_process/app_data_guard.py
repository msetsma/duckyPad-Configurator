"""Stops test helpers that run outside pytest before they write to the user's real app data.

Save writes a backup and deletes the oldest ones, so a throwaway script that drove the core with
these helpers deleted real backups. Under pytest ``tests/conftest.py`` moves the app data first.
"""

import tempfile
from pathlib import Path

from dpconfig.adapters.shared import app_save_path


__all__ = ['require_temp_app_data']


def require_temp_app_data(folder: str = app_save_path) -> None:
    """Raise unless the app-data folder is in the temp folder."""
    if not Path(folder).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError(
            f"a Save here would delete old backups in the user's real folder {folder}. Outside pytest, set HOME, "
            'USERPROFILE, APPDATA, LOCALAPPDATA and XDG_DATA_HOME to a temp folder before Python starts'
        )
