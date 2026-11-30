"""Characterization of the GUI compile paths beyond single scripts.

Covers what only shows up in how `duckypad_config.py` drives the compiler:
per-key flags, the shared press/release import dict (B2), the phantom release
script (B48), stale error lines (B28), empty headers and the header editor.
Goldens live in tests/fixtures/compiler/save_path/.
"""

import pytest
from compiler.compiler_goldens import COMPILER_FIXTURES, assert_golden
from compiler.compiler_harness import (
    KeyFlags,
    check_syntax_compile,
    describe_result,
    fresh_compiler_state,
    header_editor_compile,
    read_header_lines,
    save_compile_key,
    save_compile_one,
)


__all__ = ['fresh_compiler_state']

pytestmark = pytest.mark.usefixtures('fresh_compiler_state')

GOLDENS_DIR = COMPILER_FIXTURES / 'save_path'
HEADER_LINES = read_header_lines(COMPILER_FIXTURES / 'user_header.txt')
STDLIB_KEY_SCRIPT = 'USE_STDLIB\nMEMSET(0xF100, 0, 4)\n'
GLOBAL_HEADER = ['VAR g = 1', 'FUN read_g()', '    RETURN g', 'END_FUN']


def test_key_flags_prepend_lines() -> None:
    # make_final_script prepends `$_ALLOW_ABORT = 1` / `$_DONT_REPEAT = 1`.
    flag_sets = {
        'none': KeyFlags(),
        'allow_abort': KeyFlags(allow_abort=True),
        'dont_repeat': KeyFlags(dont_repeat=True),
        'both': KeyFlags(allow_abort=True, dont_repeat=True),
    }
    data = {name: save_compile_one('STRING x\n', HEADER_LINES, flags) for name, flags in flag_sets.items()}
    assert_golden(GOLDENS_DIR / 'key_flags.json', data)


def test_flags_shift_error_lines() -> None:
    # Save reports line numbers offset by the prepended flag lines; the GUI shows only "Compile failed" (B21).
    script = 'STRING ok\nx = 1\n'
    data = {
        'check_syntax': describe_result(check_syntax_compile(script, HEADER_LINES)),
        'save_both_flags': save_compile_one(script, HEADER_LINES, KeyFlags(allow_abort=True, dont_repeat=True)),
    }
    assert_golden(GOLDENS_DIR / 'flags_shift_error_lines.json', data)


def test_save_strips_leading_whitespace_of_first_line_only() -> None:
    script = '  \tSTRING first\n  \tSTRING second\n'
    data = {
        'check_syntax': describe_result(check_syntax_compile(script, HEADER_LINES)),
        'save': save_compile_one(script, HEADER_LINES),
    }
    assert_golden(GOLDENS_DIR / 'leading_whitespace.json', data)


def test_b2_shared_import_dict_breaks_release_compile() -> None:
    # B2: compile_all_scripts reuses one import dict for press and release; the
    # second compile sees mutated import lines and fails. Fixing B2 changes this golden.
    data = {
        'stdlib_memset': save_compile_key(STDLIB_KEY_SCRIPT, STDLIB_KEY_SCRIPT, HEADER_LINES),
        'header_global': save_compile_key('USE_UH\nread_g()\n', 'USE_UH\nread_g()\n', GLOBAL_HEADER),
    }
    assert_golden(GOLDENS_DIR / 'b2_shared_import_dict.json', data)
    release = data['stdlib_memset']['release']
    assert isinstance(release, dict)
    assert release.get('is_success') is not True


def test_b2_fresh_dict_release_compiles() -> None:
    # The live check builds a fresh dict per compile, so the same release script is "OK" there.
    press = save_compile_one(STDLIB_KEY_SCRIPT, HEADER_LINES)
    release = save_compile_one(STDLIB_KEY_SCRIPT, HEADER_LINES)
    assert press['is_success'] is True
    assert release == press


def test_b48_newline_only_release_script() -> None:
    # B48: a release script of "\n" passes the emptiness test and compiles to a 4-byte image.
    data = save_compile_key('STRING press\n', '\n', HEADER_LINES)
    assert_golden(GOLDENS_DIR / 'b48_newline_release.json', data)
    release = data['release']
    assert isinstance(release, dict)
    assert release['dsb_hex'] == 'ff02000b'


def test_b28_stale_error_line_after_previous_compile() -> None:
    # B28: an exception raised in the preprocessor (Recursive DEFINE) is reported
    # with the line number left over from the previous compile.
    recursive = 'DEFINE A B\nDEFINE B A\nVAR x = A\n'
    fresh = describe_result(check_syntax_compile(recursive, HEADER_LINES))
    previous = describe_result(check_syntax_compile('STRING a\nSTRING b\nSTRING c\nnope = 1\n', HEADER_LINES))
    stale = describe_result(check_syntax_compile(recursive, HEADER_LINES))
    data = {'fresh_process': fresh, 'previous_compile': previous, 'after_previous_compile': stale}
    assert_golden(GOLDENS_DIR / 'b28_stale_error_line.json', data)


def test_empty_and_comment_only_headers() -> None:
    # An empty preprocessed import leaves the USE_UH line in place -> "Unknown symbol".
    script = 'USE_UH\nSTRING after\n'
    data = {
        'empty_header': describe_result(check_syntax_compile(script, [])),
        'comment_only_header': describe_result(check_syntax_compile(script, ['REM nothing here', '// still nothing'])),
    }
    assert_golden(GOLDENS_DIR / 'header_edge_cases.json', data)


def test_broken_header_crashes_import_dict_build() -> None:
    # Not yet in docs/tech-debt.md: preprocess_import_str_dict reads rdict['define_dict'],
    # which run_all only sets on success, so ANY header (or stdlib) that fails
    # preprocessing raises KeyError instead of falling back to the raw lines as
    # its code intends. Every compile (live check and Save) then raises.
    with pytest.raises(KeyError, match='define_dict'):
        check_syntax_compile('STRING x\n', ['IF 1'])
    with pytest.raises(KeyError, match='define_dict'):
        save_compile_one('STRING x\n', ['IF 1'])


def test_header_editor_compile() -> None:
    # check_user_header_syntax compiles the header alone with remove_unused_func=False.
    data = {
        'fixture_header': describe_result(header_editor_compile(HEADER_LINES)),
        'global_header': describe_result(header_editor_compile(GLOBAL_HEADER)),
        'header_using_stdlib': describe_result(header_editor_compile(['USE_STDLIB'])),
    }
    assert_golden(GOLDENS_DIR / 'header_editor.json', data)


def test_repeated_compiles_are_identical() -> None:
    script = 'USE_UH\nUSE_STDLIB\nVAR m = MAX(hdr_add(1, 2), 4)\nSTRING $m\n'
    first = describe_result(check_syntax_compile(script, HEADER_LINES))
    second = describe_result(check_syntax_compile(script, HEADER_LINES))
    assert first['is_success'] is True
    assert first == second
