"""Hardware tests stay read-only: enumeration and the info query, nothing else.

Every test file under tests/ that uses ``pytest.mark.hardware`` talks to a real
duckyPad. AST scan of those files: they may use only the dpconfig names listed
in ALLOWED_DPCONFIG, import none of the modules that write to a device, and name
no reset, file, dump or mass-storage (MSC) command.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path


TESTS_DIR = Path(__file__).resolve().parent
HW_MARK = ('pytest', 'mark', 'hardware')
ALLOWED_DPCONFIG = frozenset(
    {
        'dpconfig.adapters.hid_common',
        'dpconfig.adapters.hid_common.get_duckypad_path',
        'dpconfig.adapters.hid_common.get_all_dp_info',
        'dpconfig.adapters.hid_common.get_empty_pc_to_duckypad_buf',
        'dpconfig.adapters.hid_common.DUCKYPAD_TO_PC_HID_BUF_SIZE',
        'dpconfig.adapters.hid_common.HID_RESPONSE_OK',
    }
)
FORBIDDEN_MODULES = frozenset({'hid_op', 'dp20_dumpsd', 'sync_exec', 'file_sync', 'profile_transfer'})
FORBIDDEN_NAME = re.compile(r'reset|file|dump|msc', re.IGNORECASE)


def _dotted(node: ast.expr) -> tuple[str, ...]:
    """Name parts of an attribute chain such as a.b.c, or () when it is not one."""
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return (*base, node.attr) if base else ()
    return ()


def _hardware_files() -> list[Path]:
    found = []
    for path in sorted(TESTS_DIR.rglob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        if any(_dotted(n) == HW_MARK for n in ast.walk(tree) if isinstance(n, ast.Attribute)):
            found.append(path)
    return found


def _import_aliases(tree: ast.Module) -> dict[str, str]:
    """Local name to the full dotted name it stands for, for every import."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                local = a.asname or a.name.split('.')[0]
                aliases[local] = a.name if a.asname else local
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                aliases[a.asname or a.name] = f'{node.module}.{a.name}'
    return aliases


def _imported_modules(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield from (f'{node.module}.{a.name}' for a in node.names)


def _dpconfig_uses(tree: ast.Module) -> set[str]:
    """Full dotted dpconfig names the file imports or reads (outermost chain only)."""
    aliases = _import_aliases(tree)
    uses = {m for m in _imported_modules(tree) if m.startswith('dpconfig')}
    inner = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for node in ast.walk(tree):
        if id(node) in inner or not isinstance(node, ast.Name | ast.Attribute):
            continue
        parts = _dotted(node)
        if parts and parts[0] in aliases:
            full = '.'.join((aliases[parts[0]], *parts[1:]))
            if full.startswith('dpconfig'):
                uses.add(full)
    return uses


def _identifiers(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id
        elif isinstance(node, ast.Attribute):
            yield node.attr
        elif isinstance(node, ast.alias):
            yield node.name
            yield node.asname or ''
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield node.name


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding='utf-8'))


def test_hardware_files_are_found() -> None:
    assert _hardware_files(), 'no test file uses pytest.mark.hardware'


def test_hardware_files_use_only_allowed_dpconfig_names() -> None:
    for path in _hardware_files():
        extra = _dpconfig_uses(_parse(path)) - ALLOWED_DPCONFIG
        assert not extra, f'{path.name} uses dpconfig names outside the read-only list: {sorted(extra)}'


def test_hardware_files_import_no_writing_module() -> None:
    for path in _hardware_files():
        bad = {m for m in _imported_modules(_parse(path)) if FORBIDDEN_MODULES & set(m.split('.'))}
        assert not bad, f'{path.name} imports a module that writes to a device: {sorted(bad)}'


def test_hardware_files_name_no_reset_file_dump_or_msc_command() -> None:
    for path in _hardware_files():
        bad = {n for n in _identifiers(_parse(path)) if FORBIDDEN_NAME.search(n)}
        assert not bad, f'{path.name} names a reset, file, dump or MSC command: {sorted(bad)}'


INFO_BUFFER = 'get_empty_pc_to_duckypad_buf'


def _bad_writes(tree: ast.Module) -> list[str]:
    """``.write(...)`` calls whose argument is not a fresh info-query buffer, as source text.

    The names check cannot see a raw opcode (``buf[2] = 15`` or a list literal), so every write
    must send ``get_empty_pc_to_duckypad_buf()`` itself: opcode 0, the info query.
    """
    bad = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'write'):
            continue
        args = node.args
        ok = len(args) == 1 and not node.keywords and isinstance(args[0], ast.Call) and not args[0].args
        if not (ok and _dotted(args[0].func)[-1:] == (INFO_BUFFER,)):
            bad.append(ast.unparse(node))
    return bad


def test_hardware_files_write_only_the_info_query() -> None:
    for path in _hardware_files():
        bad = _bad_writes(_parse(path))
        assert not bad, f'{path.name} writes something other than the info query: {bad}'
