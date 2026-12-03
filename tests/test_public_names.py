"""Every module in ``src/dpconfig`` defines ``__all__``, and every name in it exists.

The package ``__init__.py`` files are empty and have none. Read from the source, so no Tk module is imported.
"""

import ast
from pathlib import Path

import pytest
from src_paths import SRC, app_modules


MODULES = tuple(path for path in app_modules() if path.is_relative_to(SRC / 'dpconfig') and path.name != '__init__.py')


def _bound_names(node: ast.stmt) -> set[str]:
    """The names a top-level statement binds, nested ``if`` and ``try`` blocks included."""
    if isinstance(node, ast.FunctionDef | ast.ClassDef):
        return {node.name}
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {(alias.asname or alias.name).partition('.')[0] for alias in node.names}
    return {sub.id for sub in ast.walk(node) if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store)}


def _declared(tree: ast.Module) -> list[str] | None:
    for node in tree.body:
        if isinstance(node, ast.Assign) and [ast.unparse(target) for target in node.targets] == ['__all__']:
            return ast.literal_eval(node.value)
    return None


@pytest.mark.parametrize('path', MODULES, ids=lambda p: p.stem)
def test_all_lists_existing_names(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding='utf-8'))
    names = _declared(tree)
    assert names
    assert len(names) == len(set(names))
    assert set(names) <= set().union(*map(_bound_names, tree.body))


def test_guard_scans_the_package() -> None:
    assert {'hid_op', 'duck_objs', 'tk_gui'} <= {path.stem for path in MODULES}
