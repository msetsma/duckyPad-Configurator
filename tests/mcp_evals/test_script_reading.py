"""F12: the script reader the harder eval tasks score with: ``function_def`` and ``traced_calls``.

The tracer follows a script's top level without running it, so a scorer can tell a loop that calls a
function with 1 to 5 from one that is off by one. A line it does not follow ends the trace and is named.
"""

import pytest
from script_reading import FunctionDef, Trace, function_def, traced_calls


def _script(*lines: str) -> str:
    return '\n'.join(lines)


def test_function_def_reads_fun_and_function_blocks() -> None:
    script = _script('FUN A(x, y)', '    STRING $x', 'END_FUN', 'FUNCTION B()', '    ENTER', 'END_FUNCTION', 'A(1, 2)')
    assert function_def(script, 'A') == FunctionDef(('x', 'y'), ('STRING $x',))
    assert function_def(script, 'B') == FunctionDef((), ('ENTER',))
    assert function_def(script, 'C') is None


@pytest.mark.parametrize(
    ('script', 'calls'),
    [
        (_script('VAR i = 1', 'WHILE i <= 5', '    F(i)', '    i = i + 1', 'END_WHILE'), (1, 2, 3, 4, 5)),
        (_script('VAR $i = 0', 'WHILE ($i < 3)', '    $i += 1', '    F($i)', '    DELAY 10', 'END_WHILE'), (1, 2, 3)),
        (_script('VAR i = 1', 'WHILE i <= 2 && i > 0', '    F(i * 10)', '    i = i + 1', 'END_WHILE'), (10, 20)),
        (_script('VAR i = 7', 'F(i / 2)', 'F(i % 2)', 'F(-i)', 'F(!0)'), (3, 1, -7, 1)),
        (
            _script(
                'VAR i = 1',
                'WHILE i <= 2',
                '    VAR j = 1',
                '    WHILE j <= 2',
                '        F(i * 10 + j)',
                '        j = j + 1',
                '    END_WHILE',
                '    i = i + 1',
                'END_WHILE',
            ),
            (11, 12, 21, 22),
        ),
        (_script('FUN F(n)', '    F2(n)', 'END_FUN', 'F(4)'), (4,)),
        (_script('VAR i = 9', 'WHILE i < 5', '    F(i)', 'END_WHILE'), ()),
    ],
)
def test_traced_calls_follows_variables_and_loops(script: str, calls: tuple[int, ...]) -> None:
    assert traced_calls(script, 'F') == Trace(calls)


@pytest.mark.parametrize(
    ('script', 'unread'),
    [
        (_script('VAR i = 1', 'IF i == 1', '    F(i)', 'END_IF'), 'IF i == 1'),
        (_script('F(x)'), 'x'),
        (_script('WHILE 1', '    F(1)', 'END_WHILE'), 'more than 10000 steps'),
        (_script('F(1)', 'END_WHILE'), 'END_WHILE'),
        (_script('WHILE 1', 'F(1)'), 'WHILE 1'),
        (_script('F(1 / 0)'), 'integer division or modulo by zero'),
        (_script('F("a")'), "'a'"),
    ],
)
def test_traced_calls_names_the_line_it_does_not_follow(script: str, unread: str) -> None:
    assert traced_calls(script, 'F').unread == unread


def test_a_trace_keeps_the_calls_before_the_line_it_does_not_follow() -> None:
    assert traced_calls(_script('F(1)', 'STRING hi', 'F(2)'), 'F') == Trace((1,), 'STRING hi')
