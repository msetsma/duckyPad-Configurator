"""DEFINE comment cutting (B59) and errors only Python's parser catches (B64).

B59 (fixed): a DEFINE line's trailing comment starts at its first `//`, in
every pass, so `DEFINE X a//b//c` defines X as `a` instead of failing with
"X is already defined". A DEFINE value still cannot contain `//` (B30, open).

B64 (fixed): a line the preprocessor lets through but whose transpiled Python
does not parse reports "Unknown command or invalid syntax" instead of Python's
"invalid syntax", and its `error_line_str` has no trailing newline.
"""

import pytest
from compiler.compiler_harness import check_syntax_compile, save_compile_one


UNKNOWN_COMMAND = 'Unknown command or invalid syntax'


def test_define_value_with_two_comments_compiles() -> None:
    # B59 (fixed): the value ends at the first `//`, like a DEFINE with one comment.
    two_comments = save_compile_one('DEFINE X a//b//c\nSTRING X\n', [])
    assert two_comments['is_success'] is True
    assert two_comments == save_compile_one('DEFINE X a\nSTRING X\n', [])


def test_define_value_with_one_comment_is_unchanged() -> None:
    one_comment = save_compile_one('DEFINE X a // note\nSTRING X\n', [])
    assert one_comment == save_compile_one('DEFINE X a\nSTRING X\n', [])


def test_define_redefined_after_comment_cut_still_clashes() -> None:
    # Same name, different value before the first `//`: still an error.
    outcome = save_compile_one('DEFINE X a//b\nDEFINE X b//a\nSTRING X\n', [])
    assert outcome['is_success'] is False
    assert outcome['error_comment'] == 'X is already defined'


def test_define_with_two_comments_in_header_imports_the_cut_value() -> None:
    script = 'USE_UH\nSTRING HDR_X\n'
    outcome = save_compile_one(script, ['DEFINE HDR_X a//b//c'])
    assert outcome == save_compile_one(script, ['DEFINE HDR_X a'])


@pytest.mark.parametrize(
    ('script', 'line', 'line_str'),
    [
        ('STRING a\nXLOOP0:\nSTRING b\n', 2, 'XLOOP0:'),
        ('string lowercase is a name\n', 1, 'string lowercase is a name'),
        ('MOUSE_MOVE 1  2\n', 1, 'MOUSE_MOVE(1, , 2)'),
    ],
)
def test_parser_only_error_names_the_problem(script: str, line: int, line_str: str) -> None:
    # B64 (fixed): not Python's "invalid syntax", and no trailing newline.
    result = check_syntax_compile(script, [])
    assert result.is_success is False
    assert result.error_comment == UNKNOWN_COMMAND
    assert result.error_line_number_starting_from_1 == line
    assert result.error_line_str == line_str
    saved = save_compile_one(script, [])
    assert saved['error_comment'] == UNKNOWN_COMMAND
    assert saved['error_line_str'] == line_str


def test_other_parser_messages_are_kept_without_newline() -> None:
    # Python's specific messages are kept; only the line's newline goes.
    result = check_syntax_compile('VAR a = (1 +\n', [])
    assert result.is_success is False
    assert result.error_comment == "'(' was never closed"
    assert result.error_line_str == 'a = (1 +'
