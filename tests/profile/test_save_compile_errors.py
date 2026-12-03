"""The Save compile-error dialog text (B21, B63 fixed).

Before the fix Save showed "Compile failed" for a result with is_success=False
(B21) and the bare compiler exception text, with no line, for a raised one
(B63). The dialog now names the key, the script line (counted in the user's
script, without the prepended flag lines), the line text and the compiler message.
"""

import pytest
from profile_support import add_blank_key, key_at, make_setting

from dpconfig.domain import duck_objs
from dpconfig.domain.domain_errors import CompileError
from dpconfig.service_layer.compile_service import compile_all_scripts, compile_save_listing


PREFIX = 'ERROR on Profile [P] Key [K1]:\n-------\n'


def _profile(
    press: str, release: str = '', *, allow_abort: bool = False, dont_repeat: bool = False
) -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = 'P'
    add_blank_key(profile, 0)
    key = key_at(profile, 0)
    key.name = 'K1'
    key.script = press
    key.script_on_release = release
    key.allow_abort = allow_abort
    key.dont_repeat = dont_repeat
    return profile


def _error_text(profile: duck_objs.dp_profile, header: tuple[str, ...] = ()) -> str:
    with pytest.raises(CompileError) as info:
        compile_all_scripts([profile], make_setting(header))
    return str(info.value)


def test_b63_unknown_symbol_names_the_line() -> None:
    text = _error_text(_profile('STRING ok\na\n'))
    assert text == PREFIX + 'Line 2: a\nUnknown symbol "a"'


def test_b21_failed_result_names_the_line_and_message() -> None:
    text = _error_text(_profile('STRING ok\nIF 1\nSTRING a\n'))
    assert text == PREFIX + 'Line 2: IF 1\nMissing END_IF'


def test_line_number_ignores_the_prepended_flag_lines() -> None:
    text = _error_text(_profile('STRING ok\nx = 1\n', allow_abort=True, dont_repeat=True))
    assert text == PREFIX + 'Line 2: x = 1\nUnknown symbol "x"'


def test_line_number_inside_a_message_ignores_the_flag_lines_b161() -> None:
    text = _error_text(_profile('REM note\nVAR a = (1 +\na = 2 ]\n', allow_abort=True, dont_repeat=True))
    message = "closing parenthesis ']' does not match opening parenthesis '(' on line 2"
    assert text == PREFIX + 'Line 3: a = 2 ]\n' + message


def test_symtable_error_names_the_line_b162() -> None:
    text = _error_text(_profile('STRING ok\nnonlocal a\n', dont_repeat=True))
    assert text == PREFIX + 'Line 2: nonlocal a\nnonlocal declaration not allowed at module level'


def test_release_script_error_says_release() -> None:
    text = _error_text(_profile('STRING ok\n', 'STRING ok\nzz\n'))
    assert text == PREFIX + 'Line 2 (release script): zz\nUnknown symbol "zz"'


def test_error_in_the_user_header_names_the_import_line() -> None:
    text = _error_text(_profile('USE_UH\nSTRING x\n'), header=('IF 1',))
    assert text == PREFIX + 'USE_UH line 1\nMissing END_IF'


def test_error_inside_an_imported_function_names_the_import_line() -> None:
    header = ('FUN foo()', '  b = zz', 'END_FUN')
    text = _error_text(_profile('USE_UH\nfoo()\n'), header=header)
    assert text == PREFIX + 'USE_UH line 2\nUnknown symbol "zz" in function "foo()"'


def test_error_without_a_line_shows_the_message_only() -> None:
    text = _error_text(_profile('VAR $x = 1\x00'))
    assert text == PREFIX + 'source code string cannot contain null bytes'


def test_compile_save_listing_returns_a_raised_error_as_a_result() -> None:
    result = compile_save_listing('STRING ok\na\n', key_at(_profile(''), 0), {})
    assert result.is_success is False
    assert result.error_comment == 'Unknown symbol "a"'
    assert result.error_line_number_starting_from_1 == 2


def test_too_many_globals_has_no_line() -> None:
    script = ''.join(f'VAR $v{n} = {n}\n' for n in range(600)) + 'STRING end\n'
    text = _error_text(_profile(script))
    assert text == PREFIX + 'Too many user-declared global variables'


def test_bin_size_too_large_has_no_line() -> None:
    script = ''.join(f'STRING {n:04d}{"x" * 200}\n' for n in range(300)) + 'DELAY 10\n'
    text = _error_text(_profile(script))
    assert text.startswith(PREFIX + 'Bin size too large!\nThis: ')


def test_too_many_locals_has_no_line() -> None:
    body = ''.join(f'    VAR l{n} = {n}\n' for n in range(300))
    text = _error_text(_profile(f'FUN f()\n{body}END_FUN\nf()\nSTRING end\n'))
    assert text == PREFIX + 'Too many local variables in function "f()"'
