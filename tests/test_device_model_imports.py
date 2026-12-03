"""Step L1a guard: ``device_model`` and the modules that only need the model numbers stay off ``hid``.

``DP_MODEL_*`` and the device record moved out of ``hid_common`` so these modules
no longer pull in ``import hid``. A hand-written AST scan, like the other guards.
"""

import sys

import pytest
from import_scan import imported_modules
from src_paths import module_path


HID_FREE = (
    'device_model',
    'app_state',
    'check_update',
    'connect_flow',
    'connect_state',
    'file_sync',
    'fw_window',
    'key_layout',
    'key_slots',
    'profile_delete_confirm',
    'profile_store',
    'save_flow',
    'session',
    'ui_layout',
    'ui_ports',
)
HID_MODULES = frozenset({'hid', 'hid_common'})


def _imported(name: str) -> set[str]:
    return imported_modules(module_path(name).read_text(encoding='utf-8'))


@pytest.mark.parametrize('name', HID_FREE)
def test_module_does_not_import_hid(name: str) -> None:
    assert not _imported(name) & HID_MODULES


def test_device_model_imports_only_stdlib() -> None:
    assert _imported('device_model') <= set(sys.stdlib_module_names)
