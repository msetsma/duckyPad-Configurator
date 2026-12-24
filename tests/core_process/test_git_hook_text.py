"""Typed text that a hook adds to a commit (dpc-ck1), with real hooks: Git runs them with ``sh`` on every OS."""

import sys
from pathlib import Path

import pytest

from core_process.git_time_limit import run_out_once_there
from core_process.test_flush_close_transfer import Rig
from core_process.test_git import KEY, _git, git_settings, other, rig
from core_process.test_git_commit import _hook, _write
from dpconfig.adapters.git_cli import SystemGit
from dpconfig.domain.domain_errors import GitError
from dpconfig.service_layer import git_flow


__all__ = ['git_settings', 'other', 'rig']  # fixtures, used by name

NOTE = 'profile_Coding/note.txt'
ADD_SECRET = f'echo "STRING hunter2" >> {KEY}; git add {KEY}'


@pytest.fixture
def folder(rig: Rig, other: Path) -> Path:
    """The open folder, committed and published, with an edit that types nothing."""
    del other
    _write(rig.side.target / KEY, 'DELAY 5\n')
    _git(rig.side.target, 'commit', '--all', '-m', 'Base')
    _write(rig.side.target / NOTE, 'mine\n')
    rig.asked.clear()
    return rig.side.target


def _commit(rig: Rig) -> list[str]:
    """Commit, and the text of each warning about text the user was not shown."""
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    return [str(text) for _kind, title, text in rig.asked if title == git_flow.UNSEEN_TITLE]


def test_text_a_hook_adds_is_named_before_a_push(rig: Rig, folder: Path) -> None:
    _hook(folder, ADD_SECRET)
    (text,) = _commit(rig)
    assert f'{KEY}, line 2' in text
    assert git_flow.NOT_PUSHED_TEXT in text
    assert 'hunter2' not in text
    assert [title for _kind, title, _text in rig.asked] == [git_flow.UNSEEN_TITLE]
    assert _git(folder, 'show', f'HEAD:{KEY}') == 'DELAY 5\nSTRING hunter2'
    assert rig.state()['git']['ahead'] == 2


def test_only_the_lines_that_were_not_listed_are_named(rig: Rig, folder: Path) -> None:
    _write(folder / KEY, 'STRING hello\n')
    _hook(folder, ADD_SECRET)
    (text,) = _commit(rig)
    assert f'{KEY}, line 2' in text
    assert f'{KEY}, line 1' not in text


def test_a_line_added_inside_a_text_block_is_named(rig: Rig, folder: Path) -> None:
    _write(folder / KEY, 'STRING_BLOCK\nhello\nEND_STRING\n')
    _hook(folder, f"printf 'STRING_BLOCK\\nhello\\nhunter2\\nEND_STRING\\n' > {KEY}; git add {KEY}")
    (text,) = _commit(rig)
    assert f'{KEY}, line 3' in text
    assert f'{KEY}, line 1' not in text


@pytest.mark.parametrize(
    'body',
    [
        'exit 0',
        f'echo formatted >> {NOTE}; git add {NOTE}',
        f"printf 'REM made by a hook\\n\\n  STRING hello\\nDELAY 5\\n' > {KEY}; git add {KEY}",
        f'echo "STRING hunter2" >> {KEY}',
    ],
    ids=['nothing', 'another file', 'a comment above the text', 'only the disk'],
)
@pytest.mark.parametrize('autocrlf', ['false', 'true'])
def test_a_hook_that_commits_no_new_text_says_nothing(rig: Rig, folder: Path, body: str, autocrlf: str) -> None:
    _git(folder, 'config', 'core.autocrlf', autocrlf)
    _write(folder / KEY, 'STRING hello\r\nDELAY 5\r\n' if autocrlf == 'true' else 'STRING hello\nDELAY 5\n')
    _hook(folder, body)
    assert _commit(rig) == []
    assert [title for _kind, title, _text in rig.asked] == [git_flow.PASSWORDS_TITLE]
    assert rig.state()['git']['last_commit'].endswith('Mine')


def test_text_of_an_earlier_commit_is_not_named(rig: Rig, folder: Path) -> None:
    _write(folder / KEY, 'STRING old\n')
    _git(folder, 'commit', '--all', '-m', 'Earlier')
    _hook(folder, f"printf 'DELAY 1\\nSTRING old\\n' > {KEY}; git add {KEY}")
    assert _commit(rig) == []


@pytest.mark.parametrize(
    ('before', 'now'),
    [
        (b'DELAY 1\n', b'STRING caf\xe9\n'),
        (b'DELAY 1\n', b'STRING caf\xe9\nSTRING \xc3\xbcber\n'),
        (b'STRING \x81\n', b'STRING hello\n'),
    ],
    ids=['cp1252', 'cp1252 and UTF-8 lines', 'a byte cp1252 lacks in the version before'],
)
def test_the_encoding_of_an_old_script_is_not_new_text(rig: Rig, folder: Path, before: bytes, now: bytes) -> None:
    (folder / KEY).write_bytes(before)
    _git(folder, 'commit', '--all', '-m', 'Before')
    (folder / KEY).write_bytes(now)
    assert _commit(rig) == []


def test_the_first_commit_in_a_larger_repository(rig: Rig) -> None:
    parent = rig.side.target.parent
    _git(parent, 'init')
    path = f'{rig.side.target.name}/{KEY}'
    _hook(parent, f'echo "STRING hunter2" > {path}; git add {path}')
    (text,) = _commit(rig)
    assert f'{path}, line 1' in text


def test_names_and_text_do_not_depend_on_the_users_git_config(rig: Rig, folder: Path) -> None:
    for name, value in (
        ('diff.external', 'false'),
        ('diff.noprefix', 'true'),
        ('diff.mnemonicPrefix', 'true'),
        ('diff.suppressBlankEmpty', 'true'),
        ('diff.pads.textconv', 'false'),
        ('color.ui', 'always'),
    ):
        _git(folder, 'config', name, value)
    _write(folder / '.gitattributes', '*.txt diff=pads\n')
    names = ['profile_My \u00e9/key1.txt', *([] if sys.platform == 'win32' else ['profile_a"b\\c/key1.txt'])]
    made = [
        f"mkdir -p '{Path(name).parent.as_posix()}'; printf '\\n\\n++ b/x\\nSTRING hunter2\\n' > '{name}'"
        for name in names
    ]
    _hook(folder, '; '.join((*made, 'git add .')))
    (text,) = _commit(rig)
    assert [row for row in text.splitlines() if ', line ' in row] == [f'{name}, line 4' for name in sorted(names)]


def test_a_commit_made_before_the_time_limit_is_checked_too(
    rig: Rig, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = tmp_path / 'started'
    _hook(folder, ADD_SECRET)
    _hook(folder, f'touch "{started.as_posix()}"; sleep 20', 'post-commit')
    run_out_once_there(monkeypatch, started)
    (text,) = _commit(rig)
    assert f'{KEY}, line 2' in text
    assert rig.asked[-1][:2] == ('showerror', 'Git says')


def test_a_check_that_fails_says_that_the_commit_was_made(
    rig: Rig, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object) -> None:
        raise GitError('broken pack')

    monkeypatch.setattr(SystemGit, 'committed_scripts', refuse)
    (text,) = _commit(rig)
    assert text == f'{git_flow.UNCHECKED_TEXT}\n\nbroken pack'
    assert 'Git says' not in [title for _kind, title, _text in rig.asked]
    assert _git(folder, 'log', '-1', '--format=%s') == 'Mine'
