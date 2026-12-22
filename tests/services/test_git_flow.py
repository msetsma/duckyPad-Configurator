import os
import shutil
import subprocess
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.domain_errors import GitError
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


def open_peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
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


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


def _command(
    peer: Peer,
    name: str,
    answers: Sequence[bool | int | str | None] = (),
    *,
    on_question: Callable[[dict[str, Any]], None] | None = None,
    **fields: object,
) -> dict[str, Any]:
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': name, **fields}})
    remaining = list(answers)
    questions = []
    state = {}
    while True:
        message = peer.recv()
        if message['type'] == 'question':
            assert remaining, message
            questions.append(message)
            if on_question is not None:
                on_question(message)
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
    cancelled = _command(peer, 'git_commit', [False], message='first')
    (warning,) = cancelled['questions']
    assert warning['title'] == 'Possible typed passwords in scripts'
    assert 'private' not in str(warning) and 'profile_Desk/key1.txt:1' in warning['message']
    assert cancelled['git']['unborn']
    result = _command(peer, 'git_commit', [True], message='  first  ')
    assert result['git']['last_commit'].endswith(' first')
    assert result['git']['dirty_count'] == 0
    assert _git(folder, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines() == [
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
    assert '.dsb' not in _git(folder, 'ls-tree', '-r', '--name-only', 'HEAD')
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
    git.finalize_commit(str(local), 'initial', git.prepare_commit(str(local)))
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
    target = git.resolve_ref_or_none(str(other), '@{u}')
    assert target is not None
    git.merge_ff_only(str(other), target)
    desk = other / 'pads' / 'desk'
    assert text_io.read_text(desk / 'profile_Keep/key1.txt') == 'DELAY 30\n'
    _git(other, 'rm', '-r', 'pads/desk/profile_Remove')
    text_io.write_text(desk / 'profile_info.txt', '1 Keep\n')
    text_io.write_text(desk / 'profile_Keep/key3.txt', 'REM edited\n')
    git.finalize_commit(str(other), 'remove profile', git.prepare_commit(str(other)))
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


def _clone_pair(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / 'remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(remote))
    local = tmp_path / 'local'
    other = tmp_path / 'other'
    _git(tmp_path, 'clone', str(remote), str(local))
    return remote, local, other


def test_pull_refuses_to_overwrite_ignored_local_script(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    (desk / 'key1.txt').unlink()
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(local / '.gitignore', '*.dsb\nstate_dpp.sps\nprofile_Desk/key1.txt\n')
    _git(local, 'add', '.gitignore', 'profile_info.txt', 'profile_Desk/config.txt')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(desk / 'key1.txt', 'REM local ignored secret\n')
    text_io.write_text(other / 'profile_Desk/key1.txt', 'REM upstream replacement\n')
    _git(other, 'add', '-f', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'add key1 upstream')
    _git(other, 'push', 'origin', 'main')
    _command(peer, 'open_folder', [True, True], path=str(local))
    blocked = _command(peer, 'git_sync', [None])
    assert blocked['questions'][0]['kind'] == 'showerror'
    assert 'profile_Desk/key1.txt' in blocked['questions'][0]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'REM local ignored secret\n'


def test_commit_warns_on_undecodable_script_and_commits_scanned_blob(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'repo'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    (desk / 'key1.txt').write_bytes(b'STRING topsecret\n\xff\xfe')
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'git_init')
    cancelled = _command(peer, 'git_commit', [False], message='bad bytes')
    assert cancelled['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'topsecret' not in cancelled['questions'][0]['message']
    assert 'profile_Desk/key1.txt:1' in cancelled['questions'][0]['message']
    assert 'unreadable UTF-8' in cancelled['questions'][0]['message']
    assert cancelled['git']['unborn']

    (desk / 'key1.txt').write_bytes(b'\x80\x81\x82')
    binary_warn = _command(peer, 'git_commit', [False], message='binary only')
    assert binary_warn['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'unreadable UTF-8' in binary_warn['questions'][0]['message']

    text_io.write_text(desk / 'key1.txt', 'STRING approved\n')

    def tamper(_question: dict[str, Any]) -> None:
        text_io.write_text(desk / 'key1.txt', 'STRING tampered_after_scan\n')

    refused = _command(peer, 'git_commit', [True, None], on_question=tamper, message='checked blob')
    assert refused['questions'][1]['kind'] == 'showerror'
    assert 'Files changed while waiting for confirmation' in refused['questions'][1]['message']
    assert refused['git']['unborn']
    assert _git(folder, 'diff', '--cached', '--name-only') == ''


def test_pull_confirms_legacy_numbered_and_unsaved_renamed_deletes(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    legacy = local / 'profile2_Example2'
    legacy.mkdir(parents=True)
    text_io.write_text(legacy / 'config.txt', 'z1 Test\n')
    text_io.write_text(legacy / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', 'profile2_Example2')
    _git(local, 'commit', '-m', 'legacy profile')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    _git(other, 'rm', '-r', 'profile2_Example2')
    _git(other, 'commit', '-m', 'drop legacy')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    _command(peer, 'rename_profile', new_name='RenamedInMemory')
    refused = _command(peer, 'git_pull', [True, False])
    assert [q['title'] for q in refused['questions']] == ['Unsaved changes', 'Delete profiles?']
    assert 'Example2' in refused['questions'][1]['message']
    assert (legacy / 'config.txt').is_file()


def test_pull_pins_previewed_commit_sha_against_concurrent_fetch(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    _profile(local, 'Keep')
    _profile(local, 'Remove')
    text_io.write_text(local / 'profile_info.txt', '1 Keep\n2 Remove\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))

    _git(other, 'rm', '-r', 'profile_Remove')
    text_io.write_text(other / 'profile_info.txt', '1 Keep\n')
    _git(other, 'add', 'profile_info.txt')
    _git(other, 'commit', '-m', 'delete remove')
    first_sha = _git(other, 'rev-parse', 'HEAD')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))

    def advance_upstream(_question: dict[str, Any]) -> None:
        _git(other, 'rm', '-r', 'profile_Keep')
        text_io.write_text(other / 'profile_info.txt', '')
        _git(other, 'add', 'profile_info.txt')
        _git(other, 'commit', '-m', 'delete keep too')
        _git(other, 'push', 'origin', 'main')
        _git(local, 'fetch', 'origin')

    pulled = _command(peer, 'git_pull', [True], on_question=advance_upstream)
    assert pulled['questions'][0]['title'] == 'Delete profiles?'
    assert _git(local, 'rev-parse', 'HEAD') == first_sha
    assert (local / 'profile_Keep/config.txt').is_file()
    assert pulled['git']['behind'] == 1


def test_pull_preserves_2020_source_layout_opened_for_pro(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = local / 'profile_Desk'
    desk.mkdir(parents=True)
    text_io.write_text(desk / 'config.txt', 'z4 KeyFour\n')
    text_io.write_text(desk / 'key4.txt', 'DELAY 10\n')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'dp20 tree')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'notes.txt', 'readme\n')
    _git(other, 'add', 'notes.txt')
    _git(other, 'commit', '-m', 'notes only')
    _git(other, 'push', 'origin', 'main')

    opened = _command(peer, 'open_folder', [False, True], path=str(local))
    assert opened['device_model'] == 'pro'
    assert [key['slot'] for key in opened['profile']['keys']] == [4]
    pulled = _command(peer, 'git_pull')
    assert pulled['device_model'] == 'pro'
    assert [key['slot'] for key in pulled['profile']['keys']] == [4]


def test_failed_reload_after_pull_disables_save_and_editing(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'profile_Desk/key1.txt', 'DELAY 99\n')
    (other / 'profile_info.txt').unlink()
    (other / 'profile_info.txt').mkdir()
    text_io.write_text(other / 'profile_info.txt/block', 'x\n')
    _git(other, 'add', 'profile_Desk/key1.txt', 'profile_info.txt')
    _git(other, 'commit', '-m', 'corrupt profile_info')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    failed = _command(peer, 'git_pull', [None, None])
    assert failed['editable'] is False
    assert failed['target_unknown'] is True
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 99\n'
    refused_save = _command(peer, 'save', [None])
    assert refused_save['questions'][0]['kind'] == 'showerror'
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 99\n'


def test_push_targets_upstream_remote_ignoring_push_default(peer: Peer, tmp_path: Path) -> None:
    remote, local, _ = _clone_pair(tmp_path)
    mirror = tmp_path / 'mirror.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(mirror))
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(local, 'remote', 'add', 'mirror', str(mirror))
    _git(local, 'push', 'mirror', 'main')
    _git(local, 'config', 'remote.pushDefault', 'mirror')
    mirror_before = _git(mirror, 'rev-parse', 'refs/heads/main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    text_io.write_text(desk / 'key1.txt', 'DELAY 42\n')
    _command(peer, 'git_commit', message='for origin')
    pushed = _command(peer, 'git_push')
    head_sha = _git(local, 'rev-parse', 'HEAD')
    assert pushed['git']['ahead'] == 0
    assert _git(remote, 'rev-parse', 'refs/heads/main') == head_sha
    assert _git(mirror, 'rev-parse', 'refs/heads/main') == mirror_before


def test_tracked_build_outputs_are_reported_and_untracked_without_undoing_rm_cached(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'tracked'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    (desk / 'key1.dsb').write_bytes(b'old-bytecode')
    _git(folder, 'init')
    _git(
        folder,
        'add',
        '-f',
        'profile_info.txt',
        'profile_Desk/config.txt',
        'profile_Desk/key1.txt',
        'profile_Desk/key1.dsb',
    )
    _git(folder, 'commit', '-m', 'tracked dsb')

    (desk / 'key1.dsb').write_bytes(b'new-bytecode')
    opened = _command(peer, 'open_folder', [True, True], path=str(folder))
    assert opened['git']['dirty_count'] == 0
    text_io.write_text(desk / 'key1.txt', 'DELAY 25\n')
    committed = _command(peer, 'git_commit', message='ignore modified tracked dsb')
    assert committed['git']['dirty_count'] == 0
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.dsb') == 'old-bytecode'
    assert (desk / 'key1.dsb').read_bytes() == b'new-bytecode'

    (desk / 'state_dpp.sps').write_bytes(b'state1')
    _git(folder, 'add', '-f', 'profile_Desk/state_dpp.sps')
    _git(folder, 'commit', '-m', 'track state')
    _git(folder, 'rm', '--cached', 'profile_Desk/state_dpp.sps')
    text_io.write_text(desk / 'key1.txt', 'DELAY 30\n')
    refreshed = _command(peer, 'git_refresh')
    assert refreshed['git']['dirty_count'] == 1
    kept = _command(peer, 'git_commit', message='keep staged removal untouched')
    assert kept['git']['dirty_count'] == 0
    assert 'profile_Desk/state_dpp.sps' not in _git(folder, 'ls-files').splitlines()
    assert (desk / 'state_dpp.sps').read_bytes() == b'state1'

    # Force-added standalone build output does not show dirty_count=1 and stays out of HEAD (dpc-k0x).
    (desk / 'key2.dsb').write_bytes(b'forced-only')
    _git(folder, 'add', '-f', 'profile_Desk/key2.dsb')
    assert _command(peer, 'git_refresh')['git']['dirty_count'] == 0
    text_io.write_text(desk / 'key1.txt', 'DELAY 40\n')
    after_force = _command(peer, 'git_commit', message='skip force-added dsb')
    assert after_force['git']['dirty_count'] == 0
    assert 'profile_Desk/key2.dsb' not in _git(folder, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines()


def test_end_rem_with_trailing_comment_still_triggers_password_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'rem'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'REM_BLOCK\nexplanation\nEND_REM // done\nSTRING synthetic_pw\n')
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'git_init')
    cancelled = _command(peer, 'git_commit', [False], message='after rem')
    assert cancelled['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'profile_Desk/key1.txt:4' in cancelled['questions'][0]['message']
    assert 'synthetic_pw' not in cancelled['questions'][0]['message']


def test_commit_uses_private_temp_index_preserving_concurrent_staged_entries(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'isolated'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    text_io.write_text(desk / 'key1.txt', 'STRING pending\n')
    _command(peer, 'open_folder', [True, True], path=str(folder))

    staged = SystemGit().prepare_commit(str(folder))
    assert staged.tree_sha
    assert _git(folder, 'diff', '--cached', '--name-only') == ''

    def stage_concurrent(question: dict[str, Any]) -> None:
        if question['kind'] != 'askyesno_warning':
            return
        text_io.write_text(desk / 'key2.txt', 'STRING concurrent_pw\n')
        _git(folder, 'add', 'profile_Desk/key2.txt')

    cancelled = _command(peer, 'git_commit', [False], on_question=stage_concurrent, message='cancel')
    assert cancelled['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert _git(folder, 'diff', '--cached', '--name-only').splitlines() == ['profile_Desk/key2.txt']

    _git(folder, 'reset', '-q', 'HEAD', '--', 'profile_Desk/key2.txt')
    (desk / 'key2.txt').unlink()

    refused_index = _command(peer, 'git_commit', [True, None], on_question=stage_concurrent, message='confirm')
    assert refused_index['questions'][1]['kind'] == 'showerror'
    assert 'Git index changed' in refused_index['questions'][1]['message']
    assert _git(folder, 'diff', '--cached', '--name-only').splitlines() == ['profile_Desk/key2.txt']

    _git(folder, 'reset', '-q', 'HEAD', '--', 'profile_Desk/key2.txt')
    (desk / 'key2.txt').unlink()

    def switch_branch(question: dict[str, Any]) -> None:
        if question['kind'] != 'askyesno_warning':
            return
        _git(folder, 'checkout', '-b', 'side')

    refused_branch = _command(peer, 'git_commit', [True, None], on_question=switch_branch, message='on main')
    assert refused_branch['questions'][1]['kind'] == 'showerror'
    assert 'HEAD changed' in refused_branch['questions'][1]['message']
    assert _git(folder, 'rev-parse', '--abbrev-ref', 'HEAD') == 'side'
    assert _git(folder, 'log', '-n', '1', '--format=%s') == 'base'

    text_io.write_text(folder / 'notes.txt', 'cleanly staged\n')
    _git(folder, 'add', 'notes.txt')
    text_io.write_text(desk / 'key1.txt', 'DELAY 33\n')
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(hook, '#!/bin/sh\nexit 1\n')
    hook.chmod(0o755)
    failed_with_staged = _command(peer, 'git_commit', [None], message='fail keeps staged')
    assert failed_with_staged['questions'][0]['kind'] == 'showerror'
    assert _git(folder, 'diff', '--cached', '--name-only').splitlines() == ['notes.txt']
    hook.unlink()

    committed = _command(peer, 'git_commit', message='commit staged and worktree')
    assert committed['git']['last_commit'].endswith(' commit staged and worktree')
    assert _git(folder, 'show', 'HEAD:notes.txt') == 'cleanly staged'
    assert _git(folder, 'show', 'HEAD:profile_Desk/key1.txt') == 'DELAY 33'


def test_cancelled_save_and_nested_save_commit_preserve_2020_key_slots(peer: Peer, tmp_path: Path) -> None:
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

    opened = _command(peer, 'open_folder', [False, True], path=str(local))
    assert [key['slot'] for key in opened['profile']['keys']] == [4]

    _command(peer, 'save', [False])
    text_io.write_text(other / 'notes1.txt', 'first\n')
    _git(other, 'add', 'notes1.txt')
    _git(other, 'commit', '-m', 'notes 1')
    _git(other, 'push', 'origin', 'main')
    after_cancelled_save = _command(peer, 'git_pull')
    assert [key['slot'] for key in after_cancelled_save['profile']['keys']] == [4]

    _command(peer, 'store_header', text='REM pro layout\n')
    _command(peer, 'git_commit', [True, True], message='save and commit pro layout')
    _command(peer, 'git_push')
    _git(other, 'pull', '--ff-only', 'origin', 'main')
    text_io.write_text(other / 'notes2.txt', 'second\n')
    _git(other, 'add', 'notes2.txt')
    _git(other, 'commit', '-m', 'notes 2')
    _git(other, 'push', 'origin', 'main')
    after_nested_save = _command(peer, 'git_pull')
    assert [key['slot'] for key in after_nested_save['profile']['keys']] == [4]


def test_partial_merge_failure_disables_save_and_editing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'profile_Desk/key1.txt', 'DELAY 400\n')
    _git(other, 'add', 'profile_Desk/key1.txt')
    _git(other, 'commit', '-m', 'update key1')
    _git(other, 'push', 'origin', 'main')

    class _PartialFailGit(SystemGit):
        def merge_ff_only(self, repo_root: str, target_sha: str) -> str:
            del repo_root, target_sha
            text_io.write_text(desk / 'key1.txt', 'DELAY 400\n')
            raise GitError('git merge failed on locked file.')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=_PartialFailGit())
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_folder', [True, True], path=str(local))
        failed = _command(client, 'git_pull', [None])
        assert failed['editable'] is False
        assert failed['target_unknown'] is True
        refused_save = _command(client, 'save', [None])
        assert refused_save['questions'][0]['kind'] == 'showerror'
        assert text_io.read_text(desk / 'key1.txt') == 'DELAY 400\n'
    finally:
        client.close()


def test_pull_refreshes_open_pad_copy_metadata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, local, other = _clone_pair(tmp_path)
    store = PadCopyStore(local)
    copy = store.create('pro', name='Desk', serial='ABC12345')
    _profile(copy.folder, 'Main')
    text_io.write_text(copy.folder / 'profile_info.txt', '1 Main\n')
    text_io.write_text(local / '.gitignore', '*.dsb\nstate_dpp.sps\nlast_open.json\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'pad copy')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    other_pad_json = other / 'pads' / copy.folder.name / 'pad.json'
    updated_json = text_io.read_text(other_pad_json).replace('"Desk"', '"Home"').replace('"ABC12345"', '"DEF45678"')
    text_io.write_text(other_pad_json, updated_json)
    _git(other, 'add', str(other_pad_json.relative_to(other)))
    _git(other, 'commit', '-m', 'update pad metadata')
    _git(other, 'push', 'origin', 'main')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=local)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'open_pad_copy', folder=copy.folder.name)
        assert opened['pad_copy']['pad_name'] == 'Desk'
        assert opened['pad_copy']['serial'] == 'ABC12345'
        client.core.app.session.pad = {'serial': 'ABC12345'}
        pulled = _command(client, 'git_pull')
        assert pulled['pad_copy']['pad_name'] == 'Home'
        assert pulled['pad_copy']['serial'] == 'DEF45678'
        assert client.core.app.session.pad is None
    finally:
        client.close()


def test_pull_confirms_empty_profile_folder_deletion(peer: Peer, tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    _profile(local, 'Keep')
    empty = local / 'profile_Empty'
    empty.mkdir(parents=True)
    text_io.write_text(empty / '.keep', '')
    text_io.write_text(local / 'profile_info.txt', '1 Keep\n2 Empty\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'with empty profile')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    _git(other, 'rm', '-r', 'profile_Empty')
    text_io.write_text(other / 'profile_info.txt', '1 Keep\n')
    _git(other, 'add', 'profile_info.txt')
    _git(other, 'commit', '-m', 'delete empty profile')
    _git(other, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [True, True], path=str(local))
    refused = _command(peer, 'git_pull', [False])
    assert refused['questions'][0]['title'] == 'Delete profiles?'
    assert 'Empty' in refused['questions'][0]['message']
    assert (empty / '.keep').is_file()


def test_push_refuses_ambiguous_multiple_merge_refs(peer: Peer, tmp_path: Path) -> None:
    remote, local, _ = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')
    _git(local, 'push', 'origin', 'HEAD:refs/heads/other')
    _git(local, 'config', '--add', 'branch.main.merge', 'refs/heads/other')
    main_before = _git(remote, 'rev-parse', 'refs/heads/main')
    other_before = _git(remote, 'rev-parse', 'refs/heads/other')

    _command(peer, 'open_folder', [True, True], path=str(local))
    text_io.write_text(desk / 'key1.txt', 'DELAY 55\n')
    _command(peer, 'git_commit', message='ambiguous upstream')
    refused = _command(peer, 'git_push', [None])
    assert refused['questions'][0]['kind'] == 'showerror'
    assert 'multiple upstream' in refused['questions'][0]['message']
    assert _git(remote, 'rev-parse', 'refs/heads/main') == main_before
    assert _git(remote, 'rev-parse', 'refs/heads/other') == other_before


def test_commit_refuses_in_progress_merge_runs_hooks_and_supports_sha256(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'sha256_repo'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init', '--object-format=sha256')
    _git(folder, 'add', 'profile_info.txt')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(hook, '#!/bin/sh\nexit 1\n')
    hook.chmod(0o755)
    blocked_unborn = _command(peer, 'git_commit', [None], message='unborn hook blocks')
    assert blocked_unborn['questions'][0]['kind'] == 'showerror'
    v2_lines = _git(folder, 'status', '--porcelain=v2').splitlines()
    assert any(line.startswith('1 A. ') and line.endswith(' profile_info.txt') for line in v2_lines)
    assert any(line.startswith('1 .A ') and line.endswith(' profile_Desk/key1.txt') for line in v2_lines)
    hook.unlink()

    initial = _command(peer, 'git_commit', message='sha256 initial')
    assert initial['git']['last_commit'].endswith(' sha256 initial')
    head_before = _git(folder, 'rev-parse', 'HEAD')
    assert len(head_before) == 64

    text_io.write_text(desk / 'key1.txt', 'DELAY 20\n')
    merge_head = folder / '.git' / 'MERGE_HEAD'
    text_io.write_text(merge_head, head_before + '\n')
    blocked_merge = _command(peer, 'git_commit', [None], message='during merge')
    assert blocked_merge['questions'][0]['kind'] == 'showerror'
    assert 'in-progress git merge' in blocked_merge['questions'][0]['message']
    merge_head.unlink()

    committed = _command(peer, 'git_commit', message='sha256 checkpoint')
    assert committed['git']['last_commit'].endswith(' sha256 checkpoint')
    assert len(_git(folder, 'rev-parse', 'HEAD')) == 64


def test_define_alias_end_rem_still_triggers_password_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'define_rem'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DEFINE DONE END_REM\nREM_BLOCK\nDONE\nSTRING synthetic_pw\n')
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'git_init')
    cancelled = _command(peer, 'git_commit', [False], message='define alias')
    assert cancelled['questions'][0]['title'] == 'Possible typed passwords in scripts'
    assert 'profile_Desk/key1.txt:4' in cancelled['questions'][0]['message']
    assert 'synthetic_pw' not in cancelled['questions'][0]['message']


def test_pull_keeps_open_pad_copy_in_original_library_after_library_root_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, lib_a, other = _clone_pair(tmp_path)
    store_a = PadCopyStore(lib_a)
    copy_a = store_a.create('pro', name='LibA', serial='AAA11111')
    _profile(copy_a.folder, 'Main')
    text_io.write_text(copy_a.folder / 'profile_info.txt', '1 Main\n')
    text_io.write_text(lib_a / '.gitignore', '*.dsb\nstate_dpp.sps\nlast_open.json\n')
    _git(lib_a, 'add', '.')
    _git(lib_a, 'commit', '-m', 'lib a')
    _git(lib_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(other))
    other_pad = other / 'pads' / copy_a.folder.name / 'pad.json'
    text_io.write_text(other_pad, text_io.read_text(other_pad).replace('"LibA"', '"LibAUpdated"'))
    _git(other, 'add', str(other_pad.relative_to(other)))
    _git(other, 'commit', '-m', 'rename in lib a')
    _git(other, 'push', 'origin', 'main')

    lib_b = tmp_path / 'lib_b'
    store_b = PadCopyStore(lib_b)
    copy_b = store_b.create('pro', name='WrongLibB', serial='AAA11111')
    _profile(copy_b.folder, 'Wrong')
    text_io.write_text(copy_b.folder / 'profile_info.txt', '1 Wrong\n')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=lib_a)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_pad_copy', folder=copy_a.folder.name)
        _command(client, 'set_library_root', path=str(lib_b))
        pulled = _command(client, 'git_pull')
        assert pulled['pad_copy']['pad_name'] == 'LibAUpdated'
        assert client.core.app.session.pad_copy is not None
        assert client.core.app.session.pad_copy.folder == copy_a.folder
    finally:
        client.close()
