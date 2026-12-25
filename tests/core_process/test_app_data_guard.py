"""The core's test helpers refuse to run on the user's real app data."""

import tempfile
from pathlib import Path

import pytest

from core_process.app_data_guard import require_temp_app_data


def test_a_folder_outside_temp_is_refused() -> None:
    real = Path(tempfile.gettempdir()).resolve().anchor + 'users/me/duckypad_config'
    with pytest.raises(RuntimeError, match='real folder'):
        require_temp_app_data(real)


def test_the_app_data_of_a_test_run_is_accepted() -> None:
    require_temp_app_data()
