"""Store and check the user header's text, without Tk (from ``ui_header_editor.HeaderEditor.check``, F2 preparation slice 3)."""

import dsvm_make_bytecode
from dsvm_common import make_list_of_ds_line_obj_from_str_listing

from dpconfig.domain.dp_constants import USER_HEADER_SOURCE_TAG_NO_SPACE
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.service_layer.syntax_check import OK_TEXT, SyntaxReport


__all__ = ['store_and_check', 'store_header']


def store_header(settings: dp_global_settings, text: str) -> list[str]:
    """Store an editor's text as the user header; returns its lines."""
    lines = text.replace('\r', '').split('\n')
    settings.user_header_line_list = lines
    return lines


def store_and_check(settings: dp_global_settings, text: str) -> SyntaxReport:
    """Store the text, then compile it alone, keeping its unused functions; the report marks the bad line."""
    lines = store_header(settings, text)
    line_objs = make_list_of_ds_line_obj_from_str_listing(lines, source_fn=USER_HEADER_SOURCE_TAG_NO_SPACE)
    result = dsvm_make_bytecode.make_dsb_no_exception(line_objs, remove_unused_func=False)
    if result.is_success:
        return SyntaxReport(is_ok=True, text=OK_TEXT, highlight_line=None)
    return SyntaxReport(
        is_ok=False, text=result.error_comment, highlight_line=abs(result.error_line_number_starting_from_1)
    )
