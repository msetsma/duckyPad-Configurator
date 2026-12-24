"""``SystemGit.status`` starts few Git programs, each a slow start on Windows, and still says what Git says (dpc-g8v)."""

from pathlib import Path

import pytest

from core_process.test_git import _git, git_settings
from core_process.test_git_commit import repo
from dpconfig.adapters import git_cli
from dpconfig.adapters.git_cli import SystemGit


__all__ = ['git_settings', 'repo']  # fixtures, used by name


def _commands(repo: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The Git command of each program one ``status`` starts."""
    run, commands = git_cli._run, []

    def note(folder: str, *args: str, timeout: int = 60) -> str:
        commands.append(next(arg for arg in args if not arg.startswith('-')))
        return run(folder, *args, timeout=timeout)

    with monkeypatch.context() as patch:
        patch.setattr(git_cli, '_run', note)
        SystemGit().status(str(repo))
    return commands


def test_the_contents_are_compared_only_when_a_file_looks_modified(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _git(repo, 'remote', 'add', 'origin', '/pads.git')
    assert _commands(repo, monkeypatch) == ['rev-parse', 'status', 'ls-files', 'remote', 'for-each-ref', 'log']
    (repo / 'new.txt').write_text('new\n', encoding='utf-8')
    assert 'diff' not in _commands(repo, monkeypatch)
    (repo / 'a.txt').write_text('two\n', encoding='utf-8')
    assert 'diff' in _commands(repo, monkeypatch)


def test_the_push_addresses_are_the_ones_git_gives(repo: Path) -> None:
    _git(repo, 'config', 'url.ssh://short/.insteadOf', 'https://long/')
    _git(repo, 'remote', 'add', 'plain', 'https://long/pads.git')
    _git(repo, 'config', 'remote.plain.partialclonefilter', 'blob:none')  # Git marks the fetch line with it
    _git(repo, 'remote', 'add', 'several', 'https://example.invalid/fetch.git')
    for address in ('https://example.invalid/one.git', 'https://example.invalid/with space (push)'):
        _git(repo, 'remote', 'set-url', '--add', '--push', 'several', address)
    _git(repo, 'config', 'remote.push-only.pushurl', 'https://example.invalid/push.git')
    _git(repo, 'config', 'remote.no-address.fetch', '+refs/heads/*:refs/remotes/no-address/*')
    names = _git(repo, 'remote').splitlines()
    assert set(names) == {'plain', 'several', 'push-only', 'no-address'}
    for name in names:
        _git(repo, 'config', 'remote.pushDefault', name)
        status = SystemGit().status(str(repo))
        assert status is not None
        expected = _git(repo, 'remote', 'get-url', '--push', '--all', name).splitlines()
        assert (status.remote, status.remote_urls) == (name, tuple(expected))
