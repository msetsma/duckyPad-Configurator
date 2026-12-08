"""F12: what the eval scorers read in a key's duckyScript, line by line, without running it.

``has_combo`` and ``types_then_enter`` match the obvious spellings of one action. ``function_def`` gives the
body of one function as written, and ``top_level`` the lines outside every function. A scorer that judges what
a longer script does follows it with ``script_trace`` instead.
"""

import re
from dataclasses import dataclass


__all__ = ['FunctionDef', 'function_def', 'has_combo', 'script_lines', 'top_level', 'types_then_enter']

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


# --- functions ---

_FUN = re.compile(r'FUN(?:CTION)?\s+(\w+)\s*\(([^)]*)\)')
_END_FUN = ('END_FUN', 'END_FUNCTION')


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
