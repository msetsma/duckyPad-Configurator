"""The user's own ``git`` program, run on a profile folder (F5, dpc-x91).

Every call runs plain Git commands: Git decides what is allowed, and what it prints reaches the user as a ``GitError``.
Only ``commit`` adds rules of its own, so that it never loses a version the user staged.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from dpconfig.adapters import text_io
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_status import GitStatus, is_script, listed, parse_status, with_ignores, without_secrets


__all__ = ['GitCli', 'SystemGit']

NOT_INSTALLED = 'Git is not installed. Install it from git-scm.com, then press Refresh.'
_NO_FILES = 'Git has no files in this folder: it is empty, or the repository at {root} ignores it.'
_STOPPED = (
    'Git took longer than {timeout} seconds, so the app stopped it. '
    'If Git now says that index.lock exists, delete that file in the .git folder.'
)
_LOCKED = (
    'Another Git program is using this repository, so nothing was committed. Wait until it is done, then commit again. '
    'If none is running, delete this file: {lock}'
)
_UNSTAGE = (
    'run "git reset -- ." in the folder {folder}. '
    'It unstages everything in that folder and keeps the files on disk as they are.'
)
_STAGED_ONLY = (
    'These files have a staged version that is neither in the last commit nor on disk. '
    'A commit from here would lose it, so nothing was committed.\n\n{files}\n\n'
    f'To drop the staged versions, {_UNSTAGE} Then commit again.\n\n'
    'To keep one, look at it with "git diff --cached" first. '
    'It is older than the last commit if the app was stopped during that commit, and committing it would undo that one.'
)
_NOT_PUBLISHED = (
    "Git's index could not be updated, so committed files can still look changed: {error}\n\n"
    f'To update it, {_UNSTAGE}'
)
_STATUS_FLAGS = (
    '--porcelain=v2',
    '--branch',
    '--no-renames',
    '--untracked-files=all',
    '--ignore-submodules=dirty',
    '-z',
)
# Git's cleanup deletes old objects that no index uses, and it would look at the private index, not at the user's.
_NO_CLEANUP = ('-c', 'gc.auto=0', '-c', 'maintenance.auto=false')
_STAGE_ALL = ('add', '--all', '--', '.')
_REPLACE_TRIES = 20
_REPLACE_WAIT_S = 0.05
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


def _environment(index: Path | None) -> dict[str, str]:
    env = {name: value for name, value in os.environ.items() if name not in _REPO_VARIABLES}
    if index is not None:
        env['GIT_INDEX_FILE'] = str(index)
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


def _run(folder: str, *args: str, timeout: int = _LOCAL_TIMEOUT_S, index: Path | None = None) -> str:
    """Git's output, with ``index`` in place of the repository's own.

    It goes to files, not pipes: a helper Git leaves behind would keep a pipe open past the timeout.
    """
    cleanup = _NO_CLEANUP if index is not None else ()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                # A repository's own config can name a program to run at every status: opening a folder must not run it.
                [_program(), '-c', 'core.fsmonitor=false', *cleanup, *args],
                cwd=folder,
                env=_environment(index),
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


def _changes(folder: str, root: str) -> GitStatus:
    # Without the optional locks a status never stands in the way of the user's own git.
    return parse_status(_run(folder, '--no-optional-locks', 'status', *_STATUS_FLAGS, '--', '.'), root)


def _head(folder: str) -> str:
    """The commit checked out now; empty before the first one."""
    return _run(folder, 'rev-parse', '--revs-only', 'HEAD').strip()


@contextmanager
def _locked(index: Path) -> Iterator[None]:
    """Hold Git's own lock on ``index``, so no other Git can stage meanwhile."""
    lock = index.with_name(f'{index.name}.lock')
    try:
        lock.touch(exist_ok=False)
    except FileExistsError as e:
        raise GitError(_LOCKED.format(lock=lock)) from e
    except OSError as e:
        raise GitError(f"Git's index cannot be locked: {e}") from e
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _staged_only(folder: str, status: GitStatus) -> tuple[str, ...]:
    """The files of ``status.staged_only`` whose text differs: ``git diff`` leaves out those with other line endings."""
    if not status.staged_only:
        return ()
    options = ('-c', 'diff.relative=false', '-c', 'diff.autoRefreshIndex=true', '--no-optional-locks')
    differing = _run(folder, *options, 'diff', '--name-only', '--no-renames', '-z', '--', '.').split('\0')
    return tuple(path for path in status.staged_only if path in differing)


def _publish(folder: str, private: Path, index: Path) -> None:
    """Put ``private`` in place of ``index`` after a commit.

    A hook can change and commit files after they were staged, so stage again: the old text would look like the user's.
    A reset would do more: it drops what the commit left staged, such as a file mode or a skip-worktree file.
    Windows refuses to replace a file while another program reads it, so try for a second.
    """
    private.with_name(f'{private.name}.lock').unlink(missing_ok=True)  # a Git that was stopped can leave it
    _run(folder, *_STAGE_ALL, index=private)
    for left in reversed(range(_REPLACE_TRIES)):
        try:
            private.replace(index)
        except OSError as e:
            if not left:
                raise GitError(_NOT_PUBLISHED.format(error=e, folder=folder)) from e
            time.sleep(_REPLACE_WAIT_S)
        else:
            return


class SystemGit:
    """``GitCli`` over the installed Git."""

    def status(self, folder: str) -> GitStatus | None:
        """None when no parent folder has a repository; Git is not started then."""
        here = Path(folder).absolute()
        if not any((parent / '.git').exists() for parent in (here, *here.parents)):
            return None
        root = _run(folder, 'rev-parse', '--show-toplevel').strip()
        state = _changes(folder, root)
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
        """Commit everything in ``folder``, and nothing else of a larger repository.

        Git stages and commits on a private copy of the index, which replaces the real one only after a commit.
        A version that is only staged would still be lost then, so such a file stops the commit.
        """
        index = Path(folder, _run(folder, 'rev-parse', '--git-path', 'index').strip()).resolve()
        with (
            _locked(index),
            tempfile.TemporaryDirectory(prefix='duckypad-', dir=index.parent, ignore_cleanup_errors=True) as own,
        ):
            before = _changes(folder, '')
            staged_only = _staged_only(folder, before)
            if staged_only:
                raise GitError(_STAGED_ONLY.format(files=listed(staged_only), folder=folder))
            private = Path(own, 'index')
            if index.exists():
                shutil.copy2(index, private)  # with its time: Git uses it to find files changed just after staging
            try:
                _run(folder, *_STAGE_ALL, index=private)
                _run(folder, 'commit', '--quiet', '-m', message, '--', '.', timeout=_HOOK_TIMEOUT_S, index=private)
            except GitError:
                if _head(folder) != before.head:  # Git was stopped after it had committed
                    _publish(folder, private, index)
                elif not before.staged and not _run(
                    folder, 'diff', '--cached', '--name-only', '--', '.', index=private
                ):
                    # Nothing was staged and nothing is: only what Git noted of each file is new. Without it, a file
                    # that Save wrote with other line endings stays listed as changed, and Git refuses to pull over it.
                    _publish(folder, private, index)
                raise
            _publish(folder, private, index)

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
