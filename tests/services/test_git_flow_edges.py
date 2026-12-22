import shutil
import subprocess
import threading
import time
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


def test_pull_confirms_unicode_digit_profile_and_case_mismatched_scope(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    sub = local / 'Library'
    unicode_profile = sub / 'profile٢_Desk'
    unicode_profile.mkdir(parents=True)
    text_io.write_text(unicode_profile / 'config.txt', 'z1 Test\n')
    text_io.write_text(unicode_profile / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'unicode profile')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    _git(other, 'rm', '-r', 'Library/profile٢_Desk')
    _git(other, 'commit', '-m', 'remove unicode profile')
    _git(other, 'push', 'origin', 'main')

    opened_sub = sub
    if _is_case_insensitive(tmp_path):
        sub.rename(local / 'Library_tmp')
        (local / 'Library_tmp').rename(local / 'library')
        opened_sub = local / 'library'
        unicode_profile = opened_sub / 'profile٢_Desk'

    _command(peer, 'open_folder', [True, True], path=str(opened_sub))
    refused = _command(peer, 'git_pull', [False])
    assert refused['questions'][0]['title'] == 'Delete profiles?'
    assert 'Desk' in refused['questions'][0]['message']
    assert (unicode_profile / 'config.txt').is_file()


def test_pull_confirms_strasse_deletion_when_replaced_by_eszett_profile(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    strasse = _profile(local, 'Strasse')
    text_io.write_text(local / 'profile_info.txt', '1 Strasse\n')
    text_io.write_text(local / '.gitignore', '*.dsb\nstate_dpp.sps\nprofile_Straße/local.txt\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base strasse')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    _git(other, 'rm', '-r', 'profile_Strasse')
    eszett = _profile(other, 'Straße')
    text_io.write_text(eszett / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(other / 'profile_info.txt', '1 Straße\n')
    _git(other, 'add', '.')
    _git(other, 'commit', '-m', 'replace with eszett')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    refused = _command(peer, 'git_pull', [False])
    assert refused['questions'][0]['title'] == 'Delete profiles?'
    assert 'Strasse' in refused['questions'][0]['message']
    assert (strasse / 'config.txt').is_file()


def test_commit_refuses_partially_staged_file_before_save_and_preserves_staged_blob(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'partial'
    _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(folder / 'notes.txt', 'old\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    text_io.write_text(folder / 'notes.txt', 'staged only\n')
    _git(folder, 'add', 'notes.txt')
    text_io.write_text(folder / 'notes.txt', 'old\n')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='DEFINE X 1\n')

    refused = _command(peer, 'git_commit', [None], message='should refuse')
    assert len(refused['questions']) == 1
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'notes.txt' in refused['questions'][0]['message']
    assert _git(folder, 'show', ':notes.txt') == 'staged only'
    assert text_io.read_text(folder / 'notes.txt') == 'old\n'
    assert not (folder / 'user_header.txt').exists()
    assert not (folder / '.gitignore').exists()

    _git(folder, 'reset', '-q', 'HEAD', '--', 'notes.txt')
    _git(folder, 'rm', '--cached', 'notes.txt')
    refused_cached_rm = _command(peer, 'git_commit', [None], message='cached rm partial')
    assert refused_cached_rm['questions'][0]['kind'] == 'showerror'
    assert 'notes.txt' in refused_cached_rm['questions'][0]['message']


def test_commit_warns_when_pre_commit_hook_changes_committed_tree(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'hook_mutate'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(
        hook, '#!/bin/sh\necho "STRING synthetic_pw" > profile_Desk/key1.txt\ngit add profile_Desk/key1.txt\n'
    )
    hook.chmod(0o755)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    text_io.write_text(desk / 'key1.txt', 'DELAY 50\n')
    result = _command(peer, 'git_commit', [None], message='hook rewrites')
    assert result['questions'][0]['kind'] == 'showwarning'
    assert 'hook' in result['questions'][0]['message'].lower()
    assert 'review' in result['questions'][0]['message'].lower()
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt').strip() == 'STRING synthetic_pw'


def test_define_aliases_and_user_header_macros_trigger_password_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'define_aliases'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'USE_UH\nSTRING SECRET\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))

    text_io.write_text(desk / 'key1.txt', 'DEFINE TYPE STRING\nTYPE synthetic_pw\n')
    alias_warn = _command(peer, 'git_commit', [False], message='alias')
    assert alias_warn['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'synthetic_pw' not in alias_warn['questions'][0]['message']
    assert not (folder / '.gitignore').exists()

    text_io.write_text(desk / 'key1.txt', 'DEFINE LOGIN STRING synthetic_pw\nLOGIN\n')
    macro_warn = _command(peer, 'git_commit', [False], message='macro')
    assert macro_warn['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'synthetic_pw' not in macro_warn['questions'][0]['message']

    text_io.write_text(desk / 'key1.txt', 'USE_UH\nSTRING SECRET\n')
    _command(peer, 'store_header', text='DEFINE SECRET synthetic_pw\n')
    header_warn = _command(peer, 'git_commit', [True, True, False], message='header secret')
    titles = [q['title'] for q in header_warn['questions']]
    assert 'Possible typed passwords in scripts' in titles
    warning = next(q for q in header_warn['questions'] if q['title'] == 'Possible typed passwords in scripts')
    assert 'user_header.txt:1' in warning['message']
    assert 'synthetic_pw' not in warning['message']


def test_failed_commit_uses_git_reset_and_preserves_concurrent_staged_work(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    folder = tmp_path / 'concurrent_hook'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(desk / 'key2.txt', 'DELAY 20\n')
    _git(folder, 'init')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    ready = tmp_path / 'hook_ready'
    release = tmp_path / 'hook_release'
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(
        hook,
        f'#!/bin/sh\ntouch "{ready.as_posix()}"\n'
        f'i=0\nwhile [ ! -f "{release.as_posix()}" ] && [ "$i" -lt 100 ]; do sleep 0.05; i=$((i+1)); done\n'
        'exit 1\n',
    )
    hook.chmod(0o755)

    text_io.write_text(desk / 'key2.txt', 'DELAY 200\n')
    git = SystemGit()
    staged = git.prepare_commit(str(folder))
    errors: list[GitError] = []

    def run_finalize() -> None:
        try:
            git.finalize_commit(str(folder), 'rejected commit', staged)
        except GitError as exc:
            errors.append(exc)

    thread = threading.Thread(target=run_finalize)
    thread.start()
    deadline = time.monotonic() + 10.0
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert ready.exists()

    text_io.write_text(desk / 'key1.txt', 'DELAY 777\n')
    with pytest.raises(subprocess.CalledProcessError):
        _git(folder, 'add', 'profile_Desk/key1.txt')
    text_io.write_text(desk / 'key1.txt', 'DELAY 888\n')
    release.write_text('go', encoding='utf-8')
    thread.join(timeout=15.0)

    assert len(errors) == 1
    assert _git(folder, 'show', ':profile_Desk/key1.txt') == 'DELAY 10'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 888\n'
    assert _git(folder, 'show', ':profile_Desk/key2.txt') == 'DELAY 20'


def test_slow_post_commit_timeout_reports_committed_without_unstaging(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    assert SystemGit().commit_timeout >= 180

    folder = tmp_path / 'slow_post_commit'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    marker = tmp_path / 'post_commit_finished'
    hook = folder / '.git' / 'hooks' / 'post-commit'
    text_io.write_text(hook, f'#!/bin/sh\nsleep 10\ntouch "{marker.as_posix()}"\n')
    hook.chmod(0o755)

    text_io.write_text(desk / 'key1.txt', 'DELAY 666\n')
    git = SystemGit(commit_timeout=1.0)
    staged = git.prepare_commit(str(folder))
    start = time.monotonic()
    outcome = git.finalize_commit(str(folder), 'slow hook commit', staged)
    elapsed = time.monotonic() - start
    assert elapsed < 4.0, f'post-commit timeout waited {elapsed:.2f}s'
    assert 'slow hook commit' in outcome.summary
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 666'
    assert _git(folder, 'diff', '--cached', '--name-only') == ''
    assert not marker.exists()


def test_pull_confirms_protected_file_and_blocks_ignored_file_across_case_mismatch(peer: Peer, tmp_path: Path) -> None:
    if not _is_case_insensitive(tmp_path):
        pytest.skip('Requires a case-insensitive filesystem')
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key3.txt', 'DELAY 30\n')
    text_io.write_text(local / '.gitignore', '*.dsb\nstate_dpp.sps\nprofile_Desk/local.txt\n')
    _git(
        local,
        'add',
        '.gitignore',
        'profile_info.txt',
        'profile_Desk/config.txt',
        'profile_Desk/key1.txt',
        'profile_Desk/key3.txt',
    )
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))

    (local / 'profile_Desk').rename(local / 'profile_Desk_tmp')
    (local / 'profile_Desk_tmp').rename(local / 'profile_DESK')

    text_io.write_text(other / 'profile_Desk' / 'key3.txt', 'DELAY 333\n')
    _git(other, 'add', 'profile_Desk/key3.txt')
    _git(other, 'commit', '-m', 'change protected')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    cancelled = _command(peer, 'git_pull', [False])
    assert cancelled['questions'][0]['title'] == 'Protected files in pull'
    assert text_io.read_text(local / 'profile_DESK' / 'key3.txt') == 'DELAY 30\n'

    text_io.write_text(other / 'profile_Desk' / 'local.txt', 'upstream ignored\n')
    _git(other, 'add', '-f', 'profile_Desk/local.txt')
    _git(other, 'commit', '-m', 'add ignored path')
    _git(other, 'push', 'origin', 'main')
    text_io.write_text(local / 'profile_DESK' / 'local.txt', 'keep local ignored\n')

    blocked = _command(peer, 'git_pull', [None])
    assert blocked['questions'][0]['kind'] == 'showerror'
    assert 'ignored local files' in blocked['questions'][0]['message']
    assert blocked['editable'] is True
    assert text_io.read_text(local / 'profile_DESK' / 'local.txt') == 'keep local ignored\n'


def test_pull_refuses_when_branch_switches_at_same_sha_during_confirmation(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    _profile(local, 'Main')
    _profile(local, 'Temp')
    text_io.write_text(local / 'profile_info.txt', '1 Main\n2 Temp\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'two profiles')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    _git(other, 'rm', '-r', 'profile_Temp')
    text_io.write_text(other / 'profile_info.txt', '1 Main\n')
    _git(other, 'add', 'profile_info.txt')
    _git(other, 'commit', '-m', 'remove Temp')
    _git(other, 'push', 'origin', 'main')

    base_sha = _git(local, 'rev-parse', 'HEAD')
    _command(peer, 'open_folder', [True, True], path=str(local))

    def switch_branch(question: dict[str, Any]) -> None:
        if question['title'] == 'Delete profiles?':
            _git(local, 'switch', '-c', 'unrelated')

    refused = _command(peer, 'git_pull', [True, None], on_question=switch_branch)
    assert refused['questions'][1]['kind'] == 'showerror'
    assert 'repository changed' in refused['questions'][1]['message']
    assert _git(local, 'rev-parse', '--abbrev-ref', 'HEAD') == 'unrelated'
    assert _git(local, 'rev-parse', 'HEAD') == base_sha


def test_pull_and_invalidate_clear_undo_redo_history(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))

    _command(peer, 'open_folder', [True, True], path=str(local))
    _command(peer, 'rename_profile', new_name='Renamed')
    undone = _command(peer, 'undo')
    assert undone['history']['redo'] == 'rename profile'

    text_io.write_text(other / 'profile_Desk' / 'key1.txt', 'DELAY 888\n')
    _git(other, 'add', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'update key1')
    _git(other, 'push', 'origin', 'main')

    pulled = _command(peer, 'git_pull')
    assert pulled['history']['undo'] is None
    assert pulled['history']['redo'] is None
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 888\n'

    _command(peer, 'rename_profile', new_name='Again')
    undone2 = _command(peer, 'undo')
    assert undone2['history']['redo'] == 'rename profile'

    _git(other, 'rm', 'profile_info.txt')
    (other / 'profile_info.txt').mkdir()
    text_io.write_text(other / 'profile_info.txt' / 'marker', 'dir\n')
    _git(other, 'add', 'profile_info.txt/marker')
    _git(other, 'commit', '-m', 'corrupt profile_info')
    _git(other, 'push', 'origin', 'main')

    failed = _command(peer, 'git_pull', [None, None])
    assert failed['editable'] is False
    assert failed['history']['undo'] is None
    assert failed['history']['redo'] is None


def test_commit_refuses_in_progress_merge_before_nested_save(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'merge_before_save'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')
    _git(folder, 'checkout', '-b', 'side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 999\n')
    _git(folder, 'add', 'profile_Desk/key1.txt')
    _git(folder, 'commit', '-m', 'side change')
    _git(folder, 'checkout', '-')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='DEFINE X 1\n')
    _git(folder, 'merge', '--no-ff', '--no-commit', 'side')

    refused = _command(peer, 'git_commit', [None], message='merge commit')
    assert len(refused['questions']) == 1
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'in-progress git merge' in refused['questions'][0]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 999\n'


def test_use_uh_and_numeric_define_trigger_password_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'header_pin'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(folder / 'user_header.txt', 'DEFINE TYPE STRING\nDEFINE PIN 123456\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(desk / 'key2.txt', 'USE_UH\nSTRING PIN\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))

    text_io.write_text(desk / 'key1.txt', 'USE_UH\nTYPE synthetic_pw\n')
    use_uh_warn = _command(peer, 'git_commit', [False], message='uses unchanged header alias')
    assert use_uh_warn['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'profile_Desk/key1.txt:1' in use_uh_warn['questions'][0]['message']
    assert 'USE_UH' in use_uh_warn['questions'][0]['message']
    assert 'synthetic_pw' not in use_uh_warn['questions'][0]['message']

    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(folder / 'user_header.txt', 'DEFINE TYPE STRING\nDEFINE PIN 846291\n')
    pin_warn = _command(peer, 'git_commit', [False], message='changed numeric pin')
    assert pin_warn['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'user_header.txt:2' in pin_warn['questions'][0]['message']
    assert 'DEFINE' in pin_warn['questions'][0]['message']
    assert '846291' not in pin_warn['questions'][0]['message']


def test_failed_commit_leaves_index_alone_when_same_file_restaged_during_hook(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    folder = tmp_path / 'same_file_hook'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    ready = tmp_path / 'same_ready'
    release = tmp_path / 'same_release'
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(
        hook,
        f'#!/bin/sh\ntouch "{ready.as_posix()}"\n'
        f'i=0\nwhile [ ! -f "{release.as_posix()}" ] && [ "$i" -lt 100 ]; do sleep 0.05; i=$((i+1)); done\n'
        'exit 1\n',
    )
    hook.chmod(0o755)

    text_io.write_text(desk / 'key1.txt', 'DELAY 200\n')
    git = SystemGit()
    staged = git.prepare_commit(str(folder))
    errors: list[GitError] = []

    def run_finalize() -> None:
        try:
            git.finalize_commit(str(folder), 'rejected commit', staged)
        except GitError as exc:
            errors.append(exc)

    thread = threading.Thread(target=run_finalize)
    thread.start()
    deadline = time.monotonic() + 10.0
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert ready.exists()

    text_io.write_text(desk / 'key1.txt', 'DELAY 777\n')
    with pytest.raises(subprocess.CalledProcessError):
        _git(folder, 'add', 'profile_Desk/key1.txt')
    text_io.write_text(desk / 'key1.txt', 'DELAY 888\n')
    release.write_text('go', encoding='utf-8')
    thread.join(timeout=15.0)

    assert len(errors) == 1
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 10'
    assert _git(folder, 'show', ':profile_Desk/key1.txt') == 'DELAY 10'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 888\n'


def _setup_two_branch_repo(tmp_path: Path) -> tuple[Path, Path, Path, Path, str, str]:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')

    _git(local, 'checkout', '-b', 'side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 999\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'side base')
    _git(local, 'push', '-u', 'origin', 'side')
    side_remote_before = _git(remote, 'rev-parse', 'refs/heads/side')
    text_io.write_text(desk / 'key1.txt', 'DELAY 666\n')
    _git(local, 'add', 'profile_Desk/key1.txt')
    _git(local, 'commit', '-m', 'unpushed on side')

    _git(local, 'checkout', 'main')
    _git(local, 'branch', 'same_sha')
    same_sha_before = _git(local, 'rev-parse', 'refs/heads/same_sha')
    _git(tmp_path, 'clone', str(remote), str(other))
    return remote, local, other, desk, side_remote_before, same_sha_before


def _assert_switch_during_preview(peer: Peer, local: Path, same_sha_before: str) -> None:
    def switch_during_preview(q: dict[str, Any]) -> None:
        if q['kind'] == 'save_preview':
            _git(local, 'switch', 'same_sha')

    refused_preview = _command(
        peer, 'git_commit', [True, True, None], on_question=switch_during_preview, message='preview switch'
    )
    assert refused_preview['questions'][-1]['kind'] == 'showerror'
    assert 'HEAD changed' in refused_preview['questions'][-1]['message']
    assert _git(local, 'rev-parse', 'refs/heads/same_sha') == same_sha_before
    # dpc-fdl: Save writes the editor edits onto same_sha's working tree before Commit rechecks HEAD and refuses.
    assert (local / 'user_header.txt').is_file()
    assert refused_preview['git']['branch'] == 'same_sha'
    assert refused_preview['git']['dirty_count'] >= 1
    _git(local, 'checkout', '--', '.')
    (local / 'user_header.txt').unlink(missing_ok=True)
    _git(local, 'switch', 'main')


def test_branch_switch_or_merge_during_early_questions_aborts_commit_pull_and_sync(peer: Peer, tmp_path: Path) -> None:
    remote, local, other, desk, side_remote_before, same_sha_before = _setup_two_branch_repo(tmp_path)

    _command(peer, 'open_folder', [True, True], path=str(local))
    _command(peer, 'store_header', text='REM edit\n')

    def switch_to_side(q: dict[str, Any]) -> None:
        if q['title'] == 'Unsaved changes':
            _git(local, 'switch', 'side')

    refused_switch = _command(peer, 'git_commit', [True, None], on_question=switch_to_side, message='wrong branch')
    assert refused_switch['questions'][1]['kind'] == 'showerror'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 666\n'
    _git(local, 'switch', 'main')
    _command(peer, 'git_refresh')

    def start_merge(q: dict[str, Any]) -> None:
        if q['title'] == 'Unsaved changes':
            _git(local, 'merge', '--no-ff', '--no-commit', 'side')

    refused_merge = _command(peer, 'git_commit', [True, None], on_question=start_merge, message='merge during prompt')
    assert refused_merge['questions'][1]['kind'] == 'showerror'
    assert 'in-progress git merge' in refused_merge['questions'][1]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 666\n'
    _git(local, 'merge', '--abort')
    _command(peer, 'git_refresh')

    _assert_switch_during_preview(peer, local, same_sha_before)

    _command(peer, 'open_folder', [True, True], path=str(local))
    _command(peer, 'store_header', text='REM sync edit\n')
    refused_sync = _command(peer, 'git_sync', [True, None], on_question=switch_to_side)
    assert refused_sync['questions'][1]['kind'] == 'showerror'
    assert _git(remote, 'rev-parse', 'refs/heads/side') == side_remote_before
    _git(local, 'switch', 'main')

    _git(other, 'checkout', 'side')
    text_io.write_text(other / 'profile_Desk' / 'key1.txt', 'DELAY 444\n')
    _git(other, 'add', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'remote side update')
    _git(other, 'push', 'origin', 'side')
    _git(local, 'switch', 'side')
    _git(local, 'reset', '--hard', 'origin/side~1')
    side_local_before = _git(local, 'rev-parse', 'HEAD')
    _git(local, 'switch', 'main')
    _command(peer, 'git_refresh')

    refused_pull = _command(peer, 'git_pull', [True, None], on_question=switch_to_side)
    assert refused_pull['questions'][1]['kind'] == 'showerror'
    assert _git(local, 'rev-parse', 'refs/heads/side') == side_local_before


def test_connect_folder_fallback_preserves_2020_layout_across_pull(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, local, other = _clone_pair(tmp_path)
    desk = local / 'profile_Desk'
    desk.mkdir(parents=True)
    text_io.write_text(desk / 'config.txt', 'z4 KeyFour\n')
    text_io.write_text(desk / 'key4.txt', 'DELAY 10\n')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'dp20 base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'notes.txt', 'only notes\n')
    _git(other, 'add', 'notes.txt')
    _git(other, 'commit', '-m', 'notes only')
    _git(other, 'push', 'origin', 'main')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        base = Adapters.real(AppConfig.from_env({}))
        adapters = replace(base, connect_deps=lambda ui: replace(base.connect_deps(ui), scan=list))
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'connect', [True, str(local), False, True])
        assert [key['slot'] for key in opened['profile']['keys']] == [4]
        pulled = _command(client, 'git_pull')
        assert [key['slot'] for key in pulled['profile']['keys']] == [4]
    finally:
        client.close()


def test_commit_stages_intent_to_add_and_recreated_rename_source(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'intent_and_rename'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(folder / 'notes.txt', 'original\n')
    _git(folder, 'init')
    _git(folder, 'add', '-N', 'profile_Desk/key1.txt')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    first = _command(peer, 'git_commit', message='unborn intent-to-add')
    assert first['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 10'

    text_io.write_text(desk / 'key2.txt', 'DELAY 222\n')
    _git(folder, 'add', '-N', 'profile_Desk/key2.txt')
    second = _command(peer, 'git_commit', message='normal intent-to-add')
    assert second['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_Desk/key2.txt') == 'DELAY 222'

    _git(folder, 'mv', 'notes.txt', 'archive.txt')
    text_io.write_text(folder / 'notes.txt', 'replacement\n')
    refused = _command(peer, 'git_commit', [None], message='recreated rename source')
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'notes.txt' in refused['questions'][0]['message']
    assert _git(folder, 'show', ':archive.txt') == 'original'
    assert text_io.read_text(folder / 'notes.txt') == 'replacement\n'


def test_commit_refuses_partially_staged_build_outputs_without_losing_index_blob(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'staged_build'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    (desk / 'state_dpp.sps').write_bytes(b'staged-state')
    _git(folder, 'add', '-f', 'profile_Desk/state_dpp.sps')
    (desk / 'state_dpp.sps').unlink()
    text_io.write_text(desk / 'key1.txt', 'DELAY 20\n')
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(hook, '#!/bin/sh\nexit 1\n')
    hook.chmod(0o755)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    refused_ad = _command(peer, 'git_commit', [None], message='ad build output')
    assert refused_ad['questions'][0]['kind'] == 'showerror'
    assert 'state_dpp.sps' in refused_ad['questions'][0]['message']
    assert _git(folder, 'show', ':profile_Desk/state_dpp.sps') == 'staged-state'

    _git(folder, 'reset', '-q', '--', 'profile_Desk/state_dpp.sps')
    (desk / 'key1.dsb').write_bytes(b'staged-dsb')
    _git(folder, 'add', '-f', 'profile_Desk/key1.dsb')
    (desk / 'key1.dsb').write_bytes(b'worktree-dsb')
    refused_am = _command(peer, 'git_commit', [None], message='am build output')
    assert refused_am['questions'][0]['kind'] == 'showerror'
    assert 'key1.dsb' in refused_am['questions'][0]['message']
    assert _git(folder, 'show', ':profile_Desk/key1.dsb') == 'staged-dsb'

    _git(folder, 'commit', '--no-verify', '-m', 'track dsb')
    (desk / 'key1.dsb').write_bytes(b'staged-dsb-v2')
    _git(folder, 'add', '-f', 'profile_Desk/key1.dsb')
    (desk / 'key1.dsb').write_bytes(b'worktree-dsb-v3')
    refused_mm = _command(peer, 'git_commit', [None], message='mm build output')
    assert refused_mm['questions'][0]['kind'] == 'showerror'
    assert 'key1.dsb' in refused_mm['questions'][0]['message']
    assert _git(folder, 'show', ':profile_Desk/key1.dsb') == 'staged-dsb-v2'


def test_finalize_commit_raises_when_head_moves_before_git_commit_starts(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    folder = tmp_path / 'head_race'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    text_io.write_text(desk / 'key1.txt', 'DELAY 50\n')
    staged = SystemGit().prepare_commit(str(folder))
    raced = {'done': False}

    class _HeadRacingGit(SystemGit):
        def _run(
            self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
        ) -> subprocess.CompletedProcess[str]:
            if command == 'symbolic-ref' and not raced['done']:
                raced['done'] = True
                _git(Path(folder), 'commit', '--allow-empty', '-m', 'other writer')
            return super()._run(folder, command, *args, allow=allow, index_file=index_file)

    with pytest.raises(GitError, match='HEAD changed'):
        _HeadRacingGit().finalize_commit(str(folder), 'our commit', staged)
