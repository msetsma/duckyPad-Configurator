"""B54 guard: no app module opens a file in text mode without an explicit encoding.

The emulated locales in ``profile_support.LOCALES`` patch
``locale.getpreferredencoding``, which only steers ``text_io``'s fallback codec;
a bare ``open(path)`` would still use the real locale and so pass on every
UTF-8 CI machine. This static check catches it on any OS. Vendored ``dsvm_*``
files and the top-level ``_*`` build scripts are not part of the app's file I/O.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest
from src_paths import app_modules


# Recursive (step L0): modules in the dpconfig package are scanned too.
APP_MODULES = app_modules()
# 57 app modules at step L0. A glob that finds fewer has stopped looking in the
# right place; raise this when modules are added, never lower it for a move.
MIN_APP_MODULES = 57
# Receivers whose ``.open(...)`` is not a file open.
NOT_FILE_OPENERS = frozenset({'webbrowser'})


def _open_mode(call: ast.Call) -> ast.expr | None:
    """The mode argument of ``open(file, mode)`` or ``path.open(mode)``, None when defaulted."""
    for keyword in call.keywords:
        if keyword.arg == 'mode':
            return keyword.value
    position = 1 if isinstance(call.func, ast.Name) else 0
    return call.args[position] if len(call.args) > position else None


def _is_file_open(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id == 'open'
    if isinstance(func, ast.Attribute) and func.attr == 'open':
        return not (isinstance(func.value, ast.Name) and func.value.id in NOT_FILE_OPENERS)
    return False


def _text_opens_without_encoding(path: Path) -> Iterator[int]:
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if not isinstance(node, ast.Call) or not _is_file_open(node):
            continue
        mode = _open_mode(node)
        if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and 'b' in mode.value:
            continue
        if not any(keyword.arg == 'encoding' for keyword in node.keywords):
            yield node.lineno


@pytest.mark.parametrize('path', APP_MODULES, ids=lambda p: p.name)
def test_no_text_open_without_encoding(path: Path) -> None:
    assert list(_text_opens_without_encoding(path)) == []


def test_guard_flags_a_bare_open(tmp_path: Path) -> None:
    sample = tmp_path / 'sample.py'
    sample.write_text(
        "open('a')\nopen('b', 'rb')\nopen('c', 'w', encoding='utf-8')\nPath('d').open('w')\nwebbrowser.open('u')\n",
        encoding='utf-8',
    )
    assert list(_text_opens_without_encoding(sample)) == [1, 4]


def test_guard_scans_every_app_module() -> None:
    assert len(APP_MODULES) >= MIN_APP_MODULES
