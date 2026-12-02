"""Step L1d guard: the planner and the version keys are pure; the tree reads live in ``sync_scan``.

``sync_plan`` turns a ``TreeScan`` into ops without touching files, and
``version_order`` holds the version keys ``fw_window`` compares with, so the
domain can take both in step L2. A hand-written AST scan, like the other guards.
"""

import ast

from src_paths import app_modules, module_name, module_path


SYNC_PLAN_IMPORTS = frozenset({'collections', 'dataclasses', 'pathlib', 'typing', 'dp_constants', 'file_op'})
FILE_SYSTEM_NAMES = frozenset({'Path', 'open', 'os', 'stat', 'hashlib', 'shutil'})
PURE_PATHS = frozenset({'PurePath', 'PurePosixPath', 'PureWindowsPath'})
SYNC_SCAN_IMPORTERS = frozenset({'file_sync'})
NETWORK_MODULES = frozenset({'check_update', 'http_fetch', 'requests', 'urllib'})
VERSION_NAMES = frozenset({'versiontuple', 'version_key', 'VersionKey', 'PreReleaseId'})


def _source(name: str) -> str:
    return module_path(name).read_text(encoding='utf-8')


def _imports_of(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.partition('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.partition('.')[0])
    return found


def _names_used(source: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Name)}


def _top_level_names(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
    return names


def test_sync_plan_imports_no_file_system_module() -> None:
    assert _imports_of(_source('sync_plan')) == SYNC_PLAN_IMPORTS


def test_sync_plan_uses_no_file_system_name() -> None:
    assert not _names_used(_source('sync_plan')) & FILE_SYSTEM_NAMES


def test_sync_plan_takes_only_pure_paths_from_pathlib() -> None:
    tree = ast.parse(_source('sync_plan'))
    plain = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    from_pathlib = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == 'pathlib'
        for alias in node.names
    }
    assert 'pathlib' not in plain
    assert from_pathlib <= PURE_PATHS


def test_only_file_sync_imports_sync_scan() -> None:
    importers = {
        module_name(path).rpartition('.')[2]
        for path in app_modules()
        if 'sync_scan' in _imports_of(path.read_text(encoding='utf-8'))
    }
    assert importers == SYNC_SCAN_IMPORTERS


def test_version_order_imports_only_re() -> None:
    assert _imports_of(_source('version_order')) == {'re'}


def test_fw_window_imports_no_network_module() -> None:
    assert not _imports_of(_source('fw_window')) & NETWORK_MODULES


def test_check_update_defines_no_version_key() -> None:
    assert not _top_level_names(_source('check_update')) & VERSION_NAMES
