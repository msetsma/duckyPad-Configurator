"""The duckyScript names the pinned compiler knows, for the MCP server's ``list_keywords`` and error hints (F12).

The F12 evals showed agents guessing media key names (``MEDIA_NEXT`` for ``MK_NEXT``) for many calls;
these read the names from ``compiler_names``, so they follow the compiler pin. ``defined_functions`` reads the
functions a user header or the standard library defines, for ``list_keywords`` and the import-line hints.
"""

import difflib
import re
from collections.abc import Iterable
from typing import Any

from dpconfig.service_layer.compiler_names import DIRECTIVES, keyword_groups


__all__ = ['defined_functions', 'hint', 'list_keywords']

# A function definition line of a user header or the stdlib; the compiler reads FUNCTION as FUN.
_FUN_LINE = re.compile(r'\s*FUN(?:CTION)?\s+(\w+)\s*\(([^)]*)')


_UNKNOWN_SYMBOL = re.compile(r'Unknown symbol "([^"]+)"')


def hint(message: str, script: str, line: int) -> str | None:
    """For an unknown name: the compiler's names that look like it, and where to find the rest.

    None when there is no name to look up, or when the word (without a leading ``$``) is, in that exact case, a
    name the compiler knows: then the syntax around it is wrong, and a list of names does not help. The compiler
    is case-sensitive, so ``enter`` still gets ``ENTER``. USE_UH and USE_STDLIB still get the pointer: the
    compiler rejects them when the tree has nothing to import.
    """
    found = _UNKNOWN_SYMBOL.search(message)
    if found is not None:
        word = found[1]
    elif message.startswith('Unknown command') and 0 < line <= len(script.split('\n')):
        word = (script.split('\n')[line - 1].split() or [''])[0]
    else:
        return None
    names = [n for group in keyword_groups().values() for n in group]
    if word.removeprefix('$') in set(names) - set(DIRECTIVES):
        return None
    close = difflib.get_close_matches(word.upper(), names, n=5, cutoff=0.6)
    lead = f'Names the compiler knows that look like {word!r}: {", ".join(close)}. ' if close else ''
    return f'{lead}list_keywords lists every name the compiler knows.'


def defined_functions(lines: Iterable[str]) -> dict[str, str]:
    """The functions ``lines`` (a user header or the stdlib) define: each name with its call, ``MAX(a, b)``."""
    found = (m for line in lines if (m := _FUN_LINE.match(line)))
    return {m[1]: f'{m[1]}({", ".join(p.strip() for p in m[2].split(",") if p.strip())})' for m in found}


def list_keywords(stdlib: Iterable[str]) -> dict[str, Any]:
    """Every command, function, key, modifier, media key, mouse button and variable name of the compiler,
    the USE_UH and USE_STDLIB import lines, and the functions of ``stdlib``, the standard library the server
    compiles USE_STDLIB with."""
    return {
        **keyword_groups(),
        'stdlib_functions': sorted(defined_functions(stdlib).values()),
        'usage': (
            'A line of modifiers and keys presses them together, then releases them: CTRL SHIFT ESC, GUI r, MK_PP. '
            'STRING types text, DELAY waits in milliseconds. A FUN ... END_FUN in user_header.txt is called from a key '
            'whose script has a USE_UH line. The standard library functions in stdlib_functions (WAITKEY(key_id) waits '
            'for that key number to be pressed) are called the same way after a USE_STDLIB line.'
        ),
    }
