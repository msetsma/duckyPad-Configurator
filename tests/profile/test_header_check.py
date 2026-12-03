"""F2 preparation slice 3: storing and checking the user header, without Tk (the window is ``ui/test_ui_header_editor.py``)."""

import pytest

from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.service_layer import header_check
from dpconfig.service_layer.syntax_check import SyntaxReport


def _settings() -> dp_global_settings:
    return dp_global_settings(user_header_line_list=['old'], stdlib_line_list=[])


def test_store_header_drops_carriage_returns_and_splits_lines() -> None:
    settings = _settings()
    assert header_check.store_header(settings, 'A\r\n\nB') == ['A', '', 'B']
    assert settings.user_header_line_list == ['A', '', 'B']


def test_a_good_header_is_stored_and_ok() -> None:
    settings = _settings()
    report = header_check.store_and_check(settings, 'DEFINE X 1\nFUN UNUSED()\nEND_FUN')
    assert report == SyntaxReport(is_ok=True, text='Code seems OK...', highlight_line=None)
    assert settings.user_header_line_list == ['DEFINE X 1', 'FUN UNUSED()', 'END_FUN']


@pytest.mark.parametrize('text', ['DEFINE X 1\nNOT_A_COMMAND', 'VAR $a = 1\nVAR b = ='])
def test_a_bad_header_is_stored_too_and_marks_its_line(text: str) -> None:
    settings = _settings()
    report = header_check.store_and_check(settings, text)
    assert (report.is_ok, report.highlight_line, bool(report.text)) == (False, 2, True)
    assert settings.user_header_line_list == text.split('\n')
