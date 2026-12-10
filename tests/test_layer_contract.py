"""Step L layer guard: a layer of the ``dpconfig`` package imports only what its contract allows.

Hand-written AST scan of direct imports; ``test_import_contracts`` runs import-linter
for the transitive contracts (owner, 2026-12-09). Each
``LayerContract`` names a package prefix, the module prefixes no module in it may
import (``forbidden``) and, optionally, the only prefixes it may import besides the
stdlib, ``__future__`` and its own layer (``allowed``). An allow list is what
catches a still-flat module (``import profile_store`` during L2) that no
``dpconfig.*`` deny prefix covers. Imports count wherever they are: top level,
inside a function, relative, or a call of ``import_module`` / ``__import__``; a
computed name in such a call counts as ``COMPUTED_NAME``, which no allow list holds.
Step L2 added the ``DOMAIN`` contract, L3 ``ADAPTERS``, L4a ``SERVICE_LAYER`` and L5a
``ENTRYPOINTS``. L6 made them strict and complete: ``ENTRY_SHIM`` covers
``duckypad_config``, every app module must be under exactly one contract, and the
Tk-free GUI modules import neither ``tkinter`` nor a Tk module.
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
COMPUTED_NAME = '<computed name>'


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


COMPILER = ('dsvm_common', 'dsvm_ds2py', 'dsvm_make_bytecode', 'dsvm_myast', 'dsvm_optimizer', 'dsvm_preprocessor')

# Step L2: the domain imports only the stdlib, its own layer and the duckyScript
# compiler (the ``duckstack-compiler`` package); no GUI, device, network, process or file-system module. The allow list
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
        'dpconfig.service_layer',
        'dpconfig.entrypoints',
        'os',
        'shutil',
        'http',
        'urllib',
        'socket',
    ),
    allowed=COMPILER,
)

# Step L3: adapters import the domain, each other, the stdlib and the device,
# file and network libraries; no Tk and no flat app module. The allow list makes
# a flat service-layer or GUI module (``import app_state``) a violation.
ADAPTERS = LayerContract(
    'dpconfig.adapters',
    ('tkinter', 'webbrowser', 'dpconfig.service_layer', 'dpconfig.entrypoints'),
    allowed=('dpconfig.domain', 'hid', 'psutil', 'requests', 'platformdirs', 'win32api', 'win32file'),
)

# Step L4a: the service layer imports the domain, the adapters, the stdlib and the
# compiler; no Tk, no device or network library, no entrypoint. ``app_state``
# left the list in L4b (``session.Session``) and ``ui_text`` in L5a (``update_label``).
SERVICE_LAYER = LayerContract(
    'dpconfig.service_layer',
    (
        'tkinter',
        'webbrowser',
        'dpconfig.adapters.shared',
        'dpconfig.entrypoints',
        'os',
        'subprocess',
        'http',
        'urllib',
        'socket',
    ),
    allowed=('dpconfig.domain', 'dpconfig.adapters', *COMPILER),
)

# Step L5a: the entrypoints may import every layer below, Tk (stdlib), the
# compiler, ``certifi`` (``app_bootstrap``) and, since L5b, ``darkdetect`` (``tk_gui``); device and network libraries only
# through the adapters. The allow list makes an import of the entry script
# (``import duckypad_config``) a violation. F4 added the MCP SDK (``mcp``, ``pydantic``), which only
# ``MCP_SERVER_LAYER`` imports; F2 phase 3 let ``CORE_PROCESS_LAYER`` import ``pydantic`` too
# (``test_only_the_mcp_server_imports_the_mcp_sdk``, ``test_only_the_mcp_server_and_the_core_import_pydantic``).
SDK = ('mcp', 'pydantic')
ENTRYPOINTS = LayerContract(
    'dpconfig.entrypoints',
    ('hid', 'requests', 'psutil', 'platformdirs', 'win32api', 'win32file', 'http', 'urllib', 'socket'),
    allowed=(
        'dpconfig.domain',
        'dpconfig.adapters',
        'dpconfig.service_layer',
        'certifi',
        'darkdetect',
        *COMPILER,
        *SDK,
    ),
)

# Step L6: the entry shim (changelog, version, ``main``) reaches the app only through ``tk_gui``.
ENTRY_SHIM = LayerContract('duckypad_config', ('tkinter',), allowed=('dpconfig.entrypoints.tk.tk_gui',))

# F2 phase 3: the core process's entry file (the frozen build's script) reaches the app only through its package.
CORE_PROCESS_LAYER = 'dpconfig.entrypoints.core_process'
CORE_SHIM = LayerContract('duckypad_core', ('tkinter',), allowed=(CORE_PROCESS_LAYER,))

CONTRACTS: tuple[LayerContract, ...] = (DOMAIN, ADAPTERS, SERVICE_LAYER, ENTRYPOINTS, ENTRY_SHIM, CORE_SHIM)

# Step L6: the modules of the GUI layer that import Tk at module level. Every other one is
# Tk-free, so tests and a later entrypoint can import it without Tk.
TK_LAYER = 'dpconfig.entrypoints.tk'
TK_MODULES = tuple(
    f'{TK_LAYER}.{name}'
    for name in (
        'tk_gui',
        'ui_app',
        'ui_dashboard',
        'ui_dialogs',
        'ui_header_editor',
        'ui_input_lock',
        'ui_key_config',
        'ui_key_grid',
        'ui_pending_edits',
        'ui_profiles',
        'ui_script_editor',
        'ui_widgets',
    )
)

# F2 preparation slice 2: entrypoint code a second UI can share. It is under ``ENTRYPOINTS`` like
# every entrypoint module; on top of that it imports no Tk, not even in a function, and no Tk UI module.
COMMON_LAYER = 'dpconfig.entrypoints.common'
COMMON = LayerContract(COMMON_LAYER, ('tkinter', 'darkdetect', TK_LAYER))

# F4: the MCP server never talks to a device (owner decision 2026-12-04). It is under ``ENTRYPOINTS``; on
# top of that it imports no Tk, no device or drive adapter, and none of the flows or wiring that reach one.
MCP_SERVER_LAYER = 'dpconfig.entrypoints.mcp_server'
DEVICE_MODULES = (
    *(
        f'dpconfig.adapters.{name}'
        for name in (
            'dp20_dumpsd',
            'hid_common',
            'hid_find',
            'hid_open',
            'hid_op',
            'hid_transport',
            'posix_volume',
            'scan_md5',
            'sync_exec',
            'win_volume',
        )
    ),
    *(
        f'dpconfig.service_layer.{name}'
        for name in ('connect_flow', 'drive_wait', 'export_flow', 'file_sync', 'fw_gate', 'save_flow')
    ),
    'dpconfig.entrypoints.common.device_wiring',
)
MCP_SERVER = LayerContract(MCP_SERVER_LAYER, ('tkinter', 'darkdetect', TK_LAYER, *DEVICE_MODULES))

# F2 phase 3: the core process serves a UI in another process. It is under ``ENTRYPOINTS``; on top of that it
# imports no UI library (no Tk, not even in a function, no ``darkdetect``), no Tk UI module and not the MCP server.
CORE_PROCESS = LayerContract(CORE_PROCESS_LAYER, ('tkinter', 'darkdetect', TK_LAYER, MCP_SERVER_LAYER))

# F13: the command line (``push``) runs Connect and Save without a window. It is under ``ENTRYPOINTS``; on top of
# that it imports no UI library (no Tk, not even in a function, no ``darkdetect``), no Tk UI module, neither the
# MCP server nor the core process, and not the MCP SDK.
CLI_LAYER = 'dpconfig.entrypoints.cli'
CLI = LayerContract(CLI_LAYER, ('tkinter', 'darkdetect', TK_LAYER, MCP_SERVER_LAYER, CORE_PROCESS_LAYER, *SDK))


def _is_under(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(f'{prefix}.')


def _is_stdlib(name: str) -> bool:
    return name.partition('.')[0] in sys.stdlib_module_names


def _dynamic_import(node: ast.Call) -> str | None:
    """What an ``import_module`` / ``__import__`` call names (``COMPUTED_NAME`` if not a constant); None for other calls."""
    func = node.func
    is_dynamic = (isinstance(func, ast.Name) and func.id in {'__import__', 'import_module'}) or (
        isinstance(func, ast.Attribute) and func.attr == 'import_module'
    )
    if not is_dynamic:
        return None
    first = node.args[0] if node.args else None
    return first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else COMPUTED_NAME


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
    """True when ``contract`` does not let its layer import ``name``.

    The direct parent package of an allowed name passes too, because ``from a.b import c``
    also yields ``a.b``; the package root never does, since it reaches every layer.
    """
    if any(_is_under(name, prefix) for prefix in contract.forbidden):
        return True
    if contract.allowed is None or name == '__future__' or _is_stdlib(name):
        return False
    parents = {prefix.rpartition('.')[0] for prefix in contract.allowed} - {'', PACKAGE}
    return name not in parents and not any(_is_under(name, prefix) for prefix in (contract.layer, *contract.allowed))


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


def covering_layers(contracts: Iterable[LayerContract], module: str) -> list[str]:
    """The layer of every contract that ``module`` is under."""
    return [contract.layer for contract in contracts if _is_under(module, contract.layer)]


def test_every_app_module_is_under_exactly_one_contract() -> None:
    """A new flat module, or a new folder in the package, needs a contract; only the empty package root has none."""
    modules = [module for module, _ in _app_files(SRC, app_modules())]
    assert [module for module in modules if len(covering_layers(CONTRACTS, module)) != 1] == [PACKAGE]


def test_coverage_catches_a_flat_module_and_a_new_package_folder() -> None:
    assert covering_layers(CONTRACTS, 'helpers') == []
    assert covering_layers(CONTRACTS, 'dpconfig.utils.text') == []
    assert covering_layers(CONTRACTS, 'dpconfig.domain.duck_objs') == ['dpconfig.domain']


def test_package_init_files_are_empty() -> None:
    """Importing one module runs no other one through a package ``__init__``."""
    inits = {
        module_name(path): path.read_text(encoding='utf-8') for path in app_modules() if path.name == '__init__.py'
    }
    assert {PACKAGE, TK_LAYER, COMMON_LAYER, MCP_SERVER_LAYER} <= set(inits)
    assert [module for module, text in inits.items() if text.strip()] == []


def tk_free_contracts(modules: Iterable[str]) -> list[LayerContract]:
    """One contract per Tk-free module of ``TK_LAYER``: no Tk module and no ``tkinter``."""
    return [
        LayerContract(module, ('tkinter', *TK_MODULES))
        for module in modules
        if _is_under(module, TK_LAYER) and module not in {TK_LAYER, *TK_MODULES}
    ]


def test_tk_free_gui_modules_import_no_tk() -> None:
    files = _app_files(SRC, app_modules())
    contracts = tk_free_contracts(module for module, _ in files)
    assert f'{TK_LAYER}.ui_layout' in {contract.layer for contract in contracts}
    assert [found for contract in contracts for found in violations(contract, files)] == []


def test_listed_tk_modules_are_the_tkinter_users() -> None:
    """A renamed module, or one that no longer needs Tk, must leave the list; lazy imports count."""
    users = {
        module
        for module, path in _app_files(SRC, app_modules())
        if any(_is_under(name, 'tkinter') for _, name in imported_names(path.read_text(encoding='utf-8'), module))
    }
    assert users == set(TK_MODULES)


def test_common_modules_import_no_tk_and_no_tk_ui() -> None:
    files = _app_files(SRC, app_modules())
    assert f'{COMMON_LAYER}.web_links' in {module for module, _ in files}
    assert violations(COMMON, files) == []


def test_mcp_server_imports_no_tk_and_no_device_module() -> None:
    files = _app_files(SRC, app_modules())
    assert f'{MCP_SERVER_LAYER}.tree_tools' in {module for module, _ in files}
    assert violations(MCP_SERVER, files) == []


def test_mcp_server_contract_flags_a_device_module(tmp_path: Path) -> None:
    source = 'from dpconfig.adapters import profile_store\ndef f() -> None:\n    from dpconfig.adapters import hid_op\n'
    path = _write(tmp_path, 'dpconfig/entrypoints/mcp_server/some_tool.py', source)
    assert [(v.line, v.imported) for v in violations(MCP_SERVER, _app_files(tmp_path, [path]))] == [
        (3, 'dpconfig.adapters.hid_op')
    ]


def _users_of(package: str) -> set[str]:
    return {
        module
        for module, path in _app_files(SRC, app_modules())
        if any(_is_under(name, package) for _, name in imported_names(path.read_text(encoding='utf-8'), module))
    }


def test_only_the_mcp_server_imports_the_mcp_sdk() -> None:
    assert _users_of('mcp') == {f'{MCP_SERVER_LAYER}.mcp_app'}


def test_only_the_mcp_server_and_the_core_import_pydantic() -> None:
    assert _users_of('pydantic') == {
        f'{MCP_SERVER_LAYER}.mcp_app',
        f'{CORE_PROCESS_LAYER}.protocol',
        f'{CORE_PROCESS_LAYER}.records',  # the part of the contract ``protocol`` re-exports
    }


def test_core_process_imports_no_ui_library() -> None:
    files = _app_files(SRC, app_modules())
    assert f'{CORE_PROCESS_LAYER}.core' in {module for module, _ in files}
    assert violations(CORE_PROCESS, files) == []


def test_core_process_contract_flags_lazy_tkinter_and_the_mcp_server(tmp_path: Path) -> None:
    source = (
        'from dpconfig.service_layer import save_flow\nimport darkdetect\n'
        'from dpconfig.entrypoints.mcp_server import tree_tools\ndef f() -> None:\n    import tkinter\n'
    )
    path = _write(tmp_path, 'dpconfig/entrypoints/core_process/some_module.py', source)
    assert [(v.line, v.imported) for v in violations(CORE_PROCESS, _app_files(tmp_path, [path]))] == [
        (2, 'darkdetect'),
        (3, 'dpconfig.entrypoints.mcp_server'),
        (3, 'dpconfig.entrypoints.mcp_server.tree_tools'),
        (5, 'tkinter'),
    ]


def test_cli_imports_no_ui_library_and_no_other_entrypoint() -> None:
    files = _app_files(SRC, app_modules())
    assert f'{CLI_LAYER}.push' in {module for module, _ in files}
    assert violations(CLI, files) == []


def test_cli_contract_flags_lazy_tkinter_the_core_and_pydantic(tmp_path: Path) -> None:
    source = (
        'from dpconfig.service_layer import save_flow\nimport pydantic\n'
        'from dpconfig.entrypoints.core_process import core\ndef f() -> None:\n    import tkinter\n'
    )
    path = _write(tmp_path, 'dpconfig/entrypoints/cli/some_module.py', source)
    assert [(v.line, v.imported) for v in violations(CLI, _app_files(tmp_path, [path]))] == [
        (2, 'pydantic'),
        (3, 'dpconfig.entrypoints.core_process'),
        (3, 'dpconfig.entrypoints.core_process.core'),
        (5, 'tkinter'),
    ]


def test_common_contract_flags_lazy_tkinter_and_the_tk_package(tmp_path: Path) -> None:
    source = (
        'import os\nimport webbrowser\nfrom dpconfig.service_layer import save_flow\nfrom . import web_links\n'
        'from ..tk import ui_layout\nimport darkdetect\ndef f() -> None:\n    from tkinter import messagebox\n'
    )
    path = _write(tmp_path, 'dpconfig/entrypoints/common/some_wiring.py', source)
    assert [(v.line, v.imported) for v in violations(COMMON, _app_files(tmp_path, [path]))] == [
        (5, TK_LAYER),
        (5, f'{TK_LAYER}.ui_layout'),
        (6, 'darkdetect'),
        (8, 'tkinter'),
        (8, 'tkinter.messagebox'),
    ]


def test_tk_free_contracts_flag_tkinter_and_tk_modules(tmp_path: Path) -> None:
    source = 'from . import ui_text, ui_app\ndef f() -> None:\n    import tkinter\n'
    paths = [_write(tmp_path, f'dpconfig/entrypoints/tk/{name}.py', source) for name in ('some_flow', 'status_print')]
    files = _app_files(tmp_path, paths)
    found = [v for contract in tk_free_contracts(m for m, _ in files) for v in violations(contract, files)]
    assert [(v.module, v.line, v.imported) for v in found] == [
        (f'{TK_LAYER}.some_flow', 1, f'{TK_LAYER}.ui_app'),
        (f'{TK_LAYER}.some_flow', 3, 'tkinter'),
        (f'{TK_LAYER}.status_print', 1, f'{TK_LAYER}.ui_app'),
        (f'{TK_LAYER}.status_print', 3, 'tkinter'),
    ]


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
    """Every layer but the flat entry shim."""
    assert [c.layer for c in CONTRACTS if not _is_under(c.layer, PACKAGE)] == [ENTRY_SHIM.layer, CORE_SHIM.layer]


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


def test_domain_contract_flags_tkinter_io_and_outer_layers(tmp_path: Path) -> None:
    """Step L6: the real ``DOMAIN`` contract fails a domain module that imports ``tkinter``."""
    paths = [
        _write(
            tmp_path,
            'dpconfig/domain/probe.py',
            'import re\n'
            'from . import key_layout\n'
            'import dsvm_common\n'
            'import tkinter\n'
            'from tkinter import messagebox\n'
            'import os\n'
            'import requests\n'
            'import profile_store\n'
            'from ..adapters import text_io\n'
            'from ..service_layer.session import Session\n'
            'import dpconfig.entrypoints.tk.ui_layout\n',
        )
    ]
    found = violations(DOMAIN, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [
        (4, 'tkinter'),
        (5, 'tkinter'),
        (5, 'tkinter.messagebox'),
        (6, 'os'),
        (7, 'requests'),
        (8, 'profile_store'),
        (9, 'dpconfig.adapters'),
        (9, 'dpconfig.adapters.text_io'),
        (10, 'dpconfig.service_layer.session'),
        (10, 'dpconfig.service_layer.session.Session'),
        (11, 'dpconfig.entrypoints.tk.ui_layout'),
    ]


@pytest.mark.parametrize('contract', CONTRACTS, ids=lambda contract: contract.layer)
def test_no_contract_allows_the_package_root(contract: LayerContract) -> None:
    """``import dpconfig`` would reach every layer by attribute."""
    assert breaks(contract, PACKAGE)


def test_allow_list_flags_dynamic_imports(tmp_path: Path) -> None:
    """Step L6: a bare ``import_module`` counts, and a computed name cannot hide an import."""
    paths = [
        _write(
            tmp_path,
            'dpconfig/domain/probe.py',
            'from importlib import import_module\n'
            "import_module('tkinter')\n"
            "import_module('re')\n"
            'import_module(name)\n'
            '__import__(name=name)\n',
        )
    ]
    found = violations(DOMAIN, _app_files(tmp_path, paths))
    assert [(v.line, v.imported) for v in found] == [(2, 'tkinter'), (4, COMPUTED_NAME), (5, COMPUTED_NAME)]


def test_entry_shim_contract_allows_only_tk_gui(tmp_path: Path) -> None:
    source = 'from dpconfig.entrypoints.tk import tk_gui\nfrom dpconfig.entrypoints.tk import ui_app\nimport tkinter\n'
    found = violations(ENTRY_SHIM, _app_files(tmp_path, [_write(tmp_path, 'duckypad_config.py', source)]))
    assert [(v.line, v.imported) for v in found] == [(2, 'dpconfig.entrypoints.tk.ui_app'), (3, 'tkinter')]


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
            'from dpconfig.entrypoints.tk import ui_layout\n',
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
        (13, 'dpconfig.entrypoints.tk.ui_layout'),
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


TESTS = Path(__file__).resolve().parent
# Test files that may import Tk anyway, with the names they may import. None of them builds a widget.
TEST_TK_ALLOWED: dict[str, tuple[str, ...]] = {
    # status_print is Tk-free (Protocols only); the fake HID bus reports through ui_print.
    'device/conftest.py': (f'{TK_LAYER}.status_print',),
    'services/test_shared_os_helpers.py': (f'{TK_LAYER}.status_print',),
    # ui_layout is Tk-free geometry; the eval checks key positions against the app's drawing.
    'mcp_evals/test_coverage_tasks.py': (f'{TK_LAYER}.ui_layout',),
    # tkinter.TclError only, as the grid error Connect catches; no Tk root or widget is built.
    'profile/test_connect_unsaved.py': ('tkinter',),
}


def _test_tk_imports(path: Path, allowed: Sequence[str]) -> set[str]:
    """The tkinter and Tk-package names a test file imports, minus the ``allowed`` ones.

    ``from a.b import c`` also yields ``a.b``, so the direct parent of an allowed name passes too.
    """
    names = {name for _, name in imported_names(path.read_text(encoding='utf-8'), module_name(path, TESTS))}
    return {
        name
        for name in names
        if any(_is_under(name, root) for root in ('tkinter', TK_LAYER))
        and not any(_is_under(name, a) or a.rpartition('.')[0] == name for a in allowed)
    }


def test_no_test_imports_tk() -> None:
    """Owner decision: no Tk UI tests. A test imports neither tkinter nor the Tk package, lazy imports included."""
    relatives = sorted(path.relative_to(TESTS).as_posix() for path in TESTS.rglob('*.py'))
    found = {
        relative: names
        for relative in relatives
        if (names := _test_tk_imports(TESTS / relative, TEST_TK_ALLOWED.get(relative, ())))
    }
    assert found == {}
    stale = [relative for relative in TEST_TK_ALLOWED if not _test_tk_imports(TESTS / relative, ())]
    assert stale == [], 'these files no longer import Tk: drop them from TEST_TK_ALLOWED'
