import os
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.domain.git_rules import GitRepoKind
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState


def _git(root: Path, *args: str) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    for key in (
        'GIT_DIR',
        'GIT_WORK_TREE',
        'GIT_INDEX_FILE',
        'GIT_COMMON_DIR',
        'GIT_OBJECT_DIRECTORY',
        'GIT_ALTERNATE_OBJECT_DIRECTORIES',
        'GIT_PREFIX',
        'GIT_SUPER_PREFIX',
    ):
        env.pop(key, None)
    result = subprocess.run(
        ['git', '-C', str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding='utf-8',
        env=env,
        timeout=15,
    )
    return result.stdout.strip()


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        return build_core(writer, app, Adapters.real(AppConfig.from_env({})))

    client = Peer(build=build)
    try:
        client.hello()
        yield client
    finally:
        client.close()


def _command(peer: Peer, name: str, answers: Sequence[bool] = (), **fields: object) -> dict[str, Any]:
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': name, **fields}})
    remaining = list(answers)
    questions = []
    state = {}
    while True:
        message = peer.recv()
        if message['type'] == 'question':
            assert remaining, message
            questions.append(message)
            peer.answer(message['id'], remaining.pop(0))
        if message['type'] == 'state':
            state = message
        if message['type'] == 'reply':
            assert message['ok'], message
            assert not remaining
            return {**state, 'questions': questions}


def _profile(folder: Path, name: str) -> Path:
    path = folder / f'profile_{name}'
    path.mkdir(parents=True)
    text_io.write_text(path / 'config.txt', 'z1 Test\n')
    text_io.write_text(path / 'key1.txt', 'STRING private\n')
    return path


def test_missing_git(tmp_path: Path) -> None:
    assert SystemGit(git_bin='/nonexistent/git').inspect(str(tmp_path)).kind == GitRepoKind.UNAVAILABLE


def test_init_cancel_commit_and_save_edits(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'my profiles'
    profile = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    assert _command(peer, 'git_refresh')['git'] is None
    opened = _command(peer, 'open_folder', [True, True], path=str(folder))
    assert opened['git']['kind'] == 'not_repo'
    assert _command(peer, 'git_init')['git']['unborn']
    (profile / 'key1.dsb').write_bytes(b'compiled')
    (profile / 'state_dpp.sps').write_bytes(b'state')
    _git(folder, 'add', '-f', 'profile_Desk/key1.dsb', 'profile_Desk/state_dpp.sps')
    cancelled = _command(peer, 'git_commit', [False], message='first')
    (warning,) = cancelled['questions']
    assert warning['title'] == 'Possible typed passwords in scripts'
    assert 'private' not in str(warning) and 'profile_Desk/key1.txt:1' in warning['message']
    assert cancelled['git']['unborn']
    result = _command(peer, 'git_commit', [True], message='  first  ')
    assert result['git']['last_commit'].endswith(' first')
    assert result['git']['dirty_count'] == 0
    assert _git(folder, 'ls-files').splitlines() == [
        '.gitignore',
        'profile_Desk/config.txt',
        'profile_Desk/key1.txt',
        'profile_info.txt',
    ]
    _command(peer, 'store_header', text='STRING changed\n')
    assert _command(peer, 'git_commit', [False], message='header')['unsaved']
    saved = _command(peer, 'git_commit', [True, True, True], message='header')
    assert saved['questions'][0]['buttons']['yes'] == 'Save and commit'
    assert not saved['unsaved'] and saved['git']['dirty_count'] == 0
    assert 'STRING changed' in _git(folder, 'show', 'HEAD:user_header.txt')
    assert '.dsb' not in _git(folder, 'ls-files')
    _command(peer, 'remove_profile', [True])
    removed = _command(peer, 'git_commit', [True, True, True], message='remove desk')
    assert removed['questions'][0]['buttons']['yes'] == 'Save and commit'
    assert removed['questions'][1]['title'] == 'Delete profiles?'
    assert removed['questions'][2]['kind'] == 'save_preview'
    assert removed['git']['dirty_count'] == 0
    assert 'profile_Desk/config.txt' not in _git(folder, 'ls-files').splitlines()


def test_push_pull_sync_and_protected_deletions(peer: Peer, tmp_path: Path) -> None:
    remote = tmp_path / 'remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(remote))
    local = tmp_path / 'first'
    other = tmp_path / 'second'
    _git(tmp_path, 'clone', str(remote), str(local))
    folder = local / 'pads' / 'desk'
    keep = _profile(folder, 'Keep')
    _profile(folder, 'Remove')
    text_io.write_text(folder / 'profile_info.txt', '1 Keep\n2 Remove\n')
    text_io.write_text(keep / 'key3.txt', 'REM orphan\n')
    git = SystemGit()
    git.commit(str(local), 'initial', git.inspect(str(local)).changed_files)
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    opened = _command(peer, 'open_folder', [True, True], path=str(folder))
    assert opened['profile_names'] == ['Keep', 'Remove']
    assert opened['git']['upstream'] == 'origin/main'
    text_io.write_text(keep / 'key1.txt', 'DELAY 20\n')
    assert _command(peer, 'git_commit', message='new key')['git']['ahead'] == 1
    assert _command(peer, 'git_push')['git']['ahead'] == 0
    text_io.write_text(keep / 'key1.txt', 'DELAY 30\n')
    dirty = _command(peer, 'git_pull', [True])
    assert dirty['questions'][0]['kind'] == 'showerror'
    assert dirty['git']['dirty_count'] == 1
    assert _command(peer, 'git_commit', message='adjust delay')['git']['ahead'] == 1
    assert _command(peer, 'git_sync')['git']['ahead'] == 0
    git.fetch(str(other))
    git.merge_ff_only(str(other))
    desk = other / 'pads' / 'desk'
    assert text_io.read_text(desk / 'profile_Keep/key1.txt') == 'DELAY 30\n'
    _git(other, 'rm', '-r', 'pads/desk/profile_Remove')
    text_io.write_text(desk / 'profile_info.txt', '1 Keep\n')
    text_io.write_text(desk / 'profile_Keep/key3.txt', 'REM edited\n')
    git.commit(str(other), 'remove profile', git.inspect(str(other)).changed_files)
    git.push(str(other))
    refused = _command(peer, 'git_pull', [False])
    assert refused['questions'][0]['title'] == 'Protected files in pull'
    assert refused['git']['behind'] == 1
    assert text_io.read_text(keep / 'key3.txt') == 'REM orphan\n'
    refused = _command(peer, 'git_sync', [True, False])
    assert refused['questions'][1]['title'] == 'Delete profiles?'
    assert (folder / 'profile_Remove/config.txt').is_file()
    pulled = _command(peer, 'git_pull', [True, True])
    assert pulled['profile_names'] == ['Keep']
    assert pulled['git']['behind'] == 0
    assert text_io.read_text(keep / 'key3.txt') == 'REM edited\n'
    assert 'profile_Keep/key3.txt' in peer.core.app.session.skipped_on_load.report.protected_paths
