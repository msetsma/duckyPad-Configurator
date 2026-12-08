"""F12: the script tracer the eval scorers read longer scripts with (``script_trace.trace_script``).

The tracer follows a key's script without running it, as the compiler reads it: the compiler's own
preprocessor first (comments, ``DEFINE``, ``TRUE``, ``FUNCTION``, ``REPEAT``, key combinations), then
``VAR`` and assignments, ``IF`` / ``ELSE IF`` / ``ELSE``, ``WHILE`` with ``LBREAK`` and ``CONTINUE``, and
the script's own functions with their arguments, locals and ``RETURN``. It reports what the key does: the
text it types, the keys it presses, the commands, delays and calls. A line it cannot follow ends the trace
and is named, so a scorer fails the script with that line and never guesses.
"""

import pytest
from script_trace import trace_script, typed_text


def _script(*lines: str) -> str:
    return '\n'.join(lines)


def _typed(script: str) -> str | None:
    found = trace_script(script)
    assert found.unread is None, found.unread
    return typed_text(found.steps)


IF_CHAIN = (
    'IF t > 30 THEN',
    '    STRING hot',
    'ELSE IF t > 18',
    '    STRING mild',
    'ELSE',
    '    STRING cold',
    'END_IF',
)
COUNTER_BREAK = (
    'VAR i = 0',
    'WHILE 1',
    '    STRINGLN Counter is $i!',
    '    i = i + 1',
    '    IF i == 3',
    '        LBREAK',
    '    END_IF',
    'END_WHILE',
)
COUNTER_CONTINUE = (
    'VAR i = 0',
    'WHILE i < 5',
    '    i = i + 1',
    '    IF i == 3',
    '        CONTINUE',
    '    END_IF',
    '    STRINGLN $i',
    'END_WHILE',
)
NESTED_BREAK = (
    'VAR i = 1',
    'WHILE i <= 2',
    '    VAR j = 1',
    '    WHILE 1',
    '        STRING $i$j ',
    '        IF j == 2 THEN',
    '            LBREAK',
    '        END_IF',
    '        j += 1',
    '    END_WHILE',
    '    i += 1',
    'END_WHILE',
)
SHADOW = (
    'VAR x = 10',
    'VAR y = 20',
    'FUN DEMO()',
    '    VAR x = 5',
    '    x = x + y',
    '    STRINGLN Local x is: $x',
    'END_FUN',
    'DEMO()',
    'STRING $x',
)
CALLS_ANOTHER = (
    'FUN LINE(n)',
    '    STRINGLN Item $n',
    'END_FUN',
    'FUN LIST(count)',
    '    VAR i = 1',
    '    WHILE i <= count',
    '        LINE(i)',
    '        i += 1',
    '    END_WHILE',
    'END_FUN',
    'LIST(2)',
)
RECURSIVE = (
    'FUN COUNT_DOWN(n)',
    '    IF n == 0',
    '        RETURN 0',
    '    END_IF',
    '    STRING $n',
    '    COUNT_DOWN(n - 1)',
    'END_FUN',
)
COMPILER_READING = (
    'DEFINE LAST 2',
    'VAR $i = 1 // start',
    'WHILE TRUE',
    '    STRING $i',
    '    IF $i >= LAST THEN',
    '        LBREAK',
    '    END_IF',
    '    $i += 1',
    'END_WHILE',
    'REM done',
    'ENTER',
    'REPEAT 1',
)


@pytest.mark.parametrize(
    ('script', 'typed'),
    [
        (_script('VAR t = 25', *IF_CHAIN), 'mild'),
        (_script('VAR t = 40', *IF_CHAIN), 'hot'),
        (_script('VAR t = 5', *IF_CHAIN), 'cold'),
        (_script('VAR t = 5', 'IF t > 30 THEN', '    STRING hot', 'END_IF', 'STRING done'), 'done'),
        (_script(*COUNTER_BREAK), 'Counter is 0!\nCounter is 1!\nCounter is 2!\n'),
        (_script(*COUNTER_CONTINUE), '1\n2\n4\n5\n'),
        (_script(*NESTED_BREAK), '11 12 21 22 '),
        (_script(*SHADOW), 'Local x is: 25\n10'),
        (_script(*CALLS_ANOTHER), 'Item 1\nItem 2\n'),
        (_script(*RECURSIVE, 'COUNT_DOWN(3)'), '321'),
        (_script(*COMPILER_READING), '12\n\n'),
        (_script('VAR a = -7', 'VAR b = a / 2', 'VAR c = a % 2', 'STRING $b $c'), '-3 -1'),
        (_script('VAR big = 2147483647', 'big = big + 1', 'STRING $big'), '-2147483648'),
        (_script('VAR ab = 1', 'VAR a = 2', 'STRING $abc $a costs $5'), '1c 2 costs $5'),
        (_script('STRING_BLOCK', 'one', 'two', 'END_STRING'), 'onetwo'),
    ],
    ids=[
        'else if',
        'if',
        'else',
        'if not taken',
        'lbreak',
        'continue',
        'lbreak leaves the inner loop',
        'a local shadows a global',
        'a function calls another',
        'recursion and return',
        'the compiler reads it first',
        'c division',
        'signed 32 bits',
        'dollar names',
        'string block',
    ],
)
def test_the_trace_types_what_the_key_types(script: str, typed: str) -> None:
    assert _typed(script) == typed


def test_the_trace_names_calls_presses_commands_and_delays() -> None:
    script = _script(
        'USE_STDLIB',
        'FUN LOCK()',
        '    WINDOWS l',
        'END_FUN',
        'WAITKEY(20)',
        'DELAY 50 * 2',
        'OLED_CURSOR 0 10',
        'OLED_PRINT hi',
        'LOCK()',
    )
    found = trace_script(script, external=('WAITKEY',))
    assert found.unread is None
    assert [(s.kind, s.name, s.args, s.text, s.inside) for s in found.steps] == [
        ('external', 'WAITKEY', (20,), '', ()),
        ('delay', 'DELAY', (100,), '', ()),
        ('command', 'OLED_CURSOR', (0, 10), '', ()),
        ('text', 'OLED_LPRINT', (), 'hi', ()),
        ('call', 'LOCK', (), '', ()),
        ('press', 'WINDOWS l', (), '', ('LOCK',)),
    ]
    assert typed_text(found.steps) is None


def test_a_step_knows_whether_it_ran_in_a_loop() -> None:
    script = _script(
        'FUN F(n)',
        '    STRING $n',
        'END_FUN',
        'F(0)',
        'VAR i = 1',
        'WHILE i <= 1',
        '    F(i)',
        '    i += 1',
        'END_WHILE',
    )
    found = trace_script(script)
    assert [(s.kind, s.args, s.text, s.looped) for s in found.steps if s.kind != 'delay'] == [
        ('call', (0,), '', False),
        ('text', (), '0', False),
        ('call', (1,), '', True),
        ('text', (), '1', True),
    ]


@pytest.mark.parametrize(
    ('script', 'unread'),
    [
        (_script('IF _IS_CAPSLOCK_ON THEN', '    STRING caps', 'END_IF'), 'line 1, IF _IS_CAPSLOCK_ON THEN: '),
        (_script('WHILE _READKEY == 0', '    DELAY 10', 'END_WHILE'), 'line 1, WHILE _READKEY == 0: '),
        (_script('FUN ADD(a, b)', '    RETURN a + b', 'END_FUN', 'VAR x = ADD(1, 2)'), 'line 4, VAR x = ADD(1, 2): '),
        (_script('USE_STDLIB', 'VAR x = 1', 'MAX(x, 2)'), 'line 3, MAX(x, 2): '),
        (_script('VAR v = 5', 'STRING $v%02d'), 'line 2, STRING $v%02d: '),
        (_script('STRING a', 'HALT'), 'line 2, HALT: '),
        (_script('GOTO_PROFILE Home'), 'line 1, GOTO_PROFILE Home: '),
        (_script('VAR x = 0', 'x = 1 / x'), 'line 2, x = 1 / x: '),
        (_script('VAR i = 1', 'WHILE 1', '    STRING $i', '    BREAK', 'END_WHILE'), 'more than 10000 lines run'),
        (_script('FUN F(n)', '    F(n + 1)', 'END_FUN', 'F(1)'), 'calls nested more than 32 deep'),
    ],
    ids=[
        'a reserved variable in a condition',
        'a key read',
        'a call inside an expression',
        'a function the script does not define',
        'a format specifier',
        'halt',
        'a profile switch',
        'a division by zero',
        'BREAK is the Pause/Break key, not LBREAK',
        'endless recursion',
    ],
)
def test_a_line_the_trace_cannot_follow_ends_it_and_is_named(script: str, unread: str) -> None:
    assert unread in (trace_script(script).unread or '')


def test_the_trace_keeps_what_ran_before_the_line_it_cannot_follow() -> None:
    found = trace_script(_script('STRING a', 'IF _READKEY THEN', '    STRING b', 'END_IF'))
    assert typed_text(found.steps) == 'a'
    assert (found.unread or '').startswith('line 2, IF _READKEY THEN: ')


def test_typed_text_is_none_for_anything_but_typing() -> None:
    assert _typed(_script('STRING a', 'ENTER', 'STRINGLN b')) == 'a\nb\n'
    assert _typed(_script('STRING a', 'GUI l')) is None
    assert _typed(_script('STRING a', 'OLED_UPDATE')) is None
