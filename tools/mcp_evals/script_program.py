"""F12: a key's duckyScript as the compiler reads it, for ``script_trace`` to follow.

``read_program`` runs the compiler's own preprocessor (``dsvm_preprocessor.run_all``: comments, ``DEFINE``,
``TRUE`` and ``FALSE``, ``FUNCTION``, ``REPEAT``, text blocks, a line of keys as ``KEYDOWN`` / ``KEYUP``), reads
each line as ``dsvm_ds2py.run_all`` does (``VAR`` dropped, operators replaced outside text), and splits the
result into the top level and the script's functions. Each block knows where its ``WHILE`` loops, ``IF``
chains and branches lead, so the trace can follow them. ``USE_UH`` and ``USE_STDLIB`` are not spliced in: their
functions stay outside the script.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

import dsvm_preprocessor
from dsvm_common import ds_func_to_parse_as_str, make_list_of_ds_line_obj_from_str_listing, replace_operators


__all__ = ['Block', 'Function', 'Line', 'Program', 'UnreadError', 'read_program']


class UnreadError(ValueError):
    """A script, line or value the trace does not follow; the message says why."""


@dataclass(frozen=True)
class Line:
    """One line after the preprocessor: ``word`` its first word, ``code`` the line as ``dsvm_ds2py`` reads it,
    ``number`` its line in the script; ``keys`` for a line that presses keys together (``GUI l``)."""

    word: str
    code: str
    number: int
    keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class Block:
    """The lines of the top level or of one function, with where each ``WHILE``, ``IF`` and branch leads."""

    lines: tuple[Line, ...]
    loop_pair: Mapping[int, int]  # a WHILE to its END_WHILE and back
    enclosing: Mapping[int, int]  # a line inside a loop to the innermost WHILE around it
    next_branch: Mapping[int, int]  # an IF or ELSE IF to the next ELSE IF, ELSE or END_IF of its chain
    chain_end: Mapping[int, int]  # an ELSE IF or ELSE to the END_IF of its chain


@dataclass(frozen=True)
class Function:
    """A ``FUN`` block: its parameters, its lines, and its locals (the parameters and its ``VAR`` names)."""

    params: tuple[str, ...]
    block: Block
    names: frozenset[str]


@dataclass(frozen=True)
class Program:
    """The script: its top level, its functions, the names its top level declares (its globals), the functions
    it does not define that the trace records and passes over, and its lines as written."""

    top: Block
    functions: Mapping[str, Function]
    globals: frozenset[str]
    external: frozenset[str]
    source: tuple[str, ...]

    def written(self, line: Line) -> str:
        """``line`` as the script has it (stripped)."""
        return self.source[line.number - 1] if 0 < line.number <= len(self.source) else line.code

    def where(self, line: Line, why: str) -> str:
        """``line <n>, <the line as written>: <why>``, the reason a trace stopped."""
        return f'line {line.number}, {self.written(line)}: {why}'


def _code(text: str, number: int) -> Line:
    """The line as ``dsvm_ds2py.run_all`` reads it: ``VAR`` dropped, operators replaced except in text commands."""
    text = text.lstrip(' \t')
    word = text.split()[0]
    if word == 'VAR':
        text = text[len(word) :].strip()
    if word not in ds_func_to_parse_as_str:
        text = replace_operators(text)
    return Line(word, text, number)


def _from_a_key_line(line: Line, source: Sequence[str]) -> bool:
    """A ``KEYDOWN`` or ``KEYUP`` the preprocessor made from a line of keys (not one the script wrote)."""
    written = source[line.number - 1].split()[:1] if 0 < line.number <= len(source) else []
    return line.word in ('KEYDOWN', 'KEYUP') and written not in (['KEYDOWN'], ['KEYUP'])


def _presses(lines: Sequence[Line], source: Sequence[str]) -> list[Line]:
    """Each run of ``KEYDOWN`` ... ``KEYUP`` made from one line of keys, as one line that presses them together.

    ``REPEAT`` after such a line repeats the whole run, so a run ends where every key pressed is released.
    """
    merged: list[Line] = []
    keys: list[str] = []
    depth = 0
    for line in lines:
        if not _from_a_key_line(line, source):
            merged.append(line)
            continue
        if line.word == 'KEYDOWN':
            keys.append(line.code[len(line.word) :].strip())
        depth += 1 if line.word == 'KEYDOWN' else -1
        if depth == 0:
            merged.append(Line('', ' '.join(keys), line.number, tuple(keys)))
            keys = []
    if depth:
        raise UnreadError('a line of keys does not release every key it presses')
    return merged


def _listing(script: str) -> tuple[list[Line], tuple[str, ...]]:
    """The script's lines after the compiler's preprocessor, and its lines as written (as Save reads them)."""
    source = script.lstrip(' \t').split('\n')
    result = dsvm_preprocessor.run_all(make_list_of_ds_line_obj_from_str_listing(source))
    if not result['is_success']:
        number = result['error_line_number_starting_from_1']
        raise UnreadError(f'line {number}, {result["error_line_str"]}: the compiler rejects it: {result["comments"]}')
    found = result['dspp_listing_with_indent_level']
    lines = [_code(o.content, o.orig_lnum_sf1) for o in found if o.content.strip()]
    return _presses(lines, source), tuple(line.strip() for line in source)


def _block(lines: Sequence[Line]) -> Block:
    loops: list[int] = []
    chains: list[list[int]] = []
    loop_pair: dict[int, int] = {}
    enclosing: dict[int, int] = {}
    next_branch: dict[int, int] = {}
    chain_end: dict[int, int] = {}
    for index, line in enumerate(lines):
        if loops:
            enclosing[index] = loops[-1]
        if line.word == 'WHILE':
            loops.append(index)
        elif line.word == 'END_WHILE' and loops:
            start = loops.pop()
            loop_pair |= {start: index, index: start}
        elif line.word == 'IF':
            chains.append([index])
        elif line.word == 'ELSE' and chains:
            chains[-1].append(index)
        elif line.word == 'END_IF' and chains:
            chain = [*chains.pop(), index]
            next_branch |= dict(pairwise(chain))
            chain_end |= dict.fromkeys(chain[1:-1], index)
    if loops or chains:
        raise UnreadError('a WHILE or IF has no end')
    return Block(tuple(lines), loop_pair, enclosing, next_branch, chain_end)


_FUN = re.compile(r'FUN\s+(\w+)\s*\(([^)]*)\)')


def _declared(lines: Iterable[Line]) -> frozenset[str]:
    """The names the lines declare with ``VAR`` (the compiler's locals of a function, globals at the top level)."""
    return frozenset(line.code.split('=')[0].strip() for line in lines if line.word == 'VAR')


def _function(found: re.Match[str], body: Sequence[Line]) -> Function:
    params = tuple(p.strip() for p in found[2].split(',') if p.strip())
    return Function(params, _block(body), frozenset(params) | _declared(body))


def read_program(script: str, external: Iterable[str] = ()) -> Program:
    """``script`` as the compiler reads it; ``external`` names functions it does not define that a trace may pass
    over (a standard library function the scorer judges by its call). Raises ``UnreadError``."""
    lines, source = _listing(script)
    functions: dict[str, Function] = {}
    top: list[Line] = []
    index = 0
    while index < len(lines):
        found = _FUN.fullmatch(lines[index].code.rstrip()) if lines[index].word == 'FUN' else None
        if found is None:
            top.append(lines[index])
            index += 1
            continue
        end = next((j for j in range(index + 1, len(lines)) if lines[j].word == 'END_FUN'), len(lines))
        functions[found[1]] = _function(found, lines[index + 1 : end])
        index = end + 1
    return Program(_block(top), functions, _declared(top), frozenset(external), source)
