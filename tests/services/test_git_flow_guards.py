from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Literal

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, profile_reader, profile_store, sync_scan, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.sync_plan import renamed_dirs
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import profile_delete_confirm
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from services.test_git_flow import _command, _git, _profile, open_peer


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


@pytest.mark.parametrize(
    ('rel_path', 'body'),
    [
        ('profile_Desk/key2.txt', 'DELAY 777\n'),
        ('profile_Desk/key99.txt', 'DELAY 99\n'),
        ('profile_Desk/config.txt', 'z1 Test\nnew_setting 77\n'),
        ('profile_info.txt', '1 Desk\n2 Missing\n'),
        ('profile_Unlisted/config.txt', 'z1 Other\n'),
    ],
)
def test_commit_warns_before_overwriting_unparsed_orphan_and_unlisted_disk_changes(
    peer: Peer, tmp_path: Path, rel_path: str, body: str
) -> None:
    folder = tmp_path / 'disk_guard'
    _init_desk_repo(folder)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM header only\n')

    target = folder / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    text_io.write_text(target, body)
    if rel_path.startswith('profile_Unlisted/'):
        text_io.write_text(target.parent / 'key1.txt', 'DELAY 505\n')

    cancelled = _command(peer, 'git_commit', [True, False], message='header only')
    assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert rel_path in cancelled['questions'][1]['message']
    assert text_io.read_text(target) == body
    assert not (folder / 'user_header.txt').exists()


@pytest.mark.parametrize(('model', 'serial'), [('2020', '000000D7'), ('pro', '000000A1')])
def test_pad_copy_commit_warns_before_deleting_untracked_orphan_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, model: Literal['2020', 'pro'], serial: str
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    lib = tmp_path / f'lib_{model}'
    copy = PadCopyStore(lib).create(model, name='Desk', serial=serial)
    desk = _init_desk_repo(copy.folder)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=lib)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_pad_copy', folder=copy.folder.name)
        _command(client, 'store_header', text='REM header only\n')
        orphan = desk / 'key2.txt'
        text_io.write_text(orphan, 'DELAY 777\n')

        cancelled = _command(client, 'git_commit', [True, False], message='header only')
        assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
        assert 'profile_Desk/key2.txt' in cancelled['questions'][1]['message']
        assert text_io.read_text(orphan) == 'DELAY 777\n'
    finally:
        client.close()


def test_external_disk_change_during_load_is_not_absorbed(
    peer: Peer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / 'mid_load'
    desk = _init_desk_repo(folder)

    orig_build = profile_reader.build_profile
    injected = {'done': False}

    def racing_build(root_dir_path: str) -> list[profile_reader.dp_profile]:
        profiles = orig_build(root_dir_path)
        if not injected['done'] and Path(root_dir_path) == folder:
            injected['done'] = True
            text_io.write_text(desk / 'key2.txt', 'DELAY 777\n')
        return profiles

    monkeypatch.setattr(profile_reader, 'build_profile', racing_build)
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM header only\n')

    cancelled = _command(peer, 'git_commit', [True, False], message='header only')
    assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert 'profile_Desk/key2.txt' in cancelled['questions'][1]['message']
    assert text_io.read_text(desk / 'key2.txt') == 'DELAY 777\n'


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


def test_case_mismatched_profile_folder_loads_and_plans_in_place_rename(tmp_path: Path) -> None:
    disk = tmp_path / 'disk'
    desk = _profile(disk, 'Desk')
    text_io.write_text(disk / 'profile_info.txt', '1 DESK\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')

    loaded = profile_store.load_tree(str(disk), is_dir_for_dp24=True)
    assert [str(p.name) for p in loaded.profiles] == ['DESK']
    assert loaded.report.is_empty

    model_dir = tmp_path / 'model'
    upper = _profile(model_dir, 'DESK')
    text_io.write_text(model_dir / 'profile_info.txt', '1 DESK\n')
    text_io.write_text(upper / 'key1.txt', 'DELAY 10\n')

    ops = sync_scan.get_file_sync_ops(str(disk), str(model_dir), loaded.report.protected_paths)
    assert profile_delete_confirm.profile_changes(ops, str(model_dir)).removed == ()
    assert dict(renamed_dirs(ops)) == {'profile_Desk': 'profile_DESK'}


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
        def remote_upstream_sha(self, repo_root: str, *, timeout: float | None = None) -> str | None:
            if timeout is not None:
                raise GitError('git ls-remote timed out.')
            return super().remote_upstream_sha(repo_root, timeout=timeout)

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
