"""The duckyScript names the pinned compiler knows, for the MCP server's ``list_keywords`` and error hints (F12).

The F12 evals showed agents guessing media key names (``MEDIA_NEXT`` for ``MK_NEXT``) for many calls;
these read the names from ``dsvm_common``, so they follow the compiler pin. ``defined_functions`` reads the
functions a user header or the standard library defines, for ``list_keywords`` and the import-line hints.
"""

import difflib
import re
from collections.abc import Iterable
from functools import cache
from typing import Any

import dsvm_common


__all__ = ['defined_functions', 'hint', 'keyword_groups', 'list_keywords']

# The import lines the app reads before it compiles (``compile_service``), not compiler names: USE_UH pulls in
# the tree's user_header.txt, USE_STDLIB the duckyScript standard library.
DIRECTIVES = ('USE_STDLIB', 'USE_UH')
# A function definition line of a user header or the stdlib; the compiler reads FUNCTION as FUN.
_FUN_LINE = re.compile(r'\s*FUN(?:CTION)?\s+(\w+)\s*\(([^)]*)')


@cache
def keyword_groups() -> dict[str, list[str]]:
    """The names the pinned compiler knows, grouped (``dsvm_common``), so the list follows the compiler pin."""
    kinds = {
        dsvm_common.KEY_TYPE_MODIFIER: 'modifiers',
        dsvm_common.KEY_TYPE_MEDIA: 'media_keys',
        dsvm_common.KEY_TYPE_MOUSE_BUTTON: 'mouse_buttons',
    }
    groups: dict[str, list[str]] = {'modifiers': [], 'keys': [], 'media_keys': [], 'mouse_buttons': []}
    for name, (_, kind) in dsvm_common.ds_hid_keyname_dict.items():
        groups[kinds.get(kind, 'keys')].append(name)
    functions = set(dsvm_common.ds_reserved_funcs)
    taken = functions | set(dsvm_common.ds_hid_keyname_dict)
    groups['commands'] = [n for n in dsvm_common.ds_kw_set - taken if n[:1].isalpha()]
    groups['functions'] = list(functions)
    groups['variables'] = list(dsvm_common.reserved_variables_dict)
    groups['directives'] = list(DIRECTIVES)
    return {group: sorted(names) for group, names in groups.items()}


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
