"""tools/hw/dp_ctl.py sends no file, dump or SD command (docs/hid-dev-loop.md §2).

Static checks over its AST: it imports no module that writes, dumps or syncs files, and
every HID opcode it names or defines is one of the runtime opcodes it uses today
(info, goto, next and prev, sleep and wake, led, reset).
"""

import ast
from pathlib import Path

from dpconfig.adapters import hid_transport


DP_CTL = Path(__file__).resolve().parents[1] / 'tools' / 'hw' / 'dp_ctl.py'

FORBIDDEN_MODULES = frozenset({'hid_op', 'dp20_dumpsd', 'sync_exec', 'file_sync'})

# goto by number, prev, next, set LED, sleep, wake, goto by name, and the reset.
SAFE_OPCODES = frozenset({1, 2, 3, 4, 21, 22, 23, hid_transport.HID_COMMAND_SW_RESET})
SAFE_HID_COMMAND_NAMES = frozenset({'HID_COMMAND_SW_RESET', 'HID_COMMAND_GOTO_PROFILE_BY_NAME'})
OPCODE_CONSTANTS = frozenset({'GOTO_NUMBER', 'PREV', 'NEXT', 'SET_LED', 'SLEEP', 'WAKE', 'GOTO_NAME'})


def _tree() -> ast.Module:
    return ast.parse(DP_CTL.read_text(encoding='utf-8'), filename=str(DP_CTL))


def _imported_modules(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(part for alias in node.names for part in alias.name.split('.'))
        elif isinstance(node, ast.ImportFrom):
            names.update((node.module or '').split('.'))
            names.update(alias.name for alias in node.names)
    return names


def _hid_command_names(tree: ast.Module) -> set[str]:
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    return {name for name in names if name.startswith('HID_COMMAND_')}


def _module_int_constants(tree: ast.Module) -> dict[str, int]:
    found: dict[str, int] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            pairs = _target_value_pairs(target, node.value)
            found.update({k: v for k, v in pairs if isinstance(v, int)})
    return found


def _target_value_pairs(target: ast.expr, value: ast.expr) -> list[tuple[str, object]]:
    if isinstance(target, ast.Name) and isinstance(value, ast.Constant):
        return [(target.id, value.value)]
    if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
        return [p for t, v in zip(target.elts, value.elts, strict=True) for p in _target_value_pairs(t, v)]
    return []


def test_dp_ctl_imports_no_file_dump_or_sync_module() -> None:
    assert not _imported_modules(_tree()) & FORBIDDEN_MODULES


def test_dp_ctl_names_only_safe_hid_commands() -> None:
    assert _hid_command_names(_tree()) <= SAFE_HID_COMMAND_NAMES


def test_dp_ctl_opcode_constants_are_safe() -> None:
    constants = _module_int_constants(_tree())
    opcodes = {name: value for name, value in constants.items() if name in OPCODE_CONSTANTS}
    assert set(opcodes) == OPCODE_CONSTANTS
    assert set(opcodes.values()) <= SAFE_OPCODES


def test_dp_ctl_defines_no_file_or_dump_opcode_value() -> None:
    unsafe = {
        getattr(hid_transport, name)
        for name in dir(hid_transport)
        if name.startswith('HID_COMMAND_') and name not in SAFE_HID_COMMAND_NAMES
    }
    assert not set(_module_int_constants(_tree()).values()) & unsafe


# The opcode argument of each call: send(dp, opcode, ...) and make_frame(opcode, ...).
OPCODE_ARG = {'send': 1, 'make_frame': 0}
PASSTHROUGH = 'opcode'
OPCODE_TABLE = 'SIMPLE'


def _call_name(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ''


def _safe_opcode_arg(arg: ast.expr) -> bool:
    """A named safe opcode, the SIMPLE table, the send() parameter, or a safe literal."""
    if isinstance(arg, ast.Name):
        return arg.id in OPCODE_CONSTANTS or arg.id == PASSTHROUGH
    if isinstance(arg, ast.Attribute):
        return arg.attr in SAFE_HID_COMMAND_NAMES
    if isinstance(arg, ast.Subscript):
        return isinstance(arg.value, ast.Name) and arg.value.id == OPCODE_TABLE
    return isinstance(arg, ast.Constant) and arg.value in SAFE_OPCODES


def test_dp_ctl_sends_only_safe_opcodes() -> None:
    """A raw opcode literal in a send() or make_frame() call would slip past the constant checks."""
    tree = _tree()
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _call_name(n) in OPCODE_ARG]
    assert calls
    bad = [
        ast.unparse(call)
        for call in calls
        if len(call.args) <= OPCODE_ARG[_call_name(call)]
        or not _safe_opcode_arg(call.args[OPCODE_ARG[_call_name(call)]])
    ]
    assert bad == []
    tables = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == OPCODE_TABLE for t in node.targets)
    ]
    assert len(tables) == 1
    assert isinstance(tables[0], ast.Dict)
    assert all(isinstance(v, ast.Name) and v.id in OPCODE_CONSTANTS for v in tables[0].values)


def test_dp_ctl_writes_only_built_frames() -> None:
    """dev.write gets the frame make_frame built, never a hand-made buffer."""
    writes = [
        n
        for n in ast.walk(_tree())
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == 'write'
        and ast.unparse(n.func.value) != 'sys.stdout'
    ]
    assert writes
    assert all(len(w.args) == 1 and isinstance(w.args[0], ast.Name) and w.args[0].id == 'frame' for w in writes)
