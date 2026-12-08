"""F12: follow a key's duckyScript without running it, and report what the key does.

The eval scorers judge a longer script by what it does, not by how it is written. ``trace_script`` reads the
script as the compiler does (``script_program``: its preprocessor, then each line as ``dsvm_ds2py`` reads it)
and follows ``VAR`` and assignments, ``IF`` / ``ELSE IF`` / ``ELSE``, ``WHILE`` with ``LBREAK`` and
``CONTINUE``, and the calls of the script's own functions (arguments, locals that shadow globals, ``RETURN``,
recursion). Values are the VM's signed 32-bit integers, with the compiler's C-style division
(``dsvm_optimizer``).

It reports the steps a scorer judges: the text the key types or prints (``$name`` filled in as the compiler
does), the keys it presses, the other commands with their arguments, the delays, the calls, and each ``LBREAK``
that leaves a loop; and the script as it read it (``script_program.Program``). A line it
cannot follow ends the trace and is named in ``Trace.unread``: a value the script cannot know (a reserved
variable such as ``_READKEY``), a call inside an expression, a function the script does not define (unless
the caller lets the trace pass over it), a format specifier, a command that leaves the script or the profile
(``HALT``, ``GOTO_PROFILE``), more than 10,000 lines run, or calls nested more than 32 deep. So a script in a
form it does not follow fails with that line; the trace never guesses. Nothing here runs the script.
"""

import ast
import operator
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Literal

from dsvm_common import get_else_if_rest, reserved_variables_dict
from dsvm_ds2py import make_arg_func
from dsvm_make_bytecode import extract_printf_specifier
from dsvm_optimizer import c_style_div, c_style_mod, to_int32, vm_pow, vm_shift_left, vm_shift_right
from script_program import Block, Function, Line, Program, UnreadError, read_program


__all__ = ['MAX_CALL_DEPTH', 'MAX_LINES_RUN', 'Step', 'StepKind', 'Trace', 'trace_script', 'typed_text']

MAX_LINES_RUN = 10_000
MAX_CALL_DEPTH = 32

# A call of a function of the script (followed), of a function it does not define that the caller lets the
# trace pass over (``external``), a ``DELAY``, a key press, typed or printed text, another command, or an
# ``LBREAK`` that left a loop.
StepKind = Literal['call', 'external', 'delay', 'press', 'text', 'command', 'lbreak']

# The steps that act on neither the computer nor the pad: a call of the script's own function (its body's steps
# follow it), a delay, an LBREAK.
_NO_EFFECT: frozenset[StepKind] = frozenset({'call', 'delay', 'lbreak'})


@dataclass(frozen=True)
class Step:
    """One thing the traced key did, in order.

    ``name``: the function, the keys pressed together (``GUI l``) or the command (``STRINGLN``, ``OLED_CLEAR``).
    ``args``: the arguments of a call or command; a delay's milliseconds. ``text``: what a text command types or
    prints. ``line``: the script line as written; ``number``: its line number. ``inside``: the script's functions
    it ran in, outermost first. ``looped``: it ran inside a ``WHILE`` loop, in its own function or in a caller.
    """

    kind: StepKind
    name: str
    args: tuple[int, ...] = ()
    text: str = ''
    line: str = ''
    number: int = 0
    inside: tuple[str, ...] = ()
    looped: bool = False


@dataclass(frozen=True)
class Trace:
    """The steps of one run of the script; ``unread`` names the line the trace stopped at, None when it ended;
    ``program`` the script as the trace read it, None when it could not be read (``unread`` says why)."""

    steps: tuple[Step, ...]
    unread: str | None = None
    program: Program | None = None

    def calls(self, name: str) -> tuple[tuple[int, ...], ...]:
        """The arguments of each call of ``name``, in order."""
        return tuple(s.args for s in self.steps if s.kind in ('call', 'external') and s.name == name)

    @property
    def effects(self) -> tuple[Step, ...]:
        """What acts on the computer or the pad: every step but a call of the script's own function, a delay and
        an ``LBREAK``."""
        return tuple(s for s in self.steps if s.kind not in _NO_EFFECT)


def typed_text(steps: Iterable[Step]) -> str | None:
    """What the steps type, Enter as a newline; None when anything but typing happens (calls, delays and
    ``LBREAK`` aside)."""
    typed = []
    for s in steps:
        if s.kind == 'text' and s.name in ('STRING', 'STRINGLN'):
            typed.append(s.text + ('\n' if s.name == 'STRINGLN' else ''))
        elif s.kind == 'press' and s.name == 'ENTER':
            typed.append('\n')
        elif s.kind not in _NO_EFFECT:
            return None
    return ''.join(typed)


class _StoppedError(Exception):
    """The trace stopped: ``steps`` ran before ``reason`` (``line <n>, <line>: <why>``)."""

    def __init__(self, steps: tuple[Step, ...], reason: str) -> None:
        super().__init__(reason)
        self.steps = steps
        self.reason = reason


# --- values ---

_BINARY: Mapping[type[ast.operator], Callable[[int, int], int | None]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Pow: vm_pow,
    ast.Div: c_style_div,
    ast.FloorDiv: c_style_div,
    ast.Mod: c_style_mod,
    ast.LShift: vm_shift_left,
    ast.RShift: vm_shift_right,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.BitAnd: operator.and_,
}
_COMPARE: Mapping[type[ast.cmpop], Callable[[int, int], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
_UNARY: Mapping[type[ast.unaryop], Callable[[int], int]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Not: lambda v: int(not v),
    ast.Invert: operator.invert,
}


def _binary(op: ast.operator, left: int, right: int) -> int:
    result = _BINARY[type(op)](left, right)
    if result is None:
        raise UnreadError(f'{left} {ast.unparse(op)} {right} has no value (a division by zero or a bad shift)')
    return to_int32(result)


def _value(node: ast.expr, read: Callable[[str], int]) -> int:
    """The VM's value of ``node``: numbers, names, arithmetic, bit operations, one comparison and logic."""
    match node:
        case ast.Constant(value=int() as number) if not isinstance(number, bool):
            return to_int32(number)
        case ast.Name(id=name):
            return read(name)
        case ast.UnaryOp(op=op, operand=operand) if type(op) in _UNARY:
            return to_int32(_UNARY[type(op)](_value(operand, read)))
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINARY:
            return _binary(op, _value(left, read), _value(right, read))
        case ast.BoolOp(op=op, values=values):
            results = [_value(v, read) != 0 for v in values]
            return int(all(results) if isinstance(op, ast.And) else any(results))
        case ast.Compare(left=left, ops=[op], comparators=[right]) if type(op) in _COMPARE:
            return int(_COMPARE[type(op)](_value(left, read), _value(right, read)))
        case ast.Call():
            raise UnreadError(f'a call inside an expression ({ast.unparse(node)}) is not followed')
    raise UnreadError(f'{ast.unparse(node)} is not a value the scorer reads')


def _parse(text: str) -> ast.expr:
    try:
        return ast.parse(text.strip(), mode='eval').body
    except SyntaxError as e:
        raise UnreadError(f'{text.strip()} is not an expression the scorer reads') from e


# --- where the trace is ---


@dataclass(frozen=True)
class _Frame:
    """The function being run (None at the top level), its locals, its callers, and whether a loop called it."""

    function: Function | None = None
    names: Mapping[str, int] = field(default_factory=dict)
    inside: tuple[str, ...] = ()
    looped: bool = False


@dataclass(frozen=True)
class _State:
    """The run so far: the global values, the steps, and the number of lines run."""

    globals: Mapping[str, int] = field(default_factory=dict)
    steps: tuple[Step, ...] = ()
    count: int = 0


@dataclass(frozen=True)
class _At:
    """The next line to run in a block; ``testing`` when a false IF or ELSE IF jumped to it (a branch to test)."""

    index: int
    frame: _Frame
    state: _State
    testing: bool = False


def _go(at: _At, index: int, *, testing: bool = False) -> _At:
    return replace(at, index=index, testing=testing)


def _is_local(frame: _Frame, name: str) -> bool:
    return frame.function is not None and name in frame.function.names


def _reader(program: Program, at: _At) -> Callable[[str], int]:
    """The value of a name where ``at`` is: a local of the function first, then a global (the compiler's order)."""

    def read(name: str) -> int:
        if _is_local(at.frame, name):
            scope = at.frame.names
        elif name in program.globals:
            scope = at.state.globals
        else:
            kind = 'a reserved variable' if name in reserved_variables_dict else 'not a variable of the script'
            raise UnreadError(f'{name} is {kind}, so its value is not known')
        if name not in scope:
            raise UnreadError(f'{name} has no value yet')
        return scope[name]

    return read


def _evaluate(program: Program, at: _At, text: str) -> int:
    return _value(_parse(text), _reader(program, at))


def _assign(program: Program, at: _At, name: str, value: int) -> _At:
    if _is_local(at.frame, name):
        return replace(at, frame=replace(at.frame, names={**at.frame.names, name: value}))
    if name in program.globals:
        return replace(at, state=replace(at.state, globals={**at.state.globals, name: value}))
    if name in reserved_variables_dict:
        return at  # a setting of the pad (typing speed, a flag); a read of it stops the trace anyway
    raise UnreadError(f'{name} is not a variable of the script')


def _printed(program: Program, at: _At, text: str) -> str:
    """``text`` with each ``$name`` printed as the compiler does: the longest variable name after the ``$``."""

    def known(name: str) -> bool:
        return _is_local(at.frame, name) or name in program.globals or name in reserved_variables_dict

    out: list[str] = []
    index = 0
    while index < len(text):
        rest = text[index + 1 :]
        name = (
            next((rest[:n] for n in range(len(rest), 0, -1) if known(rest[:n])), None) if text[index] == '$' else None
        )
        if name is None:
            out.append(text[index])
            index += 1
            continue
        if extract_printf_specifier(rest[len(name) :]):
            raise UnreadError(f'${name} has a format specifier the scorer does not apply')
        out.append(str(_reader(program, at)(name)))
        index += 1 + len(name)
    return ''.join(out)


def _record(program: Program, block: Block, at: _At, step: Step) -> _At:
    """``at`` after ``step``: the step kept, with where it ran, and the next line."""
    looped = at.frame.looped or at.index in block.enclosing
    line = block.lines[at.index]
    step = replace(step, line=program.written(line), number=line.number, inside=at.frame.inside, looped=looped)
    return _go(replace(at, state=replace(at.state, steps=(*at.state.steps, step))), at.index + 1)


# --- the lines ---

_Handler = Callable[[Program, Block, _At, Line], _At | None]
_TEXT = ('STRING', 'STRINGLN', 'OLED_LPRINT', 'OLED_CPRINT')
_COMMANDS = (
    'OLED_CURSOR',
    'OLED_UPDATE',
    'OLED_CLEAR',
    'OLED_RESTORE',
    'OLED_LINE',
    'OLED_RECT',
    'OLED_CIRCLE',
    'MOUSE_MOVE',
    'MOUSE_SCROLL',
    'SWC_SET',
    'SWC_FILL',
    'SWC_RESET',
    'BCLR',
)
_ASSIGN = re.compile(r'(\w+)\s*(\*\*|<<|>>|[-+*/%&|^])?=(?!=)\s*(.+)')
_CALL = re.compile(r'\w+\s*\(.*\)')


def _condition(text: str) -> str:
    """An ``IF`` or ``ELSE IF`` condition as ``dsvm_ds2py`` reads it: ``THEN`` at the end dropped."""
    return text.strip().removesuffix('THEN')


def _while(program: Program, block: Block, at: _At, line: Line) -> _At:
    if _evaluate(program, at, line.code[len('WHILE') :]):
        return _go(at, at.index + 1)
    return _go(at, block.loop_pair[at.index] + 1)


def _if(program: Program, block: Block, at: _At, line: Line) -> _At:
    if _evaluate(program, at, _condition(line.code[len('IF') :])):
        return _go(at, at.index + 1)
    return _go(at, block.next_branch[at.index], testing=True)


def _else(program: Program, block: Block, at: _At, line: Line) -> _At:
    """An ``ELSE IF`` or ``ELSE``: tested when a false branch jumped here, skipped to the ``END_IF`` otherwise."""
    if not at.testing:
        return _go(at, block.chain_end[at.index] + 1)
    rest = get_else_if_rest(line.code)
    if rest is None or _evaluate(program, at, _condition(rest)):
        return _go(at, at.index + 1)
    return _go(at, block.next_branch[at.index], testing=True)


def _loop(block: Block, at: _At, line: Line) -> int:
    if at.index not in block.enclosing:
        raise UnreadError(f'{line.word} is not inside a WHILE of its function')
    return block.enclosing[at.index]


def _lbreak(program: Program, block: Block, at: _At, line: Line) -> _At:
    after_loop = block.loop_pair[_loop(block, at, line)] + 1
    return _go(_record(program, block, at, Step('lbreak', line.word)), after_loop)


def _continue(_program: Program, block: Block, at: _At, line: Line) -> _At:
    return _go(at, _loop(block, at, line))


def _return(program: Program, _block: Block, at: _At, line: Line) -> None:
    if line.code[len('RETURN') :].strip():
        _evaluate(program, at, line.code[len('RETURN') :])


def _next(_program: Program, _block: Block, at: _At, _line: Line) -> _At:
    return _go(at, at.index + 1)


def _text(program: Program, block: Block, at: _At, line: Line) -> _At:
    text = _printed(program, at, line.code[len(line.word) + 1 :])
    return _record(program, block, at, Step('text', line.word, text=text))


def _key_command(program: Program, block: Block, at: _At, line: Line) -> _At:
    return _record(program, block, at, Step('command', line.word, text=line.code[len(line.word) + 1 :]))


def _arguments(program: Program, at: _At, call: ast.expr) -> tuple[int, ...]:
    if not isinstance(call, ast.Call) or call.keywords:
        raise UnreadError(f'{ast.unparse(call)} is not a call the scorer reads')
    return tuple(_value(arg, _reader(program, at)) for arg in call.args)


def _command(program: Program, block: Block, at: _At, line: Line) -> _At:
    args = _arguments(program, at, _parse(make_arg_func(line.word, line.code)))
    kind = 'delay' if line.word == 'DELAY' else 'command'
    return _record(program, block, at, Step(kind, line.word, args))


_HANDLERS: Mapping[str, _Handler] = {
    'WHILE': _while,
    'END_WHILE': lambda _p, block, at, _line: _go(at, block.loop_pair[at.index]),
    'IF': _if,
    'ELSE': _else,
    'END_IF': _next,
    'LBREAK': _lbreak,
    'CONTINUE': _continue,
    'RETURN': _return,
    'pass': _next,
    'USE_STDLIB': _next,
    'USE_UH': _next,
    'KEYDOWN': _key_command,
    'KEYUP': _key_command,
    'DELAY': _command,
    **dict.fromkeys(_TEXT, _text),
    **dict.fromkeys(_COMMANDS, _command),
}


def _call(program: Program, block: Block, at: _At, call: ast.Call) -> _At:
    """A call of a function of the script runs it; an external one is recorded and passed over."""
    name = call.func.id if isinstance(call.func, ast.Name) else ''
    args = _arguments(program, at, call)
    function = program.functions.get(name)
    if function is None:
        if name not in program.external:
            raise UnreadError(f'{name}() is not a function of the script')
        return _record(program, block, at, Step('external', name, args))
    if len(args) != len(function.params):
        raise UnreadError(f'{name}() takes {len(function.params)} arguments')
    if len(at.frame.inside) >= MAX_CALL_DEPTH:
        raise UnreadError(f'calls nested more than {MAX_CALL_DEPTH} deep')
    called = _record(program, block, at, Step('call', name, args))
    names = dict(zip(function.params, args, strict=True))
    frame = _Frame(function, names, (*at.frame.inside, name), called.state.steps[-1].looped)
    return replace(called, state=_run(program, function.block, _At(0, frame, called.state)))


def _statement(program: Program, block: Block, at: _At, line: Line) -> _At:
    """An assignment, or a call; any other line stops the trace."""
    assigned = _ASSIGN.fullmatch(line.code)
    if assigned is not None:
        target, op, value = assigned.groups()
        result = _evaluate(program, at, f'{target} {op} ({value})' if op else value)
        return _go(_assign(program, at, target, result), at.index + 1)
    if _CALL.fullmatch(line.code):
        call = _parse(line.code)
        if isinstance(call, ast.Call):
            return _call(program, block, at, call)
    raise UnreadError(f'{line.word} is not a command the scorer follows')


def _step(program: Program, block: Block, at: _At, line: Line) -> _At | None:
    """``at`` after ``line``; None after a ``RETURN``."""
    if line.keys:
        return _record(program, block, at, Step('press', line.code))
    return _HANDLERS.get(line.word, _statement)(program, block, at, line)


def _run(program: Program, block: Block, at: _At) -> _State:
    """Run ``block`` from ``at`` to its end or a ``RETURN``; the state after it."""
    while at.index < len(block.lines):
        line = block.lines[at.index]
        if at.state.count >= MAX_LINES_RUN:
            raise _StoppedError(at.state.steps, program.where(line, f'more than {MAX_LINES_RUN} lines run'))
        at = replace(at, state=replace(at.state, count=at.state.count + 1))
        try:
            following = _step(program, block, at, line)
        except UnreadError as e:
            raise _StoppedError(at.state.steps, program.where(line, str(e))) from e
        if following is None:
            break
        at = following
    return at.state


def trace_script(script: str | None, external: Iterable[str] = ()) -> Trace:
    """Follow ``script`` from its first line; ``external`` names functions it does not define (a standard library
    function) whose calls are recorded and passed over. Any other line the trace cannot follow ends it."""
    try:
        program = read_program(script or '', external)
    except UnreadError as e:
        return Trace((), str(e))
    try:
        return Trace(_run(program, program.top, _At(0, _Frame(), _State())).steps, program=program)
    except _StoppedError as e:
        return Trace(e.steps, e.reason, program)
