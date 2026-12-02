"""Step L1a guard: ``device_model`` and the modules that only need the model numbers stay off ``hid``.

``DP_MODEL_*`` and the device record moved out of ``hid_common`` so these modules
no longer pull in ``import hid``. A hand-written AST scan, like the other guards.
"""

import ast
import sys

import pytest
from src_paths import module_path


# Modules that took DP_MODEL_* or the device record from hid_common before L1a and need nothing else from it.
HID_FREE = (
    'device_model',
    'app_state',
    'check_update',
    'connect_flow',
    'connect_state',
    'file_sync',
    'fw_window',
    'key_layout',
    'profile_delete_confirm',
    'profile_store',
    'save_flow',
    'ui_layout',
    'ui_ports',
)
HID_MODULES = frozenset({'hid', 'hid_common'})


def _imported(name: str) -> set[str]:
    tree = ast.parse(module_path(name).read_text(encoding='utf-8'))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.partition('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.partition('.')[0])
    return found


@pytest.mark.parametrize('name', HID_FREE)
def test_module_does_not_import_hid(name: str) -> None:
    assert not _imported(name) & HID_MODULES


def test_device_model_imports_only_stdlib() -> None:
    assert _imported('device_model') <= set(sys.stdlib_module_names)
