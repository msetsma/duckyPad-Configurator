"""Step L1c guard: ``duck_objs`` holds only the model; the file readers live in ``profile_reader``.

``duck_objs`` imports nothing that touches files, so the domain can take it in
step L2; only the loaders import ``profile_reader``. A hand-written AST scan,
like the other guards.
"""

import ast

from src_paths import app_modules, module_name, module_path


DUCK_OBJS_IMPORTS = frozenset({'dp_constants', 'profile_codec'})
READER_IMPORTERS = frozenset({'load_report', 'profile_store', 'profile_transfer'})


def _imports_of(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.partition('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.partition('.')[0])
    return found


def _top_level_names(source: str) -> set[str]:
    return {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef | ast.ClassDef)}


def test_duck_objs_imports_only_the_model_modules() -> None:
    assert _imports_of(module_path('duck_objs').read_text(encoding='utf-8')) == DUCK_OBJS_IMPORTS


def test_duck_objs_defines_only_the_model_classes() -> None:
    names = _top_level_names(module_path('duck_objs').read_text(encoding='utf-8'))
    assert names == {'dp_key', 'dp_profile', 'dp_global_settings'}


def test_only_the_loaders_import_profile_reader() -> None:
    importers = {
        module_name(path).rpartition('.')[2]
        for path in app_modules()
        if 'profile_reader' in _imports_of(path.read_text(encoding='utf-8'))
    }
    assert importers == READER_IMPORTERS
