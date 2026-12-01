"""One-character literals and edge cases of `$` in STRING text (`dsvm_make_bytecode`).

Locks the bytecode of a one-char literal used as a value (pushed as its code
point, up to U+00FF; above that the compile fails), a STRING that ends in a bare
`$`, and a printf specifier with a non-ASCII digit (the digit is dropped).
"""

import pytest
from compiler.compiler_harness import save_compile_one


@pytest.mark.parametrize(
    ('script', 'dsb_hex'),
    [
        ("VAR $x = 'a'\n", 'ff020013610400f00b'),
        ("VAR $x = '\u00ff'\n", 'ff020013ff0400f00b'),
        ('STRING cost $\n', 'ff0200010800480b636f7374202400'),
        # B62: a printf specifier with a non-ASCII digit is turned into a plain `%d`.
        ('VAR $x = 1\nSTRING $x%\u0663d\n', 'ff02000d0400f0010c00480b1f00f025641f00'),
    ],
    ids=['char_a', 'char_u00ff', 'string_trailing_dollar', 'printf_non_ascii_digit'],
)
def test_literal_bytecode(script: str, dsb_hex: str) -> None:
    outcome = save_compile_one(script, [])
    assert outcome.get('is_success') is True, outcome
    assert outcome['dsb_hex'] == dsb_hex


# B62: locked as is (docs/tech-debt.md).
def test_printf_non_ascii_digit_is_dropped() -> None:
    # B62: the non-ASCII digit is dropped silently instead of failing the compile.
    assert save_compile_one('VAR $x = 1\nSTRING $x%\u0663d\n', []) == save_compile_one('VAR $x = 1\nSTRING $x%d\n', [])


def test_char_literal_above_u00ff_fails() -> None:
    outcome = save_compile_one("VAR $x = '\u0100'\n", [])
    assert outcome == {'exception': 'ValueError', 'message': 'Unsupported Constant: \u0100'}
