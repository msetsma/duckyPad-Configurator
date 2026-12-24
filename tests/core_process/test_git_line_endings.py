"""The Git card on a clone with ``core.autocrlf=true`` (dpc-f0q): CRLF files, which Save writes again with LF."""

import os
from pathlib import Path

import pytest

from core_process.test_flush_close_transfer import Rig
from core_process.test_git import KEY, _git, _open, _publish, git_settings, other, rig
from dpconfig.service_layer import git_flow


__all__ = ['git_settings', 'other', 'rig']  # fixtures, used by name

EDIT = 'STRING edited'
LONG_AGO = 1_700_000_000


@pytest.fixture
def clone(rig: Rig, other: Path, tmp_path: Path) -> Path:
    """The folder as Save writes it, published, then cloned with CRLF files and open, after one Save of an edit."""
    rig.edit_first_key('STRING first')
    rig.ok({'name': 'save'})
    _git(rig.side.target, 'add', '--all')
    _git(rig.side.target, 'commit', '-m', 'Saved')
    _git(rig.side.target, 'push')
    _git(other, 'pull')
    _git(tmp_path, 'clone', '-c', 'core.autocrlf=true', 'remote.git', 'clone')
    folder = tmp_path / 'clone'
    assert b'\r\n' in (folder / KEY).read_bytes()
    # Git compares the content of files as new as its index, which would hide the bug right after a clone.
    for path in _git(folder, 'ls-files').splitlines():
        os.utime(folder / path, (LONG_AGO, LONG_AGO))
    _git(folder, 'update-index', '--refresh')
    _open(rig, folder, True)
    rig.edit_first_key(EDIT)
    rig.ok({'name': 'save'})
    assert len(_git(folder, 'status', '--porcelain').splitlines()) > 1  # Git itself lists the unchanged files too
    rig.asked.clear()
    return folder


def _undo_the_edit(rig: Rig, clone: Path) -> None:
    rig.edit_first_key(_git(clone, 'show', f'HEAD:{KEY}'))
    rig.ok({'name': 'save'})
    rig.asked.clear()


def _said(rig: Rig) -> list[str]:
    return [str(title) for _kind, title, _text in rig.asked]


def test_only_the_edited_file_counts_and_none_once_it_is_undone(rig: Rig, clone: Path) -> None:
    index = (clone / '.git' / 'index').read_bytes()
    assert rig.state()['git']['changed'] == 1
    _undo_the_edit(rig, clone)
    assert rig.state()['git']['changed'] == 0
    assert (clone / '.git' / 'index').read_bytes() == index


def test_commit_does_nothing_without_a_change_and_holds_the_edit_alone(rig: Rig, clone: Path) -> None:
    _undo_the_edit(rig, clone)
    head = _git(clone, 'rev-parse', 'HEAD')
    rig.ok({'name': 'git_commit', 'message': 'Nothing'})
    assert _git(clone, 'rev-parse', 'HEAD') == head
    rig.edit_first_key(EDIT)
    rig.ok({'name': 'save'})
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    assert _git(clone, 'show', '--format=', '--name-only', 'HEAD') == KEY
    assert 'Git says' not in _said(rig)


@pytest.mark.parametrize('safecrlf', ['false', 'true'])
def test_pull_replaces_a_file_that_differs_in_line_endings_only(
    rig: Rig, other: Path, clone: Path, safecrlf: str
) -> None:
    _git(clone, 'config', 'core.safecrlf', safecrlf)
    _undo_the_edit(rig, clone)
    _publish(other)
    rig.ok({'name': 'git_pull'})
    assert _said(rig) == [git_flow.PULL_TITLE]
    assert (clone / KEY).read_text(encoding='utf-8') == 'STRING from afar\n'


def test_pull_works_beside_an_edit_whose_commit_was_refused(rig: Rig, other: Path, clone: Path) -> None:
    """dpc-k5b."""
    hook = clone / '.git' / 'hooks' / 'pre-commit'
    hook.parent.mkdir(exist_ok=True)
    hook.write_text('#!/bin/sh\necho refused >&2; exit 1\n', encoding='utf-8', newline='')
    hook.chmod(0o755)
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    assert _said(rig)[-1] == 'Git says'
    (other / 'profile_info.txt').write_bytes((other / 'profile_info.txt').read_bytes() + b'\n')
    _git(other, 'commit', '--all', '-m', 'Afar')
    _git(other, 'push')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert _said(rig) == [git_flow.PULL_TITLE]
    assert _git(clone, 'log', '-1', '--format=%s') == 'Afar'
    assert _git(clone, 'diff', '--cached', '--name-only') == ''
    assert (clone / KEY).read_text(encoding='utf-8').strip() == EDIT


def test_a_staged_version_counts_when_the_file_on_disk_is_the_same(rig: Rig, clone: Path) -> None:
    _git(clone, 'add', KEY)
    (clone / KEY).write_bytes((clone / KEY).read_bytes().replace(b'\n', b'\r\n'))
    rig.ok({'name': 'git_refresh'})
    assert _git(clone, 'status', '--porcelain', KEY).startswith('MM')
    assert rig.state()['git']['changed'] == 1
