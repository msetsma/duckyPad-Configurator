import os
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import text_io
from services.test_git_flow import _command, _git, _profile, open_peer


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


def _git_with_autocrlf(root: Path, autocrlf: str, *args: str) -> str:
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
        ['git', '-C', str(root), '-c', f'core.autocrlf={autocrlf}', *args],
        check=True,
        capture_output=True,
        text=True,
        encoding='utf-8',
        env=env,
        timeout=15,
    )
    return result.stdout.strip()


def _init_two_profile_pair(
    tmp_path: Path, autocrlf: str, gitattributes: str | None, peer_a: Peer | None = None
) -> tuple[Path, Path, Path]:
    remote = tmp_path / 'remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(remote))
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    _git_with_autocrlf(tmp_path, autocrlf, 'clone', str(remote), str(first))
    _git(first, 'config', 'user.name', 'Test')
    _git(first, 'config', 'user.email', 'test@example.invalid')
    _git(first, 'config', 'core.autocrlf', autocrlf)
    if gitattributes is not None:
        text_io.write_text(first / '.gitattributes', gitattributes)
    alpha = _profile(first, 'Alpha')
    beta = _profile(first, 'Beta')
    text_io.write_text(first / 'profile_info.txt', '1 Alpha\n2 Beta\n')
    text_io.write_text(alpha / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(beta / 'key1.txt', 'DELAY 20\n')
    if peer_a is not None:
        _command(peer_a, 'open_folder', [True, True], path=str(first))
        _command(peer_a, 'save', [True])
    _git(first, 'add', '.')
    _git(first, 'commit', '-m', 'initial two profiles')
    _git(first, 'push', '-u', 'origin', 'main')

    _git_with_autocrlf(tmp_path, autocrlf, 'clone', str(remote), str(second))
    _git(second, 'config', 'user.name', 'Test')
    _git(second, 'config', 'user.email', 'test@example.invalid')
    _git(second, 'config', 'core.autocrlf', autocrlf)
    return remote, first, second


def _open_and_edit_key(peer: Peer, folder: Path, profile_idx: int, text: str) -> dict[str, Any]:
    opened = _command(peer, 'open_folder', [True, True], path=str(folder))
    if profile_idx != 0:
        _command(peer, 'select_profile', index=profile_idx)
    _command(peer, 'select_key', slot=0)
    _command(peer, 'store_script', profile=profile_idx, slot=0, tab='press', text=text)
    return opened


def _edit_commit_and_sync(peer: Peer, profile_idx: int, text: str, message: str) -> None:
    _command(peer, 'select_profile', index=profile_idx)
    _command(peer, 'select_key', slot=0)
    _command(peer, 'store_script', profile=profile_idx, slot=0, tab='press', text=text)
    committed = _command(peer, 'git_commit', [True, True], message=message)
    assert committed['git']['dirty_count'] == 0
    assert committed['git']['ahead'] == 1
    synced = _command(peer, 'git_sync')
    assert synced['questions'] == []
    assert synced['git']['dirty_count'] == 0
    assert synced['git']['ahead'] == 0


def _sync_and_expect(peer: Peer, file_path: Path, expected_text: str) -> None:
    synced = _command(peer, 'git_sync')
    assert synced['questions'] == []
    assert synced['git']['dirty_count'] == 0
    assert text_io.read_text(file_path).strip() == expected_text


def _assert_noop_save_is_clean(peer_b: Peer, second: Path) -> None:
    index_b = second / '.git' / 'index'
    index_before = index_b.read_bytes()
    opened_b = _command(peer_b, 'open_folder', [True, True], path=str(second))
    assert opened_b['git']['dirty_count'] == 0
    assert index_b.read_bytes() == index_before

    saved_noop = _command(peer_b, 'save', [True])
    assert saved_noop['git']['dirty_count'] == 0
    index_after_save = index_b.read_bytes()
    refreshed = _command(peer_b, 'git_refresh')
    assert refreshed['git']['dirty_count'] == 0
    assert index_b.read_bytes() == index_after_save
    nothing = _command(peer_b, 'git_commit', [None], message='noop')
    assert nothing['questions'][0]['kind'] == 'showinfo'
    assert 'Nothing to commit' in nothing['questions'][0]['message']
    assert nothing['git']['dirty_count'] == 0
    assert index_b.read_bytes() == index_after_save


@pytest.mark.parametrize(
    ('autocrlf', 'gitattributes'),
    [('true', None), ('input', None), ('false', None), ('false', '* text=auto\n'), ('true', '* text=auto\n')],
)
def test_autocrlf_and_gitattributes_full_lifecycle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, autocrlf: str, gitattributes: str | None
) -> None:
    peers = [open_peer(monkeypatch), open_peer(monkeypatch)]
    peer_a = next(peers[0])
    peer_b = next(peers[1])
    try:
        _, first, second = _init_two_profile_pair(tmp_path, autocrlf, gitattributes, peer_a=peer_a)
        if autocrlf == 'true':
            assert b'\r\n' in (second / 'profile_Alpha' / 'key1.txt').read_bytes()
        _assert_noop_save_is_clean(peer_b, second)

        _open_and_edit_key(peer_a, first, 1, 'DELAY 201')
        commit_a1 = _command(peer_a, 'git_commit', [True, True], message='A edits Beta')
        assert commit_a1['git']['dirty_count'] == 0
        sync_a1 = _command(peer_a, 'git_sync')
        assert sync_a1['git']['ahead'] == 0
        assert sync_a1['git']['dirty_count'] == 0

        pulled_b1 = _command(peer_b, 'git_pull')
        assert pulled_b1['questions'] == []
        assert pulled_b1['git']['dirty_count'] == 0
        assert pulled_b1['git']['behind'] == 0
        assert text_io.read_text(second / 'profile_Beta' / 'key1.txt').strip() == 'DELAY 201'

        _edit_commit_and_sync(peer_b, 0, 'DELAY 101', 'B edits Alpha')
        _sync_and_expect(peer_a, first / 'profile_Alpha' / 'key1.txt', 'DELAY 101')
        _edit_commit_and_sync(peer_a, 1, 'DELAY 202', 'A round 2')
        _sync_and_expect(peer_b, second / 'profile_Beta' / 'key1.txt', 'DELAY 202')
        _edit_commit_and_sync(peer_b, 1, 'DELAY 203', 'B round 2')

        _command(peer_a, 'save', [True])
        pull_a3 = _command(peer_a, 'git_pull')
        assert pull_a3['questions'] == []
        assert pull_a3['git']['dirty_count'] == 0
        assert text_io.read_text(first / 'profile_Beta' / 'key1.txt').strip() == 'DELAY 203'
    finally:
        peer_a.close()
        peer_b.close()


def test_autocrlf_never_hides_real_change_or_alters_staged_content(peer: Peer, tmp_path: Path) -> None:
    _, first, second = _init_two_profile_pair(tmp_path, 'true', None)
    assert b'\r\n' in (second / 'profile_Alpha' / 'key1.txt').read_bytes()

    text_io.write_text(first / 'profile_Alpha' / 'key1.txt', 'DELAY 777\n')
    _git(first, 'add', 'profile_Alpha/key1.txt')
    _git(first, 'commit', '-m', 'upstream alpha')
    _git(first, 'push', 'origin', 'main')

    (second / 'profile_Alpha' / 'key1.txt').write_bytes(b'DELAY 10\n')
    (second / 'profile_Beta' / 'key1.txt').write_bytes(b'DELAY 999\n')
    (second / 'profile_Alpha' / 'config.txt').write_bytes(b'z1 StagedName\r\n')
    _git(second, 'add', 'profile_Alpha/config.txt')
    (second / 'profile_Alpha' / 'config.txt').write_bytes(b'z1 StagedName\n')

    index_path = second / '.git' / 'index'
    index_before = index_path.read_bytes()
    opened = _command(peer, 'open_folder', [True, True], path=str(second))
    assert opened['git']['dirty_count'] == 2
    assert index_path.read_bytes() == index_before

    blocked = _command(peer, 'git_pull', [None])
    assert blocked['questions'][0]['kind'] == 'showerror'
    assert _git(second, 'show', ':profile_Alpha/config.txt') == 'z1 StagedName'
    assert index_path.read_bytes() == index_before

    committed = _command(peer, 'git_commit', message='real plus staged')
    assert committed['questions'] == []
    assert committed['git']['dirty_count'] == 0
    assert _git(second, 'show', 'HEAD:profile_Alpha/config.txt') == 'z1 StagedName'
    assert _git(second, 'show', 'HEAD:profile_Beta/key1.txt') == 'DELAY 999'


def test_autocrlf_stored_crlf_blob_and_safecrlf_pull(peer: Peer, tmp_path: Path) -> None:
    crlf_repo = tmp_path / 'crlf_blob'
    desk = _profile(crlf_repo, 'Desk')
    text_io.write_text(crlf_repo / 'profile_info.txt', '1 Desk\n')
    (desk / 'key1.txt').write_bytes(b'DELAY 10\r\n')
    _git(crlf_repo, 'init', '-b', 'main')
    _git(crlf_repo, 'config', 'core.autocrlf', 'false')
    _git(crlf_repo, 'add', '.')
    _git(crlf_repo, 'commit', '-m', 'crlf stored')
    _git(crlf_repo, 'config', 'core.autocrlf', 'true')
    (desk / 'key1.txt').write_bytes(b'DELAY 10\n')
    opened_crlf = _command(peer, 'open_folder', [True, True], path=str(crlf_repo))
    assert opened_crlf['git']['dirty_count'] == 1

    safe_dir = tmp_path / 'safe'
    safe_dir.mkdir()
    _, safe_a, safe_b = _init_two_profile_pair(safe_dir, 'true', None)
    _git(safe_b, 'config', 'core.safecrlf', 'true')
    text_io.write_text(safe_a / 'profile_Alpha' / 'key1.txt', 'DELAY 505\n')
    _git(safe_a, 'add', 'profile_Alpha/key1.txt')
    _git(safe_a, 'commit', '-m', 'upstream safe')
    _git(safe_a, 'push', 'origin', 'main')
    (safe_b / 'profile_Alpha' / 'key1.txt').write_bytes(b'DELAY 10\n')
    opened_safe = _command(peer, 'open_folder', [True, True], path=str(safe_b))
    assert opened_safe['git']['dirty_count'] == 0
    pulled_safe = _command(peer, 'git_pull')
    assert pulled_safe['questions'] == []
    assert text_io.read_text(safe_b / 'profile_Alpha' / 'key1.txt').strip() == 'DELAY 505'
