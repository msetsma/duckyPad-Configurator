"""F18 R6: a key's problem count is how many of its scripts Save would refuse to compile."""

import pytest

from dpconfig.domain.duck_objs import dp_global_settings, dp_key
from dpconfig.service_layer.compile_service import build_import_dict, compile_save_listing
from dpconfig.service_layer.script_problems import Imports, key_problems


NO_IMPORTS = Imports(header=(), stdlib=())


def _key(press: str, release: str = '', *, allow_abort: bool = False) -> dp_key:
    key = dp_key()
    key.script = press
    key.script_on_release = release
    key.allow_abort = allow_abort
    return key


@pytest.mark.parametrize(
    ('press', 'release', 'problems'),
    [
        ('CONTROL c', '', 0),
        ('NOT_A_COMMAND', '', 1),
        ('CONTROL c', 'NOT_A_COMMAND', 1),
        ('NOT_A_COMMAND', 'ALSO_BAD', 2),
        ('', '  \n', 0),
        ('NOT_A_COMMAND', ' \n\t', 1),
    ],
)
def test_counts_the_press_script_and_a_release_script_that_is_not_blank(
    press: str, release: str, problems: int
) -> None:
    assert key_problems(_key(press, release), NO_IMPORTS) == problems


def test_a_script_that_uses_the_header_follows_the_header() -> None:
    key = _key('USE_UH\nSTRING hi')
    assert key_problems(key, Imports(header=('BAD_LINE',), stdlib=())) == 1
    assert key_problems(key, Imports(header=('DEFINE X 1',), stdlib=())) == 0


@pytest.mark.parametrize('script', ['STRING hi', 'NOT_A_COMMAND', 'VAR $x = 1\nSTRING $x'])
def test_a_script_without_imports_fails_as_save_compiles_it_with_the_imports(script: str) -> None:
    settings = dp_global_settings(user_header_line_list=['BAD_LINE'], stdlib_line_list=['ALSO_BAD'])
    key = _key(script, allow_abort=True)
    save = compile_save_listing(script, key, build_import_dict(settings))
    assert key_problems(key, Imports.of(settings)) == (save.is_success is False)
