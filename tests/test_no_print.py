"""B46 guard: no module in ``src/dpconfig`` calls ``print``; ``console_log.console`` and ``logging`` do the output."""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest
from src_paths import SRC, app_modules


PACKAGE_MODULES = tuple(path for path in app_modules() if path.is_relative_to(SRC / 'dpconfig'))


def _print_calls(path: Path) -> Iterator[int]:
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'print':
            yield node.lineno


@pytest.mark.parametrize('path', PACKAGE_MODULES, ids=lambda p: p.name)
def test_no_print_call(path: Path) -> None:
    assert list(_print_calls(path)) == []


def test_guard_scans_the_package_and_flags_a_print(tmp_path: Path) -> None:
    sample = tmp_path / 'sample.py'
    sample.write_text("print('a')\nui_print('b')\nif x:\n    print()\n", encoding='utf-8')
    assert list(_print_calls(sample)) == [1, 4]
    assert SRC / 'dpconfig' / 'entrypoints' / 'core_process' / 'core.py' in PACKAGE_MODULES
