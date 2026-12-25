"""What ``SystemGit.commit`` does to the user's index (dpc-1kq), with real Git in temporary repositories."""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from core_process.git_time_limit import run_out_once_there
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


@pytest.mark.parametrize('break_commit', [_refusing_hook, _no_identity, _signing_fails])
def test_a_commit_that_fails_leaves_the_index_as_it_was(repo: Path, break_commit: Callable[[Path], None]) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    _write(repo / 'new.txt', 'untracked\n')
    _write(repo / 'planned.txt', 'intent to add\n')
    _git(repo, 'add', '--intent-to-add', 'planned.txt')
    break_commit(repo)
    _index(repo).chmod(0o444)
    before = (_index(repo).read_bytes(), _index(repo).stat().st_mode)
    with pytest.raises(GitError):
        SystemGit().commit(str(repo), 'Refused')
    assert (_index(repo).read_bytes(), _index(repo).stat().st_mode) == before
    assert not _index(repo).with_name('index.lock').exists()
    assert _git(repo, 'log', '--format=%s') == 'First'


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


@pytest.fixture
def another(repo: Path, tmp_path: Path) -> Path:
    """Another repository next to ``repo``, with an edit that is not committed and an untracked file."""
    del repo
    _git(tmp_path, 'init', 'another')
    folder = tmp_path / 'another'
    _write(folder / 'theirs.txt', 'one\n')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'Theirs')
    _write(folder / 'theirs.txt', 'two\n')
    _write(folder / 'untracked.txt', 'new\n')
    return folder


@pytest.mark.parametrize(
    ('command', 'status', 'commits'),
    [('git add -A && git commit -m Hook', '', 'Hook\nTheirs'), ('git clean -fdq', 'M theirs.txt', 'Theirs')],
)
def test_a_hook_can_work_in_another_repository(
    repo: Path, another: Path, command: str, status: str, commits: str
) -> None:
    _hook(repo, f'cd ../another; {command}', 'post-commit')
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'pads/key1.txt', 'mine\n')
    SystemGit().commit(str(repo / 'pads'), 'Pads')
    assert _git(repo, 'ls-files').split() == ['a.txt', 'b.txt', 'pads/key1.txt']
    assert _git(repo, 'show', ':a.txt') == 'staged'
    assert (another / 'theirs.txt').read_text(encoding='utf-8') == 'two\n'
    assert (_git(another, 'status', '--porcelain'), _git(another, 'log', '--format=%s')) == (status, commits)


def test_a_folder_opened_through_a_link_uses_its_own_repository(repo: Path, another: Path) -> None:
    link = another / 'link'
    if sys.platform == 'win32':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(repo / 'pads')], check=True, capture_output=True)
    else:
        link.symlink_to(repo / 'pads', target_is_directory=True)
    _refusing_hook(repo)
    _write(repo / 'pads/key1.txt', 'staged\n')
    _git(repo, 'add', '.')
    _write(repo / 'pads/key1.txt', 'later\n')
    before = [_index(folder).read_bytes() for folder in (repo, another)]
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(link), 'Refused')
    assert [_index(folder).read_bytes() for folder in (repo, another)] == before


@pytest.mark.parametrize('moment', ['add', 'commit'])
def test_what_another_git_stages_meanwhile_stays(repo: Path, monkeypatch: pytest.MonkeyPatch, moment: str) -> None:
    """Another Git stages ``a.txt`` just before the app's ``git add``, or just after its ``git commit`` failed."""
    _refusing_hook(repo)
    _write(repo / 'pads/key1.txt', 'mine\n')
    _write(repo / 'a.txt', 'theirs\n')
    run = git_cli._run

    def meanwhile(folder: str, *args: str, timeout: int = 60) -> str:
        if args[0] == moment == 'add':
            _git(repo, 'add', 'a.txt')
        try:
            return run(folder, *args, timeout=timeout)
        finally:
            if args[0] == moment == 'commit':
                _git(repo, 'add', 'a.txt')

    monkeypatch.setattr(git_cli, '_run', meanwhile)
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(repo / 'pads'), 'Refused')
    assert _git(repo, 'show', ':a.txt') == 'theirs'


@pytest.mark.parametrize(
    ('held', 'then', 'staged'),
    [('index.lock', 'free', 'staged'), ('index', 'free', 'staged'), ('index.lock', 'stage', 'theirs')],
)
def test_the_index_is_put_back_once_another_program_lets_go(
    repo: Path, monkeypatch: pytest.MonkeyPatch, held: str, then: str, staged: str
) -> None:
    """Another program holds the file when the commit has failed, and lets go while the app waits."""
    _refusing_hook(repo)
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    run, holders = git_cli._run, []

    def hold(folder: str, *args: str, timeout: int = 60) -> str:
        try:
            return run(folder, *args, timeout=timeout)
        finally:
            if args[0] == 'commit':
                holders.append((repo / '.git' / held).open('rb' if held == 'index' else 'xb'))

    def let_go(_seconds: float) -> None:
        holders[0].close()
        (repo / '.git/index.lock').unlink(missing_ok=True)
        if then == 'stage':
            _write(repo / 'a.txt', 'theirs\n')
            _git(repo, 'add', 'a.txt')

    monkeypatch.setattr(git_cli, '_run', hold)
    monkeypatch.setattr(git_cli, 'sleep', let_go)
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(repo), 'Refused')
    holders[0].close()
    assert _git(repo, 'show', ':a.txt') == staged


def test_an_index_git_cannot_open_for_a_moment_is_put_back(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _refusing_hook(repo)
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    run, calls = git_cli._run, []

    def fail_after_add(folder: str, *args: str, timeout: int = 60) -> str:
        calls.append(args[0])
        if calls[-2:] == ['add', 'ls-files']:
            raise GitError('index file open failed')
        return run(folder, *args, timeout=timeout)

    monkeypatch.setattr(git_cli, '_run', fail_after_add)
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(repo), 'Refused')
    assert _git(repo, 'show', ':a.txt') == 'staged'


def test_a_lock_that_stays_is_not_removed(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(repo / 'a.txt', 'two\n')
    lock = repo / '.git/index.lock'
    run = git_cli._run

    def fail_locked(folder: str, *args: str, timeout: int = 60) -> str:
        if args[0] == 'commit':
            lock.touch()
        return run(folder, *args, timeout=timeout)

    monkeypatch.setattr(git_cli, '_run', fail_locked)
    with pytest.raises(GitError, match=r'index\.lock'):
        SystemGit().commit(str(repo), 'Locked')
    assert lock.exists()


def test_an_index_that_cannot_be_read_is_a_git_error(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(path: Path) -> bytes:
        raise PermissionError(13, 'Access is denied', str(path))

    _write(repo / 'a.txt', 'two\n')
    monkeypatch.setattr(Path, 'read_bytes', refuse)
    with pytest.raises(GitError, match=r'cannot be read.*Access is denied'):
        SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'diff', '--cached', '--name-only') == ''


def test_an_add_that_fails_half_way_leaves_the_index_as_it_was(repo: Path) -> None:
    _git(repo, 'config', 'add.ignoreErrors', 'true')
    _git(repo, 'init', 'broken')  # Git cannot add a repository that has no commit
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    before = _index(repo).read_bytes()
    with pytest.raises(GitError, match='broken'):
        SystemGit().commit(str(repo), 'Half')
    assert _index(repo).read_bytes() == before


def test_a_failure_does_not_hide_a_change_of_the_same_size_in_the_second_of_staging(repo: Path) -> None:
    _git(repo, 'config', 'core.trustctime', 'false')  # else Git sees it by the other time of a file
    second = (1_700_000_000, 1_700_000_000)
    _write(repo / 'a.txt', 'two\n')
    os.utime(repo / 'a.txt', second)
    _git(repo, 'add', 'a.txt')
    os.utime(_index(repo), second)
    _write(repo / 'a.txt', 'six\n')
    os.utime(repo / 'a.txt', second)
    _refusing_hook(repo)
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(repo), 'Refused')
    assert _git(repo, 'status', '--porcelain') == 'MM a.txt'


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
    for folder in (repo, linked):
        _write(folder / 'a.txt', 'staged\n')
        _git(folder, 'add', 'a.txt')
        _write(folder / 'a.txt', 'later\n')
    _refusing_hook(repo)
    before = [_index(folder).read_bytes() for folder in (repo, linked)]
    with pytest.raises(GitError, match='refused'):
        SystemGit().commit(str(linked), 'Refused')
    assert [_index(folder).read_bytes() for folder in (repo, linked)] == before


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


def test_a_time_limit_after_the_commit_leaves_a_clean_status(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = tmp_path / 'started'
    _hook(repo, f'touch "{started.as_posix()}"; sleep 20', 'post-commit')
    _write(repo / 'a.txt', 'two\n')
    run_out_once_there(monkeypatch, started)
    with pytest.raises(GitError, match='longer than 3 seconds'):
        SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'log', '-1', '--format=%s') == 'Second'
    assert _git(repo, 'status', '--porcelain') == ''
