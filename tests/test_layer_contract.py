"""Step L layer guard: a layer of the ``dpconfig`` package imports only what its contract allows.

Hand-written AST scan (owner decision 2026-12-01: no ``import-linter``). Each
``LayerContract`` names a package prefix, the module prefixes no module in it may
import (``forbidden``) and, optionally, the only prefixes it may import besides the
stdlib, ``__future__`` and its own layer (``allowed``). An allow list is what
catches a still-flat module (``import profile_store`` during L2) that no
``dpconfig.*`` deny prefix covers. Imports count wherever they are: top level,
inside a function, relative, or ``importlib.import_module`` / ``__import__`` with
a constant name (a computed name is not seen). Step L2 added the ``DOMAIN`` contract, L3 ``ADAPTERS`` and
L4a ``SERVICE_LAYER`` and L5a ``ENTRYPOINTS``; L6 makes them strict.
"""

import ast
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from src_paths import SRC, app_modules, module_name, module_path


PACKAGE = 'dpconfig'


@dataclass(frozen=True)
class LayerContract:
    """Modules under ``layer`` must not import any module under one of ``forbidden``.

    With ``allowed`` set, they also import nothing outside it, the stdlib,
    ``__future__`` and ``layer`` itself.
    """

    layer: str
    forbidden: tuple[str, ...]
    allowed: tuple[str, ...] | None = None

    def names(self) -> tuple[str, ...]:
        """Every module prefix the contract mentions, its layer first."""
        return (self.layer, *self.forbidden, *(self.allowed or ()))


@dataclass(frozen=True)
class Violation:
    module: str
    line: int
    imported: str


VENDORED_COMPILER = (
    'dsvm_common',
    'dsvm_ds2py',
    'dsvm_make_bytecode',
    'dsvm_myast',
    'dsvm_optimizer',
    'dsvm_preprocessor',
)

# Step L2: the domain imports only the stdlib, its own layer and the flat vendored
# compiler; no GUI, device, network, process or file-system module. The allow list
# makes a still-flat app module (``import profile_store``) a violation.
DOMAIN = LayerContract(
    'dpconfig.domain',
    (
        'tkinter',
        'hid',
        'requests',
        'platformdirs',
        'webbrowser',
        'subprocess',
        'dpconfig.adapters',
        'os',
        'shutil',
        'http',
        'urllib',
        'socket',
    ),
    allowed=VENDORED_COMPILER,
)

# Step L3: adapters import the domain, each other, the stdlib and the device,
# file and network libraries; no Tk and no flat app module. The allow list makes
# a flat service-layer or GUI module (``import app_state``) a violation.
ADAPTERS = LayerContract(
    'dpconfig.adapters',
    ('tkinter', 'webbrowser'),
    allowed=('dpconfig.domain', 'hid', 'psutil', 'requests', 'platformdirs', 'win32api'),
)

# Step L4a: the service layer imports the domain, the adapters, the stdlib and the flat
# vendored compiler; no Tk, no device or network library, no entrypoint. ``app_state``
# left the list in L4b (``session.Session``) and ``ui_text`` in L5a (``update_label``).
SERVICE_LAYER = LayerContract(
    'dpconfig.service_layer',
    ('tkinter', 'webbrowser', 'dpconfig.adapters.shared', 'dpconfig.entrypoints'),
    allowed=('dpconfig.domain', 'dpconfig.adapters', *VENDORED_COMPILER),
)

# Step L5a: the entrypoints may import every layer below, Tk (stdlib), the vendored
# compiler, ``certifi`` (``app_bootstrap``) and, since L5b, ``darkdetect`` (``tk_gui``); device and network libraries only
# through the adapters. The allow list makes an import of the entry script
# (``import duckypad_config``) a violation.
ENTRYPOINTS = LayerContract(
    'dpconfig.entrypoints',
    ('hid', 'requests', 'psutil', 'platformdirs', 'win32api'),
    allowed=(
        'dpconfig.domain',
        'dpconfig.adapters',
        'dpconfig.service_layer',
        'certifi',
        'darkdetect',
        *VENDORED_COMPILER,
    ),
)

CONTRACTS: tuple[LayerContract, ...] = (DOMAIN, ADAPTERS, SERVICE_LAYER, ENTRYPOINTS)


def _is_under(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(f'{prefix}.')


def _is_stdlib(name: str) -> bool:
    return name.partition('.')[0] in sys.stdlib_module_names


def _dynamic_import(node: ast.Call) -> str | None:
    """The constant name of ``importlib.import_module('x')`` or ``__import__('x')``, else None."""
    func = node.func
    is_dynamic = (isinstance(func, ast.Name) and func.id == '__import__') or (
        isinstance(func, ast.Attribute) and func.attr == 'import_module'
    )
    if not is_dynamic or not node.args:
        return None
    first = node.args[0]
    return first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None


def _package_of(module: str, *, is_package: bool) -> str:
    return module if is_package else module.rpartition('.')[0]


def _resolve_from(node: ast.ImportFrom, package: str) -> str:
    """The absolute module an ``from ... import`` names, relative levels resolved against ``package``."""
    if node.level == 0:
        return node.module or ''
    parts = package.split('.') if package else []
    base = parts[: len(parts) - (node.level - 1)]
    return '.'.join([*base, node.module] if node.module else base)


def imported_names(source: str, module: str, *, is_package: bool = False) -> Iterator[tuple[int, str]]:
    """``(line, name)`` for every import in ``source``; ``from a import b`` yields ``a`` and ``a.b``."""
    package = _package_of(module, is_package=is_package)
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = _resolve_from(node, package)
            yield node.lineno, base
            for alias in node.names:
                yield node.lineno, f'{base}.{alias.name}'
        elif isinstance(node, ast.Call) and (name := _dynamic_import(node)) is not None:
            yield node.lineno, name


def breaks(contract: LayerContract, name: str) -> bool:
    """True when ``contract`` does not let its layer import ``name``."""
    if any(_is_under(name, prefix) for prefix in contract.forbidden):
        return True
    if contract.allowed is None or name == '__future__' or _is_stdlib(name):
        return False
    return not any(_is_under(name, prefix) for prefix in (contract.layer, *contract.allowed))


def violations(contract: LayerContract, files: Iterable[tuple[str, Path]]) -> list[Violation]:
    """Every import in a ``(module, path)`` of ``contract.layer`` that ``contract`` does not allow."""
    found = []
    for module, path in files:
        if not _is_under(module, contract.layer):
            continue
        source = path.read_text(encoding='utf-8')
        for line, name in imported_names(source, module, is_package=path.name == '__init__.py'):
            if breaks(contract, name):
                found.append(Violation(module, line, name))
    return found


def _app_files(root: Path, paths: Sequence[Path]) -> list[tuple[str, Path]]:
    return [(module_name(path, root), path) for path in paths]


def test_every_contract_holds() -> None:
    files = _app_files(SRC, app_modules())
    assert [found for contract in CONTRACTS for found in violations(contract, files)] == []


# Step L4b: the adapter names Connect and Save may import: the console logger and the
# records Save builds. Every adapter function reaches them through ConnectDeps / SaveDeps.
FLOW_ADAPTER_NAMES = {
    'connect_flow': {'console_log.console'},
    'save_flow': {'console_log.console', 'profile_store.SaveHooks', 'profile_store.SaveTarget'},
}


def adapter_names(source: str, module: str) -> set[str]:
    """What ``source`` imports from the adapters; ``from a import b`` counts as ``a.b`` only, so a module import shows."""
    package = _package_of(module, is_package=False)
    bases = Counter(
        _resolve_from(node, package) for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ImportFrom)
    )
    names = Counter(name for _, name in imported_names(source, module)) - bases
    return {name.removeprefix('dpconfig.adapters.') for name in names if _is_under(name, 'dpconfig.adapters')}


@pytest.mark.parametrize('flow', sorted(FLOW_ADAPTER_NAMES))
def test_flows_import_no_adapter_function(flow: str) -> None:
    source = module_path(flow).read_text(encoding='utf-8')
    assert adapter_names(source, f'dpconfig.service_layer.{flow}') == FLOW_ADAPTER_NAMES[flow]


@pytest.mark.parametrize(
    ('line', 'extra'),
    [
        ('from dpconfig.adapters import profile_store', 'profile_store'),
        ('from ..adapters import profile_store', 'profile_store'),
        ('import dpconfig.adapters.profile_store', 'profile_store'),
        ('from dpconfig.adapters.profile_store import write_profile_tree', 'profile_store.write_profile_tree'),
        ("__import__('dpconfig.adapters.device_backup')", 'device_backup'),
    ],
)
def test_adapter_names_catch_a_module_import_beside_the_records(line: str, extra: str) -> None:
    source = f'from dpconfig.adapters.profile_store import SaveHooks\n{line}\n'
    assert adapter_names(source, 'dpconfig.service_layer.save_flow') == {'profile_store.SaveHooks', extra}


def test_contract_layers_sit_in_the_package() -> None:
    assert [c.layer for c in CONTRACTS if not _is_under(c.layer, PACKAGE)] == []


def unresolved_names(contracts: Iterable[LayerContract], modules: Iterable[str]) -> list[str]:
    """Package names in ``contracts`` that no module is under, so a typo cannot pass silently."""
    known = tuple(modules)
    return [
        name
        for contract in contracts
        for name in contract.names()
        if _is_under(name, PACKAGE) and not any(_is_under(module, name) for module in known)
    ]


def test_every_contract_names_real_modules() -> None:
    assert unresolved_names(CONTRACTS, (module for module, _ in _app_files(SRC, app_modules()))) == []


def test_unresolved_names_catch_a_typo() -> None:
    modules = ('dpconfig.service_layer.save_flow', 'dpconfig.adapters.fs')
    good = LayerContract('dpconfig.service_layer', ('dpconfig.adapters', 'tkinter'))
    typo = LayerContract('dpconfig.service', ('dpconfig.adapter',), allowed=('dpconfig.domian',))
    assert unresolved_names([good], modules) == []
    assert unresolved_names([typo], modules) == ['dpconfig.service', 'dpconfig.adapter', 'dpconfig.domian']


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def test_guard_flags_forbidden_imports(tmp_path: Path) -> None:
    paths = [
        _write(tmp_path, 'dpconfig/__init__.py', ''),
        _write(tmp_path, 'dpconfig/domain/__init__.py', 'from ..adapters import fs\n'),
        _write(
            tmp_path,
            'dpconfig/domain/model.py',
            'import tkinter.messagebox\n'
            'import os\n'
            'from . import rules\n'
            'from ..entrypoints.tk import app\n'
            'def lazy() -> None:\n'
            '    import hid\n'
            "    importlib.import_module('requests')\n"
            "    __import__('dpconfig.adapters.net')\n"
            '    importlib.import_module(name)\n',
        ),
        _write(tmp_path, 'dpconfig/adapters/fs.py', 'import tkinter\n'),
    ]
    contract = LayerContract(
        'dpconfig.domain', ('tkinter', 'hid', 'requests', 'dpconfig.adapters', 'dpconfig.entrypoints')
    )
    found = violations(contract, _app_files(tmp_path, paths))
    assert [(v.module, v.line, v.imported) for v in found] == [
        ('dpconfig.domain', 1, 'dpconfig.adapters'),
        ('dpconfig.domain', 1, 'dpconfig.adapters.fs'),
        ('dpconfig.domain.model', 1, 'tkinter.messagebox'),
        ('dpconfig.domain.model', 4, 'dpconfig.entrypoints.tk'),
        ('dpconfig.domain.model', 4, 'dpconfig.entrypoints.tk.app'),
        ('dpconfig.domain.model', 6, 'hid'),
        ('dpconfig.domain.model', 7, 'requests'),
        ('dpconfig.domain.model', 8, 'dpconfig.adapters.net'),
    ]


def test_allow_list_flags_flat_and_third_party_imports(tmp_path: Path) -> None:
    paths = [
        _write(
            tmp_path,
            'dpconfig/domain/model.py',
            'from __future__ import annotations\n'
            'import os.path\n'
            'from collections.abc import Sequence\n'
            'from . import rules\n'
            'from dpconfig.domain.rules import X\n'
            'import dsvm_common\n'
            'import profile_store\n'
            'import darkdetect\n',
        )
    ]
    contract = LayerContract('dpconfig.domain', ('tkinter',), allowed=('dsvm_common',))
    found = violations(contract, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [(7, 'profile_store'), (8, 'darkdetect')]


def test_prefix_match_is_by_whole_name_part() -> None:
    assert _is_under('tkinter.ttk', 'tkinter')
    assert not _is_under('tkinterx', 'tkinter')


def test_adapters_contract_flags_flat_service_and_tk_imports(tmp_path: Path) -> None:
    paths = [
        _write(
            tmp_path,
            'dpconfig/adapters/probe.py',
            'import os\n'
            'import hid\n'
            'from . import hid_op\n'
            'from dpconfig.domain.file_op import DpFileOp\n'
            'from dpconfig.adapters.text_io import read_text\n'
            'import file_sync\n'
            'import ui_text\n'
            'import tkinter\n'
            'import certifi\n'
            'from ..service_layer import save_flow\n',
        )
    ]
    found = violations(ADAPTERS, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [
        (6, 'file_sync'),
        (7, 'ui_text'),
        (8, 'tkinter'),
        (9, 'certifi'),
        (10, 'dpconfig.service_layer'),
        (10, 'dpconfig.service_layer.save_flow'),
    ]


def test_service_layer_contract_flags_tk_shared_and_flat_ui_imports(tmp_path: Path) -> None:
    paths = [
        _write(
            tmp_path,
            'dpconfig/service_layer/probe.py',
            'import shutil\n'
            'import dsvm_make_bytecode\n'
            'from . import ui_ports\n'
            'from .update_label import UpdateLabel\n'
            'from dpconfig.domain.file_op import DpFileOp\n'
            'from dpconfig.adapters import sync_exec\n'
            'from dpconfig.adapters.shared import delete_path\n'
            'import tkinter\n'
            'import hid\n'
            'import ui_dialogs\n'
            'import save_flow\n'
            'import app_state\n'
            'from dpconfig.entrypoints.tk import ui_text\n',
        )
    ]
    found = violations(SERVICE_LAYER, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [
        (7, 'dpconfig.adapters.shared'),
        (7, 'dpconfig.adapters.shared.delete_path'),
        (8, 'tkinter'),
        (9, 'hid'),
        (10, 'ui_dialogs'),
        (11, 'save_flow'),
        (12, 'app_state'),
        (13, 'dpconfig.entrypoints.tk'),
        (13, 'dpconfig.entrypoints.tk.ui_text'),
    ]


def test_entrypoints_contract_flags_device_network_and_entry_script_imports(tmp_path: Path) -> None:
    paths = [
        _write(
            tmp_path,
            'dpconfig/entrypoints/tk/probe.py',
            'import tkinter\n'
            'import webbrowser\n'
            'import certifi\n'
            'import dsvm_make_bytecode\n'
            'from . import ui_text\n'
            'from dpconfig.adapters import ds_stdlib\n'
            'from dpconfig.service_layer import save_flow\n'
            'import hid\n'
            'import requests\n'
            'import duckypad_config\n'
            'import ui_layout\n'
            'import darkdetect\n',
        )
    ]
    found = violations(ENTRYPOINTS, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [
        (8, 'hid'),
        (9, 'requests'),
        (10, 'duckypad_config'),
        (11, 'ui_layout'),
    ]
