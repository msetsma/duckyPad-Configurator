"""B48: the blank-script rule shared by the editor, the compile and the save path."""

import pytest

from dpconfig.domain.script_text import is_blank_script


@pytest.mark.parametrize('script', ['', '\n', '\r\n', '   ', '\t', ' \t\n \n\n'])
def test_blank_scripts(script: str) -> None:
    assert is_blank_script(script) is True


@pytest.mark.parametrize('script', ['a', '\nSTRING a\n', '  // comment\n', 'DELAY 10'])
def test_non_blank_scripts(script: str) -> None:
    assert is_blank_script(script) is False
