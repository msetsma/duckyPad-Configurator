"""F18 R6: a key's problem count is how many of its scripts Save would refuse to compile."""

import uuid

import pytest

from dpconfig.domain.duck_objs import dp_global_settings, dp_key
from dpconfig.service_layer.compile_service import build_import_dict, compile_save_listing
from dpconfig.service_layer.script_problems import Checked, Imports, check_some, key_problems, known_key_problems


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


@pytest.mark.parametrize(
    ('header', 'stdlib'),
    [(['BAD_LINE'], ['DEFINE Y 2']), (['DEFINE X 1'], ['ALSO_BAD']), (['USE_STDLIB'], ['DEFINE Y 2'])],
)
def test_b202_a_script_with_one_import_fails_as_save_compiles_it_with_both(
    header: list[str], stdlib: list[str]
) -> None:
    settings = dp_global_settings(user_header_line_list=header, stdlib_line_list=stdlib)
    for script in ('USE_STDLIB\nSTRING hi', 'USE_UH\nSTRING hi'):
        key = _key(script)
        save = compile_save_listing(script, key, build_import_dict(settings))
        assert key_problems(key, Imports.of(settings)) == (save.is_success is False)


def _unique(script: str) -> str:
    """``script`` with a line no other test compiles, so the shared cache has not checked it yet."""
    return f'{script}\nSTRING {uuid.uuid4().hex}'


def test_b202_a_header_edit_keeps_the_checks_of_scripts_that_do_not_use_the_header() -> None:
    stdlib_only, plain, header = (_key(_unique(script)) for script in ('USE_STDLIB', 'CONTROL c', 'USE_UH'))
    before = Imports(header=('DEFINE X 1',), stdlib=('DEFINE Y 2',))
    for key in (stdlib_only, plain, header):
        key_problems(key, before)
    after = Imports(header=('DEFINE X 3',), stdlib=before.stdlib)
    assert known_key_problems(stdlib_only, after) == 0
    assert known_key_problems(plain, after) == 0
    assert known_key_problems(header, after) is None


def test_b202_check_some_fills_in_the_counts_a_slice_at_a_time() -> None:
    keys = [_key(_unique('CONTROL c')), _key(_unique('NOT_A_COMMAND'), _unique('ALSO_BAD'))]
    rows = [keys]
    assert [known_key_problems(key, NO_IMPORTS) for key in keys] == [None, None]
    assert check_some(rows, NO_IMPORTS, budget_s=0).compiled == 1  # a used-up budget still compiles one script
    assert check_some(rows, NO_IMPORTS, budget_s=60).compiled == 2
    assert check_some(rows, NO_IMPORTS, budget_s=60).compiled == 0
    assert [known_key_problems(key, NO_IMPORTS) for key in keys] == [0, 2]


def test_b206_check_some_names_the_rows_it_filled_in_and_where_to_go_on() -> None:
    one, two = [_key(_unique('CONTROL c'))], [_key(_unique('CONTROL c')), _key(_unique('NOT_A_COMMAND'))]
    rows = [one, two]
    assert check_some(rows, NO_IMPORTS, budget_s=0) == Checked(compiled=1, filled=1, resume=0)
    assert check_some(rows, NO_IMPORTS, budget_s=0, start=0) == Checked(compiled=1, filled=0, resume=1)
    assert check_some(rows, NO_IMPORTS, budget_s=0, start=1) == Checked(compiled=1, filled=1, resume=1)
    assert check_some(rows, NO_IMPORTS, budget_s=60, start=1) == Checked(compiled=0, filled=0, resume=1)
    assert [known_key_problems(key, NO_IMPORTS) for key in two] == [0, 1]


def test_b206_check_some_goes_on_from_start_round_to_the_rows_before_it() -> None:
    """A row edited before the resume row is still checked: the scan goes round, so no count stays unknown."""
    before, after = [_key(_unique('CONTROL c'))], [_key(_unique('CONTROL c'))]
    assert check_some([before, after], NO_IMPORTS, budget_s=0, start=1) == Checked(compiled=1, filled=1, resume=1)
    assert (known_key_problems(before[0], NO_IMPORTS), known_key_problems(after[0], NO_IMPORTS)) == (None, 0)
    assert check_some([before, after], NO_IMPORTS, budget_s=0, start=1) == Checked(compiled=1, filled=1, resume=0)
    assert known_key_problems(before[0], NO_IMPORTS) == 0
    assert check_some([before], NO_IMPORTS, budget_s=60, start=5).compiled == 0  # a start past the end after a removal
