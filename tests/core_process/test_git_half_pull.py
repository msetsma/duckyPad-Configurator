"""Pulls that stop part way (dpc-k6a): the steps the message gives must work, and never touch the user's own changes."""

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from time import sleep

import pytest

from core_process import test_git, test_git_line_endings
from core_process.test_flush_close_transfer import Rig
from core_process.test_git import KEY, _git, _open, _publish, _script
from dpconfig.adapters import git_cli
from dpconfig.adapters.git_cli import SystemGit
from dpconfig.domain.domain_errors import GitError
from dpconfig.service_layer import git_flow


git_settings = test_git.git_settings
rig = test_git.rig
other = test_git.other
clone = test_git_line_endings.clone


def _stop_the_next_pull_half_way(monkeypatch: pytest.MonkeyPatch, after: Callable[[Path], object]) -> None:
    """The next merge ends with every file replaced but no commit, as when it is stopped just before its end."""
    merge = SystemGit.fast_forward

    def half(_self: SystemGit, folder: str, commit: str) -> None:
        monkeypatch.setattr(SystemGit, 'fast_forward', merge)
        _git(Path(folder), 'restore', f'--source={commit}', '--worktree', '--', ':/')
        after(Path(folder))
        raise GitError('unable to unlink')

    monkeypatch.setattr(SystemGit, 'fast_forward', half)


def _start_the_time_limit_when(monkeypatch: pytest.MonkeyPatch, limit: int, appears: Path) -> None:
    """On a busy computer Git can need longer than ``limit`` before it writes its first file."""
    wait = subprocess.Popen.wait

    def later(process: subprocess.Popen[bytes], timeout: float | None = None) -> int:
        while timeout == limit and not appears.exists() and process.poll() is None:
            sleep(0.05)
        return wait(process, timeout)

    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', limit)
    monkeypatch.setattr(subprocess.Popen, 'wait', later)


def _shown_command(said: str) -> str:
    return next(line for line in said.splitlines() if line.startswith('git '))


@pytest.mark.skipif(sys.platform != 'win32', reason='only Windows refuses to replace a file that is open')
def test_the_steps_after_a_pull_that_an_open_file_stopped(rig: Rig, other: Path) -> None:
    """The names come from the remote, so the shown command must not hold them: a shell runs what is in ``$(...)``."""
    target = rig.side.target
    for name in ('b gone.txt', 'c open.txt'):
        (target / name).write_text('old\n', encoding='utf-8')
    rig.ok({'name': 'git_commit', 'message': 'More'})
    rig.ok({'name': 'git_push'})
    _git(other, 'pull')
    for name in ('a $(touch MARK).txt', 'c open.txt'):
        (other / name).write_text('new\n', encoding='utf-8')
    (other / 'b gone.txt').unlink()
    _git(other, 'add', '--all')
    _publish(other)
    rig.asked.clear()
    with (target / 'c open.txt').open(encoding='utf-8'):
        rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    assert 'a $(touch MARK).txt\nb gone.txt (deleted)\n' in said
    shell = shutil.which('pwsh') or 'powershell'
    subprocess.run([shell, '-NoProfile', '-Command', _shown_command(said)], cwd=target, check=True, capture_output=True)
    rig.ok({'name': 'git_pull'})
    assert _git(target, 'status', '--porcelain') == ''
    assert rig.state()['git']['behind'] == 0
    assert not (target / 'MARK').exists()


@pytest.fixture
def subfolder(rig: Rig, other: Path, tmp_path: Path) -> Path:
    """The open profile folder, inside a larger repository."""
    shutil.copytree(other, other / 'pad', ignore=shutil.ignore_patterns('.git'))
    _git(other, 'add', '--all')
    _publish(other)
    _git(tmp_path, 'clone', 'remote.git', 'larger')
    folder = tmp_path / 'larger' / 'pad'
    _open(rig, folder, True)
    return folder


def test_the_shown_command_covers_files_outside_the_profile_folder(
    rig: Rig, other: Path, subfolder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (other / 'pad' / KEY).write_text('STRING inside\n', encoding='utf-8')
    (other / 'new outside.txt').write_text('new\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _publish(other, 'STRING outside\n')
    _stop_the_next_pull_half_way(monkeypatch, lambda _folder: None)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    subprocess.run(_shown_command(str(rig.asked[-1][2])).split(), cwd=subfolder, check=True, capture_output=True)
    rig.ok({'name': 'git_pull'})
    assert _git(subfolder, 'status', '--porcelain') == ''
    assert (subfolder / KEY).read_text(encoding='utf-8') == 'STRING inside\n'


def test_an_own_edit_outside_the_profile_folder_is_not_taken_for_the_pulls(
    rig: Rig, other: Path, subfolder: Path
) -> None:
    (other / 'pad' / KEY).write_text('STRING inside\n', encoding='utf-8')
    _publish(other, 'STRING outside\n')
    mine = subfolder.parent / KEY
    mine.write_text('STRING mine\n', encoding='utf-8')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    assert 'would be overwritten by merge' in said
    assert git_flow.HALF_PULLED_TEXT not in said
    assert mine.read_text(encoding='utf-8') == 'STRING mine\n'


@pytest.mark.parametrize('edited', ['before', 'during'])
def test_a_half_pull_beside_the_users_own_changes_shows_no_command(
    rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch, edited: str
) -> None:
    pulled = [f'new {number}.txt' for number in range(15)]
    for name in pulled:
        (other / name).write_text('new\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _publish(other)

    def edit(folder: Path) -> None:
        (folder / 'mine.txt').write_text('my edit\n', encoding='utf-8')

    if edited == 'before':
        edit(rig.side.target)
    _stop_the_next_pull_half_way(monkeypatch, edit)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    assert {KEY, *pulled} <= set(said.splitlines())
    assert git_flow.DISCARD_TEXT in said
    assert 'mine.txt' not in said
    assert 'git stash' not in said


def test_an_edit_made_while_git_refuses_a_pull_is_not_blamed_on_it(
    rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _publish(other)

    def refused(_self: SystemGit, folder: str, _commit: str) -> None:
        (Path(folder) / 'mine.txt').write_text('my edit\n', encoding='utf-8')
        raise GitError('refused')

    monkeypatch.setattr(SystemGit, 'fast_forward', refused)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert git_flow.HALF_PULLED_TEXT not in str(rig.asked[-1][2])


def test_a_pull_names_the_lock_file_a_stopped_git_left(rig: Rig, other: Path) -> None:
    _publish(other)
    lock = rig.side.target / '.git' / 'index.lock'
    lock.touch()
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert str(rig.asked[-1][2]).endswith(f'delete this file, then try again:\n{lock.resolve()}')
    lock.unlink()
    rig.ok({'name': 'git_pull'})
    assert _script(rig) == 'STRING from afar\n'


def test_the_steps_after_a_pull_past_the_time_limit(rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout filter that hangs stops the merge with one file replaced and, on Windows, Git's lock file left."""
    target = rig.side.target
    (other / 'a first.bin').write_text('new\n', encoding='utf-8')
    (other / 'b slow.slow').write_text('new\n', encoding='utf-8')
    (target / '.git' / 'info' / 'attributes').write_text('*.slow filter=slow\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _publish(other)
    _git(target, 'config', 'filter.slow.smudge', 'sleep 30')
    _start_the_time_limit_when(monkeypatch, 3, target / 'a first.bin')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    lock = (target / '.git' / 'index.lock').resolve()
    assert 'longer than 3 seconds' in said
    assert lock.exists() == (sys.platform == 'win32')  # elsewhere Git removes it when it is stopped
    if lock.exists():
        assert said.count('index.lock') == 1
        assert 'try again' not in said
        assert said.index(str(lock)) < said.index('git stash') < said.index('Press Pull')
        lock.unlink()
    subprocess.run(_shown_command(said).split(), cwd=target, check=True, capture_output=True)
    _git(target, 'config', 'filter.slow.smudge', 'cat')
    rig.ok({'name': 'git_pull'})
    assert rig.state()['git']['behind'] == 0


def test_a_lock_that_stops_the_line_endings_step_is_named_too(rig: Rig, other: Path, clone: Path) -> None:
    """dpc-f0q: a pull first runs ``git add`` for the files that differ in line endings only."""
    (other / 'new.txt').write_text('new\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _git(other, 'commit', '-m', 'Afar')
    _git(other, 'push')
    lock = clone / '.git' / 'index.lock'
    lock.touch()
    rig.ok({'name': 'git_pull'})
    assert str(rig.asked[-1][2]).endswith(f'delete this file, then try again:\n{lock.resolve()}')


@pytest.mark.skipif(sys.platform != 'win32', reason='only Windows refuses to replace a file that is open')
def test_a_file_with_other_line_endings_only_is_not_listed_as_replaced(rig: Rig, other: Path, clone: Path) -> None:
    same = 'profile_info.txt'
    (other / same).write_bytes((other / same).read_bytes() + b'\n')
    (other / 'a new.txt').write_text('new\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _git(other, 'commit', '-m', 'Afar')
    _git(other, 'push')
    assert same in _git(clone, 'ls-files', '--modified').splitlines()
    with (clone / same).open(encoding='utf-8'):
        rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    assert f'{git_flow.HALF_PULLED_TEXT}\na new.txt\n\n1.' in said
    assert git_flow.DISCARD_TEXT in said  # the clone also holds the user's own edit
