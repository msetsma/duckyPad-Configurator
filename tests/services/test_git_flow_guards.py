from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.domain.domain_errors import GitError
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from services.test_git_flow import _clone_pair, _command, _git, _profile, open_peer


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


def _is_case_insensitive(folder: Path) -> bool:
    probe = folder / 'CaseProbe'
    probe.mkdir(exist_ok=True)
    same = (folder / 'caseprobe').exists()
    probe.rmdir()
    return same


def _init_desk_repo(folder: Path) -> Path:
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')
    return desk


def test_commit_refuses_cached_delete_on_disk_without_committing_password_or_hook_warning(
    peer: Peer, tmp_path: Path
) -> None:
    folder = tmp_path / 'rm_cached_ignored'
    desk = _init_desk_repo(folder)
    head_before = _git(folder, 'rev-parse', 'HEAD')

    text_io.write_text(folder / '.gitignore', '*.dsb\nprofile_Desk/key1.txt\n')
    _git(folder, 'rm', '--cached', 'profile_Desk/key1.txt')
    text_io.write_text(desk / 'key1.txt', 'STRING test-password-888\n')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    refused = _command(peer, 'git_commit', [None], message='should refuse')
    assert len(refused['questions']) == 1
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'Git' in refused['questions'][0]['message']
    assert 'hook' not in refused['questions'][0]['message'].lower()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before

    # Even with unsaved edits in the app, refuse BEFORE Save writes to disk.
    _command(peer, 'store_header', text='REM unsaved\n')
    refused_unsaved = _command(peer, 'git_commit', [None], message='refuse before save')
    assert len(refused_unsaved['questions']) == 1
    assert refused_unsaved['questions'][0]['kind'] == 'showerror'
    assert not (folder / 'user_header.txt').exists()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before


def test_commit_refuses_staged_mode_only_change_without_filemode_or_hook_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'mode_only'
    _init_desk_repo(folder)
    _git(folder, 'config', 'core.filemode', 'false')
    head_before = _git(folder, 'rev-parse', 'HEAD')

    _git(folder, 'update-index', '--chmod=+x', 'profile_Desk/key1.txt')
    _command(peer, 'open_folder', [True, True], path=str(folder))

    refused_alone = _command(peer, 'git_commit', [None], message='mode alone')
    assert len(refused_alone['questions']) == 1
    assert refused_alone['questions'][0]['kind'] == 'showerror'
    assert 'finish' in refused_alone['questions'][0]['message'].lower()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before

    text_io.write_text(folder / 'notes.txt', 'hello\n')
    refused_mixed = _command(peer, 'git_commit', [None], message='mode mixed')
    assert len(refused_mixed['questions']) == 1
    assert refused_mixed['questions'][0]['kind'] == 'showerror'
    assert 'hook' not in refused_mixed['questions'][0]['message'].lower()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before


def test_commit_refuses_staged_case_only_rename_on_case_insensitive_fs(peer: Peer, tmp_path: Path) -> None:
    if not _is_case_insensitive(tmp_path):
        pytest.skip('Requires a case-insensitive filesystem')
    folder = tmp_path / 'case_rename'
    desk = _init_desk_repo(folder)
    text_io.write_text(folder / 'notes.txt', 'old\n')
    _git(folder, 'add', 'notes.txt')
    _git(folder, 'commit', '-m', 'add notes')
    head_before = _git(folder, 'rev-parse', 'HEAD')

    _git(folder, 'mv', 'notes.txt', 'Notes.txt')
    text_io.write_text(desk / 'key1.txt', 'DELAY 89\n')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    refused = _command(peer, 'git_commit', [None], message='case rename')
    assert len(refused['questions']) == 1
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'finish' in refused['questions'][0]['message'].lower()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before


def test_case_only_profile_rename_with_new_key_commits_cleanly(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'case_and_new'
    _init_desk_repo(folder)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'rename_profile', new_name='DESK')
    _command(peer, 'select_key', slot=1)
    _command(peer, 'rename_key', slot=1, profile=0, text='Extra')
    _command(peer, 'store_script', profile=0, slot=1, tab='press', text='DELAY 123')

    committed = _command(peer, 'git_commit', [True, True], message='rename and add key')
    assert [q['title'] for q in committed['questions']] == ['Unsaved changes', 'Save these changes?']
    assert committed['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_info.txt') == '1 DESK'
    tree_files = set(_git(folder, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines())
    assert 'profile_Desk/key2.txt' in tree_files or 'profile_DESK/key2.txt' in tree_files


def test_unborn_commit_asks_before_starting_second_history_when_remote_times_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote = tmp_path / 'empty.git'
    remote.mkdir()
    _git(remote, 'init', '--bare', '--initial-branch=main')
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    _git(tmp_path, 'clone', str(remote), str(first))
    _git(tmp_path, 'clone', str(remote), str(second))
    desk_first = _profile(first, 'Desk')
    text_io.write_text(first / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk_first / 'key1.txt', 'DELAY 10\n')
    _git(first, 'add', '.')
    _git(first, 'commit', '-m', 'first root')
    _git(first, 'push', '-u', 'origin', 'main')

    desk_second = _profile(second, 'Desk')
    text_io.write_text(second / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk_second / 'key1.txt', 'DELAY 10\n')

    class _SlowRemoteGit(SystemGit):
        def remote_upstream_sha(
            self, repo_root: str, *, timeout: float | None = None, allow_prompts: bool = True
        ) -> str | None:
            if timeout is not None:
                raise GitError('git ls-remote timed out.')
            return super().remote_upstream_sha(repo_root, timeout=timeout, allow_prompts=allow_prompts)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=_SlowRemoteGit())
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_folder', [True, True], path=str(second))
        cancelled = _command(client, 'git_commit', [False], message='slow remote')
        assert len(cancelled['questions']) == 1
        assert cancelled['questions'][0]['kind'] == 'askyesno_warning'
        assert 'remote' in cancelled['questions'][0]['message'].lower()
        assert cancelled['git']['unborn'] is True
        assert _git(second, 'rev-list', '--max-parents=0', '--all') == ''

        confirmed = _command(client, 'git_commit', [True], message='commit anyway')
        assert confirmed['questions'][0]['kind'] == 'askyesno_warning'
        assert confirmed['git']['unborn'] is False
    finally:
        client.close()


def test_commit_names_existing_index_lock_and_never_deletes_it(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'stale_lock'
    desk = _init_desk_repo(folder)
    head_before = _git(folder, 'rev-parse', 'HEAD')
    lock = folder / '.git' / 'index.lock'
    lock.write_bytes(b'lock')

    text_io.write_text(desk / 'key1.txt', 'DELAY 23\n')
    _command(peer, 'open_folder', [True, True], path=str(folder))
    failed_tracked = _command(peer, 'git_commit', [None], message='blocked by lock')
    assert failed_tracked['questions'][0]['kind'] == 'showerror'
    assert 'index.lock' in failed_tracked['questions'][0]['message']
    assert lock.exists()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before

    # Also when untracked files trigger git add -N before git commit.
    text_io.write_text(folder / 'notes.txt', 'untracked\n')
    failed_untracked = _command(peer, 'git_commit', [None], message='blocked at add -N')
    assert failed_untracked['questions'][0]['kind'] == 'showerror'
    assert 'index.lock' in failed_untracked['questions'][0]['message']
    assert lock.exists()
    assert _git(folder, 'rev-parse', 'HEAD') == head_before


def test_commit_warns_on_utf16_script_without_bom(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'utf16_nobom'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')
    head_before = _git(folder, 'rev-parse', 'HEAD')

    (desk / 'key1.txt').write_bytes('STRING topsecret\n'.encode('utf-16-le'))
    _command(peer, 'open_folder', [True, True], path=str(folder))
    cancelled = _command(peer, 'git_commit', [False], message='utf16 secret')
    assert cancelled['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'profile_Desk/key1.txt' in cancelled['questions'][0]['message']
    assert 'topsecret' not in cancelled['questions'][0]['message']
    assert _git(folder, 'rev-parse', 'HEAD') == head_before


def test_prepare_commit_batches_script_blob_reads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    folder = tmp_path / 'batch_scripts'
    desk = _profile(folder, 'Desk One')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk One\n')
    text_io.write_text(folder / 'user_header.txt', 'DEFINE HDR 1\n')
    cfg = ''.join(f'z{i} Key{i}\n' for i in range(1, 9))
    text_io.write_text(desk / 'config.txt', cfg)
    for i in range(1, 9):
        text_io.write_text(desk / f'key{i}.txt', f'DELAY {i * 10}\n')
    (desk / 'key1-release.txt').write_bytes(b'')
    (desk / 'key2-release.txt').write_bytes('STRING hidden\n'.encode('utf-16-le'))
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')

    cat_file_calls = 0
    orig_exec = SystemGit._exec

    def spy_exec(self: SystemGit, cwd: str, command: str, *args: str, **kwargs: Any) -> Any:
        nonlocal cat_file_calls
        if command == 'cat-file':
            cat_file_calls += 1
        return orig_exec(self, cwd, command, *args, **kwargs)

    monkeypatch.setattr(SystemGit, '_exec', spy_exec)
    git = SystemGit()
    staged = git.prepare_commit(str(folder))
    assert len(staged.scripts) == 11
    assert staged.scripts['user_header.txt'] == b'DEFINE HDR 1\n'
    assert staged.scripts['profile_Desk One/key1-release.txt'] == b''
    assert staged.scripts['profile_Desk One/key2-release.txt'] == 'STRING hidden\n'.encode('utf-16-le')
    assert staged.scripts['profile_Desk One/key8.txt'] == b'DELAY 80\n'
    assert cat_file_calls == 1

    git.finalize_commit(str(folder), 'batch initial', staged)
    assert cat_file_calls == 1

    # Also test subsequent commit (HEAD present, diff-index --raw -z path) with multiple modified scripts.
    for i in range(1, 5):
        text_io.write_text(desk / f'key{i}.txt', f'DELAY {i * 100}\n')
    staged2 = git.prepare_commit(str(folder))
    assert len(staged2.scripts) == 4
    assert staged2.scripts['profile_Desk One/key4.txt'] == b'DELAY 400\n'
    assert cat_file_calls == 2
    git.finalize_commit(str(folder), 'batch update', staged2)
    assert cat_file_calls == 2


def test_pull_refuses_when_tracking_ref_does_not_match_remote_after_fetch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))

    class _ConcurrentPushGit(SystemGit):
        def fetch(self, repo_root: str) -> None:
            super().fetch(repo_root)
            text_io.write_text(other / 'profile_Desk' / 'key1.txt', 'DELAY 99\n')
            _git(other, 'add', 'profile_Desk/key1.txt')
            _git(other, 'commit', '-m', 'concurrent push after fetch')
            _git(other, 'push', 'origin', 'main')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=_ConcurrentPushGit())
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_folder', [True, True], path=str(local))
        failed = _command(client, 'git_pull', [None])
        assert failed['questions'][0]['kind'] == 'showerror'
        assert 'tracking ref' in failed['questions'][0]['message']
        assert text_io.read_text(desk / 'key1.txt') == 'DELAY 10\n'
    finally:
        client.close()


def test_recheck_after_overwrite_and_password_questions(peer: Peer, tmp_path: Path) -> None:
    # 1. Recheck after "Files changed on disk" must stop BEFORE Save overwrites disk.
    folder = tmp_path / 'recheck_overwrite'
    desk = _init_desk_repo(folder)
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM should not be saved\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 444\n')

    def switch_branch_during_overwrite(q: dict[str, Any]) -> None:
        if q['title'] == 'Files changed on disk':
            _git(folder, 'checkout', '-b', 'switched')

    refused_head = _command(
        peer, 'git_commit', [True, True, None], on_question=switch_branch_during_overwrite, message='recheck head'
    )
    assert [q['title'] for q in refused_head['questions'][:2]] == ['Unsaved changes', 'Files changed on disk']
    assert refused_head['questions'][2]['kind'] == 'showerror'
    assert 'HEAD changed' in refused_head['questions'][2]['message']
    assert not (folder / 'user_header.txt').exists()
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 444\n'

    # Also test partial staging introduced while "Files changed on disk" is open.
    _git(folder, 'switch', 'main')
    _command(peer, 'git_refresh')
    text_io.write_text(folder / 'notes.txt', 'v1\n')
    _git(folder, 'add', 'notes.txt')
    _git(folder, 'commit', '-m', 'add notes')
    text_io.write_text(desk / 'key1.txt', 'DELAY 555\n')

    def partial_stage_during_overwrite(q: dict[str, Any]) -> None:
        if q['title'] == 'Files changed on disk':
            text_io.write_text(folder / 'notes.txt', 'v2\n')
            _git(folder, 'add', 'notes.txt')
            text_io.write_text(folder / 'notes.txt', 'v3\n')

    refused_partial = _command(
        peer, 'git_commit', [True, True, None], on_question=partial_stage_during_overwrite, message='recheck partial'
    )
    assert refused_partial['questions'][2]['kind'] == 'showerror'
    assert 'partially staged' in refused_partial['questions'][2]['message'].lower()
    assert not (folder / 'user_header.txt').exists()
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 555\n'

    # 2. Recheck after "Possible typed passwords in scripts" must stop if upstream changes.
    unborn = tmp_path / 'recheck_password'
    desk_u = _profile(unborn, 'Desk')
    text_io.write_text(unborn / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk_u / 'key1.txt', 'STRING synthetic_pw\n')
    _git(unborn, 'init', '-b', 'main')

    remote = tmp_path / 'recheck_remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(remote))

    _command(peer, 'open_folder', [True, True, True], path=str(unborn))

    def add_upstream_during_password(q: dict[str, Any]) -> None:
        if q['title'] == 'Possible typed passwords in scripts':
            _git(unborn, 'remote', 'add', 'origin', str(remote))
            _git(unborn, 'config', 'branch.main.remote', 'origin')
            _git(unborn, 'config', 'branch.main.merge', 'refs/heads/main')

    refused_pw = _command(
        peer, 'git_commit', [True, None], on_question=add_upstream_during_password, message='recheck pw'
    )
    assert refused_pw['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert refused_pw['questions'][1]['kind'] == 'showerror'
    assert 'upstream' in refused_pw['questions'][1]['message'].lower()
    assert refused_pw['git']['unborn'] is True


def test_commit_warns_on_keypad_and_keydown_pin_but_not_ctrl_shortcut(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'pin_warn'
    _init_desk_repo(folder)
    head_before = _git(folder, 'rev-parse', 'HEAD')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'select_key', slot=0)
    _command(peer, 'store_script', profile=0, slot=0, tab='press', text='KP_8\nKP_4\nKP_6\nKP_2\nKP_9\nKP_1\nKP_ENTER')
    cancelled_kp = _command(peer, 'git_commit', [True, True, False], message='keypad pin')
    assert [q['title'] for q in cancelled_kp['questions']] == [
        'Unsaved changes',
        'Save these changes?',
        'Possible typed passwords in scripts',
    ]
    assert 'profile_Desk/key1.txt:1' in cancelled_kp['questions'][2]['message']
    assert 'KP_8' not in cancelled_kp['questions'][2]['message']
    assert _git(folder, 'rev-parse', 'HEAD') == head_before

    _command(
        peer,
        'store_script',
        profile=0,
        slot=0,
        tab='press',
        text='KEYDOWN 8\nKEYUP 8\nKEYDOWN 4\nKEYUP 4\nKEYDOWN 6\nKEYUP 6\nKEYDOWN ENTER\nKEYUP ENTER',
    )
    cancelled_kd = _command(peer, 'git_commit', [True, True, False], message='keydown pin')
    assert cancelled_kd['questions'][-1]['title'] == 'Possible typed passwords in scripts'
    assert _git(folder, 'rev-parse', 'HEAD') == head_before

    _command(peer, 'store_script', profile=0, slot=0, tab='press', text='CTRL c')
    committed_shortcut = _command(peer, 'git_commit', [True, True], message='plain copy shortcut')
    assert [q['title'] for q in committed_shortcut['questions']] == ['Unsaved changes', 'Save these changes?']
    assert committed_shortcut['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'CTRL c'


def _populated_bare_remote(tmp_path: Path, name: str = 'populated.git', branch: str = 'main') -> Path:
    remote = tmp_path / name
    _git(tmp_path, 'init', '--bare', f'--initial-branch={branch}', str(remote))
    seed = tmp_path / f'seed_{name}'
    _git(tmp_path, 'clone', str(remote), str(seed))
    desk = _profile(seed, 'Desk')
    text_io.write_text(seed / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(seed, 'add', '.')
    _git(seed, 'commit', '-m', 'remote root')
    _git(seed, 'push', '-u', 'origin', branch)
    return remote


def _unborn_app_repo(peer: Peer, folder: Path) -> None:
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _command(peer, 'open_folder', [True, True], path=str(folder))
    assert _command(peer, 'git_init')['git']['unborn'] is True


def test_unborn_commit_warns_when_any_remote_has_branches_without_upstream(peer: Peer, tmp_path: Path) -> None:
    populated = _populated_bare_remote(tmp_path)

    # 1. Exact round-10 repro: git init in app, add populated remote, git fetch origin, Commit.
    fetched = tmp_path / 'fetched'
    _unborn_app_repo(peer, fetched)
    _git(fetched, 'remote', 'add', 'origin', str(populated))
    _git(fetched, 'fetch', 'origin')
    _command(peer, 'git_refresh')

    cancelled = _command(peer, 'git_commit', [False], message='fetched first')
    assert len(cancelled['questions']) == 1
    assert cancelled['questions'][0]['kind'] == 'askyesno_warning'
    assert 'separate history' in cancelled['questions'][0]['message'].lower()
    assert 'origin/main' in cancelled['questions'][0]['message']
    assert cancelled['git']['unborn'] is True

    confirmed = _command(peer, 'git_commit', [True], message='fetched confirm')
    assert confirmed['questions'][0]['kind'] == 'askyesno_warning'
    assert confirmed['git']['unborn'] is False

    # 2. Live ls-remote --heads without fetch, on a non-origin remote name.
    unfetched = tmp_path / 'unfetched'
    _unborn_app_repo(peer, unfetched)
    _git(unfetched, 'remote', 'add', 'upstream', str(populated))
    _command(peer, 'git_refresh')

    cancelled_live = _command(peer, 'git_commit', [False], message='live check')
    assert len(cancelled_live['questions']) == 1
    assert cancelled_live['questions'][0]['kind'] == 'askyesno_warning'
    assert 'separate history' in cancelled_live['questions'][0]['message'].lower()
    assert 'upstream/main' in cancelled_live['questions'][0]['message']
    assert cancelled_live['git']['unborn'] is True


def test_unborn_commit_empty_and_unreachable_remote_without_upstream(peer: Peer, tmp_path: Path) -> None:
    # Empty remote must NOT ask.
    empty_remote = tmp_path / 'empty_remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(empty_remote))
    empty_local = tmp_path / 'empty_local'
    _unborn_app_repo(peer, empty_local)
    _git(empty_local, 'remote', 'add', 'origin', str(empty_remote))
    _command(peer, 'git_refresh')

    committed = _command(peer, 'git_commit', message='empty remote ok')
    assert committed['questions'] == []
    assert committed['git']['unborn'] is False

    # Unreachable remote asks as today and allows offline first commit when confirmed.
    offline_local = tmp_path / 'offline_local'
    _unborn_app_repo(peer, offline_local)
    _git(offline_local, 'remote', 'add', 'origin', str(tmp_path / 'missing_remote.git'))
    _command(peer, 'git_refresh')

    cancelled_off = _command(peer, 'git_commit', [False], message='offline cancel')
    assert cancelled_off['questions'][0]['kind'] == 'askyesno_warning'
    assert 'separate history' in cancelled_off['questions'][0]['message'].lower()
    assert cancelled_off['git']['unborn'] is True

    confirmed_off = _command(peer, 'git_commit', [True], message='offline confirm')
    assert confirmed_off['questions'][0]['kind'] == 'askyesno_warning'
    assert confirmed_off['git']['unborn'] is False

    # Configured upstream pointing to an empty branch on a remote that has another branch asks.
    other_branch_remote = _populated_bare_remote(tmp_path, name='other_branch.git', branch='other')
    tracked_local = tmp_path / 'tracked_other'
    _unborn_app_repo(peer, tracked_local)
    _git(tracked_local, 'remote', 'add', 'origin', str(other_branch_remote))
    branch = _git(tracked_local, 'symbolic-ref', '--short', 'HEAD')
    _git(tracked_local, 'config', f'branch.{branch}.remote', 'origin')
    _git(tracked_local, 'config', f'branch.{branch}.merge', f'refs/heads/{branch}')
    _command(peer, 'git_refresh')

    cancelled_other = _command(peer, 'git_commit', [False], message='other branch exists')
    assert cancelled_other['questions'][0]['kind'] == 'askyesno_warning'
    assert 'separate history' in cancelled_other['questions'][0]['message'].lower()
    assert 'origin/other' in cancelled_other['questions'][0]['message']
    assert cancelled_other['git']['unborn'] is True


def test_pull_names_index_lock_and_keeps_editing_enabled_when_unchanged(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'profile_Desk' / 'key1.txt', 'DELAY 99\n')
    _git(other, 'add', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'incoming')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    lock = local / '.git' / 'index.lock'
    lock.write_bytes(b'lock')

    failed = _command(peer, 'git_pull', [None])
    assert failed['questions'][0]['kind'] == 'showerror'
    assert 'index.lock' in failed['questions'][0]['message']
    assert lock.exists()
    assert failed['editable'] is True
    assert failed['target_unknown'] is False
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 10\n'

    lock.unlink()
    pulled = _command(peer, 'git_pull')
    assert pulled['questions'] == []
    assert pulled['editable'] is True
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 99\n'


def test_pull_names_locked_branch_ref_with_git_error_text(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'profile_Desk' / 'key1.txt', 'DELAY 99\n')
    _git(other, 'add', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'incoming')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    remote_ref_lock = local / '.git' / 'refs' / 'remotes' / 'origin' / 'main.lock'
    remote_ref_lock.parent.mkdir(parents=True, exist_ok=True)
    remote_ref_lock.write_bytes(b'lock')
    fetch_failed = _command(peer, 'git_pull', [None])
    fetch_msg = fetch_failed['questions'][0]['message']
    assert 'main.lock' in fetch_msg and 'cannot lock ref' in fetch_msg
    remote_ref_lock.unlink()

    branch_lock = local / '.git' / 'refs' / 'heads' / 'main.lock'
    branch_lock.parent.mkdir(parents=True, exist_ok=True)
    branch_lock.write_bytes(b'lock')
    merge_failed = _command(peer, 'git_pull', [None])
    merge_msg = merge_failed['questions'][0]['message']
    assert 'main.lock' in merge_msg
    assert 'cannot lock ref' in merge_msg
    assert 'File exists' in merge_msg
    assert merge_failed['editable'] is False
    branch_lock.unlink()
