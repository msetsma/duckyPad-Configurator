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
from dpconfig.entrypoints.core_process.git_ops import GitOps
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

    status = _OldGit().inspect(str(tmp_path), verify_git=True)
    assert status.kind == GitRepoKind.UNAVAILABLE
    assert status.error is not None and '2.26' in status.error and '2.25.1' in status.error
    (tmp_path / '.git').mkdir()
    repo_status = _OldGit().inspect(str(tmp_path))
    assert repo_status.kind == GitRepoKind.UNAVAILABLE
    assert repo_status.error is not None and '2.26' in repo_status.error and '2.25.1' in repo_status.error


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

    # Push with a stale local tracking ref (remote advanced without local fetch) must fail, not say already pushed.
    _command(peer, 'open_folder', [True, True], path=str(a1))
    stale_push = _command(peer, 'git_push', [None])
    assert stale_push['questions'][0]['kind'] == 'showerror'
    assert 'tracking ref' in stale_push['questions'][0]['message']

    _git(a1, 'fetch', 'origin')

    remote_b = tmp_path / 'remote_b.git'
    remote_b.mkdir()
    _git(remote_b, 'init', '--bare', '--initial-branch=main')
    _git(a1, 'remote', 'set-url', 'origin', str(remote_b))

    _command(peer, 'git_refresh')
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

    # Check Commit FIRST before any fetch populates @{u}, so only the live remote check can stop it.
    text_io.write_text(clone_b / 'user_header.txt', 'REM b edit\n')
    _command(peer, 'open_folder', [True, True], path=str(clone_b))
    commit_refused = _command(peer, 'git_commit', [None], message='should not fork root')
    assert commit_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in commit_refused['questions'][0]['message']
    assert commit_refused['git']['unborn'] is True
    assert _git(clone_b, 'rev-list', '--max-parents=0', '--all') == ''

    (clone_b / 'user_header.txt').unlink()
    sync_refused = _command(peer, 'git_sync', [None])
    assert sync_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in sync_refused['questions'][0]['message']

    pull_refused = _command(peer, 'git_pull', [None])
    assert pull_refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in pull_refused['questions'][0]['message']


def test_unborn_commit_succeeds_when_remote_is_unreachable(peer: Peer, tmp_path: Path) -> None:
    remote = tmp_path / 'empty_unreach.git'
    remote.mkdir()
    _git(remote, 'init', '--bare', '--initial-branch=main')
    local = tmp_path / 'local'
    _git(tmp_path, 'clone', str(remote), str(local))
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'remote', 'set-url', 'origin', str(tmp_path / 'missing_remote.git'))

    _command(peer, 'open_folder', [True, True], path=str(local))
    # Pull, Sync, and Push still fail when the remote is unreachable.
    assert _command(peer, 'git_pull', [None])['questions'][0]['kind'] == 'showerror'
    assert _command(peer, 'git_sync', [None])['questions'][0]['kind'] == 'showerror'
    assert _command(peer, 'git_push', [None])['questions'][0]['kind'] == 'showerror'
    # Local Commit asks before starting an offline first commit when remote state is unknown.
    cancelled = _command(peer, 'git_commit', [False], message='offline first commit')
    assert cancelled['questions'][0]['kind'] == 'askyesno_warning'
    assert 'remote' in cancelled['questions'][0]['message'].lower()
    assert cancelled['git']['unborn'] is True
    committed = _command(peer, 'git_commit', [True], message='offline first commit')
    assert committed['questions'][0]['kind'] == 'askyesno_warning'
    assert committed['git']['unborn'] is False
    assert committed['git']['last_commit'].endswith(' offline first commit')

    # If the local tracking ref already knows remote has commits, Commit still refuses offline.
    remote2 = tmp_path / 'known_tracking.git'
    remote2.mkdir()
    _git(remote2, 'init', '--bare', '--initial-branch=main')
    c_a, c_b = tmp_path / 'c_a', tmp_path / 'c_b'
    _git(tmp_path, 'clone', str(remote2), str(c_a))
    _git(tmp_path, 'clone', str(remote2), str(c_b))
    d_a = _profile(c_a, 'Desk')
    text_io.write_text(c_a / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d_a / 'key1.txt', 'DELAY 10\n')
    _git(c_a, 'add', '.')
    _git(c_a, 'commit', '-m', 'remote root')
    _git(c_a, 'push', '-u', 'origin', 'main')
    _git(c_b, 'fetch', 'origin')
    _git(c_b, 'remote', 'set-url', 'origin', str(tmp_path / 'offline.git'))
    text_io.write_text(c_b / 'user_header.txt', 'REM b\n')
    _command(peer, 'open_folder', [True, True], path=str(c_b))
    refused = _command(peer, 'git_commit', [None], message='tracking ref blocks offline')
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'git pull' in refused['questions'][0]['message']


def _auto_cmd(peer: Peer, cmd_name: str, answers: tuple[bool | str | None, ...] = (), **fields: object) -> None:
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': cmd_name, **fields}})
    remaining = list(answers)
    while True:
        msg = peer.recv()
        if msg['type'] == 'question':
            if remaining:
                peer.answer(msg['id'], remaining.pop(0))
            elif msg['kind'] in {'showwarning', 'showinfo'}:
                peer.answer(msg['id'], None)
            elif msg['kind'] in {'askyesno', 'askyesno_warning', 'askokcancel', 'save_preview'}:
                peer.answer(msg['id'], True)
            else:
                raise AssertionError(msg)
        elif msg['type'] == 'reply':
            assert msg['ok'], msg
            return


def _make_git_ops_peer(
    monkeypatch: pytest.MonkeyPatch, *, lib_root: Path | None = None, scan_empty: bool = False
) -> tuple[Peer, GitOps]:
    captured: list[GitOps] = []
    orig_handlers = GitOps.handlers

    def spy_handlers(self: GitOps) -> Any:
        captured.append(self)
        return orig_handlers(self)

    monkeypatch.setattr(GitOps, 'handlers', spy_handlers)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = Adapters.real(AppConfig.from_env({}))
        if lib_root is not None:
            adapters = replace(adapters, library_root=lib_root)
        if scan_empty:
            orig_cd = adapters.connect_deps
            adapters = replace(adapters, connect_deps=lambda ui: replace(orig_cd(ui), scan=list))
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    client.hello()
    return client, captured[-1]


def _case_2020_for_pro(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = f / 'profile_Desk'
    d.mkdir(parents=True)
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'config.txt', 'z4 Four\n')
    text_io.write_text(d / 'key4.txt', 'DELAY 10\n')
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (False, True), path=str(f))
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'store_header', text='REM edit\n')
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_pro_for_2020(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = f / 'profile_Desk'
    d.mkdir(parents=True)
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'config.txt', 'z1 One\nz4 Four\nz16 Sixteen\nz21 Enc\n')
    for num, body in ((1, 'DELAY 10\n'), (4, 'DELAY 4\n'), (16, 'DELAY 16\n'), (21, 'DELAY 21\n')):
        text_io.write_text(d / f'key{num}.txt', body)
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (True, False), path=str(f))
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'store_header', text='REM edit\n')
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
        # External edit to a 2020-valid key is still caught after Save.
        text_io.write_text(d / 'key1.txt', 'DELAY 999\n')
        assert ops.disk_changed_files() == ('profile_Desk/key1.txt',)
    finally:
        client.close()


def _case_after_pull(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rem, a, b = _clone_pair(tmp_path)
    d = _profile(a, 'Desk')
    text_io.write_text(a / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'key1.txt', 'DELAY 10\n')
    _git(a, 'add', '.')
    _git(a, 'commit', '-m', 'base')
    _git(a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(rem), str(b))
    text_io.write_text(b / 'profile_Desk' / 'key1.txt', 'DELAY 20\n')
    _git(b, 'add', '.')
    _git(b, 'commit', '-m', 'update')
    _git(b, 'push', 'origin', 'main')
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (False, True), path=str(a))
        _auto_cmd(client, 'git_pull')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_connect_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = f / 'profile_Desk'
    d.mkdir(parents=True)
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'config.txt', 'z4 Four\n')
    text_io.write_text(d / 'key4.txt', 'DELAY 10\n')
    client, ops = _make_git_ops_peer(monkeypatch, scan_empty=True)
    try:
        _auto_cmd(client, 'connect', (True, str(f), False, True))
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_pad_copy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, model: Literal['2020', 'pro']) -> None:
    lib = tmp_path / f'lib_{model}'
    copy = PadCopyStore(lib).create(model, name=f'Pad_{model}', serial='000000D7')
    d = _profile(copy.folder, 'Desk')
    text_io.write_text(copy.folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'key1.txt', 'DELAY 10\n')
    client, ops = _make_git_ops_peer(monkeypatch, lib_root=lib)
    try:
        _auto_cmd(client, 'open_pad_copy', folder=copy.folder.name)
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'store_header', text='REM copy\n')
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_script_text_variants(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = f / 'profile_Desk'
    d.mkdir(parents=True)
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    (f / 'user_header.txt').write_bytes(b'REM header   \r\nREM line2  ')
    text_io.write_text(d / 'config.txt', 'z1 K1\nz2 K2\nz3 K3\n')
    (d / 'key1.txt').write_bytes(b'DELAY 10\r\nDELAY 20\r\n')
    (d / 'key2.txt').write_bytes(b'DELAY 10')
    (d / 'key3.txt').write_bytes(b'  DELAY 10   \nDELAY 20  \n')
    (d / 'key3-release.txt').write_bytes(b'   \r\n')
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (True, True), path=str(f))
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()
    # UTF-8 BOM on header and key script before Save.
    f_bom = tmp_path / 'f_bom'
    d_bom = f_bom / 'profile_Desk'
    d_bom.mkdir(parents=True)
    text_io.write_text(f_bom / 'profile_info.txt', '1 Desk\n')
    (f_bom / 'user_header.txt').write_bytes(b'\xef\xbb\xbfREM header\r\n')
    text_io.write_text(d_bom / 'config.txt', 'z1 K1\n')
    (d_bom / 'key1.txt').write_bytes(b'\xef\xbb\xbfDELAY 10\r\n')
    client2, ops2 = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client2, 'open_folder', (True, True), path=str(f_bom))
        assert ops2.disk_changed_files() == ()
    finally:
        client2.close()


def _case_numbered_profiles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    for folder, key_body in (('profile1_Alpha', 'DELAY 10\n'), ('profile2_Beta', 'DELAY 20\n')):
        d = f / folder
        d.mkdir(parents=True)
        text_io.write_text(d / 'config.txt', 'z1 One\n')
        text_io.write_text(d / 'key1.txt', key_body)
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (True, True), path=str(f))
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'store_header', text='REM num\n')
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_skipped_unreadable_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = f / 'profile_Desk'
    d.mkdir(parents=True)
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'config.txt', 'z1 Good\nz2 BadBytes\nz3 BadDir\n')
    text_io.write_text(d / 'key1.txt', 'DELAY 10\n')
    (d / 'key2.txt').write_bytes(b'\x80\x81\x82')
    (d / 'key3.txt').mkdir()
    text_io.write_text(d / 'key99.txt', 'REM orphan\n')
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (True, True), path=str(f))
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'store_header', text='REM skip\n')
        _auto_cmd(client, 'save')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


def _case_profile_ops(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / 'f'
    d = _profile(f, 'Desk')
    text_io.write_text(f / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(d / 'key1.txt', 'DELAY 10\n')
    client, ops = _make_git_ops_peer(monkeypatch)
    try:
        _auto_cmd(client, 'open_folder', (True, True), path=str(f))
        _auto_cmd(client, 'new_profile', new_name='Extra')
        _auto_cmd(client, 'save')
        _auto_cmd(client, 'store_header', text='REM after new\n')
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'select_profile', index=1)
        _auto_cmd(client, 'rename_profile', new_name='Renamed')
        _auto_cmd(client, 'save')
        _auto_cmd(client, 'store_header', text='REM after rename\n')
        assert ops.disk_changed_files() == ()
        _auto_cmd(client, 'select_profile', index=1)
        _auto_cmd(client, 'remove_profile')
        _auto_cmd(client, 'save')
        _auto_cmd(client, 'store_header', text='REM after delete\n')
        assert ops.disk_changed_files() == ()
    finally:
        client.close()


@pytest.mark.parametrize(
    'case',
    [
        '2020_for_pro',
        'pro_for_2020',
        'after_pull',
        'connect_fallback',
        'pad_copy_2020',
        'pad_copy_pro',
        'script_text_variants',
        'numbered_profiles',
        'skipped_unreadable_keys',
        'profile_ops',
    ],
)
def test_disk_changed_files_is_empty_without_external_edits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    runners = {
        '2020_for_pro': _case_2020_for_pro,
        'pro_for_2020': _case_pro_for_2020,
        'after_pull': _case_after_pull,
        'connect_fallback': _case_connect_fallback,
        'pad_copy_2020': lambda mp, p: _case_pad_copy(mp, p, '2020'),
        'pad_copy_pro': lambda mp, p: _case_pad_copy(mp, p, 'pro'),
        'script_text_variants': _case_script_text_variants,
        'numbered_profiles': _case_numbered_profiles,
        'skipped_unreadable_keys': _case_skipped_unreadable_keys,
        'profile_ops': _case_profile_ops,
    }
    runners[case](monkeypatch, tmp_path)
