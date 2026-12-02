"""Where the app's source files are, for the static guards (step L0).

The guards read source files by module name, not by a hard-coded flat path, so
they keep working when step L moves a module into the ``dpconfig`` package.
``module_path`` finds a module by its last name part anywhere under ``src/``;
a missing or ambiguous name fails loudly instead of letting a guard scan nothing.
"""

from collections.abc import Iterable
from pathlib import Path


__all__ = ['REPO', 'SRC', 'SrcPathError', 'app_modules', 'module_name', 'module_path', 'module_paths']

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / 'src'
# Top-level files that are not app code: the vendored compiler and the build scripts.
_NOT_APP_PREFIXES = ('dsvm_', '_')
_SKIPPED_DIRS = frozenset({'__pycache__', '.venv', 'build', 'dist'})


class SrcPathError(LookupError):
    """A module name matched no file, or more than one, under ``src/``."""


def _is_app_file(path: Path) -> bool:
    relative = path.relative_to(SRC)
    if any(part in _SKIPPED_DIRS for part in relative.parts[:-1]):
        return False
    return len(relative.parts) > 1 or not path.name.startswith(_NOT_APP_PREFIXES)


def app_modules() -> tuple[Path, ...]:
    """Every app ``.py`` file under ``src/`` at any depth, sorted.

    Leaves out the top-level ``dsvm_*`` and ``_*`` files and cache, venv and build folders.
    """
    return tuple(sorted(path for path in SRC.rglob('*.py') if _is_app_file(path)))


def module_name(path: Path, root: Path = SRC) -> str:
    """The import name of a file under ``root``: ``a/b.py`` -> ``a.b``, ``a/__init__.py`` -> ``a``."""
    parts = path.relative_to(root).with_suffix('').parts
    return '.'.join(parts[:-1] if parts[-1] == '__init__' else parts)


def module_path(name: str) -> Path:
    """The one app file whose module name is ``name`` or ends with ``.name``."""
    matches = [path for path in app_modules() if f'.{module_name(path)}'.endswith(f'.{name}')]
    if len(matches) != 1:
        message = f'module {name!r} matched {len(matches)} files under {SRC}: {matches}'
        raise SrcPathError(message)
    return matches[0]


def module_paths(names: Iterable[str]) -> tuple[Path, ...]:
    """``module_path`` for each name, in order."""
    return tuple(module_path(name) for name in names)
