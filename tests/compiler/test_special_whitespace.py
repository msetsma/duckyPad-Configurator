"""Lines of special whitespace (B164) and tabs after a command word (B166), compiler 2.0.5.

B164 (fixed): a line of only a no-break space, a form feed or the like is an empty
line. It raised an IndexError, and in the user header or the stdlib that broke the
compile of every key. Inside STRING and STRINGLN blocks it is typed text.

B166 (fixed): a tab ends a command word as a space does, so `DEFINE<tab>NAME value`
works. Every result equals that of the same script with spaces.

B168 (open): `ELSE<tab>IF` and `FUNCTION<tab>name()` do not work. The tests pin the failure
and the lines that compile today, which a fix must keep.
"""

import pytest
from compiler.compiler_harness import check_syntax_compile, header_editor_compile, save_compile_one
from dsvm_common import ds_hid_keyname_dict, is_ds_keyword


# no-break space, form feed, vertical tab, em space, ideographic space, next line, line separator
SPECIAL_LINES = [chr(code) for code in (0xA0, 0x0C, 0x0B, 0x2003, 0x3000, 0x85, 0x2028)]
SPECIAL_LINES += [f' {chr(0xA0)}{chr(9)}', f'{chr(0xA0)}// note']
special = pytest.mark.parametrize('blank', SPECIAL_LINES, ids=ascii)


def _compiled(script: str, header: list[str] | None = None) -> bytes:
    result = check_syntax_compile(script, header or [])
    assert result.is_success is True, result.error_comment
    return result.bin_array


@special
@pytest.mark.parametrize(
    'script',
    [
        '{}\nSTRING a',
        'STRING a\n{}',
        'STRING a\n{}\nREPEAT 2',
        'VAR a = 1\nIF a\n{}\nEND_IF\nSTRING b',
        'FUN f()\n{}\nEND_FUN\nf()',
        'LOOP0:\nSTRING a\n{}\nLOOP1:\n{}',
        'REM_BLOCK\n{}\nEND_REM\nSTRING a',
    ],
)
def test_special_whitespace_line_is_an_empty_line_b164(script: str, blank: str) -> None:
    assert _compiled(script.replace('{}', blank)) == _compiled(script.replace('{}', ''))


@special
def test_special_whitespace_line_in_the_header_b164(blank: str) -> None:
    header = ['DEFINE N 5', blank, 'FUN f()', blank, 'DELAY N', 'END_FUN', blank]
    plain = ['' if line == blank else line for line in header]
    assert save_compile_one('STRING a', header) == save_compile_one('STRING a', [])
    assert _compiled('USE_UH\nf()', header) == _compiled('USE_UH\nf()', plain)
    assert header_editor_compile(header).bin_array == header_editor_compile(plain).bin_array


def test_special_whitespace_line_in_the_stdlib_b164() -> None:
    stdlib = ['\xa0', 'FUN f()', 'DELAY 5', 'END_FUN']
    script = 'USE_STDLIB\nf()'
    assert check_syntax_compile(script, [], stdlib).bin_array == check_syntax_compile(script, [], stdlib[1:]).bin_array


def test_special_whitespace_line_keeps_the_line_numbers_b164() -> None:
    result = check_syntax_compile('\xa0\nSTRING a\n\x0c\n  VAR b = nope', [])
    assert (result.error_line_number_starting_from_1, result.error_line_str) == (4, '  VAR b = nope')
    result = check_syntax_compile('USE_UH\nf()', ['\xa0', 'FUN f()', '\x0c', 'x = nope', 'END_FUN'])
    assert (result.error_line_number_starting_from_1, result.error_source_fn) == (-4, 'USE_UH')


@pytest.mark.parametrize(('block', 'command'), [('STRING', 'STRING'), ('STRINGLN', 'STRINGLN')])
def test_special_whitespace_in_a_block_is_typed_b164(block: str, command: str) -> None:
    script = f'{block}_BLOCK\na\n\xa0\n \x0c\nb\nEND_{block}'
    assert _compiled(script) == _compiled(f'{command} a\n{command} \xa0\n{command}  \x0c\n{command} b')
    assert '\xa0'.encode() in _compiled(script)


def test_special_whitespace_after_string_is_typed_b164() -> None:
    assert '\xa0'.encode() in _compiled('STRING \xa0')


@pytest.mark.parametrize(
    'script',
    [
        'DEFINE~N 7\nDELAY N',
        'DEFINE~N~7\nDELAY N',
        'DEFINE N~7\nDELAY N',
        'DEFINE~ N 7 // note\nDELAY N',
        'DEFINE~URL https://a.b/c\nSTRING URL',
        'REM~note',
        'REM_BLOCK~\nx\nEND_REM~\nSTRING a',
        'STRING_BLOCK~\nx!\nEND_STRING~',
        'STRINGLN_BLOCK~note\nx!\nEND_STRINGLN~',
        'STRING a\nREPEAT~3',
        'ENTER~',
        'CTRL~c',
        'CTRL~ALT~x',
        'CTRL ALT x~',
        'CTRL~!',
        'INJECT_MOD~GUI r',
        'PREV_PROFILE~',
        'NEXT_PROFILE~',
        'USE_UH~\nf()',
    ],
)
def test_tab_after_a_command_word_is_a_space_b166(script: str) -> None:
    header = ['DEFINE~HN 3', 'FUN f()', 'REM~note', 'DELAY HN', 'END_FUN']
    with_tabs = _compiled(script.replace('~', '\t'), [line.replace('~', '\t') for line in header])
    assert with_tabs == _compiled(script.replace('~', ' '), [line.replace('~', ' ') for line in header])


@pytest.mark.parametrize('value', ['a\tb', 'a  b', 'a \t b', '\ta'])
def test_define_value_keeps_its_exact_text_b166(value: str) -> None:
    typed = _compiled(f'STRING [{value}]')
    assert _compiled(f'DEFINE\tN {value}\nSTRING [N]') == typed
    assert _compiled(f'DEFINE N {value}\nSTRING [N]') == typed


def test_define_clash_with_a_tab_is_reported_on_the_key_line_b166() -> None:
    result = check_syntax_compile('USE_UH\nDEFINE\tX 6', ['DEFINE\tX 5'])
    assert (result.error_comment, result.error_line_number_starting_from_1) == ('X is already defined in USE_UH', 2)


def test_no_key_name_can_be_a_variable_b166() -> None:
    """So `ENTER<tab>...` was never the start of an assignment that compiled."""
    assert all(is_ds_keyword(name) for name in ds_hid_keyname_dict)


@pytest.mark.parametrize(
    ('script', 'same_as'),
    [('STRING\ta!b//c', 'STRING a not b'), ('STRINGLN\t$a', 'STRINGLN a'), ('OLED_PRINT\ta!b', 'OLED_PRINT a not b')],
)
def test_text_after_a_tab_is_rewritten_like_code_b167(script: str, same_as: str) -> None:
    """B167 (open): a fix changes the bytecode of scripts that compile."""
    assert _compiled(script) == _compiled(same_as)


DEAD_FUN = 'FUN g()\n{}\nEND_FUN\nSTRING q'
IF_LINE = 'VAR a = 1\nIF a == 2\nSTRING x\n{}\nSTRING y\nEND_IF'


@pytest.mark.parametrize(
    ('script', 'line', 'message'),
    [
        (IF_LINE.format('ELSE\tIF a == 3'), 4, 'extra stuff at end'),
        (IF_LINE.format('ELSE\tIF // note'), 4, 'extra stuff at end'),
        ('FUNCTION\tf()\nSTRING a\nEND_FUNCTION\nf()', 3, 'Invalid indent level'),
        ('FUNCTION\t1f()\nSTRING a\nEND_FUNCTION', 3, 'Invalid indent level'),
    ],
)
def test_tab_in_else_if_or_after_function_fails_b168(script: str, line: int, message: str) -> None:
    result = check_syntax_compile(script, [])
    assert (result.is_success, result.error_comment) == (False, message)
    assert result.error_line_number_starting_from_1 == line


@pytest.mark.parametrize(
    ('template', 'line'),
    [
        ('DEFINE U a://b\n' + IF_LINE, 'ELSE\tIF U'),
        ('DEFINE S /\n' + IF_LINE, 'ELSE\tIF a == 4 S/ 2'),
        ('DEFINE S /\n' + IF_LINE, 'ELSE\tIF a S/ 2'),
        (IF_LINE + '\nDEFINE U http://x', 'ELSE\tIF U // note'),
        ('USE_UH\n' + IF_LINE, 'ELSE\tIF U // note'),
    ],
)
def test_else_if_with_a_tab_and_a_double_slash_is_a_plain_else_b168(template: str, line: str) -> None:
    """`else_check` lets a line with `//` pass, so these compile today: a fix must keep their bytes."""
    header = ['DEFINE U http://x']
    assert _compiled(template.format(line), header) == _compiled(template.format('ELSE'), header)


@pytest.mark.parametrize('opening', ['IF 1', 'LOOP0:'])
def test_function_with_a_tab_in_a_python_string_compiles_b168(opening: str) -> None:
    """A line of a multi-line string in live code; a fix must not read it as a function."""
    end = ['END_IF'] if opening == 'IF 1' else []
    script = '\n'.join([opening, 'STRING a', "'''x", 'FUNCTION\tname', "y'''", *end])
    assert _compiled(script) == _compiled(script.replace('FUNCTION\tname', 'other\ttext')).replace(
        b'other\ttext', b'FUNCTION\tname'
    )


@pytest.mark.parametrize('rest', ['in x', 'and x', 'is x', 'if x else y', '(x)', '= 2', '- x', '# x'])
def test_dead_function_line_that_is_valid_python_keeps_its_bytes_b168(rest: str) -> None:
    assert _compiled(DEAD_FUN.format('FUNCTION\t' + rest)) == _compiled('STRING q')


def test_comprehension_over_two_lines_keeps_its_bytes_b168() -> None:
    assert _compiled(DEAD_FUN.format('VAR a = [\nFUNCTION\tfor x in y]')) == _compiled('STRING q')


def test_function_and_else_if_lines_in_a_block_are_typed_b168() -> None:
    text = ['FUNCTION\tf()', 'ELSE\tIF a']
    assert _compiled('\n'.join(['STRING_BLOCK', *text, 'END_STRING'])) == _compiled(
        '\n'.join(f'STRING {line}' for line in text)
    )
    assert b'FUNCTION\tf()' in _compiled('STRING FUNCTION\tf()')


@pytest.mark.parametrize('line', ['ELSE IF\ta == 3', 'ELSE IF(a == 3)', 'ELSE IFa', 'ELSE IF'])
def test_else_if_without_a_space_after_it_drops_the_condition_b169(line: str) -> None:
    """B169 (open): a fix changes the bytecode of scripts that compile."""
    assert _compiled(IF_LINE.format(line)) == _compiled(IF_LINE.format('ELSE'))


@pytest.mark.parametrize('line', ['CTRL\t- ab', 'REPEAT\t(x)', 'INJECT_MOD\t= 2'])
def test_dead_header_line_with_a_tab_fails_every_key_with_the_header_b166(line: str) -> None:
    """Known limit of B166: as valid Python in a function nobody calls it compiled to nothing.

    The form with a space failed before and still does.
    """
    header = ['FUN unused()', line, 'END_FUN', 'FUN f()', 'STRING a', 'END_FUN']
    for head in (header, [text.replace('\t', ' ') for text in header]):
        result = check_syntax_compile('USE_UH\nf()', head)
        assert result.is_success is False
        assert (result.error_source_fn, result.error_line_number_starting_from_1) == ('USE_UH', -2)
    assert check_syntax_compile('STRING a', header).is_success is True
