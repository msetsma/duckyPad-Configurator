"""B12: profile names that clash ignoring case (``profile_names``)."""

import subprocess
import sys
from pathlib import Path

import pytest

from profile_names import clash_text, find_name_clashes, is_name_taken, name_key


REPO = Path(__file__).resolve().parents[2]


def test_name_key_ignores_case() -> None:
    assert name_key('My Profile') == name_key('my PROFILE')
    assert name_key('a') != name_key('b')


def test_name_key_ignores_trailing_dots_and_spaces() -> None:
    """Windows and FAT drop them, so 'abc.' and 'abc' name one folder."""
    assert name_key('abc.') == name_key('ABC') == name_key('abc. .')
    assert name_key('a.bc') != name_key('abc')
    assert name_key('.abc') != name_key('abc')


def test_name_key_does_not_join_what_file_systems_keep_apart() -> None:
    """No full Unicode case folding: FAT, NTFS and APFS keep 'ß' and 'ss' apart."""
    assert name_key('Straße') != name_key('STRASSE')


@pytest.mark.parametrize(
    ('name', 'names', 'skip_index', 'taken'),
    [
        ('Work', ['Home', 'Work'], None, True),
        ('work', ['Home', 'Work'], None, True),
        ('Games', ['Home', 'Work'], None, False),
        ('Games', [], None, False),
        ('Work.', ['Home', 'Work'], None, True),
        # Rename: a profile may keep its name or change its case.
        ('Work', ['Home', 'Work'], 1, False),
        ('WORK', ['Home', 'Work'], 1, False),
        # ... but not take another profile's name.
        ('home', ['Home', 'Work'], 1, True),
        # A model that already holds a clash still reports it.
        ('Work', ['Work', 'work'], 0, True),
    ],
)
def test_is_name_taken(name: str, names: list[str], skip_index: int | None, taken: bool) -> None:
    assert is_name_taken(name, names, skip_index=skip_index) is taken


def test_find_name_clashes_groups_in_first_appearance_order() -> None:
    names = ['b', 'A', 'c', 'B', 'a', 'd', 'b']
    assert find_name_clashes(names) == (('b', 'B', 'b'), ('A', 'a'))


@pytest.mark.parametrize('names', [[], ['one'], ['one', 'two', 'one two']])
def test_find_name_clashes_none(names: list[str]) -> None:
    assert find_name_clashes(names) == ()


def test_clash_text_one_line_per_group() -> None:
    assert clash_text((('Same', 'same'), ('X', 'x', 'X'))) == (
        'Two or more profiles have the same name. Upper and lower case count as the same.\n\n'
        'Same, same\nX, x, X\n\n'
        'Rename them and save again.'
    )


def test_no_tk_on_import() -> None:
    r = subprocess.run(
        [sys.executable, '-c', "import sys, profile_names; sys.exit('tkinter' in sys.modules)"],
        cwd=REPO / 'src',
        check=False,
    )
    assert r.returncode == 0
