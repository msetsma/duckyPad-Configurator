"""The user's own ``git`` program, run on a profile folder (F5, dpc-x91).

Every call runs plain Git commands: Git decides what is allowed, and what it prints reaches the user as a ``GitError``.
"""

import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from itertools import batched
from pathlib import Path
from time import sleep
from typing import Protocol

import psutil

from dpconfig.adapters import text_io
from dpconfig.adapters.console_log import console
from dpconfig.domain.domain_errors import GitError, GitLockedError
from dpconfig.domain.git_status import GitStatus, is_script, parse_patch, parse_status, with_ignores, without_secrets


__all__ = ['GitCli', 'SystemGit']

NOT_INSTALLED = 'Git is not installed. Install it from git-scm.com, then press Refresh.'
_NO_FILES = 'Git has no files in this folder: it is empty, or the repository at {root} ignores it.'
_STOPPED = 'Git took longer than {timeout} seconds, so the app stopped it.'
_LOCK_HINT = ' If Git now says that index.lock exists, delete that file in the .git folder.'
_LOCAL_TIMEOUT_S = 60
_HOOK_TIMEOUT_S = 180  # a commit or merge can run hooks, or wait for the passphrase of a signing key
_KILL_WAIT_S = 5
_INDEX_WAITS_S = (0.05, 0.1, 0.2, 0.3, 0.4)  # another program holds the index or its lock only for a moment
_NETWORK_TIMEOUT_S = 180  # long enough to sign in to GitHub in the window Git opens
_MAC_GITS = ('/opt/homebrew/bin/git', '/usr/local/bin/git')  # an app started from Finder does not have these on PATH
_PATHS_PER_CALL = 100  # Windows limits the length of a command line
_SCRIPT_FILES = (':(top,icase,glob)**/key*.txt', ':(top,icase,glob)**/user_header.txt')
_WHOLE_FILES = '--unified=1000000'  # more lines than a script has
_PUSH_MARK = ' (push)'  # after a push address in "git remote --verbose"
_REPO_VARIABLES = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX')


class GitCli(Protocol):
    """What the Git buttons call; each raises ``GitError`` with Git's own words."""

    def status(self, folder: str) -> GitStatus | None: ...
    def init(self, folder: str) -> None: ...
    def scripts(self, status: GitStatus) -> Mapping[str, str]: ...
    def commit(self, folder: str, message: str) -> None: ...
    def committed_scripts(self, folder: str, before: str | None) -> tuple[tuple[str, ...], Mapping[str, str]]: ...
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


def _end_tree(process: psutil.Process) -> None:
    """End a process before its children: Git goes on, and can finish a merge, when its filter ends first (dpc-l3g)."""
    children: list[psutil.Process] = []
    with suppress(psutil.Error):
        process.suspend()  # it starts nothing after its children are listed
    with suppress(psutil.Error):
        children = process.children()
    with suppress(psutil.Error):
        process.kill()
    for child in children:
        _end_tree(child)


def _stop(process: subprocess.Popen[bytes]) -> None:
    """End Git and what it started: ``git.exe`` on Windows is often a launcher, with the real Git as its child."""
    if sys.platform == 'win32':
        with suppress(psutil.Error):
            _end_tree(psutil.Process(process.pid))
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
            raise GitError(_STOPPED.format(timeout=timeout) + _LOCK_HINT) from e
        out.seek(0)
        err.seek(0)
        output, errors = (stream.read().decode('utf-8', 'replace') for stream in (out, err))
    if code != 0:
        raise GitError(without_secrets(errors.strip() or output.strip()) or f'git {args[0]} failed ({code}).')
    return output


def _once_free[T](step: Callable[[], T], *errors: type[Exception]) -> T:
    """Do ``step``, and again for about a second while another program holds the index."""
    for wait in _INDEX_WAITS_S:
        try:
            return step()
        except errors:
            sleep(wait)
    return step()


def _differing(folder: str) -> frozenset[str]:
    """The files in ``folder`` whose content is not the staged one, line endings converted as the config says."""
    flags = ('--name-only', '--no-relative', '--no-renames', '--ignore-submodules=dirty', '-z')
    return frozenset(_run(folder, '--no-optional-locks', 'diff', *flags, '--', '.').split('\0'))


def _push_urls(folder: str) -> dict[str, list[str]]:
    """Each remote's name, and the addresses a push to it goes to; Git reads the name as the address when it has none."""
    urls: dict[str, list[str]] = {}
    for line in _run(folder, 'remote', '--verbose').splitlines():
        name, _, address = line.partition('\t')
        pushes = urls.setdefault(name, [])
        if address.endswith(_PUSH_MARK):
            pushes.append(address.removesuffix(_PUSH_MARK))
    return {name: pushes or [name] for name, pushes in urls.items()}


def _refresh_same(folder: str) -> None:
    """Make Git see that the files Save wrote with other line endings only are unchanged: a merge refuses to replace them.

    ``git add`` stages the content that is staged already; ``git update-index --refresh`` stops at the new file size.
    """
    modified = _run(folder, 'ls-files', '--modified', '--full-name', '-z', '--', '.').split('\0')
    same = sorted(set(modified) - _differing(folder) - {''})
    for paths in batched(same, _PATHS_PER_CALL, strict=False):
        # With core.safecrlf Git would refuse to add them.
        _run(folder, '-c', 'core.safecrlf=false', 'add', '--', *(f':(top,literal){path}' for path in paths))


def _index_and_head(folder: str) -> tuple[Path, str]:
    """The index file, and the commit checked out now: empty before the first one."""
    path, *head = _run(folder, 'rev-parse', '--git-path', 'index', '--revs-only', 'HEAD').splitlines()
    return Path(folder).resolve().joinpath(path).resolve(), ''.join(head)  # Git's path starts at the real folder


def _staged(folder: str) -> tuple[str, ...]:
    """What the whole index holds: the mode, the content's id and the path of each file."""
    listed = _once_free(lambda: _run(folder, 'ls-files', '--stage', '-v', '-z', '--', ':/'), GitError)
    return tuple(listed.split('\0'))


@dataclass(frozen=True)
class _SavedIndex:
    """The index before the app's own ``git add``; ``data`` is None when there was no index yet."""

    folder: str
    path: Path
    head: str
    staged: tuple[str, ...]
    data: bytes | None = None
    times: tuple[int, int] = (0, 0)
    mode: int = 0

    @classmethod
    def of(cls, folder: str) -> '_SavedIndex':
        path, head = _index_and_head(folder)
        saved = cls(folder, path, head, _staged(folder))
        try:
            if not path.exists():
                return saved
            info = path.stat()
            times = (info.st_atime_ns, info.st_mtime_ns)
            return replace(saved, data=path.read_bytes(), times=times, mode=stat.S_IMODE(info.st_mode))
        except OSError as e:
            raise GitError(f"Git's index cannot be read: {e}") from e

    def put_back(self, added: tuple[str, ...]) -> None:
        """Undo ``git add``, which left ``added``, unless a commit was made or another Git staged something.

        What another Git staged inside the folder before ``added`` was read cannot be told apart, and is undone too.
        """
        if added == self.staged:
            return  # it only cleared files that differ in line endings only, over which Git would refuse a pull
        _once_free(lambda: self._try_put_back(added), FileExistsError, PermissionError)

    def _try_put_back(self, added: tuple[str, ...]) -> None:
        """Like Git: a new file under Git's own lock, then a rename."""
        lock = self.path.with_name(f'{self.path.name}.lock')
        lock.touch(exist_ok=False)
        replaced = False
        try:
            if self._is_undoable(added):
                if self.data is None:
                    self.path.unlink()
                    return
                lock.write_bytes(self.data)
                os.utime(lock, ns=self.times)  # Git uses it to find files changed just after staging
                lock.replace(self.path)
                replaced = True
                self.path.chmod(self.mode)
        finally:
            if not replaced:  # once it is, a lock here is another Git's
                lock.unlink()

    def _is_undoable(self, added: tuple[str, ...]) -> bool:
        # The app stages nothing outside the folder, where paths start with "../": a change there is another Git's.
        before, after = (tuple(entry for entry in staged if '\t../' in entry) for staged in (self.staged, added))
        return before == after and _staged(self.folder) == added and _index_and_head(self.folder)[1] == self.head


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
        output = _run(folder, '--no-optional-locks', 'status', *flags, '--', '.')
        # Each Git command is a slow start on Windows, so this one runs only when "differing" can change the answer.
        only_on_disk = any(record.startswith('1 .M ') for record in output.split('\0'))
        state = parse_status(output, root, _differing(folder) if only_on_disk else frozenset())
        if not state.changed and not _run(folder, 'ls-files', '--', '.'):
            raise GitError(_NO_FILES.format(root=root))
        remotes = _push_urls(folder)
        # Git's own answer from the config: guessing here could publish a private branch to a public remote.
        ref = f'refs/heads/{state.branch}'
        own = _run(folder, 'for-each-ref', '--format=%(push:remotename)', ref).strip() if state.branch else ''
        if own in {'', '.'}:  # "." is a branch that tracks a local one
            own = next((name for name in ('origin', *remotes) if name in remotes), '')
        # The config can also give a URL in place of a name.
        urls = remotes.get(own, [own])
        return replace(
            state,
            last_commit=_run(folder, 'log', '-1', '--no-show-signature', '--format=%h %s').strip()
            if state.head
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

        ``git add`` replaces what the user staged, so the index is put back when no commit follows.
        """
        saved = _SavedIndex.of(folder)
        added = saved.staged
        try:
            try:
                _run(folder, 'add', '--all', '--', '.')
            finally:  # it can stage a part and then fail
                added = _staged(folder)
            _run(folder, 'commit', '--quiet', '-m', message, '--', '.', timeout=_HOOK_TIMEOUT_S)
        except GitError:
            try:
                saved.put_back(added)
            except (OSError, GitError) as e:
                console.warning('git: the index could not be put back: %s', e)
            raise

    def committed_scripts(self, folder: str, before: str | None) -> tuple[tuple[str, ...], Mapping[str, str]]:
        """The scripts that differ between the commit ``before`` and HEAD, in the whole repository: old and new text."""
        config = ('-c', 'core.quotePath=false', '-c', 'diff.suppressBlankEmpty=false')
        flags = ('-r', '--patch', '--text', '--no-renames', '--no-ext-diff', '--no-textconv', _WHOLE_FILES)
        commits = (before, 'HEAD') if before else ('--root', '--no-commit-id', 'HEAD')
        before_texts, after = parse_patch(_run(folder, *config, 'diff-tree', *flags, *commits, '--', *_SCRIPT_FILES))
        return before_texts, {path: text for path, text in after.items() if is_script(path)}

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
        lock = _index_and_head(folder)[0].with_name('index.lock')
        try:
            _refresh_same(folder)
            _run(folder, 'merge', '--ff-only', commit, timeout=_HOOK_TIMEOUT_S)
        except GitError as e:
            if lock.exists():
                raise GitLockedError(str(e).removesuffix(_LOCK_HINT), str(lock)) from e
            raise
