"""F5 through the core with real Git: the Git buttons on a folder that has a local bare repository as its remote."""

import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import Scenario, _side, _tree, _write
from dpconfig.domain.git_status import parse_status, parse_url, typed_text_lines, with_ignores
from dpconfig.service_layer import git_flow


KEY = 'profile_Coding/key1.txt'
CONFIG = ('user.name=Test', 'user.email=test@example.invalid', 'core.autocrlf=false', 'commit.gpgsign=false')
NO: dict[str, object] = {git_flow.PASSWORDS_TITLE: False, git_flow.PULL_TITLE: False}


def _open(rig: Rig, folder: Path, *answers: bool) -> None:
    """Open ``folder`` with ``answers`` in turn: its two model questions have no title to tell them apart."""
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
def rig(tmp_path: Path, make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch) -> Rig:
    """A folder open as a Pro's, with no repository."""
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(tmp_path / 'gitconfig'))
    settings = [setting.split('=') for setting in CONFIG]
    for name, value in (*settings, ('init.defaultBranch', 'main')):
        _git(tmp_path, 'config', '--global', name, value)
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


def test_a_2020_folder_open_for_a_pro_pulls_with_every_key_in_its_place(rig: Rig, tmp_path: Path) -> None:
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
    _open(rig, folder, False, True)  # made from a 2020, used on a Pro
    before = _key_names(rig)
    assert len(before) == 15
    (tmp_path / 'mixed-other' / 'profile_Default/key4.txt').write_text('STRING afar\n', encoding='utf-8')
    _git(tmp_path / 'mixed-other', 'commit', '--all', '-m', 'Afar')
    _git(tmp_path / 'mixed-other', 'push')
    rig.asked.clear()
    rig.ok({'name': 'git_pull'})
    assert 'opens again as duckyPad 2020' in str(rig.asked[0][2])
    assert _key_names(rig) == before
    assert rig.state()['device_model'] == 'pro'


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
