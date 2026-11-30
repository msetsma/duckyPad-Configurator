"""Characterization goldens for every script in tests/fixtures/compiler/scripts.

Each script is compiled twice, through the two GUI paths:

- `check_syntax`: the live check (raw text, `make_dsb_no_exception`);
- `save`: the Save path (`lstrip`, `make_final_script`, `make_dsb_with_exception`).

Both use `tests/fixtures/compiler/user_header.txt` as USE_UH and the built-in
fallback stdlib as USE_STDLIB. The golden records the exact `.dsb` bytes as hex,
or the error comment, line and line text. Goldens lock CURRENT behaviour,
including the known bugs listed in KNOWN_BUGS; fixing one of those bugs must
update its golden deliberately (see docs/tech-debt.md).
"""

import pytest
from compiler.compiler_goldens import COMPILER_FIXTURES, assert_golden
from compiler.compiler_harness import (
    check_syntax_compile,
    describe_result,
    fresh_compiler_state,
    read_header_lines,
    read_script_text,
    save_compile_one,
)


__all__ = ['fresh_compiler_state']

SCRIPTS_DIR = COMPILER_FIXTURES / 'scripts'
GOLDENS_DIR = COMPILER_FIXTURES / 'goldens'
HEADER_PATH = COMPILER_FIXTURES / 'user_header.txt'
SCRIPT_NAMES = sorted(p.stem for p in SCRIPTS_DIR.glob('*.txt'))

# Scripts whose golden records behaviour that docs/tech-debt.md lists as a bug.
# The note is copied into the golden so a later fix sees why the golden changes.
KNOWN_BUGS: dict[str, list[str]] = {
    # B1: nested WHILE overwrites the outer loop's labels; outer CONTINUE/LBREAK jump to the inner loop.
    'B01_nested_while_continue': ['B1'],
    'B01_nested_while_lbreak': ['B1'],
    # B7: constant `%` folding calls math.fmod but math is not imported (NameError).
    'B07_constant_modulo': ['B7'],
    # B8: inserted `pass` lines shift Python line numbers; labels/error lines map to the wrong DS line.
    'B08_empty_if_shifts_lines': ['B8'],
    'B08_empty_if_error_line': ['B8'],
    '069_noop_and_empty_blocks': ['B8'],
    # B27: key operand uses `% 0xff` instead of `& 0xff` (chars >= U+00FF are mangled).
    'B27_key_operand_mod_ff': ['B27'],
    # B29: REPEAT appends the same ds_line object N times.
    'B29_repeat_shared_line_error': ['B29'],
    'B29_repeat_shared_call': ['B29'],
    '050_repeat': ['B29'],
    '051_repeat_combo': ['B29'],
    # B30: DEFINE values cannot contain `//` (cut as a comment).
    'B30_define_with_url': ['B30'],
    # B31: command arguments are split on single spaces.
    'B31_spaced_args_delay': ['B31'],
    'B31_double_space_args': ['B31'],
    'B31_call_args_with_space': ['B31'],
    # B24: constant folding uses Python big integers (1 << 40 is folded, not wrapped).
    '031_constant_folding': ['B24'],
    # B28: preprocessor exceptions report the previous compile's line (fresh state here: 0).
    'E022_recursive_define': ['B28'],
    # B33 + B32: stdlib ABS uses undefined _UNSIGNED_MATH; the error carries a negative
    # (import) line, which the GUI reports as "Errors in USE_UH".
    'E063_stdlib_abs_bug_B33': ['B32', 'B33'],
    # B51: header DEFINEs leak into the script; redefining one fails on an import line.
    'B51_header_define_conflict': ['B51', 'B32'],
}


def test_corpus_is_large_enough() -> None:
    assert len(SCRIPT_NAMES) >= 60


def test_every_golden_has_a_script() -> None:
    goldens = sorted(p.stem for p in GOLDENS_DIR.glob('*.json'))
    assert goldens == SCRIPT_NAMES


def test_known_bug_names_exist() -> None:
    named = {name for name, bugs in KNOWN_BUGS.items() if bugs}
    assert named <= set(SCRIPT_NAMES)


@pytest.mark.usefixtures('fresh_compiler_state')
@pytest.mark.parametrize('name', SCRIPT_NAMES)
def test_script_golden(name: str) -> None:
    script = read_script_text(SCRIPTS_DIR / f'{name}.txt')
    header = read_header_lines(HEADER_PATH)
    data = {
        'script': f'{name}.txt',
        'known_bugs': KNOWN_BUGS.get(name, []),
        'check_syntax': describe_result(check_syntax_compile(script, header)),
        'save': save_compile_one(script, header),
    }
    assert_golden(GOLDENS_DIR / f'{name}.json', data)
