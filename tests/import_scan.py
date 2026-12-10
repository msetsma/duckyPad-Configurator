"""The modules a source file imports, by short name, for the step L1 split guards.

A third-party or stdlib import counts by its top-level name (``os.path`` -> ``os``).
A ``dpconfig`` module counts by its last name part, so the guards keep naming
modules the same way while step L moves them into the package:
``from dpconfig.domain.duck_objs import dp_key`` and
``from dpconfig.domain import duck_objs`` both count as ``duck_objs``, and so do
the modules of the nested packages of ``dpconfig.entrypoints``.
"""

import ast

from src_paths import app_modules, module_name


__all__ = ['imported_modules']

PACKAGE = 'dpconfig'
_PACKAGE_PREFIX = f'{PACKAGE}.'
_PACKAGES = frozenset(module_name(path) for path in app_modules() if path.name == '__init__.py')


def _short(name: str) -> str:
    if name.startswith(_PACKAGE_PREFIX):
        return name.rpartition('.')[2]
    return name.partition('.')[0]


def _from_names(node: ast.ImportFrom) -> set[str]:
    module = node.module or ''
    if module in _PACKAGES:
        return {alias.name for alias in node.names}
    return {_short(module)}


def imported_modules(source: str) -> set[str]:
    """The short name of every module ``source`` imports, at any depth; relative imports are skipped."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(_short(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.update(_from_names(node))
    return found
