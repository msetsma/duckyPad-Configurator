"""Step L1b guard: who imports what after ``shared`` was split.

``dp_constants`` and ``file_op`` are domain modules with no imports but the
standard library's record helpers (``file_op``, B80); ``shared``
keeps only the app-data paths and the file helpers; ``app_bootstrap`` and
``web_links`` are entrypoint modules. A hand-written AST scan, like the other
guards, plus one subprocess check that no library module has import side effects.
"""

import os
import subprocess
import sys

import pytest
from import_scan import imported_modules
from src_paths import SRC, app_modules, module_name, module_path


# F4: ``mcp_app`` reads the app-data paths to keep the MCP server out of the app's data folder.
# F13: the ``push`` command reads the stdlib cache path (``push``) and makes the app-data folders (``cli.__main__``).
SHARED_IMPORTERS = frozenset(
    {'tk_gui', 'device_wiring', 'profile_store', 'profile_transfer', 'mcp_app', 'operations', 'push', '__main__'}
)
APP_BOOTSTRAP_IMPORTERS = frozenset({'tk_gui', 'core', '__main__'})
WEB_LINKS_IMPORTERS = frozenset({'tk_gui', 'ui_dialogs', 'operations'})
# Step L5b: the layer contract allows imports within a layer, so this pins that no GUI module imports the wiring back.
TK_GUI_IMPORTERS = frozenset({'duckypad_config'})
SIDE_EFFECT_FREE = (
    'dpconfig.adapters.shared',
    'dpconfig.domain.duck_objs',
    'dpconfig.adapters.profile_reader',
    'dpconfig.adapters.ds_stdlib',
    'dpconfig.domain.sync_plan',
    'dpconfig.adapters.sync_scan',
    'dpconfig.domain.version_order',
)
SUBPROCESS_TIMEOUT_S = 60


def _importers(target: str) -> set[str]:
    """The last name part of every app module that imports ``target``."""
    return {
        module_name(path).rpartition('.')[2]
        for path in app_modules()
        if target in imported_modules(path.read_text(encoding='utf-8'))
    }


def test_scan_names_modules_of_a_nested_layer() -> None:
    assert imported_modules('from dpconfig.entrypoints.tk import ui_layout, ui_theme') == {'ui_layout', 'ui_theme'}
    assert imported_modules('from dpconfig.entrypoints.common import web_links') == {'web_links'}
    assert imported_modules('from dpconfig.service_layer.ui_text import rgb_to_hex') == {'ui_text'}


@pytest.mark.parametrize(('name', 'allowed'), [('dp_constants', set()), ('file_op', {'dataclasses', 'enum'})])
def test_domain_module_imports_nothing_of_the_app(name: str, allowed: set[str]) -> None:
    assert imported_modules(module_path(name).read_text(encoding='utf-8')) == allowed


@pytest.mark.parametrize(
    ('target', 'allowed'),
    [
        ('shared', SHARED_IMPORTERS),
        ('app_bootstrap', APP_BOOTSTRAP_IMPORTERS),
        ('web_links', WEB_LINKS_IMPORTERS),
        ('tk_gui', TK_GUI_IMPORTERS),
    ],
)
def test_only_the_listed_modules_import(target: str, allowed: frozenset[str]) -> None:
    assert _importers(target) == allowed


def test_library_imports_leave_ssl_and_stdout_alone() -> None:
    env = {key: value for key, value in os.environ.items() if key != 'SSL_CERT_FILE'}
    env['PYTHONPATH'] = str(SRC)
    code = '\n'.join(
        [
            'import os',
            *(f'import {name}' for name in SIDE_EFFECT_FREE),
            "assert 'SSL_CERT_FILE' not in os.environ, os.environ['SSL_CERT_FILE']",
        ]
    )
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=SRC,
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT_S,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ''
