"""F12: what the eval scorers read in a key's duckyScript, line by line, without running it.

``has_combo`` and ``types_then_enter`` match the obvious spellings of one action. A scorer that judges what a
longer script does follows it with ``script_trace`` instead, which reads the script as the compiler does.
"""

__all__ = ['has_combo', 'script_lines', 'types_then_enter']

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
