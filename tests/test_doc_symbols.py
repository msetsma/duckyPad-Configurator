"""Backticked ``module.symbol`` references in the live docs name symbols that exist.

A reference is a whole code span ``module.symbol``, ``module._symbol`` or ``module.Class.attr``
(an optional trailing ``()`` is allowed), where ``module`` is the stem of exactly one ``.py``
file under ``src/dpconfig``. The symbol must be bound at the module's top level (def, class,
assignment, annotated assignment or import); ``Class.attr`` must be a method or attribute of that
top-level class. ``docs/archive/`` is history and is skipped. Read from the source; nothing is imported.
"""

import ast
import re
from collections import Counter
from functools import cache
from pathlib import Path

from src_paths import REPO, SRC


DOCS = REPO / 'docs'
DOC_FILES = (
    *sorted(path for path in DOCS.rglob('*.md') if not path.is_relative_to(DOCS / 'archive')),
    REPO / 'tests' / 'README.md',
    REPO / 'README.md',
)
REFERENCE = re.compile(r'`([A-Za-z_]\w*)\.([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?(?:\(\))?`')
FILE_SUFFIXES = frozenset(
    {'py', 'md', 'txt', 'toml', 'json', 'ts', 'tsx', 'yml', 'spec', 'sh', 'exe', 'log', 'lock', 'c'}
)


def _module_files() -> dict[str, Path]:
    paths = [path for path in (SRC / 'dpconfig').rglob('*.py') if '__pycache__' not in path.parts]
    counts = Counter(path.stem for path in paths)
    return {path.stem: path for path in paths if counts[path.stem] == 1 and not path.stem.startswith('__')}


MODULES = _module_files()


def _bound(node: ast.stmt) -> set[str]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return {node.name}
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {(alias.asname or alias.name).partition('.')[0] for alias in node.names}
    return {sub.id for sub in ast.walk(node) if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store)}


def _self_attrs(cls: ast.ClassDef) -> set[str]:
    return {
        sub.attr
        for sub in ast.walk(cls)
        if isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Store) and ast.unparse(sub.value) == 'self'
    }


@cache
def _symbols(stem: str) -> tuple[frozenset[str], dict[str, frozenset[str]]]:
    tree = ast.parse(MODULES[stem].read_text(encoding='utf-8'))
    names = frozenset().union(*map(_bound, tree.body))
    classes = {
        node.name: frozenset(set().union(*map(_bound, node.body)) | _self_attrs(node))
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    }
    return names, classes


def _missing(stem: str, symbol: str, attr: str | None) -> str | None:
    names, classes = _symbols(stem)
    if symbol not in names:
        return f'{stem}.{symbol}'
    if attr is not None and symbol in classes and attr not in classes[symbol]:
        return f'{stem}.{symbol}.{attr}'
    return None


def _broken(path: Path) -> list[str]:
    found = []
    for line_no, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
        for match in REFERENCE.finditer(line):
            stem, symbol, attr = match.groups()
            if stem not in MODULES or (attr is None and symbol in FILE_SUFFIXES):
                continue
            missing = _missing(stem, symbol, attr)
            if missing:
                found.append(f'{path.relative_to(REPO).as_posix()}:{line_no}: {missing}')
    return found


def test_docs_name_existing_symbols() -> None:
    assert MODULES
    broken = [entry for path in DOC_FILES for entry in _broken(path)]
    assert not broken, '\n'.join(broken)


MIN_CHECKED_REFERENCES = 100


def test_docs_reference_check_sees_references() -> None:
    """A changed REFERENCE pattern or module lookup that matches nothing would pass the check above vacuously."""
    checked = sum(
        1
        for path in DOC_FILES
        for match in REFERENCE.finditer(path.read_text(encoding='utf-8'))
        if match.group(1) in MODULES and not (match.group(3) is None and match.group(2) in FILE_SUFFIXES)
    )
    assert checked >= MIN_CHECKED_REFERENCES, checked
