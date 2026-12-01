"""The script editor's label text and error line (`syntax_check.syntax_report`, B32)."""

import pytest
from compiler.compiler_harness import check_syntax_compile

from dsvm_common import compile_result
from syntax_check import OK_TEXT, SyntaxReport, syntax_report


BUTTON = 'Edit Header'
UH_TEXT = 'Errors in USE_UH\nClick "Edit Header" Button.'


def _failed(line: int, source: str, comment: str = 'boom') -> compile_result:
    return compile_result(
        is_success=False, error_comment=comment, error_line_number_starting_from_1=line, error_source_fn=source
    )


def test_success_is_green_text_without_highlight() -> None:
    assert syntax_report(compile_result(is_success=True), BUTTON) == SyntaxReport(True, OK_TEXT, None)


@pytest.mark.parametrize('line', [0, 1, 7])
def test_script_error_shows_comment_and_marks_line(line: int) -> None:
    assert syntax_report(_failed(line, 'main'), BUTTON) == SyntaxReport(False, 'boom', line)


@pytest.mark.parametrize('source', ['USE_UH', ''])
def test_header_error_keeps_the_edit_header_hint(source: str) -> None:
    assert syntax_report(_failed(-3, source), BUTTON) == SyntaxReport(False, UH_TEXT, None)


def test_stdlib_error_names_the_stdlib_not_the_header_b32() -> None:
    report = syntax_report(_failed(-21, 'USE_STDLIB', 'Unknown symbol'), BUTTON)
    assert report == SyntaxReport(False, 'Errors in USE_STDLIB\nUnknown symbol', None)


def test_real_stdlib_error_end_to_end_b32() -> None:
    # A stdlib codegen error; the label used to blame USE_UH.
    stdlib = ('FUN BAD(n)', '    RETURN n + _NOT_RESERVED', 'END_FUN')
    report = syntax_report(check_syntax_compile('USE_STDLIB\nVAR q = BAD(-3)', [], stdlib), BUTTON)
    assert report.text.startswith('Errors in USE_STDLIB\n')
    assert report.highlight_line is None


def test_key_define_clash_marks_the_key_line_b51() -> None:
    report = syntax_report(check_syntax_compile('USE_UH\nDEFINE X 6', ['DEFINE X 5']), BUTTON)
    assert report == SyntaxReport(False, 'X is already defined in USE_UH', 2)
