"""The duckyScript names the pinned compiler knows, read from its tables (``dsvm_common``) so they follow the pin.

The MCP server lists them (``list_keywords``, F12) and the core sends them to the app's action builder (F19).
"""

from functools import cache

import dsvm_common


__all__ = ['DIRECTIVES', 'combo_chars', 'keyword_groups']

# The import lines the app reads before it compiles (``compile_service``), not compiler names: USE_UH pulls in
# the tree's user_header.txt, USE_STDLIB the duckyScript standard library.
DIRECTIVES = ('USE_STDLIB', 'USE_UH')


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


@cache
def combo_chars() -> list[str]:
    """The characters a key combo line takes after its first name (``CTRL c``, ``SHIFT 1``), as the compiler does."""
    return sorted(dsvm_common.valid_combo_chars)
