"""Checklist A15: at start the core makes the app-data folders and writes the welcome lines, as Tk does.

``core.serve_stdio`` calls ``operations.prepare_app_data`` first, after ``transport.claim_stdout``, so the
lines go to stderr (the shell appends it to core.log), never to the protocol stream. Here the folders
point into ``tmp_path``, so no test writes to the real app data.
"""

from functools import partial
from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.entrypoints.core_process import operations
from dpconfig.service_layer import startup_checks
from dpconfig.service_layer.app_config import AppConfig


def test_the_app_data_folders_are_made_then_the_welcome_lines_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    app_data = tmp_path / 'duckypad_config'
    folders = {
        'app_save_path': app_data,
        'backup_path': app_data / 'profile_backups',
        'hid_dump_path': app_data / 'hid_dump',
    }
    for name, folder in folders.items():
        monkeypatch.setattr(operations, name, str(folder))
    operations.prepare_app_data()
    assert [folder.is_dir() for folder in folders.values()] == [True, True, True]
    assert capsys.readouterr().out == ''.join(f'{line}\n' for line in operations.WELCOME_LINES)
    assert 'Welcome to duckyPad Configurator!' in operations.WELCOME_LINES[1]
    operations.prepare_app_data()  # the next start finds them made
    assert [folder.is_dir() for folder in folders.values()] == [True, True, True]


def test_the_stdlib_folder_comes_with_the_stdlib_load_at_start(tmp_path: Path) -> None:
    """``dpds_libs``: the real adapters load the stdlib from ``ext_lib_path``, which the load makes first."""
    load = operations.Adapters.real(AppConfig.from_env({})).load_stdlib
    assert isinstance(load, partial)
    assert (load.func, load.keywords) == (startup_checks.load_stdlib, {'lib_path': ext_lib_path})
    lib_path = tmp_path / 'dpds_libs'
    ds_stdlib.ensure_dpds_stdlib(str(lib_path))  # the load's first step (``startup_checks.load_stdlib``)
    assert lib_path.is_dir()
