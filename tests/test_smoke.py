"""Every non-GUI module imports cleanly in the sandboxed environment (since step 7.10 also `ui_app`, which builds nothing at import)."""

import importlib

import pytest


MODULES = [
    'shared',
    'dpconfig.domain.dp_constants',
    'dpconfig.domain.file_op',
    'web_links',
    'app_bootstrap',
    'dpconfig.domain.duck_objs',
    'profile_reader',
    'dpconfig.domain.device_model',
    'hid_common',
    'hid_op',
    'progress_report',
    'dpconfig.domain.sync_plan',
    'sync_scan',
    'sync_exec',
    'dp20_dumpsd',
    'scan_md5',
    'check_update',
    'dpconfig.domain.version_order',
    'ds_stdlib',
    'file_sync',
    'dpconfig.domain.domain_errors',
    'http_fetch',
    'dpconfig.domain.key_layout',
    'compile_service',
    'dpconfig.domain.profile_codec',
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
    'dpconfig.domain.fw_window',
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
    'ui_app',
    'dsvm_make_bytecode',
]


@pytest.mark.parametrize('name', MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


def test_app_data_is_sandboxed(sandbox_home: object) -> None:
    shared = importlib.import_module('shared')
    assert str(shared.app_save_path).startswith(str(sandbox_home))
