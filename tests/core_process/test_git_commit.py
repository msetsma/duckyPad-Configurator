"""What ``SystemGit.commit`` does to the user's own staging (dpc-1kq), with real Git in temporary repositories."""

from collections.abc import Callable
from pathlib import Path

import pytest

from core_process.test_flush_close_transfer import Rig
from core_process.test_git import KEY, _git, git_settings, other, rig
from dpconfig.adapters import git_cli
from dpconfig.adapters.git_cli import SystemGit
from dpconfig.domain.domain_errors import GitError


__all__ = ['git_settings', 'other', 'rig']  # fixtures, used by name

SHOW_STAGED = 'git diff --cached --name-only'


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
    """One commit that holds ``a.txt`` and ``b.txt``."""
    del git_settings
    folder = tmp_path / 'repo'
    folder.mkdir()
    _git(folder, 'init')
    _write(folder / 'a.txt', 'one\n')
    _write(folder / 'b.txt', 'one\n')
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
    _write(repo / 'b.txt', 'not staged\n')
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


@pytest.mark.parametrize('on_disk', ['one\n', 'later\n', None])
def test_a_version_that_is_only_staged_is_never_replaced(repo: Path, on_disk: str | None) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    if on_disk is None:
        (repo / 'a.txt').unlink()
    else:
        _write(repo / 'a.txt', on_disk)
    _write(repo / 'b.txt', 'two\n')
    before = _index(repo).read_bytes()
    with pytest.raises(GitError, match='a\\.txt'):
        SystemGit().commit(str(repo), 'Replaces it')
    assert _index(repo).read_bytes() == before
    assert _git(repo, 'show', ':a.txt') == 'staged'
    assert _git(repo, 'log', '--format=%s') == 'First'


def test_the_commit_button_names_the_staged_file_and_keeps_it(rig: Rig, other: Path) -> None:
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
    assert KEY in str(text)
    assert _git(folder, 'show', f':{KEY}') == 'DELAY 7'
    assert rig.state()['git']['last_commit'].endswith('First')


def test_nothing_to_commit_leaves_the_staged_content_as_it_was(repo: Path) -> None:
    before = _git(repo, 'ls-files', '--stage')
    with pytest.raises(GitError, match='nothing to commit'):
        SystemGit().commit(str(repo), 'Empty')
    assert _git(repo, 'ls-files', '--stage') == before


def test_a_commit_takes_staged_changed_new_and_deleted_files(repo: Path) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    (repo / 'b.txt').unlink()
    _write(repo / 'new.txt', 'untracked\n')
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', '--name-status', '--format=') == 'M\ta.txt\nD\tb.txt\nA\tnew.txt'
    assert _git(repo, 'status', '--porcelain') == ''
    assert _left(repo) == []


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


def test_a_subfolder_commits_alone_and_its_hook_sees_only_that(repo: Path) -> None:
    pads = repo / 'pads'
    _write(pads / 'key1.txt', 'mine\n')
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'later\n')
    _hook(repo, f'{SHOW_STAGED} > seen')
    SystemGit().commit(str(pads), 'Pads')
    assert (repo / 'seen').read_text(encoding='utf-8').split() == ['pads/key1.txt']
    assert _git(repo, 'show', '--name-only', '--format=') == 'pads/key1.txt'
    assert _git(repo, 'diff', '--cached', '--name-only') == 'a.txt'
    assert _git(repo, 'show', ':a.txt') == 'staged'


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


def test_a_hook_that_formats_and_stages_does_not_block_the_next_commit(repo: Path) -> None:
    _hook(repo, 'echo formatted >> a.txt; git add a.txt')
    _write(repo / 'a.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', 'HEAD:a.txt') == 'two\nformatted'
    assert _git(repo, 'status', '--porcelain') == ''
    _write(repo / 'a.txt', 'three\n')
    SystemGit().commit(str(repo), 'Third')
    assert _git(repo, 'log', '-1', '--format=%s') == 'Third'


def test_a_git_stopped_after_it_committed_leaves_a_clean_status(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _hook(repo, 'sleep 20', 'post-commit')
    _write(repo / 'a.txt', 'two\n')
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 3)
    with pytest.raises(GitError, match='longer than 3 seconds'):
        SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'log', '-1', '--format=%s') == 'Second'
    assert _git(repo, 'status', '--porcelain') == ''
    assert _left(repo) == []


def test_nobody_else_can_stage_while_a_hook_runs(repo: Path) -> None:
    """The index is published after the hook, so a file staged meanwhile would be lost."""
    _hook(repo, 'unset GIT_INDEX_FILE; git add b.txt 2> seen; exit 0')
    _write(repo / 'a.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert 'index.lock' in (repo / 'seen').read_text(encoding='utf-8')


def _rewrite_with_lf(repo: Path) -> None:
    """``a.txt`` checked out with CRLF, then written with LF: the same text to Git, but listed as modified."""
    _git(repo, 'config', 'core.autocrlf', 'true')
    (repo / 'a.txt').unlink()
    _git(repo, 'checkout', 'a.txt')
    assert (repo / 'a.txt').read_bytes() == b'one\r\n'
    _write(repo / 'a.txt', 'one\n')


def test_files_that_differ_only_in_line_endings_do_not_block_commit_or_pull(repo: Path, tmp_path: Path) -> None:
    _git(tmp_path, 'clone', '--bare', str(repo), 'remote.git')
    _git(tmp_path, 'clone', 'remote.git', 'mine')
    mine = tmp_path / 'mine'
    _rewrite_with_lf(mine)
    _write(repo / 'a.txt', 'from afar\n')
    _git(repo, 'commit', '--all', '-m', 'Afar')
    _git(repo, 'push', str(tmp_path / 'remote.git'), 'main')
    git = SystemGit()
    git.fetch(str(mine))
    status = git.status(str(mine))
    assert status is not None
    assert status.changed == ('a.txt',)
    with pytest.raises(GitError):
        git.commit(str(mine), 'Nothing new')
    status = git.status(str(mine))
    assert status is not None
    assert status.changed == ()
    git.fast_forward(str(mine), 'origin/main')
    assert _git(mine, 'log', '-1', '--format=%s') == 'Afar'


def test_nothing_to_commit_keeps_what_is_staged_outside_the_folder(repo: Path) -> None:
    pads = repo / 'pads'
    _write(pads / 'key1.txt', 'mine\n')
    SystemGit().commit(str(pads), 'Pads')
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'one\n')
    with pytest.raises(GitError):
        SystemGit().commit(str(pads), 'Nothing new')
    assert _git(repo, 'show', ':a.txt') == 'staged'


def test_nothing_to_commit_keeps_a_staged_delete(repo: Path) -> None:
    _git(repo, 'rm', '--cached', 'a.txt')
    before = _index(repo).read_bytes()
    with pytest.raises(GitError):
        SystemGit().commit(str(repo), 'Nothing new')
    assert _index(repo).read_bytes() == before


def test_a_staged_file_that_differs_only_in_line_endings_is_committed(repo: Path) -> None:
    _git(repo, 'config', 'core.autocrlf', 'true')
    _write(repo / 'a.txt', 'two\n')
    _git(repo, 'add', 'a.txt')
    _write(repo / 'a.txt', 'two\r\n')
    assert _git(repo, 'status', '--porcelain') == 'MM a.txt'
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', 'HEAD:a.txt') == 'two'
    assert _git(repo, 'status', '--porcelain') == ''


def _advice(folder: Path) -> str:
    """The Git command the refusal gives, after checking that it says where to run it."""
    with pytest.raises(GitError) as refused:
        SystemGit().commit(str(folder), 'Refused')
    text = str(refused.value)
    assert str(folder) in text
    commands = [part for part in text.split('"')[1::2] if part.startswith('git reset')]
    assert len(commands) == 1
    return commands[0]


def test_the_command_in_the_refusal_works_as_written(repo: Path) -> None:
    pads = repo / 'my pads'
    for number in range(12):
        _write(pads / f'key {number}.txt', 'staged\n')
    _git(repo, 'add', '.')
    for number in range(12):
        _write(pads / f'key {number}.txt', 'on disk\n')
    _git(pads, *_advice(pads).split()[1:])
    SystemGit().commit(str(pads), 'Pads')
    assert _git(repo, 'show', 'HEAD:my pads/key 11.txt') == 'on disk'


def test_the_advice_never_undoes_a_commit_the_app_did_not_finish(repo: Path) -> None:
    """The app was killed during a hook: Git committed, but the index still holds the version before."""
    old = _index(repo).read_bytes()
    _write(repo / 'a.txt', 'second\n')  # another length: Git may not see a change of the same size in the same second
    _git(repo, 'commit', '--all', '-m', 'Second')
    _index(repo).write_bytes(old)
    with pytest.raises(GitError) as refused:
        SystemGit().commit(str(repo), 'Refused')
    assert 'Commit the staged version' not in str(refused.value)
    assert 'older than the last commit' in str(refused.value)
    _git(repo, *_advice(repo).split()[1:])
    assert _git(repo, 'status', '--porcelain') == ''
    assert _git(repo, 'show', 'HEAD:a.txt') == 'second'


def test_a_commit_keeps_a_staged_version_git_does_not_compare_with_the_disk(repo: Path) -> None:
    _write(repo / 'a.txt', 'staged\n')
    _git(repo, 'add', 'a.txt')
    _git(repo, 'update-index', '--skip-worktree', 'a.txt')
    _write(repo / 'a.txt', 'on disk\n')
    _write(repo / 'b.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', '--name-only', '--format=') == 'b.txt'
    assert _git(repo, 'show', ':a.txt') == 'staged'


@pytest.mark.parametrize('changed', ['a.txt', 'b.txt'])
def test_a_commit_keeps_a_staged_mode(repo: Path, changed: str) -> None:
    _git(repo, 'config', 'core.filemode', 'false')
    _write(repo / changed, 'two\n')
    _git(repo, 'add', '.')
    _git(repo, 'update-index', '--chmod=+x', 'a.txt')
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'ls-files', '--stage', 'a.txt').startswith('100755')


def test_a_new_file_that_a_hook_commits_is_not_listed_as_changed(repo: Path) -> None:
    _hook(repo, 'echo made > made.txt; git add made.txt')
    _write(repo / 'a.txt', 'two\n')
    SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'show', 'HEAD:made.txt') == 'made'
    assert _git(repo, 'status', '--porcelain') == ''


def test_a_lock_left_by_a_stopped_git_does_not_hide_the_time_limit(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _hook(repo, ': > "$GIT_INDEX_FILE.lock"; sleep 20', 'post-commit')
    _write(repo / 'a.txt', 'two\n')
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 3)
    with pytest.raises(GitError, match='longer than 3 seconds'):
        SystemGit().commit(str(repo), 'Second')
    assert _git(repo, 'log', '-1', '--format=%s') == 'Second'
    assert _git(repo, 'status', '--porcelain') == ''
    assert _left(repo) == []
