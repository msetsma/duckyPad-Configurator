import subprocess
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.git_rules import GitRepoKind
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import pad_copy_flow
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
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


def test_upstream_retargeting_during_sync_fails_with_upstream_message_not_head(peer: Peer, tmp_path: Path) -> None:
    remote, local, _ = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'shared base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(local, 'push', 'origin', 'HEAD:refs/heads/side')
    _git(local, 'fetch', 'origin')
    side_before = _git(remote, 'rev-parse', 'refs/heads/side')

    text_io.write_text(desk / 'key1.txt', 'DELAY 666\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'ahead on main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    _command(peer, 'store_header', text='REM unsaved\n')

    def retarget_upstream(q: dict[str, Any]) -> None:
        if q['title'] == 'Unsaved changes':
            _git(local, 'branch', '--set-upstream-to', 'origin/side')

    refused = _command(peer, 'git_sync', [True, None], on_question=retarget_upstream)
    assert refused['questions'][1]['kind'] == 'showerror'
    assert 'upstream' in refused['questions'][1]['message'].lower()
    assert 'HEAD changed' not in refused['questions'][1]['message']
    assert _git(remote, 'rev-parse', 'refs/heads/side') == side_before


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
    committed = _command(peer, 'git_commit', message='hook never sees real staging')
    assert committed['git']['dirty_count'] == 0
    assert not (folder / '.git' / 'seen').exists()
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 200'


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


def _assert_pad_copy_warns_on_disk_change(tmp_path: Path, model: Literal['2020', 'pro'], serial: str) -> None:
    lib = tmp_path / f'lib_{model}'
    store = PadCopyStore(lib)
    copy = store.create(model, name=f'Pad_{model}', serial=serial)
    p = _profile(copy.folder, 'Desk')
    text_io.write_text(copy.folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(p / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(lib / '.gitignore', '*.dsb\nstate_dpp.sps\nlast_open.json\n')
    _git(lib, 'init')
    _git(lib, 'add', '.')
    _git(lib, 'commit', '-m', 'pad base')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=lib)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_pad_copy', folder=copy.folder.name)
        _command(client, 'store_header', text='REM pad header\n')
        text_io.write_text(p / 'key1.txt', 'DELAY 888\n')
        _git(lib, 'add', str((p / 'key1.txt').relative_to(lib)))
        _git(lib, 'commit', '-m', 'terminal pad edit')
        res = _command(client, 'git_commit', [True, False], message='pad commit')
        assert res['questions'][1]['title'] == 'Files changed on disk'
        assert 'key1.txt' in res['questions'][1]['message']
        assert text_io.read_text(p / 'key1.txt') == 'DELAY 888\n'
    finally:
        client.close()


def test_commit_warns_before_overwriting_disk_changes_on_folder_and_pad_copies(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'folder_overwrite'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')
    _git(folder, 'checkout', '-b', 'side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 222\n')
    _git(folder, 'add', 'profile_Desk/key1.txt')
    _git(folder, 'commit', '-m', 'side key')
    _git(folder, 'checkout', '-')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM header only\n')

    text_io.write_text(desk / 'key1.txt', 'DELAY 999\n')
    _git(folder, 'add', 'profile_Desk/key1.txt')
    _git(folder, 'commit', '-m', 'terminal commit')

    cancelled = _command(peer, 'git_commit', [True, False], message='header only')
    assert cancelled['questions'][1]['title'] == 'Files changed on disk'
    assert 'key1.txt' in cancelled['questions'][1]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 999\n'
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 999'

    # Switching branch and retrying Commit also warns instead of overwriting the other branch.
    _git(folder, 'switch', 'side')
    first_try = _command(peer, 'git_commit', [None], message='stale branch')
    assert first_try['questions'][0]['kind'] == 'showerror'
    retry = _command(peer, 'git_commit', [True, False], message='retry on side')
    assert retry['questions'][1]['title'] == 'Files changed on disk'
    assert 'key1.txt' in retry['questions'][1]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 222\n'

    # App Save followed by terminal commit must NOT count as an external disk change.
    _command(peer, 'open_folder', [True, True, True], path=str(folder))
    _command(peer, 'store_header', text='REM saved first\n')
    _command(peer, 'save', [True])
    _git(folder, 'add', 'user_header.txt')
    _git(folder, 'commit', '-m', 'terminal commits saved header')
    _command(peer, 'store_header', text='REM second edit\n')
    clean = _command(peer, 'git_commit', [True, True], message='no false disk warning')
    assert all(q['title'] != 'Files changed on disk' for q in clean['questions'])

    for model, serial in (('2020', '000000D7'), ('pro', '000000A1')):
        _assert_pad_copy_warns_on_disk_change(tmp_path, model, serial)


def test_51_file_hook_rejection_preserves_index_and_retries_after_edit(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'many_files'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    for idx in range(50):
        text_io.write_text(folder / f'n{idx:02d}.txt', 'old\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    text_io.write_text(desk / 'key1.txt', 'DELAY 200\n')
    for idx in range(50):
        text_io.write_text(folder / f'n{idx:02d}.txt', 'new\n')
    text_io.write_text(desk / 'key2.txt', 'DELAY 300\n')

    pre = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(pre, '#!/bin/sh\ntouch .git/reject\nexit 1\n')
    pre.chmod(0o755)
    pic = folder / '.git' / 'hooks' / 'post-index-change'
    text_io.write_text(
        pic,
        '#!/bin/sh\n'
        'if test -f .git/reject && test ! -f .git/seen && git diff --cached --quiet -- n00.txt; then\n'
        '  touch .git/seen\n'
        '  echo "DELAY 777" > profile_Desk/key1.txt\n'
        '  git add profile_Desk/key1.txt\n'
        '  echo "DELAY 888" > profile_Desk/key1.txt\n'
        'fi\n'
        'exit 0\n',
    )
    pic.chmod(0o755)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    failed = _command(peer, 'git_commit', [None], message='hook rejects 51 files')
    assert failed['questions'][0]['kind'] == 'showerror'
    assert not (folder / '.git' / 'seen').exists()
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 10'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 200\n'

    # Retry after fixing the hook and editing the previously untracked file further.
    pre.unlink()
    pic.unlink()
    text_io.write_text(desk / 'key2.txt', 'DELAY 350\n')
    retried = _command(peer, 'git_commit', message='retry succeeds')
    assert retried['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_Desk/key2.txt') == 'DELAY 350'
    assert _git(folder, 'show', 'HEAD:n49.txt') == 'new'


def test_old_git_version_reports_clear_upgrade_message(tmp_path: Path) -> None:
    class _OldGit(SystemGit):
        def _run(
            self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
        ) -> subprocess.CompletedProcess[str]:
            if command == '--version':
                return subprocess.CompletedProcess(['git', '--version'], 0, 'git version 2.25.1\n', '')
            return super()._run(folder, command, *args, allow=allow, index_file=index_file)

    status = _OldGit().inspect(str(tmp_path))
    assert status.kind == GitRepoKind.UNAVAILABLE
    assert status.error is not None and '2.26' in status.error and '2.25.1' in status.error


def test_sync_and_push_use_live_remote_ignoring_stale_tracking_ref(peer: Peer, tmp_path: Path) -> None:
    remote_a, a1, a2 = _clone_pair(tmp_path)
    desk = _profile(a1, 'Desk')
    text_io.write_text(a1 / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(a1, 'add', '.')
    _git(a1, 'commit', '-m', 'base 10')
    _git(a1, 'push', '-u', 'origin', 'main')

    _git(tmp_path, 'clone', str(remote_a), str(a2))
    text_io.write_text(a2 / 'profile_Desk' / 'key1.txt', 'DELAY 333\n')
    _git(a2, 'add', 'profile_Desk/key1.txt')
    _git(a2, 'commit', '-m', 'remote A 333')
    _git(a2, 'push', 'origin', 'main')
    _git(a1, 'fetch', 'origin')

    remote_b = tmp_path / 'remote_b.git'
    remote_b.mkdir()
    _git(remote_b, 'init', '--bare', '--initial-branch=main')
    _git(a1, 'remote', 'set-url', 'origin', str(remote_b))

    _command(peer, 'open_folder', [True, True], path=str(a1))
    synced = _command(peer, 'git_sync')
    assert synced['git']['ahead'] == 0
    assert _git(a1, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 10'
    assert _git(remote_b, 'rev-parse', 'refs/heads/main') == _git(a1, 'rev-parse', 'HEAD')

    # Deleting remote branch without pruning local tracking ref must still push, not say already pushed.
    _git(remote_b, 'branch', '-D', 'main')
    pushed = _command(peer, 'git_push')
    assert pushed['questions'] == []
    assert _git(remote_b, 'rev-parse', 'refs/heads/main') == _git(a1, 'rev-parse', 'HEAD')


def test_unborn_clone_refuses_sync_pull_and_commit_when_remote_has_commits(peer: Peer, tmp_path: Path) -> None:
    remote = tmp_path / 'shared_empty.git'
    remote.mkdir()
    _git(remote, 'init', '--bare', '--initial-branch=main')
    clone_a = tmp_path / 'clone_a'
    clone_b = tmp_path / 'clone_b'
    _git(tmp_path, 'clone', str(remote), str(clone_a))
    _git(tmp_path, 'clone', str(remote), str(clone_b))

    desk_a = _profile(clone_a, 'Desk')
    text_io.write_text(clone_a / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk_a / 'key1.txt', 'DELAY 10\n')
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'first from A')
    _git(clone_a, 'push', '-u', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(clone_b))
    sync_refused = _command(peer, 'git_sync', [None])
    assert sync_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in sync_refused['questions'][0]['message']

    pull_refused = _command(peer, 'git_pull', [None])
    assert pull_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in pull_refused['questions'][0]['message']

    text_io.write_text(clone_b / 'user_header.txt', 'REM b edit\n')
    commit_refused = _command(peer, 'git_commit', [None], message='should not fork root')
    assert commit_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in commit_refused['questions'][0]['message']
    assert _git(clone_b, 'rev-list', '--max-parents=0', '--all').splitlines() == [
        _git(remote, 'rev-parse', 'refs/heads/main')
    ]
