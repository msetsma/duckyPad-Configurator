"""F12: what the eval scorers read in a key's duckyScript, without running it.

``has_combo`` and ``types_then_enter`` match the obvious spellings of one action. ``function_def`` and
``traced_calls`` read a longer script: the body of one function, and the arguments the script's top level
calls it with, followed through ``VAR``, assignments and ``WHILE`` loops. Expressions are read the way the
compiler reads them (``dsvm_common.replace_operators``: no ``$``, ``&&`` / ``||`` / ``!`` as Python's
``and`` / ``or`` / ``not``) and evaluated on integers only, never executed. A line the tracer does not
follow ends the trace and is named, so a script in another form fails with a reason, not a guess.
"""

import ast
import operator
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from dsvm_common import replace_operators


__all__ = [
    'FunctionDef',
    'Trace',
    'called_outside_loop',
    'function_def',
    'has_combo',
    'script_lines',
    'top_level',
    'traced_calls',
    'types_then_enter',
]

_ALIASES = {'WINDOWS': 'GUI', 'COMMAND': 'GUI', 'CONTROL': 'CTRL', 'OPTION': 'ALT', 'UPARROW': 'UP'}


def script_lines(script: str | None) -> list[str]:
    """The script's lines, stripped, without blanks and ``REM`` / ``//`` comments."""
    lines = [line.strip() for line in (script or '').split('\n')]
    return [line for line in lines if line and not line.upper().startswith(('REM', '//'))]


def _token(word: str) -> str:
    """A key name in upper case with its alias resolved; a single character keeps its case (``R`` is Shift+r)."""
    if len(word) == 1:
        return word
    return _ALIASES.get(word.upper(), word.upper())


def _tokens(line: str) -> frozenset[str]:
    return frozenset(_token(t) for t in line.replace('+', ' ').split())


def has_combo(script: str | None, *keys: str) -> bool:
    """A line presses exactly ``keys`` together (``COMMAND`` and ``GUI`` count as one name; a letter's case counts)."""
    wanted = _tokens(' '.join(keys))
    return any(_tokens(line) == wanted for line in script_lines(script))


def types_then_enter(script: str | None, text: str) -> bool:
    """The script types ``text`` and then presses Enter (``STRINGLN text``, or ``STRING text`` and a later ``ENTER``)."""
    lines = script_lines(script)
    if f'STRINGLN {text}' in lines:
        return True
    return f'STRING {text}' in lines and 'ENTER' in lines[lines.index(f'STRING {text}') + 1 :]


# --- functions and loops ---

_FUN = re.compile(r'FUN(?:CTION)?\s+(\w+)\s*\(([^)]*)\)')
_END_FUN = ('END_FUN', 'END_FUNCTION')
# ``VAR x = 1``, ``x = x + 1``, ``$x += 1``; not ``x == 1``.
_ASSIGN = re.compile(r'(?:VAR\s+)?\$?(\w+)\s*([-+*/%]?)=(?!=)\s*(.+)')
_WHILE = re.compile(r'WHILE\b(.*)')
_MAX_STEPS = 10_000


@dataclass(frozen=True)
class FunctionDef:
    """A ``FUN`` block: its parameter names and its body lines."""

    params: tuple[str, ...]
    body: tuple[str, ...]


def _blocks(lines: list[str]) -> tuple[dict[str, FunctionDef], list[str]]:
    """The script's functions by name, and its top-level lines (everything outside a ``FUN`` block)."""
    functions: dict[str, FunctionDef] = {}
    top: list[str] = []
    index = 0
    while index < len(lines):
        found = _FUN.fullmatch(lines[index])
        if found is None:
            top.append(lines[index])
            index += 1
            continue
        end = next((j for j in range(index + 1, len(lines)) if lines[j] in _END_FUN), len(lines))
        params = tuple(p.strip() for p in found[2].split(',') if p.strip())
        functions[found[1]] = FunctionDef(params, tuple(lines[index + 1 : end]))
        index = end + 1
    return functions, top


def function_def(script: str | None, name: str) -> FunctionDef | None:
    """The function ``name`` the script defines (``FUN`` or ``FUNCTION``), or None."""
    return _blocks(script_lines(script))[0].get(name)


def top_level(script: str | None) -> list[str]:
    """The script's lines outside every ``FUN`` block: what runs when the key is pressed."""
    return _blocks(script_lines(script))[1]


def called_outside_loop(script: str | None, name: str) -> bool:
    """A top-level line calls ``name`` outside every ``WHILE`` block."""
    call = re.compile(rf'{re.escape(name)}\s*\(')
    depth = 0
    for line in top_level(script):
        if _WHILE.fullmatch(line):
            depth += 1
        elif line == 'END_WHILE':
            depth -= 1
        elif depth <= 0 and call.match(line):
            return True
    return False


_BINARY: Mapping[type[ast.operator], Callable[[int, int], int]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.floordiv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_COMPARE: Mapping[type[ast.cmpop], Callable[[int, int], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


class _UnreadError(ValueError):
    """An expression or line the tracer does not follow."""


def _value(node: ast.expr, names: Mapping[str, int]) -> int:
    """The integer ``node`` evaluates to; only numbers, known names, arithmetic, comparisons and logic."""
    match node:
        case ast.Constant(value=int() as number):
            return int(number)
        case ast.Name(id=name) if name in names:
            return names[name]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_value(operand, names)
        case ast.UnaryOp(op=ast.Not(), operand=operand):
            return int(not _value(operand, names))
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINARY:
            return _BINARY[type(op)](_value(left, names), _value(right, names))
        case ast.BoolOp(op=op, values=values):
            results = [bool(_value(v, names)) for v in values]
            return int(all(results) if isinstance(op, ast.And) else any(results))
        case ast.Compare(left=left, ops=[op], comparators=[right]) if type(op) in _COMPARE:
            return int(_COMPARE[type(op)](_value(left, names), _value(right, names)))
    raise _UnreadError(ast.unparse(node))


def _evaluate(text: str, names: Mapping[str, int]) -> int:
    try:
        tree = ast.parse(replace_operators(text).strip(), mode='eval')
    except SyntaxError as e:
        raise _UnreadError(text) from e
    return _value(tree.body, names)


def _loop_ends(lines: list[str]) -> dict[int, int]:
    """Each ``WHILE`` line's index mapped to its ``END_WHILE`` index, and the other way round."""
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for index, line in enumerate(lines):
        if _WHILE.fullmatch(line):
            stack.append(index)
        elif line == 'END_WHILE':
            if not stack:
                raise _UnreadError(line)
            start = stack.pop()
            pairs |= {start: index, index: start}
    if stack:
        raise _UnreadError(lines[stack[-1]])
    return pairs


@dataclass(frozen=True)
class Trace:
    """The arguments of each call of the traced function, in order; ``unread`` names the line the trace stopped at."""

    calls: tuple[int, ...]
    unread: str | None = None


@dataclass(frozen=True)
class _Walk:
    """Where the tracer is: the index of the line it reads next, the variables' values and the calls so far."""

    index: int = 0
    names: Mapping[str, int] = field(default_factory=dict)
    calls: tuple[int, ...] = ()


def _loop_step(walk: _Walk, line: str, ends: Mapping[int, int]) -> _Walk | None:
    """A ``WHILE`` enters its body or skips past its ``END_WHILE``; an ``END_WHILE`` goes back to its ``WHILE``."""
    loop = _WHILE.fullmatch(line)
    if loop is not None:
        return replace(walk, index=walk.index + 1 if _evaluate(loop[1], walk.names) else ends[walk.index] + 1)
    if line == 'END_WHILE':
        return replace(walk, index=ends[walk.index])
    return None


def _plain_step(walk: _Walk, line: str, call: re.Pattern[str]) -> _Walk | None:
    """A call of the traced function, an assignment or a ``DELAY``; None for any other line."""
    following = replace(walk, index=walk.index + 1)
    called = call.fullmatch(line)
    if called is not None:
        return replace(following, calls=(*walk.calls, _evaluate(called[1], walk.names)))
    assigned = _ASSIGN.fullmatch(line)
    if assigned is not None:
        target, op, value = assigned.groups()
        result = _evaluate(f'{target} {op} ({value})' if op else value, walk.names)
        return replace(following, names={**walk.names, target: result})
    return following if line.startswith('DELAY') else None


def traced_calls(script: str | None, name: str) -> Trace:
    """Follow the script's top level and collect the argument of every one-argument call of ``name``.

    Read: ``VAR x = <expr>``, ``x = <expr>`` (also ``+=`` and the like), ``WHILE <expr>`` ... ``END_WHILE``,
    ``<name>(<expr>)`` and ``DELAY``. Any other top-level line (``IF``, ``LBREAK``, a call of another function), a
    name with no value yet, or more than 10,000 steps ends the trace.
    """
    top = top_level(script)
    call = re.compile(rf'{re.escape(name)}\s*\((.*)\)')
    walk = _Walk()
    try:
        ends = _loop_ends(top)
        for _ in range(_MAX_STEPS):
            if walk.index >= len(top):
                return Trace(walk.calls)
            line = top[walk.index]
            following = _loop_step(walk, line, ends)
            if following is None:
                following = _plain_step(walk, line, call)
            if following is None:
                return Trace(walk.calls, line)
            walk = following
    except (_UnreadError, ZeroDivisionError) as e:
        return Trace(walk.calls, str(e))
    return Trace(walk.calls, f'more than {_MAX_STEPS} steps')
