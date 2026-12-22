from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import text_io
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.service_layer import pad_copy_flow
from services.test_git_flow import _clone_pair, _command, _git, _profile, open_peer


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


def test_first_sync_and_push_to_empty_and_pruned_remote(peer: Peer, tmp_path: Path) -> None:
    remote = tmp_path / 'empty_remote.git'
    remote.mkdir()
    _git(remote, 'init', '--bare', '--initial-branch=main')
    local = tmp_path / 'local'
    _git(tmp_path, 'clone', str(remote), str(local))
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')

    _command(peer, 'open_folder', [True, True], path=str(local))
    committed = _command(peer, 'git_commit', message='first commit')
    assert committed['git']['upstream'] == 'origin/main'
    assert committed['git']['ahead'] == 1
    assert committed['git']['behind'] == 0

    synced = _command(peer, 'git_sync')
    head_sha = _git(local, 'rev-parse', 'HEAD')
    assert synced['git']['ahead'] == 0
    assert _git(remote, 'rev-parse', 'refs/heads/main') == head_sha

    _git(remote, 'branch', '-D', 'main')
    _git(local, 'fetch', '--prune')
    text_io.write_text(desk / 'key1.txt', 'DELAY 20\n')
    after_prune = _command(peer, 'git_commit', message='after remote branch deleted')
    assert after_prune['git']['upstream'] == 'origin/main'
    assert after_prune['git']['ahead'] >= 1
    pushed = _command(peer, 'git_push')
    assert pushed['git']['ahead'] == 0
    assert _git(remote, 'rev-parse', 'refs/heads/main') == _git(local, 'rev-parse', 'HEAD')


def test_stale_branch_or_upstream_refuses_before_action_starts_and_during_questions(peer: Peer, tmp_path: Path) -> None:
    remote, local, _ = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'main base')
    _git(local, 'push', '-u', 'origin', 'main')

    _git(local, 'checkout', '-b', 'side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 999\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'side base')
    _git(local, 'push', '-u', 'origin', 'side')
    side_remote_before = _git(remote, 'rev-parse', 'refs/heads/side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 666\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'side unpushed')

    _git(local, 'checkout', 'main')
    text_io.write_text(desk / 'key1.txt', 'DELAY 11\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'main unpushed')
    main_remote_before = _git(remote, 'rev-parse', 'refs/heads/main')

    opened = _command(peer, 'open_folder', [True, True], path=str(local))
    assert opened['git']['branch'] == 'main'

    _git(local, 'switch', 'side')
    refused_push = _command(peer, 'git_push', [None])
    assert refused_push['questions'][0]['kind'] == 'showerror'
    assert 'side' in refused_push['questions'][0]['message']
    assert refused_push['git']['branch'] == 'side'
    assert _git(remote, 'rev-parse', 'refs/heads/side') == side_remote_before
    assert _git(remote, 'rev-parse', 'refs/heads/main') == main_remote_before

    _git(local, 'switch', 'main')
    _command(peer, 'git_refresh')
    _command(peer, 'store_header', text='REM header edit\n')
    _git(local, 'switch', 'side')
    refused_commit = _command(peer, 'git_commit', [None], message='stale branch commit')
    assert len(refused_commit['questions']) == 1
    assert refused_commit['questions'][0]['kind'] == 'showerror'
    assert 'side' in refused_commit['questions'][0]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 666\n'

    _git(local, 'switch', 'main')
    _command(peer, 'git_refresh')
    _command(peer, 'store_header', text='REM upstream change\n')

    def retarget_upstream(q: dict[str, Any]) -> None:
        if q['title'] == 'Unsaved changes':
            _git(local, 'branch', '--set-upstream-to', 'origin/side')

    refused_sync = _command(peer, 'git_sync', [True, None], on_question=retarget_upstream)
    assert refused_sync['questions'][1]['kind'] == 'showerror'
    assert _git(remote, 'rev-parse', 'refs/heads/side') == side_remote_before


def test_post_index_change_hook_before_commit_does_not_lose_newer_staged_blob(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'post_index_change'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    hook = folder / '.git' / 'hooks' / 'post-index-change'
    text_io.write_text(
        hook,
        '#!/bin/sh\n'
        'if test -z "$GIT_INDEX_FILE" && test ! -f .git/seen && git diff --cached --name-only | grep -q key1; then\n'
        '  touch .git/seen\n'
        '  echo "DELAY 777" > profile_Desk/key1.txt\n'
        '  git add profile_Desk/key1.txt\n'
        '  echo "DELAY 888" > profile_Desk/key1.txt\n'
        'fi\n'
        'exit 0\n',
    )
    hook.chmod(0o755)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    text_io.write_text(desk / 'key1.txt', 'DELAY 200\n')
    refused = _command(peer, 'git_commit', [None], message='hook mutates index')
    assert refused['questions'][0]['kind'] == 'showerror'
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 10'
    assert _git(folder, 'show', ':profile_Desk/key1.txt') == 'DELAY 777'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 888\n'


def test_intent_to_add_rename_commits_both_delete_and_new_script(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'ita_rename'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'config.txt', 'z1 Test\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    (desk / 'key1.txt').rename(desk / 'key2.txt')
    text_io.write_text(desk / 'config.txt', 'z2 Test\n')
    _git(folder, 'add', '-N', 'profile_Desk/key2.txt')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    committed = _command(peer, 'git_commit', message='rename key1 to key2')
    assert committed['git']['dirty_count'] == 0
    tree_files = set(_git(folder, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines())
    assert 'profile_Desk/key2.txt' in tree_files
    assert 'profile_Desk/key1.txt' not in tree_files


def test_copy_session_preserves_source_is_pro(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('2020', name='Pad20', serial='000000D7')
    for value in (False, True):
        scratch = pad_copy_flow.scratch_session(pad_copy_flow.dp_global_settings())
        scratch.source_is_pro = value
        target = pad_copy_flow._copy_session(scratch, copy)
        assert target.source_is_pro is value
