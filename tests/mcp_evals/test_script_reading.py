"""F12: ``script_reading.function_def``, the body of one function a scorer checks on its own."""

from script_reading import FunctionDef, function_def


def _script(*lines: str) -> str:
    return '\n'.join(lines)


def test_function_def_reads_fun_and_function_blocks() -> None:
    script = _script('FUN A(x, y)', '    STRING $x', 'END_FUN', 'FUNCTION B()', '    ENTER', 'END_FUNCTION', 'A(1, 2)')
    assert function_def(script, 'A') == FunctionDef(('x', 'y'), ('STRING $x',))
    assert function_def(script, 'B') == FunctionDef((), ('ENTER',))
    assert function_def(script, 'C') is None
