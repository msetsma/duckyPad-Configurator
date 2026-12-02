"""The script editor's live syntax check, without Tk.

``check_syntax`` in the GUI compiles the shown script with
``check_listing`` and shows the label text and error line of
``syntax_report``. An error on an imported line (negative line number) names
the import the line came from (``compile_result.error_source_fn``): the user
header keeps its 'Click "Edit Headers" Button.' hint, any other import (the stdlib) shows
the compiler's message. Before B32 every import error blamed the user header.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import dsvm_make_bytecode
from dpconfig.domain.dp_constants import USER_HEADER_SOURCE_TAG_NO_SPACE
from dpconfig.service_layer.compile_service import ImportDict
from dsvm_common import compile_result, make_list_of_ds_line_obj_from_str_listing


__all__ = ['OK_TEXT', 'SyntaxReport', 'check_listing', 'syntax_report']

OK_TEXT = 'Code seems OK...'


@dataclass(frozen=True)
class SyntaxReport:
    """What the editor shows after a check: label text and the line to mark, if any."""

    is_ok: bool
    text: str
    highlight_line: int | None


def check_listing(listing: Sequence[str], import_dict: ImportDict) -> compile_result:
    """Compile the editor's lines (no Save-time trimming or key flags), never raising."""
    line_objs = make_list_of_ds_line_obj_from_str_listing(list(listing))
    return dsvm_make_bytecode.make_dsb_no_exception(line_objs, import_name_to_line_obj_dict=import_dict)


def _import_error_text(result: compile_result, edit_header_button: str) -> str:
    source = result.error_source_fn
    if source in ('', USER_HEADER_SOURCE_TAG_NO_SPACE):
        return f'Errors in {USER_HEADER_SOURCE_TAG_NO_SPACE}\nClick "{edit_header_button}" Button.'
    return f'Errors in {source}\n{result.error_comment}'


def syntax_report(result: compile_result, edit_header_button: str) -> SyntaxReport:
    """Label text and script line for one check; a negative line is an imported line (B32)."""
    if result.is_success:
        return SyntaxReport(is_ok=True, text=OK_TEXT, highlight_line=None)
    error_lnum = result.error_line_number_starting_from_1
    if error_lnum >= 0:
        return SyntaxReport(is_ok=False, text=result.error_comment, highlight_line=error_lnum)
    return SyntaxReport(is_ok=False, text=_import_error_text(result, edit_header_button), highlight_line=None)
