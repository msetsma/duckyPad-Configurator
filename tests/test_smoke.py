"""Every non-GUI module imports cleanly in the sandboxed environment (since step 7.10 also `ui_app`, which builds nothing at import)."""

import importlib

import pytest


MODULES = [
    'dpconfig.adapters.shared',
    'dpconfig.domain.dp_constants',
    'dpconfig.domain.file_op',
    'web_links',
    'app_bootstrap',
    'dpconfig.domain.duck_objs',
    'dpconfig.adapters.profile_reader',
    'dpconfig.domain.device_model',
    'dpconfig.adapters.hid_common',
    'dpconfig.adapters.hid_op',
    'dpconfig.adapters.progress_report',
    'dpconfig.domain.sync_plan',
    'dpconfig.adapters.sync_scan',
    'dpconfig.adapters.sync_exec',
    'dpconfig.adapters.dp20_dumpsd',
    'dpconfig.adapters.scan_md5',
    'dpconfig.adapters.check_update',
    'dpconfig.domain.version_order',
    'dpconfig.adapters.ds_stdlib',
    'dpconfig.service_layer.file_sync',
    'dpconfig.domain.domain_errors',
    'dpconfig.adapters.http_fetch',
    'dpconfig.domain.key_layout',
    'dpconfig.service_layer.compile_service',
    'dpconfig.domain.profile_codec',
    'dpconfig.adapters.profile_store',
    'dpconfig.adapters.profile_transfer',
    'dpconfig.adapters.text_io',
    'dpconfig.service_layer.connect_prompts',
    'dpconfig.service_layer.connect_state',
    'dpconfig.service_layer.load_notice',
    'dpconfig.service_layer.profile_delete_confirm',
    'dpconfig.adapters.device_backup',
    'dpconfig.service_layer.stale_key_files',
    'dpconfig.adapters.load_report',
    'app_config',
    'ui_theme',
    'dpconfig.domain.fw_window',
    'ui_layout',
    'ui_text',
    'dpconfig.service_layer.ui_ports',
    'dpconfig.service_layer.connect_flow',
    'dpconfig.service_layer.save_flow',
    'dpconfig.service_layer.fw_gate',
    'dpconfig.service_layer.syntax_check',
    'dpconfig.service_layer.session',
    'dpconfig.service_layer.dropped_keys',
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
    shared = importlib.import_module('dpconfig.adapters.shared')
    assert str(shared.app_save_path).startswith(str(sandbox_home))
