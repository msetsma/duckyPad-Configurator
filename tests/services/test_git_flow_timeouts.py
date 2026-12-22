import http.server
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path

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
from services.test_git_flow import _clone_pair, _command, _git, _profile


@pytest.fixture(autouse=True)
def _git_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    for key in ('GIT_SSH_COMMAND', 'GIT_SSH', 'GIT_CONFIG_PARAMETERS', 'GIT_CONFIG_COUNT'):
        monkeypatch.delenv(key, raising=False)


@contextmanager
def _peer_with_git(git: SystemGit) -> Iterator[Peer]:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), git=git)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        yield client
    finally:
        client.close()


@contextmanager
def _hanging_http_server(hold_seconds: float = 15.0) -> Iterator[str]:
    release = threading.Event()

    class HangingHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            release.wait(timeout=hold_seconds)
            with suppress(OSError):
                self.send_response(500)
                self.end_headers()

        def do_POST(self) -> None:
            self.do_GET()

        def log_request(self, code: int | str = '-', size: int | str = '-') -> None:
            del code, size

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), HangingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_address[1]}/repo.git'
    finally:
        release.set()
        server.shutdown()
        server.server_close()


@contextmanager
def _hanging_tcp_server(hold_seconds: float = 15.0) -> Iterator[int]:
    release = threading.Event()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(('127.0.0.1', 0))
    srv.listen(4)
    srv.settimeout(0.2)
    port = srv.getsockname()[1]
    clients: list[socket.socket] = []

    def accept_loop() -> None:
        while not release.is_set():
            try:
                conn, _ = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            clients.append(conn)
            threading.Thread(target=lambda c=conn: release.wait(timeout=hold_seconds), daemon=True).start()

    thread = threading.Thread(target=accept_loop, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        release.set()
        srv.close()
        for conn in clients:
            with suppress(OSError):
                conn.close()
        thread.join(timeout=2.0)


@contextmanager
def _auth_http_server() -> Iterator[str]:
    class AuthHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(401)
            self.send_header('WWW-Authenticate', 'Basic realm="test"')
            self.end_headers()

        def log_request(self, code: int | str = '-', size: int | str = '-') -> None:
            del code, size

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), AuthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_address[1]}/repo.git'
    finally:
        server.shutdown()
        server.server_close()


def test_default_network_and_commit_timeouts_allow_sign_in() -> None:
    git = SystemGit()
    assert git.commit_timeout >= 180.0
    assert git.network_timeout >= 180.0


def test_unborn_first_commit_bounds_hanging_http_helper(tmp_path: Path) -> None:
    folder = tmp_path / 'unborn_hang'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init', '-b', 'main')

    with _hanging_http_server(hold_seconds=25.0) as url:
        _git(folder, 'remote', 'add', 'origin', url)
        # Direct adapter call returns tightly within the 2.0 s limit.
        start = time.monotonic()
        with pytest.raises(GitError, match='timed out'):
            SystemGit().remote_heads(str(folder), 'origin', timeout=2.0, allow_prompts=False)
        assert time.monotonic() - start < 4.0

        # Real Peer git_commit uses the 5 s unborn limit, asks "Could not check the remote", and commits.
        with _peer_with_git(SystemGit()) as peer:
            _command(peer, 'open_folder', [True, True], path=str(folder))
            start = time.monotonic()
            question_elapsed: list[float] = []
            committed = _command(
                peer,
                'git_commit',
                [True],
                on_question=lambda _q: question_elapsed.append(time.monotonic() - start),
                message='first',
            )
            assert question_elapsed and question_elapsed[0] < 9.0, f'unborn check waited {question_elapsed}'
            assert committed['questions'][0]['title'] == 'Could not check the remote'
            assert committed['git']['last_commit'].endswith(' first')


def test_pull_and_push_bound_hanging_http_helper_with_actionable_message(tmp_path: Path) -> None:
    remote, local, _ = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')

    with _hanging_http_server(hold_seconds=15.0) as url:
        _git(local, 'remote', 'set-url', 'origin', url)
        fast_git = SystemGit(network_timeout=1.5)
        start = time.monotonic()
        with pytest.raises(GitError, match='timed out'):
            fast_git.fetch(str(local))
        assert time.monotonic() - start < 3.5

        with _peer_with_git(fast_git) as peer:
            _command(peer, 'open_folder', [True, True], path=str(local))
            start = time.monotonic()
            pulled = _command(peer, 'git_pull', [None])
            assert time.monotonic() - start < 7.0
            pull_err = pulled['questions'][0]['message'].lower()
            assert 'timed out' in pull_err
            assert 'sign-in' in pull_err or 'network' in pull_err

            text_io.write_text(desk / 'key1.txt', 'DELAY 20\n')
            _command(peer, 'git_commit', message='ahead')
            start = time.monotonic()
            pushed = _command(peer, 'git_push', [None])
            assert time.monotonic() - start < 7.0
            push_err = pushed['questions'][0]['message'].lower()
            assert 'timed out' in push_err
            assert 'sign-in' in push_err or 'network' in push_err
            assert remote.is_dir()


def test_slow_pre_commit_hook_is_killed_within_limit_and_reports_lock(tmp_path: Path) -> None:
    folder = tmp_path / 'slow_pre_commit'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    marker = tmp_path / 'hook_escaped'
    hook = folder / '.git' / 'hooks' / 'pre-commit'
    text_io.write_text(hook, f'#!/bin/sh\nsleep 15\ntouch "{marker.as_posix()}"\n')
    hook.chmod(0o755)

    text_io.write_text(desk / 'key1.txt', 'DELAY 20\n')
    with _peer_with_git(SystemGit(commit_timeout=1.5)) as peer:
        _command(peer, 'open_folder', [True, True], path=str(folder))
        start = time.monotonic()
        failed = _command(peer, 'git_commit', [None], message='slow hook')
        elapsed = time.monotonic() - start
        assert elapsed < 8.0, f'pre-commit timeout waited {elapsed:.2f}s'
        err = failed['questions'][0]['message']
        assert 'timed out' in err
        assert 'index.lock' in err
        lock = folder / '.git' / 'index.lock'
        assert lock.exists()
        lock.unlink()
        assert not marker.exists()


def test_cut_off_merge_bounds_time_and_disables_editing(tmp_path: Path) -> None:
    remote, local, other = _clone_pair(tmp_path)
    desk = _profile(local, 'Desk')
    text_io.write_text(local / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(local, 'add', '.')
    _git(local, 'commit', '-m', 'base')
    _git(local, 'push', '-u', 'origin', 'main')

    _git(tmp_path, 'clone', str(remote), str(other))
    text_io.write_text(other / 'profile_Desk/key1.txt', 'DELAY 99\n')
    _git(other, 'add', '.')
    _git(other, 'commit', '-m', 'upstream change')
    _git(other, 'push', 'origin', 'main')

    marker = tmp_path / 'post_merge_escaped'
    hook = local / '.git' / 'hooks' / 'post-merge'
    text_io.write_text(hook, f'#!/bin/sh\nsleep 15\ntouch "{marker.as_posix()}"\n')
    hook.chmod(0o755)

    with _peer_with_git(SystemGit(command_timeout=1.5)) as peer:
        _command(peer, 'open_folder', [True, True], path=str(local))
        start = time.monotonic()
        failed = _command(peer, 'git_pull', [None])
        elapsed = time.monotonic() - start
        assert elapsed < 8.0, f'merge timeout waited {elapsed:.2f}s'
        assert 'timed out' in failed['questions'][0]['message']
        assert not failed['editable']
        assert not marker.exists()


def test_unborn_check_suppresses_askpass_gcm_and_ssh_prompts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    folder = tmp_path / 'no_prompts'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    _git(folder, 'init', '-b', 'main')

    marker = tmp_path / 'askpass_invoked'
    askpass = tmp_path / 'askpass.sh'
    text_io.write_text(askpass, f'#!/bin/sh\ntouch "{marker.as_posix()}"\nsleep 10\necho secret\n')
    askpass.chmod(0o755)
    _git(folder, 'config', 'core.askPass', askpass.as_posix())
    monkeypatch.setenv('GIT_ASKPASS', askpass.as_posix())
    monkeypatch.setenv('SSH_ASKPASS', askpass.as_posix())

    with _auth_http_server() as url, _peer_with_git(SystemGit()) as peer:
        _git(folder, 'remote', 'add', 'origin', url)
        _command(peer, 'open_folder', [True, True], path=str(folder))
        start = time.monotonic()
        cancelled = _command(peer, 'git_commit', [False], message='first')
        elapsed = time.monotonic() - start
        assert elapsed < 5.0, f'unborn auth check waited {elapsed:.2f}s'
        assert cancelled['questions'][0]['title'] == 'Could not check the remote'
        assert not marker.exists()

    # Verify a hanging SSH helper (including Windows OpenSSH when present) is killed within the limit
    # and receives BatchMode=yes on the non-interactive check.
    args_log = tmp_path / 'ssh_args.txt'
    shim_dir = tmp_path / 'bin'
    shim_dir.mkdir()
    ssh_shim = shim_dir / 'ssh'
    text_io.write_text(ssh_shim, f'#!/bin/sh\nprintf "%s\\n" "$@" > "{args_log.as_posix()}"\nexit 1\n')
    ssh_shim.chmod(0o755)
    _git(folder, 'config', 'core.sshCommand', f'{ssh_shim.as_posix()} -i keyfile')
    _git(folder, 'remote', 'set-url', 'origin', 'ssh://git@127.0.0.1:22/repo.git')
    with pytest.raises(GitError):
        SystemGit().remote_heads(str(folder), 'origin', timeout=2.0, allow_prompts=False)
    logged_args = text_io.read_text(args_log)
    assert 'BatchMode=yes' in logged_args
    assert 'keyfile' in logged_args

    if sys.platform == 'win32':
        win_ssh = Path(os.environ.get('SYSTEMROOT', r'C:\Windows')) / 'System32' / 'OpenSSH' / 'ssh.exe'
        if win_ssh.is_file():
            _git(folder, 'config', 'core.sshCommand', win_ssh.as_posix())
            with _hanging_tcp_server(hold_seconds=15.0) as port:
                _git(folder, 'remote', 'set-url', 'origin', f'ssh://git@127.0.0.1:{port}/repo.git')
                start = time.monotonic()
                with pytest.raises(GitError, match='timed out'):
                    SystemGit().remote_heads(str(folder), 'origin', timeout=1.5, allow_prompts=False)
                assert time.monotonic() - start < 3.5


def test_background_fsmonitor_daemon_survives_normal_git_call(tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    folder = tmp_path / 'fsmon_repo'
    folder.mkdir()
    _git(folder, 'init')
    _git(folder, 'config', 'core.fsmonitor', 'true')
    try:
        status = SystemGit().inspect(str(folder))
        assert status.repo_root is not None
        out = _git(folder, 'fsmonitor--daemon', 'status')
        assert 'watching' in out.lower()
    finally:
        with suppress(subprocess.CalledProcessError, OSError):
            _git(folder, 'fsmonitor--daemon', 'stop')
