import shutil
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.domain.domain_errors import GitError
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
    _git(folder, 'add', 'profile_Desk/key1.txt')
    text_io.write_text(desk / 'key1.txt', 'DELAY 888\n')
    release.write_text('go', encoding='utf-8')
    thread.join(timeout=15.0)

    assert len(errors) == 1
    assert _git(folder, 'show', ':profile_Desk/key1.txt') == 'DELAY 777'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 888\n'
    assert 'profile_Desk/key2.txt' not in _git(folder, 'diff', '--cached', '--name-only').splitlines()


def test_slow_post_commit_timeout_reports_committed_without_unstaging(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    assert SystemGit().commit_timeout >= 120

    folder = tmp_path / 'slow_post_commit'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'config', 'user.name', 'Test')
    _git(folder, 'config', 'user.email', 'test@example.invalid')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    hook = folder / '.git' / 'hooks' / 'post-commit'
    text_io.write_text(hook, '#!/bin/sh\nsleep 3\n')
    hook.chmod(0o755)

    text_io.write_text(desk / 'key1.txt', 'DELAY 666\n')
    git = SystemGit(commit_timeout=1.0)
    staged = git.prepare_commit(str(folder))
    outcome = git.finalize_commit(str(folder), 'slow hook commit', staged)
    assert 'slow hook commit' in outcome.summary
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 666'
    assert _git(folder, 'diff', '--cached', '--name-only') == ''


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
