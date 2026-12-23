"""What ``SystemGit.commit`` does to the user's index (dpc-1kq), with real Git in temporary repositories."""

import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from core_process.test_flush_close_transfer import Rig
from core_process.test_git import KEY, _git, git_settings, other, rig
from dpconfig.adapters import git_cli
from dpconfig.adapters.git_cli import SystemGit
from dpconfig.domain.domain_errors import GitError


__all__ = ['git_settings', 'other', 'rig']  # fixtures, used by name


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='')


def _hook(repo: Path, body: str, name: str = 'pre-commit') -> None:
    hook = repo / '.git' / 'hooks' / name
    _write(hook, f'#!/bin/sh\n{body}\n')
    hook.chmod(0o755)


def _index(folder: Path) -> Path:
    return folder / _git(folder, 'rev-parse', '--git-path', 'index')


def _left(folder: Path) -> list[str]:
    """What the app's commit left next to the index; a killed Git can leave a ``next-index-<pid>.lock`` of its own."""
    names = [path.name for path in _index(folder).parent.iterdir()]
    return [name for name in names if name == 'index.lock' or name.startswith('duckypad-')]


@pytest.fixture
def repo(git_settings: None, tmp_path: Path) -> Path:
    """One commit that holds ``a.txt``, ``b.txt`` and ``pads/key1.txt``."""
    del git_settings
    folder = tmp_path / 'repo'
    folder.mkdir()
    _git(folder, 'init')
    for name in ('a.txt', 'b.txt', 'pads/key1.txt'):
        _write(folder / name, 'one\n')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'First')
    return folder


def _refusing_hook(repo: Path) -> None:
    _hook(repo, 'echo refused >&2; exit 1')


def _no_identity(repo: Path) -> None:
    _git(repo, 'config', '--global', '--unset', 'user.email')
    _git(repo, 'config', 'user.useConfigOnly', 'true')


def _signing_fails(repo: Path) -> None:
    _git(repo, 'config', 'commit.gpgsign', 'true')
    _git(repo, 'config', 'gpg.program', 'no-such-program')


def _slow_hook(repo: Path) -> None:
    _hook(repo, 'sleep 20')


@pytest.mark.parametrize('break_commit', [_refusing_hook, _no_identity, _signing_fails, _slow_hook])
def test_a_commit_that_fails_leaves_the_index_as_it_was(
    repo: Path, break_commit: Callable[[Path], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    _write(repo / 'new.txt', 'untracked\n')
    _write(repo / 'planned.txt', 'intent to add\n')
    _git(repo, 'add', '--intent-to-add', 'planned.txt')
    break_commit(repo)
    before = _index(repo).read_bytes()
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 3)
    with pytest.raises(GitError):
        SystemGit().commit(str(repo), 'Refused')
    assert _index(repo).read_bytes() == before
    assert _git(repo, 'log', '--format=%s') == 'First'
    assert _left(repo) == []


def test_the_commit_button_keeps_a_staged_version_when_there_is_nothing_to_commit(rig: Rig, other: Path) -> None:
    del other
    folder = rig.side.target
    committed = (folder / KEY).read_bytes()
    _write(folder / KEY, 'DELAY 7\n')
    _git(folder, 'add', KEY)
    (folder / KEY).write_bytes(committed)
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    kind, title, text = rig.asked[-1]
    assert (kind, title) == ('showerror', 'Git says')
    assert 'nothing to commit' in str(text)
    assert _git(folder, 'show', f':{KEY}') == 'DELAY 7'


def test_nothing_to_commit_keeps_a_staged_delete(repo: Path) -> None:
    _git(repo, 'rm', '--cached', 'a.txt')
    with pytest.raises(GitError, match='nothing to commit'):
        SystemGit().commit(str(repo), 'Nothing new')
    assert _git(repo, 'diff', '--cached', '--name-status') == 'D\ta.txt'


def test_files_that_differ_only_in_line_endings_do_not_block_a_pull(repo: Path, tmp_path: Path) -> None:
    _git(tmp_path, 'clone', '--bare', str(repo), 'remote.git')
    _git(tmp_path, 'clone', '-c', 'core.autocrlf=true', 'remote.git', 'mine')
    mine = tmp_path / 'mine'
    assert (mine / 'a.txt').read_bytes() == b'one\r\n'
    _write(mine / 'a.txt', 'one\n')  # as Save writes it
    assert _git(mine, 'status', '--porcelain') == 'M a.txt'
    _write(repo / 'a.txt', 'from afar\n')
    _git(repo, 'commit', '--all', '-m', 'Afar')
    _git(repo, 'push', str(tmp_path / 'remote.git'), 'main')
    with pytest.raises(GitError):
        SystemGit().commit(str(mine), 'Nothing new')
    assert _git(mine, 'status', '--porcelain') == ''
    SystemGit().fetch(str(mine))
    SystemGit().fast_forward(str(mine), 'origin/main')
    assert _git(mine, 'log', '-1', '--format=%s') == 'Afar'


def _plain_changes(repo: Path) -> None:
    (repo / 'b.txt').unlink()
    _write(repo / 'pads/key 2 é.txt', 'untracked\n')


def _staged_then_changed(repo: Path) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'newer text\n')


def _staged_skip_worktree(repo: Path) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _git(repo, 'update-index', '--skip-worktree', 'a.txt')
    _write(repo / 'a.txt', 'on disk\n')


def _staged_mode(repo: Path) -> None:
    _git(repo, 'config', 'core.filemode', 'false')
    _git(repo, 'update-index', '--chmod=+x', 'a.txt')
    _write(repo / 'a.txt', 'two\n')


def _hook_formats_and_stages(repo: Path) -> None:
    _write(repo / 'a.txt', 'two\n')
    _hook(repo, 'git diff --cached --name-only > seen.txt; echo formatted >> a.txt; git add a.txt seen.txt')


def _hook_changes_only_the_disk(repo: Path) -> None:
    _write(repo / 'a.txt', 'two\n')
    _hook(repo, 'echo formatted >> a.txt')


def _later_hook_stages(repo: Path) -> None:
    _write(repo / 'a.txt', 'two\n')
    _hook(repo, 'echo made > made.txt; git add made.txt', 'post-commit')


@pytest.mark.parametrize(
    'prepare',
    [
        _plain_changes,
        _staged_then_changed,
        _staged_skip_worktree,
        _staged_mode,
        _hook_formats_and_stages,
        _hook_changes_only_the_disk,
        _later_hook_stages,
    ],
)
@pytest.mark.parametrize('folder', ['.', 'pads'])
def test_a_commit_ends_as_git_add_and_git_commit_do(
    repo: Path, tmp_path: Path, prepare: Callable[[Path], None], folder: str
) -> None:
    """The same change committed by the app and by Git; in ``pads``, the change to ``a.txt`` stays out of the commit."""
    _write(repo / 'pads/key1.txt', 'mine\n')
    prepare(repo)
    plain = tmp_path / 'plain'
    shutil.copytree(repo, plain)
    SystemGit().commit(str(repo / folder), 'Second')
    _git(plain / folder, 'add', '--all', '--', '.')
    _git(plain / folder, 'commit', '-m', 'Second', '--', '.')
    for command in (('ls-tree', '-r', 'HEAD'), ('ls-files', '--stage', '-v'), ('status', '--porcelain')):
        assert _git(repo, *command) == _git(plain, *command)
    assert _git(repo, 'log', '--format=%s') == 'Second\nFirst'
    assert _left(repo) == []


def test_a_hook_that_works_in_another_repository_does_not_replace_the_index(repo: Path, tmp_path: Path) -> None:
    _git(tmp_path, 'init', 'another')
    another = tmp_path / 'another'
    _write(another / 'theirs.txt', 'one\n')
    _git(another, 'add', '.')
    _git(another, 'commit', '-m', 'Theirs')
    _hook(repo, 'cd ../another; echo two > theirs.txt; git add -A && git commit -m Hook', 'post-commit')
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'pads/key1.txt', 'mine\n')
    SystemGit().commit(str(repo / 'pads'), 'Pads')
    assert _git(repo, 'show', '--name-only', '--format=') == 'pads/key1.txt'
    assert _git(repo, 'ls-files').split() == ['a.txt', 'b.txt', 'pads/key1.txt']
    assert _git(repo, 'show', ':a.txt') == 'staged'
    assert _git(another, 'ls-files') == 'theirs.txt'
    assert (another / 'theirs.txt').read_text(encoding='utf-8') == 'two\n'


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows keeps the permissions of the folder a file was made in')
def test_a_commit_keeps_the_permissions_of_the_index(repo: Path) -> None:
    def icacls(*args: str) -> str:
        done = subprocess.run(['icacls', *args], cwd=repo / '.git', check=True, capture_output=True)
        return done.stdout.decode(errors='replace')

    icacls('.', '/grant', '*S-1-1-0:(OI)(CI)R')  # everyone may read, as in a folder that several accounts share
    before = icacls('index')
    _write(repo / 'a.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert icacls('index') == before


def test_a_change_of_the_same_size_in_the_second_of_staging_is_committed(repo: Path) -> None:
    _git(repo, 'config', 'core.trustctime', 'false')  # else Git sees it by the other time of a file
    second = (1_700_000_000, 1_700_000_000)
    for text in ('two\n', 'six\n'):
        _write(repo / 'a.txt', text)
        os.utime(repo / 'a.txt', second)
        if text == 'two\n':
            _git(repo, 'add', 'a.txt')
            os.utime(_index(repo), second)
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', 'HEAD:a.txt') == 'six'
    assert _git(repo, 'show', ':a.txt') == 'six'


def test_the_first_commit_of_a_repository(git_settings: None, tmp_path: Path) -> None:
    del git_settings
    _git(tmp_path, 'init', 'fresh')
    folder = tmp_path / 'fresh'
    _write(folder / 'a.txt', 'one\n')
    _refusing_hook(folder)
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(folder), 'First')
    assert not _index(folder).exists()
    (folder / '.git' / 'hooks' / 'pre-commit').unlink()
    SystemGit().commit(str(folder), 'First')
    assert _git(folder, 'ls-tree', '--name-only', 'HEAD') == 'a.txt'
    assert _git(folder, 'status', '--porcelain') == ''


def test_a_linked_worktree_uses_its_own_index(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / 'linked'
    _git(repo, 'worktree', 'add', '-b', 'side', str(linked))
    _write(repo / 'a.txt', 'staged in main\n')
    _git(repo, 'add', 'a.txt')
    main_index = _index(repo).read_bytes()
    _write(linked / 'b.txt', 'two\n')
    SystemGit().commit(str(linked), 'Side')
    assert _git(linked, 'status', '--porcelain') == ''
    assert _git(repo, 'log', '--format=%s', 'side') == 'Side\nFirst'
    assert _index(repo).read_bytes() == main_index
    assert _left(linked) == []


def test_a_locked_index_stops_the_commit_and_keeps_the_lock(repo: Path) -> None:
    _write(repo / 'a.txt', 'two\n')
    lock = repo / '.git' / 'index.lock'
    _write(lock, 'another git')
    before = _index(repo).read_bytes()
    with pytest.raises(GitError, match='index\\.lock'):
        SystemGit().commit(str(repo), 'Locked')
    assert lock.read_text(encoding='utf-8') == 'another git'
    assert _index(repo).read_bytes() == before
    assert _git(repo, 'log', '--format=%s') == 'First'


def test_nobody_else_can_stage_while_a_hook_runs(repo: Path) -> None:
    """The index is replaced after the hook, so a file staged meanwhile would be lost."""
    _hook(repo, 'unset GIT_INDEX_FILE; git add b.txt 2> seen; exit 0')
    _write(repo / 'a.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert 'index.lock' in (repo / 'seen').read_text(encoding='utf-8')


def test_a_git_stopped_after_it_committed_says_so_and_leaves_a_clean_status(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _hook(repo, ': > "$GIT_INDEX_FILE.lock"; sleep 20', 'post-commit')  # the lock a stopped Git can leave
    _write(repo / 'a.txt', 'two\n')
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 3)
    with pytest.raises(GitError, match='longer than 3 seconds'):
        SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'log', '-1', '--format=%s') == 'Second'
    assert _git(repo, 'status', '--porcelain') == ''
    assert _left(repo) == []


@pytest.mark.skipif(sys.platform != 'win32', reason='only Windows refuses to replace a file that is open')
def test_a_program_that_reads_the_index_for_a_moment_does_not_break_the_commit(repo: Path) -> None:
    ready = repo / '.git' / 'committed'
    _hook(repo, 'touch .git/committed', 'post-commit')
    _write(repo / 'a.txt', 'two\n')
    held = _index(repo).open('rb')

    def let_go() -> None:
        while not ready.exists():
            time.sleep(0.05)
        time.sleep(0.3)
        held.close()

    reader = threading.Thread(target=let_go)
    reader.start()
    SystemGit().commit(str(repo), 'Second')
    reader.join()
    assert _git(repo, 'status', '--porcelain') == ''


def test_a_file_git_cannot_add_to_a_new_repository_is_shown_in_gits_words(git_settings: None, tmp_path: Path) -> None:
    del git_settings
    _git(tmp_path, 'init', 'fresh')
    folder = tmp_path / 'fresh'
    _git(folder, 'config', 'core.autocrlf', 'true')
    _git(folder, 'config', 'core.safecrlf', 'true')
    _write(folder / 'a.txt', 'one\n')
    with pytest.raises(GitError, match='LF would be replaced by CRLF'):
        SystemGit().commit(str(folder), 'First')
