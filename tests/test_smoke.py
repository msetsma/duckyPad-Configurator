"""Every non-GUI module imports cleanly in the sandboxed environment (since step 7.10 also `ui_app`, which builds nothing at import)."""

import importlib

import pytest


MODULES = [
    'shared',
    # Step L1b: the modules split out of shared.
    'dp_constants',
    'file_op',
    'web_links',
    'app_bootstrap',
    'duck_objs',
    'device_model',
    'hid_common',
    'hid_op',
    'progress_report',
    'sync_plan',
    'sync_exec',
    'dp20_dumpsd',
    'scan_md5',
    'check_update',
    'ds_stdlib',
    'file_sync',
    'domain_errors',
    'http_fetch',
    'key_layout',
    'compile_service',
    'profile_codec',
    'profile_store',
    'profile_transfer',
    'text_io',
    'connect_prompts',
    'connect_state',
    'load_notice',
    'profile_delete_confirm',
    'device_backup',
    'stale_key_files',
    'load_report',
    'app_config',
    'ui_theme',
    'fw_window',
    'ui_layout',
    'ui_text',
    'ui_ports',
    'connect_flow',
    'save_flow',
    'fw_gate',
    'profile_list_flow',
    'script_editor_flow',
    'key_config_flow',
    'key_grid_flow',
    # Step 7.10: the window build imports tkinter but makes no widget at import.
    'ui_app',
    'dsvm_make_bytecode',
]


@pytest.mark.parametrize('name', MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


def test_app_data_is_sandboxed(sandbox_home: object) -> None:
    shared = importlib.import_module('shared')
    assert str(shared.app_save_path).startswith(str(sandbox_home))
