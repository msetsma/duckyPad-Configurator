import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.git_repo import SystemGit
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_rules import GitRepoKind
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from services.test_git_flow import _command, _git


def _completed(
    args: Sequence[str], code: int = 0, out: bytes = b'', err: bytes = b''
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(list(args), code, out, err)


def test_macos_usr_bin_git_stub_is_never_started_when_xcode_select_fails(tmp_path: Path) -> None:
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    started: list[list[str]] = []
    tools_installed = False

    def fake_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        del env, input_bytes, timeout
        started.append(list(args))
        if args[0] == 'xcode-select' or args[0].endswith('/xcode-select'):
            if tools_installed:
                return _completed(args, 0, b'/Library/Developer/CommandLineTools\n')
            return _completed(args, 2, b'', b'xcode-select: error: unable to get active developer directory\n')
        if args[0] == '/usr/bin/git':
            if not tools_installed:
                raise AssertionError('Apple /usr/bin/git stub must never be started without developer tools')
            if '--version' in args:
                return _completed(args, 0, b'git version 2.39.3 (Apple Git-146)\n')
            if 'rev-parse' in args:
                return _completed(args, 0, f'{repo}\n'.encode())
            if 'status' in args:
                return _completed(args, 0, b'# branch.oid (initial)\0# branch.head main\0')
        return _completed(args, 1)

    git = SystemGit(platform='darwin', which=lambda _: '/usr/bin/git', runner=fake_runner)

    # Without developer tools: reports unavailable with install instructions, never starts /usr/bin/git.
    status = git.inspect(str(repo))
    assert status.kind == GitRepoKind.UNAVAILABLE
    assert status.error is not None and 'xcode-select --install' in status.error
    assert all(cmd[0] != '/usr/bin/git' for cmd in started)

    with pytest.raises(GitError, match='xcode-select --install'):
        git.init(str(tmp_path / 'fresh'))
    assert all(cmd[0] != '/usr/bin/git' for cmd in started)

    # After tools are installed, Refresh (inspect) succeeds without a restart.
    tools_installed = True
    refreshed = git.inspect(str(repo))
    assert refreshed.kind == GitRepoKind.REPO
    assert any(cmd[0] == '/usr/bin/git' for cmd in started)


def test_macos_homebrew_git_ignores_missing_xcode_select(tmp_path: Path) -> None:
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    started: list[list[str]] = []

    def fake_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        del env, input_bytes, timeout
        started.append(list(args))
        if 'xcode-select' in args[0]:
            raise AssertionError('Homebrew git must not invoke xcode-select')
        if '--version' in args:
            return _completed(args, 0, b'git version 2.47.0\n')
        if 'rev-parse' in args:
            return _completed(args, 0, f'{repo}\n'.encode())
        if 'status' in args:
            return _completed(args, 0, b'# branch.oid (initial)\0# branch.head main\0')
        return _completed(args, 1)

    git = SystemGit(platform='darwin', which=lambda _: '/opt/homebrew/bin/git', runner=fake_runner)
    status = git.inspect(str(repo))
    assert status.kind == GitRepoKind.REPO
    assert all('xcode-select' not in cmd[0] for cmd in started)


def test_open_and_save_non_repo_folder_starts_zero_git_processes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / 'plain_profiles'
    prof = folder / 'profile_Desk'
    prof.mkdir(parents=True)
    text_io.write_text(prof / 'config.txt', 'z1 A\n')
    text_io.write_text(prof / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')

    # Ensure no ancestor repo interferes and GIT_DIR pointing elsewhere does not trigger git.
    other_repo = tmp_path / 'other_repo'
    other_repo.mkdir()
    _git(other_repo, 'init')
    monkeypatch.setenv('GIT_DIR', str(other_repo / '.git'))
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path))

    started: list[list[str]] = []

    def counting_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        del env, input_bytes, timeout
        started.append(list(args))
        raise AssertionError(f'Unexpected subprocess for non-repo folder: {args}')

    git = SystemGit(platform='darwin', which=lambda _: '/usr/bin/git', runner=counting_runner)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=git)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'open_folder', [True, True], path=str(folder))
        assert opened['git']['kind'] == 'not_repo'
        _command(client, 'select_key', slot=0)
        _command(client, 'store_script', profile=0, slot=0, tab='press', text='DELAY 20\n')
        saved = _command(client, 'save', [True])
        assert saved['git']['kind'] == 'not_repo'
        assert started == []
    finally:
        client.close()


def test_git_file_and_ceiling_directories_and_refresh_on_non_repo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # 1. A .git file (worktree/submodule) is detected as a possible repo.
    parent = tmp_path / 'parent'
    child = parent / 'sub'
    child.mkdir(parents=True)
    text_io.write_text(parent / '.git', 'gitdir: ../real_gitdir\n')
    called = 0

    def spy_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        nonlocal called
        del env, input_bytes, timeout
        called += 1
        if '--version' in args:
            return _completed(args, 0, b'git version 2.45.0\n')
        return _completed(args, 128, b'', b'fatal: not a git repository\n')

    git = SystemGit(platform='linux', which=lambda _: '/usr/bin/git', runner=spy_runner)
    monkeypatch.delenv('GIT_CEILING_DIRECTORIES', raising=False)
    assert git.inspect(str(child)).kind == GitRepoKind.NOT_REPO
    assert called > 0  # .git file was seen, so git was invoked

    # 2. GIT_CEILING_DIRECTORIES blocks walking up to parent/.git -> 0 processes started.
    called = 0
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(parent))
    assert git.inspect(str(child)).kind == GitRepoKind.NOT_REPO
    assert called == 0

    # 3. GIT_CEILING_DIRECTORIES naming child itself does NOT block walking up to parent/.git.
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(child))
    assert git.inspect(str(child)).kind == GitRepoKind.NOT_REPO
    assert called > 0

    # 4. Explicit verify_git=True (used by GitRefresh) still checks Git version/stub on a non-repo folder.
    called = 0
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(parent))
    old_git = SystemGit(
        platform='linux',
        which=lambda _: '/usr/bin/git',
        runner=lambda args, **_kw: _completed(args, 0, b'git version 2.25.1\n'),
    )
    status = old_git.inspect(str(child), verify_git=True)
    assert status.kind == GitRepoKind.UNAVAILABLE
    assert status.error is not None and '2.26' in status.error and '2.25.1' in status.error


def test_macos_refresh_recovers_after_tools_installed_without_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / 'profiles'
    prof = folder / 'profile_Desk'
    prof.mkdir(parents=True)
    text_io.write_text(prof / 'config.txt', 'z1 A\n')
    text_io.write_text(prof / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path))

    tools_installed = False
    started: list[list[str]] = []

    def fake_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        del env, input_bytes, timeout
        started.append(list(args))
        if args[0] == 'xcode-select' or args[0].endswith('/xcode-select'):
            if tools_installed:
                return _completed(args, 0, b'/Library/Developer/CommandLineTools\n')
            return _completed(args, 2, b'', b'unable to get active developer directory\n')
        if args[0] == '/usr/bin/git':
            if not tools_installed:
                raise AssertionError('Apple /usr/bin/git stub must never be started')
            if '--version' in args:
                return _completed(args, 0, b'git version 2.39.3\n')
            return _completed(args, 128, b'', b'fatal: not a git repository\n')
        return _completed(args, 1)

    git = SystemGit(platform='darwin', which=lambda _: '/usr/bin/git', runner=fake_runner)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=git)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'open_folder', [True, True], path=str(folder))
        assert opened['git']['kind'] == 'not_repo'
        assert started == []
        # Clicking Refresh checks xcode-select without starting /usr/bin/git and reports install steps.
        missing = _command(client, 'git_refresh')
        assert missing['git']['kind'] == 'unavailable'
        assert 'xcode-select --install' in missing['git']['error']
        assert all(cmd[0] != '/usr/bin/git' for cmd in started)
        # Installing the tools and pressing Refresh recovers without restarting the core.
        tools_installed = True
        recovered = _command(client, 'git_refresh')
        assert recovered['git']['kind'] == 'not_repo'
        assert any(cmd[0] == '/usr/bin/git' for cmd in started)
    finally:
        client.close()


def test_pyinstaller_library_paths_are_restored_in_git_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    captured: list[dict[str, str]] = []

    def capture_runner(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        del input_bytes, timeout
        captured.append(dict(env))
        if '--version' in args:
            return _completed(args, 0, b'git version 2.45.0\n')
        return _completed(args, 128, b'', b'fatal: not a git repository\n')

    monkeypatch.setenv('LD_LIBRARY_PATH', '/tmp/_MEI12345')
    monkeypatch.setenv('LD_LIBRARY_PATH_ORIG', '/usr/local/lib')
    monkeypatch.setenv('DYLD_LIBRARY_PATH', '/tmp/_MEI12345')
    monkeypatch.setenv('DYLD_LIBRARY_PATH_ORIG', '/opt/custom/lib')
    monkeypatch.setenv('DYLD_FRAMEWORK_PATH', '/tmp/_MEI12345')
    monkeypatch.delenv('DYLD_FRAMEWORK_PATH_ORIG', raising=False)

    # When frozen, _ORIG values are restored and vars without _ORIG are removed.
    monkeypatch.setattr('sys.frozen', True, raising=False)
    git = SystemGit(platform='linux', which=lambda _: '/usr/bin/git', runner=capture_runner)
    git.inspect(str(repo))
    assert captured
    env = captured[0]
    assert env['LD_LIBRARY_PATH'] == '/usr/local/lib'
    assert 'LD_LIBRARY_PATH_ORIG' not in env
    assert env['DYLD_LIBRARY_PATH'] == '/opt/custom/lib'
    assert 'DYLD_LIBRARY_PATH_ORIG' not in env
    assert 'DYLD_FRAMEWORK_PATH' not in env

    # When frozen and LD_LIBRARY_PATH_ORIG is absent, LD_LIBRARY_PATH is removed.
    captured.clear()
    monkeypatch.delenv('LD_LIBRARY_PATH_ORIG')
    git.inspect(str(repo))
    assert 'LD_LIBRARY_PATH' not in captured[0]

    # When not frozen, user's LD_LIBRARY_PATH is left untouched.
    captured.clear()
    monkeypatch.setattr('sys.frozen', False, raising=False)
    git.inspect(str(repo))
    assert captured[0]['LD_LIBRARY_PATH'] == '/tmp/_MEI12345'


def test_macos_xcode_select_errors_and_bare_repo_and_trailing_slash_ceiling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)

    # Missing/timed-out xcode-select still refuses to launch /usr/bin/git.
    for exc in (FileNotFoundError('xcode-select'), subprocess.TimeoutExpired(['xcode-select', '-p'], 5.0)):

        def failing_runner(
            args: Sequence[str],
            *,
            env: Mapping[str, str],
            input_bytes: bytes | None = None,
            timeout: float | None = None,
            err: Exception = exc,
        ) -> subprocess.CompletedProcess[bytes]:
            del env, input_bytes, timeout
            if 'xcode-select' in args[0]:
                raise err
            raise AssertionError(f'/usr/bin/git must never be started: {args}')

        git = SystemGit(platform='darwin', which=lambda _: '/usr/bin/git', runner=failing_runner)
        status = git.inspect(str(repo))
        assert status.kind == GitRepoKind.UNAVAILABLE
        assert status.error is not None and 'xcode-select --install' in status.error

    # Trailing slash in GIT_CEILING_DIRECTORIES still stops before parent/.git.
    child = repo / 'nested'
    child.mkdir()
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(repo) + '/')
    no_call_git = SystemGit(
        platform='linux',
        which=lambda _: '/usr/bin/git',
        runner=lambda args, **_kw: (_ for _ in ()).throw(AssertionError(f'unexpected call: {args}')),
    )
    assert no_call_git.inspect(str(child)).kind == GitRepoKind.NOT_REPO

    # Bare repository (HEAD + objects/) still invokes git so it reports the real Git error.
    bare = tmp_path / 'bare.git'
    _git(tmp_path, 'init', '--bare', str(bare))
    monkeypatch.delenv('GIT_CEILING_DIRECTORIES', raising=False)
    assert SystemGit().inspect(str(bare)).kind == GitRepoKind.ERROR
