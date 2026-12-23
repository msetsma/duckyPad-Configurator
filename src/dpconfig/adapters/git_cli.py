"""The user's own ``git`` program, run on a profile folder (F5, dpc-x91).

Every call is one plain Git command: Git decides what is allowed, and what it prints reaches the user as a ``GitError``.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from dpconfig.adapters import text_io
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_status import GitStatus, is_script, parse_status, with_ignores, without_secrets


__all__ = ['GitCli', 'SystemGit']

NOT_INSTALLED = 'Git is not installed. Install it from git-scm.com, then press Refresh.'
_NO_FILES = 'Git has no files in this folder: it is empty, or the repository at {root} ignores it.'
_STOPPED = (
    'Git took longer than {timeout} seconds, so the app stopped it. '
    'If Git now says that index.lock exists, delete that file in the .git folder.'
)
_LOCAL_TIMEOUT_S = 60
_HOOK_TIMEOUT_S = 180  # a commit or merge can run hooks, or wait for the passphrase of a signing key
_KILL_WAIT_S = 5
_NETWORK_TIMEOUT_S = 180  # long enough to sign in to GitHub in the window Git opens
_MAC_GITS = ('/opt/homebrew/bin/git', '/usr/local/bin/git')  # an app started from Finder does not have these on PATH
_REPO_VARIABLES = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX')


class GitCli(Protocol):
    """What the Git buttons call; each raises ``GitError`` with Git's own words."""

    def status(self, folder: str) -> GitStatus | None: ...
    def init(self, folder: str) -> None: ...
    def scripts(self, status: GitStatus) -> Mapping[str, str]: ...
    def commit(self, folder: str, message: str) -> None: ...
    def push(self, folder: str, publish_to: str | None) -> None: ...
    def fetch(self, folder: str) -> None: ...
    def upstream_commit(self, folder: str) -> str: ...
    def incoming(self, folder: str, commit: str) -> tuple[str, ...]: ...
    def fast_forward(self, folder: str, commit: str) -> None: ...


def _environment() -> dict[str, str]:
    env = {name: value for name, value in os.environ.items() if name not in _REPO_VARIABLES}
    # No console is attached, so a question asked there would wait for ever; sign-in windows still work.
    env['GIT_TERMINAL_PROMPT'] = '0'
    env.setdefault('SSH_ASKPASS_REQUIRE', 'force')
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        # PyInstaller points this at the app's own libraries, which break the system's git and ssh.
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        env.pop('LD_LIBRARY_PATH', None)
        if original:
            env['LD_LIBRARY_PATH'] = original
    return env


def _program() -> str:
    own = next((path for path in _MAC_GITS if Path(path).is_file()), None) if sys.platform == 'darwin' else None
    program = own or shutil.which('git')
    if program is None:
        raise GitError(NOT_INSTALLED)
    return program


def _stop(process: subprocess.Popen[bytes]) -> None:
    """End Git and what it started: ``git.exe`` on Windows is often a launcher, with the real Git as its child."""
    if sys.platform == 'win32':
        taskkill = ['taskkill', '/T', '/F', '/PID', str(process.pid)]
        with suppress(OSError):
            subprocess.run(taskkill, capture_output=True, check=False, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        with suppress(OSError):  # it may have ended by itself just now
            os.killpg(process.pid, signal.SIGTERM)  # Git removes its lock files on this one
        with suppress(subprocess.TimeoutExpired):
            process.wait(_KILL_WAIT_S)
        with suppress(OSError):
            os.killpg(process.pid, signal.SIGKILL)  # a hook can ignore the first one
    process.kill()
    process.wait()


def _run(folder: str, *args: str, timeout: int = _LOCAL_TIMEOUT_S) -> str:
    """Git's output. It goes to files, not pipes: a helper Git leaves behind would keep a pipe open past the timeout."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                # A repository's own config can name a program to run at every status: opening a folder must not run it.
                [_program(), '-c', 'core.fsmonitor=false', *args],
                cwd=folder,
                env=_environment(),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except OSError as e:
            raise GitError(f'Git could not start: {e}') from e
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired as e:
            _stop(process)
            raise GitError(_STOPPED.format(timeout=timeout)) from e
        out.seek(0)
        err.seek(0)
        output, errors = (stream.read().decode('utf-8', 'replace') for stream in (out, err))
    if code != 0:
        raise GitError(without_secrets(errors.strip() or output.strip()) or f'git {args[0]} failed ({code}).')
    return output


class SystemGit:
    """``GitCli`` over the installed Git."""

    def status(self, folder: str) -> GitStatus | None:
        """None when no parent folder has a repository; Git is not started then."""
        here = Path(folder).absolute()
        if not any((parent / '.git').exists() for parent in (here, *here.parents)):
            return None
        root = _run(folder, 'rev-parse', '--show-toplevel').strip()
        # Without the optional locks a status never stands in the way of the user's own git.
        flags = (
            '--porcelain=v2',
            '--branch',
            '--no-renames',
            '--untracked-files=all',
            '--ignore-submodules=dirty',
            '-z',
        )
        state = parse_status(_run(folder, '--no-optional-locks', 'status', *flags, '--', '.'), root)
        if not state.changed and not _run(folder, 'ls-files', '--', '.'):
            raise GitError(_NO_FILES.format(root=root))
        remotes = _run(folder, 'remote').split()
        # Git's own answer from the config: guessing here could publish a private branch to a public remote.
        ref = f'refs/heads/{state.branch}'
        own = _run(folder, 'for-each-ref', '--format=%(push:remotename)', ref).strip() if state.branch else ''
        if own in {'', '.'}:  # "." is a branch that tracks a local one
            own = next((name for name in ('origin', *remotes) if name in remotes), '')
        # The config can also give a URL in place of a name.
        urls = _run(folder, 'remote', 'get-url', '--push', '--all', own).splitlines() if own in remotes else [own]
        return replace(
            state,
            last_commit=_run(folder, 'log', '-1', '--no-show-signature', '--format=%h %s').strip()
            if state.has_commits
            else None,
            remote=own or None,
            remote_urls=tuple(url for url in urls if url),
        )

    def init(self, folder: str) -> None:
        _run(folder, 'init')
        ignore = Path(folder, '.gitignore')
        text_io.write_text(ignore, with_ignores(text_io.read_text(ignore) if ignore.exists() else ''))

    def scripts(self, status: GitStatus) -> Mapping[str, str]:
        """The text of the changed key scripts and user header."""
        paths = [path for path in status.changed if is_script(path) and Path(status.root, path).is_file()]
        return {path: text_io.read_text(Path(status.root, path)) for path in paths}

    def commit(self, folder: str, message: str) -> None:
        """Commit everything in ``folder``, and nothing else of a larger repository."""
        _run(folder, 'add', '--all', '--', '.')
        _run(folder, 'commit', '--quiet', '-m', message, '--', '.', timeout=_HOOK_TIMEOUT_S)

    def push(self, folder: str, publish_to: str | None) -> None:
        """Push; ``publish_to`` names the remote of a branch that has no upstream yet."""
        target = ('--set-upstream', publish_to, 'HEAD') if publish_to else ()
        _run(folder, 'push', *target, timeout=_NETWORK_TIMEOUT_S)

    def fetch(self, folder: str) -> None:
        _run(folder, 'fetch', timeout=_NETWORK_TIMEOUT_S)

    def upstream_commit(self, folder: str) -> str:
        """The upstream branch's commit now: a fetch elsewhere can move the branch while the user reads a question."""
        return _run(folder, 'rev-parse', '@{upstream}').strip()

    def incoming(self, folder: str, commit: str) -> tuple[str, ...]:
        """``path`` or ``path (deleted)`` for each file ``commit`` changes."""
        fields = _run(folder, 'diff', '--name-status', '--no-renames', '-z', 'HEAD', commit).split('\0')
        return tuple(
            f'{path} (deleted)' if code == 'D' else path for code, path in zip(fields[::2], fields[1::2], strict=False)
        )

    def fast_forward(self, folder: str, commit: str) -> None:
        _run(folder, 'merge', '--ff-only', commit, timeout=_HOOK_TIMEOUT_S)
