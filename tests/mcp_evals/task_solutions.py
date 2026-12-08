"""F12: the correct scripts of the ``fizz_break`` and ``oled_mute`` tasks, which several test files start from.

Line numbers matter: the tests name line 8 (``IF i == 10 THEN``) of ``FIZZ_SOLUTION``, and they cut lines out of
``OLED_SOLUTION`` by their exact text.
"""

FIZZ_SOLUTION = (
    'VAR i = 1\n'
    'WHILE 1\n'
    '    IF i % 3 == 0 THEN\n'
    '        STRINGLN Fizz\n'
    '    ELSE\n'
    '        STRINGLN $i\n'
    '    END_IF\n'
    '    IF i == 10 THEN\n'
    '        LBREAK\n'
    '    END_IF\n'
    '    i = i + 1\n'
    'END_WHILE'
)
OLED_SOLUTION = 'MK_MUTE\nOLED_CLEAR\nOLED_CURSOR 0 0\nOLED_PRINT Muted\nOLED_UPDATE\nDELAY 2000\nOLED_RESTORE'
