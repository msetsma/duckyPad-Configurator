"""Every non-GUI module imports cleanly in the sandboxed environment (since step 7.10 also `ui_app`, which builds nothing at import)."""

import importlib

import pytest


MODULES = [
    'dpconfig.adapters.shared',
    'dpconfig.domain.dp_constants',
    'dpconfig.domain.file_op',
    'dpconfig.entrypoints.common.web_links',
    'dpconfig.entrypoints.common.app_bootstrap',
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
    'dpconfig.domain.key_slots',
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
    'dpconfig.service_layer.app_config',
    'dpconfig.entrypoints.tk.ui_theme',
    'dpconfig.domain.fw_window',
    'dpconfig.entrypoints.tk.ui_layout',
    'dpconfig.service_layer.ui_text',
    'dpconfig.service_layer.ui_ports',
    'dpconfig.service_layer.connect_flow',
    'dpconfig.service_layer.drive_wait',
    'dpconfig.service_layer.save_flow',
    'dpconfig.service_layer.fw_gate',
    'dpconfig.service_layer.syntax_check',
    'dpconfig.service_layer.update_label',
    'dpconfig.service_layer.session',
    'dpconfig.service_layer.dropped_keys',
    'dpconfig.service_layer.worker',
    'dpconfig.service_layer.background',
    'dpconfig.service_layer.startup_checks',
    'dpconfig.service_layer.profile_list_flow',
    'dpconfig.service_layer.script_editor_flow',
    'dpconfig.service_layer.key_config_flow',
    'dpconfig.service_layer.key_grid_flow',
    'dpconfig.entrypoints.tk.status_print',
    'dpconfig.service_layer.operation',
    'dpconfig.service_layer.offload',
    'dpconfig.entrypoints.common.backup_folder',
    'dpconfig.entrypoints.common.device_wiring',
    'dpconfig.service_layer.close_flow',
    'dpconfig.service_layer.export_flow',
    'dpconfig.service_layer.header_check',
    'dpconfig.entrypoints.tk.ui_app',
    'dsvm_make_bytecode',
]


@pytest.mark.parametrize('name', MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


def test_app_data_is_sandboxed(sandbox_home: object) -> None:
    shared = importlib.import_module('dpconfig.adapters.shared')
    assert str(shared.app_save_path).startswith(str(sandbox_home))
