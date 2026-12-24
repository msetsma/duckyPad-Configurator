"""F5 through the core with real Git: the Git buttons on a folder that has a local bare repository as its remote."""

import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import Scenario, _side, _snapshot, _tree, _write
from core_process.test_pad_copies import PAD, _copy, _rig as _pad_rig
from dpconfig.adapters import git_cli
from dpconfig.adapters.git_cli import SystemGit
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_status import parse_status, parse_url, typed_text_lines, with_ignores, without_secrets
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE, PICK_COPY_TITLE
from dpconfig.service_layer import git_flow
from dpconfig.service_layer.deploy_flow import DEPLOY_TITLE
from dpconfig.service_layer.pad_copy_flow import COPY_ERROR_TITLE


KEY = 'profile_Coding/key1.txt'
CONFIG = ('user.name=Test', 'user.email=test@example.invalid', 'core.autocrlf=false', 'commit.gpgsign=false')
NO: dict[str, object] = {git_flow.PASSWORDS_TITLE: False, git_flow.PULL_TITLE: False}


def _open(rig: Rig, folder: Path, *answers: bool) -> None:
    """Open ``folder`` with ``answers`` in turn (the "made from" question)."""
    rig.peer.send({'type': 'cmd', 'id': 9000, 'command': {'name': 'open_folder', 'path': str(folder)}})
    left = iter(answers)
    while (message := rig.peer.recv())['type'] != 'reply':
        if message['type'] == 'question':
            rig.peer.answer(message['id'], next(left))
    assert message['ok'] is True


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(['git', *args], cwd=folder, check=True, capture_output=True, text=True, encoding='utf-8')
    return done.stdout.strip()


@pytest.fixture
def git_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Git with the test's own settings only."""
    for name in _git(tmp_path, 'rev-parse', '--local-env-vars').split():
        monkeypatch.delenv(name, raising=False)  # a Git hook sets GIT_DIR: the tests would write to that repository
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(tmp_path / 'gitconfig'))
    settings = [setting.split('=') for setting in CONFIG]
    for name, value in (*settings, ('init.defaultBranch', 'main')):
        _git(tmp_path, 'config', '--global', name, value)


@pytest.fixture
def rig(git_settings: None, tmp_path: Path, make_peer: Callable[..., Peer]) -> Rig:
    """A folder open as a Pro's, with no repository."""
    del git_settings
    side = _side(tmp_path, 'core', Scenario(tree=_tree('pro_typical'), steps=(), answers=(), order=()))
    peer = make_peer(build=_build(side, []))
    peer.hello()
    opened = Rig(side, peer)
    opened.open()
    return opened


@pytest.fixture
def other(rig: Rig, tmp_path: Path) -> Path:
    """The open folder committed and published; a second clone, as on another computer."""
    _git(tmp_path, 'init', '--bare', 'remote.git')
    rig.ok({'name': 'git_init'})
    _git(rig.side.target, 'remote', 'add', 'origin', str(tmp_path / 'remote.git'))
    rig.ok({'name': 'git_commit', 'message': 'First'})
    rig.ok({'name': 'git_push'})
    _git(tmp_path, 'clone', 'remote.git', 'other')
    return tmp_path / 'other'


def _publish(other: Path, text: str = 'STRING from afar\n') -> None:
    (other / KEY).write_text(text, encoding='utf-8', newline='')
    _git(other, 'commit', '--all', '-m', 'Afar')
    _git(other, 'push')


def _script(rig: Rig) -> str:
    return (rig.side.target / KEY).read_text(encoding='utf-8')


def test_create_commit_and_publish(rig: Rig, other: Path) -> None:
    view = rig.state()['git']
    assert (view['repo'], view['branch'], view['upstream'], view['changed']) == (True, 'main', 'origin/main', 0)
    assert view['remote_name'] == 'remote'
    assert view['last_commit'].endswith('First')
    assert (other / KEY).is_file()
    assert not list(other.rglob('*.dsb'))


def test_commit_saves_first_and_warns_about_typed_text(rig: Rig, other: Path) -> None:
    del other
    rig.edit_first_key('STRING hunter2')
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    assert rig.state()['git']['last_commit'].endswith('Mine')
    assert rig.state()['git']['ahead'] == 1
    assert 'hunter2' in _script(rig)
    titles = [title for _kind, title, _text in rig.asked]
    assert (titles[0], titles[-1]) == (git_flow.UNSAVED_TITLE, git_flow.PASSWORDS_TITLE)
    assert f'{KEY}, line 1' in str(rig.asked[-1][2])
    assert 'hunter2' not in str(rig.asked[-1][2])


def test_no_at_the_password_warning_commits_nothing(rig: Rig, other: Path) -> None:
    del other
    (rig.side.target / KEY).write_text('STRING hunter2\n', encoding='utf-8')
    rig.ok({'name': 'git_commit', 'message': 'Mine'}, NO)
    assert rig.state()['git']['last_commit'].endswith('First')
    assert rig.state()['git']['changed'] == 1


def test_commit_leaves_the_rest_of_a_larger_repository_alone(rig: Rig) -> None:
    parent = rig.side.target.parent
    _git(parent, 'init')
    (parent / 'staged.txt').write_text('mine', encoding='utf-8')
    _git(parent, 'add', 'staged.txt')
    rig.ok({'name': 'git_commit', 'message': 'Pads'})
    assert 'staged.txt' not in _git(parent, 'ls-tree', '-r', '--name-only', 'HEAD')
    assert _git(parent, 'diff', '--cached', '--name-only') == 'staged.txt'


def test_pull_shows_the_files_and_the_model_then_reloads(rig: Rig, other: Path) -> None:
    _publish(other)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    ((_kind, title, text),) = rig.asked
    assert title == git_flow.PULL_TITLE
    assert KEY in str(text)
    assert 'duckyPad Pro' in str(text)
    assert _script(rig) == 'STRING from afar\n'
    state = rig.state()
    assert (state['git']['behind'], state['unsaved'], state['editable']) == (0, False, True)
    rig.ok({'name': 'select_key', 'slot': 0})
    assert 'from afar' in str(rig.state()['key_editor'])


def _key_names(rig: Rig) -> list[object]:
    return [key['name'] for key in rig.state()['profile']['keys'] if key]


def _mixed_2020_folder(rig: Rig, tmp_path: Path) -> Path:
    """A 2020's tree with a remote and a second clone (``mixed-other``), open as a 2020."""
    folder = tmp_path / 'mixed'
    _write(folder, _tree('dp20_typical'))
    (tmp_path / 'mixed-remote.git').mkdir()
    _git(tmp_path / 'mixed-remote.git', 'init', '--bare')
    _git(folder, 'init')
    _git(folder, 'add', '--all')
    _git(folder, 'commit', '-m', 'First')
    _git(folder, 'remote', 'add', 'origin', str(tmp_path / 'mixed-remote.git'))
    _git(folder, 'push', '--set-upstream', 'origin', 'main')
    _git(tmp_path, 'clone', 'mixed-remote.git', 'mixed-other')
    _open(rig, folder, False)  # made from a 2020
    return folder


def test_a_2020_folder_pulls_as_a_2020_with_every_key_in_its_place(rig: Rig, tmp_path: Path) -> None:
    _mixed_2020_folder(rig, tmp_path)
    before = _key_names(rig)
    assert len(before) == 15
    (tmp_path / 'mixed-other' / 'profile_Default/key4.txt').write_text('STRING afar\n', encoding='utf-8')
    _git(tmp_path / 'mixed-other', 'commit', '--all', '-m', 'Afar')
    _git(tmp_path / 'mixed-other', 'push')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert 'opens again as duckyPad 2020' in str(rig.asked[0][2])
    assert _key_names(rig) == before
    assert rig.state()['device_model'] == 'dp20'


def test_a_pull_of_a_pros_files_into_a_2020_folder_is_refused_and_locks_the_editor(rig: Rig, tmp_path: Path) -> None:
    """dpc-ig6, dpc-7yv: pulled files with key 20 are a Pro's; the 2020 folder does not load them, so no Save drops them."""
    _mixed_2020_folder(rig, tmp_path)
    other = tmp_path / 'mixed-other' / 'profile_Default'
    with (other / 'config.txt').open('a', encoding='utf-8') as config:
        config.write('z20 Corner\n')
    (other / 'key20.txt').write_text('STRING pro\n', encoding='utf-8')
    _git(tmp_path / 'mixed-other', 'add', '--all')
    _git(tmp_path / 'mixed-other', 'commit', '-m', 'Pro files')
    _git(tmp_path / 'mixed-other', 'push')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    kinds = [(kind, title) for kind, title, _ in rig.asked]
    assert ('showwarning', git_flow.RELOAD_TITLE) in kinds
    refusal = next(str(text) for kind, _, text in rig.asked if kind == 'showerror')
    assert 'for a duckyPad Pro, not a duckyPad 2020' in refusal
    assert rig.state()['editable'] is False


def test_cancel_pulls_nothing(rig: Rig, other: Path) -> None:
    before = _script(rig)
    _publish(other)
    rig.edit_first_key('STRING unsaved')
    rig.ok({'name': 'git_pull'}, NO)
    assert _script(rig) == before
    assert rig.state()['unsaved'] is True
    assert rig.state()['git']['behind'] == 1


def test_git_refuses_to_replace_an_uncommitted_file(rig: Rig, other: Path) -> None:
    _publish(other)
    (rig.side.target / KEY).write_text('STRING local\n', encoding='utf-8')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert 'not committed' in str(rig.asked[0][2])
    assert rig.asked[-1][:2] == ('showerror', 'Git says')
    assert _script(rig) == 'STRING local\n'


def test_new_commits_on_both_sides_are_left_to_git(rig: Rig, other: Path) -> None:
    _publish(other)
    (rig.side.target / KEY).write_text('STRING local\n', encoding='utf-8')
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    rig.asked.clear()
    rig.ok({'name': 'git_push'})
    assert rig.asked[-1][:2] == ('showerror', 'Git says')
    rig.ok({'name': 'git_pull'})
    assert rig.asked[-1][:2] == ('showwarning', git_flow.DIVERGED_TITLE)
    assert _script(rig) == 'STRING local\n'


def test_a_pulled_folder_that_does_not_load_turns_editing_off(rig: Rig, other: Path) -> None:
    listing = other / 'profile_info.txt'
    listing.unlink()
    listing.mkdir()
    (listing / 'keep').write_text('', encoding='utf-8')
    _git(other, 'add', '--all')
    _git(other, 'commit', '-m', 'Broken')
    _git(other, 'push')
    rig.ok({'name': 'git_pull'})
    assert rig.asked[-1][:2] == ('showwarning', git_flow.RELOAD_TITLE)
    assert rig.state()['editable'] is False


@pytest.mark.parametrize(
    ('url', 'name'),
    [
        ('https://github.com/me/pads.git', ('me/pads', True)),
        ('https://token@github.com/me/pads', ('me/pads', True)),
        ('git@github.com:me/pads.git', ('me/pads', True)),
        ('ssh://git@github.com/me/pads.git', ('me/pads', True)),
        ('https://user:secret@example.com/x/pads.git', ('pads', False)),
        ('https://ghp_SECRET@example.com', ('example.com', False)),
        ('https://github.com/me/pads?t=SECRET', ('me/pads', True)),
        ('https://notgithub.com/me/pads.git', ('pads', False)),
        ('C:\\repos\\pads.git', ('pads', False)),
    ],
)
def test_the_remote_name_never_shows_credentials(url: str, name: tuple[str, bool]) -> None:
    assert parse_url(url) == name


def test_status_text() -> None:
    entry = '1 .M N... 100644 100644 100644 aa bb profile_My Pad/key1.txt'
    output = f'# branch.oid aa\0# branch.head (detached)\0# branch.ab +2 -3\0{entry}\0? new file.txt\0'
    status = parse_status(output, '/r')
    assert (status.branch, status.ahead, status.behind) == (None, 2, 3)
    assert status.changed == ('new file.txt', 'profile_My Pad/key1.txt')
    unborn = parse_status('# branch.oid (initial)\0# branch.head main\0', '/r')
    assert replace(unborn, root='') == replace(unborn, root='', has_commits=False, branch='main')


def test_typed_text_and_ignores() -> None:
    script = 'REM hi\n  STRINGLN x\nDELAY 5\nDEFINE PW y\n'
    assert typed_text_lines({'key1.txt': script}) == ('key1.txt, line 2', 'key1.txt, line 4')
    assert with_ignores('*.dsb') == '*.dsb\nstate_dpp.sps\n'
    assert with_ignores(with_ignores('')) == with_ignores('')


def _stash_conflict(rig: Rig) -> None:
    folder = rig.side.target
    (folder / KEY).write_text('STRING stashed\n', encoding='utf-8')
    _git(folder, 'stash')
    (folder / KEY).write_text('STRING committed\n', encoding='utf-8')
    _git(folder, 'commit', '--all', '-m', 'Mine')
    subprocess.run(['git', 'stash', 'pop'], cwd=folder, check=False, capture_output=True)


def test_commit_refuses_merge_conflicts_and_leaves_them(rig: Rig, other: Path) -> None:
    del other
    _stash_conflict(rig)
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Markers'})
    assert rig.asked == [('showerror', 'Git says', git_flow.CONFLICTS_TEXT)]
    view = rig.state()['git']
    assert view['conflicts'] is True
    assert view['last_commit'].endswith('Mine')


def test_a_clone_of_an_empty_remote_is_not_published_yet(rig: Rig, tmp_path: Path) -> None:
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'empty.git')
    _git(tmp_path, 'clone', 'empty.git', 'clone')
    (tmp_path / 'clone' / '.git').rename(folder / '.git')
    rig.ok({'name': 'git_commit', 'message': 'First'})
    view = rig.state()['git']
    assert (view['upstream'], view['remote_name']) == (None, 'empty')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert rig.asked == [('showerror', 'Git says', git_flow.NO_UPSTREAM_TEXT)]
    rig.ok({'name': 'git_push'})
    assert rig.state()['git']['upstream'] == 'origin/main'


def test_a_folder_its_repository_ignores_is_not_shown_as_committed(rig: Rig) -> None:
    parent = rig.side.target.parent
    _git(parent, 'init')
    (parent / '.gitignore').write_text('*\n', encoding='utf-8')
    rig.ok({'name': 'git_refresh'})
    view = rig.state()['git']
    assert view['repo'] is False
    assert 'Git has no files in this folder' in view['error']


def test_opening_a_folder_never_runs_a_program_its_repository_names(rig: Rig, other: Path, tmp_path: Path) -> None:
    del other
    ran = tmp_path / 'ran'
    _git(rig.side.target, 'config', 'core.fsmonitor', f'touch "{ran.as_posix()}"; false')
    _git(rig.side.target, 'config', 'log.showSignature', 'true')
    rig.ok({'name': 'git_refresh'})
    assert rig.state()['git']['repo'] is True
    assert not ran.exists()


def test_a_git_that_takes_too_long_is_stopped_with_all_it_started(
    rig: Rig, other: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del other
    late = tmp_path / 'late'
    hook = rig.side.target / '.git' / 'hooks' / 'pre-commit'
    hook.write_text(f'#!/bin/sh\nsleep 4\ntouch "{late.as_posix()}"\n', encoding='utf-8', newline='')
    hook.chmod(0o755)
    (rig.side.target / KEY).write_text('DELAY 1\n', encoding='utf-8')
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 2)
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Slow'})
    assert 'longer than 2 seconds' in str(rig.asked[-1][2])
    time.sleep(3)
    assert not late.exists()
    assert _git(rig.side.target, 'log', '-1', '--format=%s') == 'First'


def test_pull_merges_only_what_it_listed(rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _publish(other)
    incoming = SystemGit.incoming

    def then_more_arrives(git: SystemGit, folder: str, commit: str) -> tuple[str, ...]:
        files = incoming(git, folder, commit)
        _publish(other, 'STRING later\n')
        git.fetch(folder)
        return files

    monkeypatch.setattr(SystemGit, 'incoming', then_more_arrives)
    rig.ok({'name': 'git_pull'})
    assert _script(rig) == 'STRING from afar\n'
    assert rig.state()['git']['behind'] == 1


def test_a_pull_that_stops_half_way_loads_the_files_it_replaced(
    rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _publish(other)

    def half(_git: SystemGit, folder: str, _commit: str) -> None:
        (Path(folder) / KEY).write_text('STRING half\n', encoding='utf-8')
        raise GitError('unable to unlink')

    monkeypatch.setattr(SystemGit, 'fast_forward', half)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert git_flow.PARTLY_TEXT in str(rig.asked[-1][2])
    rig.ok({'name': 'select_key', 'slot': 0})
    assert 'half' in str(rig.state()['key_editor'])


@pytest.mark.skipif(sys.platform != 'win32', reason='only Windows refuses to replace a file that is open')
def test_the_way_out_of_a_pull_that_an_open_file_stopped(rig: Rig, other: Path) -> None:
    """Real Git stops half way; the command in the message makes Pull work and keeps the user's own changes."""
    target = rig.side.target
    for name in ('b gone.txt', 'c open.txt', 'd changed.txt', 'mine.txt'):
        (target / name).write_text('old\n', encoding='utf-8')
    rig.ok({'name': 'git_commit', 'message': 'More'})
    rig.ok({'name': 'git_push'})
    _git(other, 'pull')
    (other / 'a added.txt').write_text('new\n', encoding='utf-8')
    (other / 'b gone.txt').unlink()
    for name in ('c open.txt', 'd changed.txt'):
        (other / name).write_text('new\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _publish(other)
    (target / 'mine.txt').write_text('my edit\n', encoding='utf-8')
    rig.asked.clear()
    with (target / 'c open.txt').open(encoding='utf-8'):
        rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    assert git_flow.PARTLY_TEXT in said
    command = said.splitlines()[-1]
    assert 'mine.txt' not in command
    subprocess.run(command, check=True, capture_output=True)
    rig.ok({'name': 'git_pull'})
    assert rig.state()['git']['behind'] == 0
    assert (target / 'c open.txt').read_text(encoding='utf-8') == 'new\n'
    assert not (target / 'b gone.txt').exists()
    assert (target / 'mine.txt').read_text(encoding='utf-8') == 'my edit\n'


def test_a_pull_names_the_lock_file_a_stopped_git_left(rig: Rig, other: Path) -> None:
    _publish(other)
    lock = rig.side.target / '.git' / 'index.lock'
    lock.touch()
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert str(rig.asked[-1][2]).endswith(f'delete this file, then try again:\n\n{lock.resolve()}')
    assert lock.exists()
    lock.unlink()
    rig.ok({'name': 'git_pull'})
    assert _script(rig) == 'STRING from afar\n'


def test_a_pull_past_the_time_limit_names_the_lock_file(rig: Rig, other: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout filter that hangs stops the merge while Git holds its lock."""
    (other / '.gitattributes').write_text('*.txt filter=slow\n', encoding='utf-8')
    _git(other, 'add', '--all')
    _publish(other)
    _git(rig.side.target, 'config', 'filter.slow.smudge', 'sleep 30')
    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', 3)
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    said = str(rig.asked[-1][2])
    lock = (rig.side.target / '.git' / 'index.lock').resolve()
    assert 'longer than 3 seconds' in said
    assert lock.exists() == (sys.platform == 'win32')  # elsewhere Git removes it when it is stopped
    assert (str(lock) in said) == lock.exists()


def test_pull_warns_about_unsaved_edits_and_forgets_the_undo_steps(rig: Rig, other: Path) -> None:
    _publish(other)
    rig.edit_first_key('STRING unsaved')
    rig.ok({'name': 'rename_profile', 'new_name': 'Before'})
    rig.ok({'name': 'undo'})
    assert rig.state()['history'] == {'undo': 'edit script', 'redo': 'rename profile'}
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert 'unsaved edits in the app will be lost' in str(rig.asked[0][2])
    assert rig.state()['history'] == {'undo': None, 'redo': None}


def test_a_pad_copy_shows_what_deploy_and_rename_wrote_and_follows_its_pad_json(
    rig: Rig, tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    del rig  # only its Git settings
    (tmp_path / 'pad').mkdir()
    pad = _pad_rig(tmp_path / 'pad', make_peer)
    pad.ok({'name': 'connect'})
    folder = _copy(pad)
    _git(tmp_path, 'init', '--bare', 'pads.git')
    pad.ok({'name': 'git_init'})
    _git(folder, 'remote', 'add', 'origin', str(tmp_path / 'pads.git'))
    pad.ok({'name': 'git_commit', 'message': 'First'})
    pad.ok({'name': 'git_push'})
    pad.edit_first_key('DELAY 7')
    pad.ok({'name': 'deploy'})
    assert pad.state()['git']['changed'] == 2  # the script and pad.json
    pad.ok({'name': 'git_commit', 'message': 'Deployed'})
    pad.ok({'name': 'rename_pad_copy', 'pad_name': 'Desk'})
    assert pad.state()['git']['changed'] == 1
    pad.ok({'name': 'git_commit', 'message': 'Named'})
    pad.ok({'name': 'git_push'})

    _git(tmp_path, 'clone', 'pads.git', 'pads-other')
    record = tmp_path / 'pads-other' / 'pad.json'
    text = record.read_text(encoding='utf-8')
    record.write_text(text.replace('"model": "pro"', '"model": "2020"'), encoding='utf-8')
    assert record.read_text(encoding='utf-8') != text
    _git(tmp_path / 'pads-other', 'commit', '--all', '-m', 'Other model')
    _git(tmp_path / 'pads-other', 'push')
    pad.asked.clear()
    pad.ok({'name': 'git_pull'})
    assert 'the model its pad.json names' in str(pad.asked[0][2])
    refusal = str(pad.asked[1][2])  # dpc-7yv: the Pro's files stay a Pro's, and pad.json is what to fix
    assert ('duckyPad Pro' in refusal, 'pad.json' in refusal) == (True, True)
    assert pad.asked[2][:2] == ('showwarning', git_flow.RELOAD_TITLE)
    assert pad.state()['device_model'] == 'pro'
    assert pad.state()['pad_copies'][0]['model'] == '2020'

    record.write_text('not a record', encoding='utf-8')
    _git(tmp_path / 'pads-other', 'commit', '--all', '-m', 'Broken')
    _git(tmp_path / 'pads-other', 'push')
    pad.ok({'name': 'git_pull'})
    assert pad.asked[-1][:2] == ('showwarning', git_flow.RELOAD_TITLE)
    pad.asked.clear()
    pad.ok({'name': 'deploy'})
    ((kind, title, text),) = pad.asked
    assert (kind, title) == ('showerror', DEPLOY_TITLE)
    assert 'did not load' in str(text)


LISTING = 'profile_info.txt'


def _break_listing(folder: Path) -> None:
    (folder / LISTING).unlink()
    (folder / LISTING).mkdir()
    (folder / LISTING / 'keep').write_text('', encoding='utf-8')


def _break_record(folder: Path) -> None:
    record = folder / 'pad.json'
    text = record.read_text(encoding='utf-8')
    record.write_text(f'<<<<<<< HEAD\n{text}=======\n{text}>>>>>>> afar\n', encoding='utf-8', newline='')


def _remove_record(folder: Path) -> None:
    (folder / 'pad.json').unlink()


def _pull_damage(pad: Rig, folder: Path, tmp_path: Path, damage: Callable[[Path], None]) -> None:
    """Publish the open copy in ``folder``, then pull a commit made elsewhere that does ``damage`` to it."""
    _git(tmp_path, 'init', '--bare', 'pads.git')
    pad.ok({'name': 'git_init'})
    _git(folder, 'remote', 'add', 'origin', str(tmp_path / 'pads.git'))
    pad.ok({'name': 'git_commit', 'message': 'First'})
    pad.ok({'name': 'git_push'})
    other = tmp_path / 'pads-other'
    _git(tmp_path, 'clone', 'pads.git', other.name)
    damage(other)
    _git(other, 'add', '--all')
    _git(other, 'commit', '-m', 'Broken')
    _git(other, 'push')
    pad.ok({'name': 'git_pull'})
    assert pad.asked[-1][:2] == ('showwarning', git_flow.RELOAD_TITLE)


@pytest.mark.parametrize(('damage', 'named'), [(_break_listing, LISTING), (_break_record, 'pad.json')])
def test_after_a_pull_that_breaks_the_open_copy_deploy_and_connect_say_why_and_write_nothing(
    rig: Rig, tmp_path: Path, make_peer: Callable[..., Peer], damage: Callable[[Path], None], named: str
) -> None:
    del rig  # only its Git settings
    (tmp_path / 'pad').mkdir()
    pad = _pad_rig(tmp_path / 'pad', make_peer)
    pad.ok({'name': 'connect'})
    pad.edit_first_key('DELAY 8')
    pad.ok({'name': 'save'})
    folder = _copy(pad)
    _pull_damage(pad, folder, tmp_path, damage)
    on_pad, on_disk = _snapshot(pad.side.target), _snapshot(folder)

    pad.asked.clear()
    pad.ok({'name': 'deploy'})
    ((kind, title, text),) = pad.asked
    assert (kind, title) == ('showerror', DEPLOY_TITLE)
    assert 'did not load' in str(text)

    pad.asked.clear()
    pad.ok({'name': 'connect'})
    ((kind, title, text),) = pad.asked
    assert (kind, title) == ('showerror', COPY_ERROR_TITLE)
    assert str(folder / named) in str(text)
    assert pad.state()['editable'] is False
    assert (_snapshot(pad.side.target), _snapshot(folder)) == (on_pad, on_disk)

    _git(folder, 'checkout', 'HEAD~1', '--', '.')  # the user repairs the files
    if (folder / LISTING).is_dir():
        shutil.rmtree(folder / LISTING)
        _git(folder, 'checkout', 'HEAD~1', '--', LISTING)
    pad.asked.clear()
    pad.ok({'name': 'connect'})
    assert pad.asked == []
    state = pad.state()
    assert (state['editable'], state['history']['undo']) == (True, None)
    pad.edit_first_key('DELAY 9')
    pad.ok({'name': 'deploy'})
    assert b'DELAY 9' in (pad.side.target / KEY).read_bytes()


@pytest.mark.parametrize('damage', [_break_record, _remove_record])
def test_after_a_pull_that_breaks_the_record_of_an_unlinked_copy_connect_stops_and_offers_it_once_repaired(
    rig: Rig, tmp_path: Path, make_peer: Callable[..., Peer], damage: Callable[[Path], None]
) -> None:
    del rig  # only its Git settings
    (tmp_path / 'pad').mkdir()
    pad = _pad_rig(tmp_path / 'pad', make_peer)
    pad.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    folder = _copy(pad, 'new-1')
    _pull_damage(pad, folder, tmp_path, damage)
    before = _snapshot(folder)

    pad.asked.clear()
    pad.ok({'name': 'connect'})
    ((kind, title, text),) = pad.asked
    assert (kind, title) == ('showerror', COPY_ERROR_TITLE)
    assert str(folder / 'pad.json') in str(text)
    assert not _copy(pad).exists()
    assert _snapshot(folder) == before

    _git(folder, 'checkout', 'HEAD~1', '--', 'pad.json')  # the user repairs it
    pad.ok({'name': 'connect'}, {PICK_COPY_TITLE: 0, DIFF_TITLE: 1})  # this copy, and keep it
    state = pad.state()
    assert (state['editable'], state['pad_copy']['pad_name'], state['pad_copy']['folder']) == (True, 'Desk', PAD)


@pytest.mark.parametrize(
    ('said', 'shown'),
    [
        ("Password for 'https://ghp_SECRET@github.com': no", "Password for 'https://github.com': no"),
        ("'https://user:pa/SECRET@x.y/p': rejected", "'https://x.y/p': rejected"),
        ('https://x.y/p?private_token=SECRET&a=1 ended', 'https://x.y/p?private_token=...&a=1 ended'),
        ('https://x.y/p?sig=SECRET#access_token=SECRET', 'https://x.y/p?sig=...'),
        ('visit https://github.com/orgs/me/sso?authorization_request=A1', None),
    ],
)
def test_text_from_git_never_holds_a_login_but_keeps_sign_in_links(said: str, shown: str | None) -> None:
    assert without_secrets(said) == (shown or said)


def test_a_login_in_what_git_prints_never_reaches_the_page(rig: Rig, other: Path) -> None:
    del other
    hook = rig.side.target / '.git' / 'hooks' / 'pre-commit'
    hook.write_text('#!/bin/sh\necho "no https://ghp_SECRET@x.y/p" >&2\nexit 1\n', encoding='utf-8', newline='')
    hook.chmod(0o755)
    (rig.side.target / KEY).write_text('DELAY 1\n', encoding='utf-8')
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Refused'})
    assert rig.asked[-1] == ('showerror', 'Git says', 'no https://x.y/p')


def test_publish_goes_to_the_remote_the_branch_tracks(rig: Rig, other: Path, tmp_path: Path) -> None:
    del other
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'private.git')
    _git(folder, 'remote', 'add', 'my/private', str(tmp_path / 'private.git'))
    _git(folder, 'push', '--set-upstream', 'my/private', 'HEAD')
    _git(folder, 'config', 'fetch.prune', 'true')
    _git(tmp_path / 'private.git', 'update-ref', '-d', 'refs/heads/main')
    rig.ok({'name': 'git_pull'})
    view = rig.state()['git']
    assert (view['upstream'], view['remote_name']) == (None, 'private')
    (folder / KEY).write_text('DELAY 1\n', encoding='utf-8')
    rig.ok({'name': 'git_commit', 'message': 'Secret'})
    rig.asked.clear()
    rig.ok({'name': 'git_push'})
    assert 'my/private (private)' in str(rig.asked[0][2])
    assert _git(tmp_path / 'private.git', 'log', '-1', '--format=%s', 'main') == 'Secret'
    assert _git(tmp_path / 'remote.git', 'log', '-1', '--format=%s', 'main') == 'First'


def test_a_clone_made_before_the_first_push_elsewhere_can_still_pull(rig: Rig, other: Path, tmp_path: Path) -> None:
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'late.git')
    _git(tmp_path, 'clone', 'late.git', 'late')
    (tmp_path / 'mine').mkdir()
    (folder / '.git').rename(tmp_path / 'mine' / '.git')
    (tmp_path / 'late' / '.git').rename(folder / '.git')
    _git(other, 'push', str(tmp_path / 'late.git'), 'main')
    rig.ok({'name': 'git_commit', 'message': 'Mine'})
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert rig.state()['git']['behind'] == 1
    assert rig.asked[-1][0] == 'showwarning'


@pytest.mark.parametrize('setting', ['branch.secret.remote', 'branch.secret.pushRemote', 'remote.pushDefault'])
def test_publish_asks_git_which_remote_a_branch_pushes_to(rig: Rig, other: Path, tmp_path: Path, setting: str) -> None:
    del other
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'private.git')
    # "team" is the start of "team/x", and only its push URL names the private repository.
    _git(folder, 'remote', 'add', 'team', str(tmp_path / 'remote.git'))
    _git(folder, 'remote', 'add', 'team/x', str(tmp_path / 'remote.git'))
    _git(folder, 'remote', 'set-url', '--push', 'team/x', str(tmp_path / 'private.git'))
    _git(folder, 'switch', '--create', 'secret')
    _git(folder, 'config', setting, 'team/x')
    rig.ok({'name': 'git_refresh'})
    assert rig.state()['git']['remote_name'] == 'private'
    rig.asked.clear()
    rig.ok({'name': 'git_push'})
    assert 'secret is not on team/x (private) yet' in str(rig.asked[0][2])
    assert _git(tmp_path / 'private.git', 'log', '-1', '--format=%s', 'secret') == 'First'
    assert 'secret' not in _git(tmp_path / 'remote.git', 'branch', '--list')


@pytest.mark.parametrize('setting', ['branch.secret.remote', 'branch.secret.pushRemote', 'remote.pushDefault'])
def test_publish_goes_to_a_push_remote_given_as_a_url(rig: Rig, other: Path, tmp_path: Path, setting: str) -> None:
    del other
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'private.git')
    _git(folder, 'switch', '--create', 'secret')
    _git(folder, 'config', setting, (tmp_path / 'private.git').as_uri())
    rig.asked.clear()
    rig.ok({'name': 'git_push'})
    assert '(private) yet' in str(rig.asked[0][2])
    assert _git(tmp_path / 'private.git', 'log', '-1', '--format=%s', 'secret') == 'First'
    assert 'secret' not in _git(tmp_path / 'remote.git', 'branch', '--list')


def test_the_publish_question_hides_a_token_in_a_push_url(rig: Rig, other: Path) -> None:
    del other
    folder = rig.side.target
    _git(folder, 'switch', '--create', 'secret')
    _git(folder, 'config', 'remote.pushDefault', 'https://me:SECRET@example.invalid/x/pads.git')
    rig.asked.clear()
    rig.ok({'name': 'git_push'}, {'Publish this branch?': False})
    assert 'https://example.invalid/x/pads.git (pads)' in str(rig.asked[0][2])


def test_the_publish_question_names_every_push_url(rig: Rig, other: Path, tmp_path: Path) -> None:
    del other
    folder = rig.side.target
    _git(tmp_path, 'init', '--bare', 'private.git')
    for name in ('private.git', 'remote.git'):
        _git(folder, 'remote', 'set-url', '--add', '--push', 'origin', str(tmp_path / name))
    _git(folder, 'switch', '--create', 'secret')
    rig.asked.clear()
    rig.ok({'name': 'git_push'})
    assert 'origin (private and remote)' in str(rig.asked[0][2])


def test_a_pull_counts_as_a_load_so_the_page_drops_its_old_text(rig: Rig, other: Path) -> None:
    before = rig.state()
    (other / 'user_header.txt').write_text('REM afar\n', encoding='utf-8', newline='')
    _git(other, 'add', '--all')
    _publish(other)
    rig.ok({'name': 'git_pull'})
    after = rig.state()
    assert (after['root_path'], after['loads']) == (before['root_path'], before['loads'] + 1)
    assert 'REM afar' in after['user_header']
