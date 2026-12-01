"""The character whitelists for key combos and variable names (`dsvm_common`).

`valid_combo_chars` is what `parse_combo` accepts for a combo word that is not a
key name (`CTRL s`, `CTRL -`); `valid_var_chars` is what `is_valid_var_name`
accepts in a VAR/FUN/DEFINE name. A character missing from either set makes
ordinary scripts fail to compile, so Save refuses the profile.
"""

import string

import pytest
from compiler.compiler_harness import save_compile_one

import dsvm_common


# Printable ASCII without space and without upper case (parse_combo lowers each word first).
COMBO_CHARS = frozenset(chr(code) for code in range(0x21, 0x7F)) - frozenset(string.ascii_uppercase)


def test_valid_combo_chars() -> None:
    assert dsvm_common.valid_combo_chars == COMBO_CHARS


def test_valid_var_chars() -> None:
    assert dsvm_common.english_alphabets == frozenset(string.ascii_letters)
    assert dsvm_common.valid_var_chars == frozenset(string.ascii_letters + string.digits + '_')


@pytest.mark.parametrize('char', sorted(COMBO_CHARS - {'!'}))
def test_combo_with_each_char_compiles(char: str) -> None:
    assert save_compile_one(f'CTRL {char}\n', [])['is_success'] is True


# B60: locked as is (docs/tech-debt.md).
def test_combo_with_exclamation_mark_fails() -> None:
    # B60: known bug, locked as current behaviour.
    # '!' is in the whitelist, but the operator rewrite turns it into ' not '
    # before parse_combo runs, so `CTRL !` fails with 'Invalid combo character'.
    outcome = save_compile_one('CTRL !\n', [])
    assert outcome['is_success'] is False
    assert outcome['error_comment'] == 'Invalid combo character'


# B61: locked as is (docs/tech-debt.md).
def test_combo_upper_case_letter_is_checked_lowered_but_sent_as_typed() -> None:
    # B61: suspected bug, locked as current behaviour (firmware-compat check needed before a fix).
    # parse_combo lowers a word only for the whitelist check; KEYDOWN gets 'S' (0x53), not 's'.
    upper = save_compile_one('CTRL S\n', [])
    assert upper['is_success'] is True
    assert upper != save_compile_one('CTRL s\n', [])
    assert upper['dsb_hex'] == 'ff0200010102410153014101530142010102420b'


def test_variable_using_every_name_char_compiles() -> None:
    name = string.ascii_letters + string.digits + '_'
    assert save_compile_one(f'VAR ${name} = 1\nSTRING ${name}\n', [])['is_success'] is True
