"""Step L1b guard: who imports what after ``shared`` was split.

``dp_constants`` and ``file_op`` are domain modules with no imports; ``shared``
keeps only the app-data paths and the file helpers; ``app_bootstrap`` and
``web_links`` are entrypoint modules. A hand-written AST scan, like the other
guards, plus one subprocess check that no library module has import side effects.
"""

import ast
import os
import subprocess
import sys

import pytest
from src_paths import SRC, app_modules, module_name, module_path


SHARED_IMPORTERS = frozenset({'duckypad_config', 'file_sync', 'profile_store', 'profile_transfer'})
APP_BOOTSTRAP_IMPORTERS = frozenset({'duckypad_config'})
WEB_LINKS_IMPORTERS = frozenset({'duckypad_config', 'ui_header_editor'})
# Library modules that once pulled in shared's import side effects.
SIDE_EFFECT_FREE = ('shared', 'duck_objs', 'ds_stdlib', 'sync_plan')
SUBPROCESS_TIMEOUT_S = 60


def _imports_of(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.partition('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.partition('.')[0])
    return found


def _importers(target: str) -> set[str]:
    """The last name part of every app module that imports ``target``."""
    return {
        module_name(path).rpartition('.')[2]
        for path in app_modules()
        if target in _imports_of(path.read_text(encoding='utf-8'))
    }


@pytest.mark.parametrize('name', ['dp_constants', 'file_op'])
def test_domain_module_imports_nothing(name: str) -> None:
    assert _imports_of(module_path(name).read_text(encoding='utf-8')) == set()


@pytest.mark.parametrize(
    ('target', 'allowed'),
    [('shared', SHARED_IMPORTERS), ('app_bootstrap', APP_BOOTSTRAP_IMPORTERS), ('web_links', WEB_LINKS_IMPORTERS)],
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
