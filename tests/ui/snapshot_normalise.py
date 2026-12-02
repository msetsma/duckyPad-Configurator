"""Replace what Tk and tkinter name by themselves in a widget snapshot (B75, B95). No Tk needed.

A command's name holds a memory address and the Python function's name, and an
unnamed variable's ``PY_VAR<n>`` counts the variables made before it. Neither
is something the user sees, so neither is recorded. What stays visible: whether
a command is set, which widgets share a variable, and a name the app chose.
What a command calls is checked by ``test_port_wiring.py`` (callback record to
handler) and the frames' own tests (widget to callback record).
"""

import re
from collections.abc import Sequence


__all__ = ['CALLBACK', 'command_text', 'number_variables']

CALLBACK = 'callback'

# Tkinter registers a callback as "<id(func)><func.__name__>".
_PYTHON_COMMAND = re.compile(r'\d+')
_AUTO_VARIABLE = re.compile(r'(?<=variable": )"PY_VAR\d+"')


def command_text(value: str) -> str:
    """``CALLBACK`` for a registered Python callback; a plain Tcl command and the empty "not set" stay as they are."""
    return CALLBACK if _PYTHON_COMMAND.match(value) else value


def _in_first_use_order(names: Sequence[str]) -> dict[str, str]:
    return {name: f'"<var {index}>"' for index, name in enumerate(dict.fromkeys(names))}


def number_variables(text: str) -> str:
    """Name each automatic Tk variable by its first use in ``text``, so the order they were made in does not matter."""
    numbered = _in_first_use_order(_AUTO_VARIABLE.findall(text))
    return _AUTO_VARIABLE.sub(lambda match: numbered[match.group()], text)
