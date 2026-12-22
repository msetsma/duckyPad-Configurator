"""Non-interactive Git operations on a local working tree."""

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Protocol

from dpconfig.adapters import git_env, process_run, text_io
from dpconfig.domain import git_layout, git_rules
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_rules import GitRepoKind, GitStatus


__all__ = ['CommitOutcome', 'GitAdapter', 'StagedCommit', 'SystemGit']

_IN_PROGRESS_MARKERS = (
    ('MERGE_HEAD', 'merge'),
    ('REBASE_HEAD', 'rebase'),
    ('rebase-merge', 'rebase'),
    ('rebase-apply', 'rebase'),
    ('CHERRY_PICK_HEAD', 'cherry-pick'),
    ('REVERT_HEAD', 'revert'),
)


@dataclass(frozen=True)
class StagedCommit:
    staged_paths: tuple[str, ...]
    scripts: Mapping[str, bytes]
    tree_sha: str
    head_ref: str | None
    head_sha: str | None
    previous_index: bytes | None
    untracked_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class CommitOutcome:
    summary: str
    tree_changed: bool = False


class GitAdapter(Protocol):
    def inspect(self, folder: str, *, verify_git: bool = False) -> GitStatus: ...
    def init(self, folder: str) -> GitStatus: ...
    def in_progress_operation(self, repo_root: str) -> str | None: ...
    def head_ref(self, repo_root: str) -> str | None: ...
    def head_sha(self, repo_root: str) -> str | None: ...
    def commit_count(self, repo_root: str) -> int: ...
    def upstream_config(self, repo_root: str) -> tuple[tuple[str, ...], tuple[str, ...]]: ...
    def remotes(self, repo_root: str) -> tuple[str, ...]: ...
    def local_remote_branches(self, repo_root: str, remotes: Sequence[str]) -> tuple[str, ...]: ...
    def remote_heads(
        self, repo_root: str, remote: str, *, timeout: float | None = None, allow_prompts: bool = True
    ) -> tuple[str, ...]: ...
    def remote_upstream_sha(
        self, repo_root: str, *, timeout: float | None = None, allow_prompts: bool = True
    ) -> str | None: ...
    def prepare_commit(self, repo_root: str) -> StagedCommit: ...
    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> CommitOutcome: ...
    def fetch(self, repo_root: str) -> None: ...
    def resolve_ref_or_none(self, repo_root: str, ref: str) -> str | None: ...
    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]: ...
    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]: ...
    def list_profile_folders(self, folder: str) -> tuple[str, ...]: ...
    def list_tree_profile_folders(self, repo_root: str, target_sha: str, scope_prefix: str) -> tuple[str, ...]: ...
    def tree_snapshot(self, repo_root: str, commit_sha: str, scope_prefix: str) -> git_layout.TreeSnapshot: ...
    def merge_ff_only(self, repo_root: str, target_sha: str) -> str: ...
    def push(self, repo_root: str) -> str: ...
    def scope_prefix(self, repo_root: str, folder: str) -> str: ...


_MISSING = 'Install Git and make sure git is on your PATH, then refresh.'
_STRIP_ENV = (
    'GIT_DIR',
    'GIT_WORK_TREE',
    'GIT_INDEX_FILE',
    'GIT_COMMON_DIR',
    'GIT_OBJECT_DIRECTORY',
    'GIT_ALTERNATE_OBJECT_DIRECTORIES',
    'GIT_PREFIX',
    'GIT_SUPER_PREFIX',
)


_NETWORK_COMMANDS = frozenset({'fetch', 'push', 'ls-remote'})
_NO_PROMPT_CONFIG = ('credential.interactive=never', 'credential.modalPrompt=false', 'core.askPass=')
_LOCK_STDERR_RE = re.compile(r"Unable to create '[^']+\.lock': File exists\.")


def _lock_stderr_lines(stderr: str) -> str | None:
    lines = [
        line.strip()
        for line in stderr.splitlines()
        if 'cannot lock ref' in line or _LOCK_STDERR_RE.search(line) is not None
    ]
    return '\n'.join(lines) if lines else None


def _unquote_token(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in {'"', "'"}:
        return token[1:-1]
    return token


def _is_openssh_binary(token: str) -> bool:
    name = _unquote_token(token).replace('\\', '/').rsplit('/', 1)[-1].lower()
    return name in {'ssh', 'ssh.exe'}


def _with_batch_mode(command: str, *, single_executable: bool = False) -> str | None:  # dpc-qn2
    if single_executable:
        if not _is_openssh_binary(command):
            return None
        return shlex.join([command.replace('\\', '/'), '-o', 'BatchMode=yes'])
    try:
        tokens = shlex.split(command, posix=os.name != 'nt')
    except ValueError:
        return None
    if not tokens or not _is_openssh_binary(tokens[0]):
        return None
    binary = _unquote_token(tokens[0]).replace('\\', '/')
    rest = [_unquote_token(tok) if os.name == 'nt' else tok for tok in tokens[1:]]
    return shlex.join([binary, '-o', 'BatchMode=yes', *rest])


@dataclass(frozen=True)
class SystemGit:
    git_bin: str | None = None
    commit_timeout: float = 180.0
    network_timeout: float = 180.0  # dpc-q6t
    command_timeout: float = 15.0
    platform: str = sys.platform
    runner: git_env.CommandRunner = process_run.run_bounded
    which: Callable[[str], str | None] = shutil.which

    def _env(
        self, *, index_file: Path | None = None, allow_prompts: bool = True, ssh_command: str | None = None
    ) -> dict[str, str]:
        env = process_run.restore_pyinstaller_env(
            dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_LITERAL_PATHSPECS='1', GIT_OPTIONAL_LOCKS='0', LC_ALL='C')
        )
        for key in _STRIP_ENV:
            env.pop(key, None)
        if index_file is not None:
            env['GIT_INDEX_FILE'] = str(index_file)
        if not allow_prompts:
            env['GCM_INTERACTIVE'] = 'never'
            env['GIT_ASKPASS'] = ''
            env['SSH_ASKPASS'] = ''
            env['SSH_ASKPASS_REQUIRE'] = 'never'
            if ssh_command is not None:
                env['GIT_SSH_COMMAND'] = ssh_command
        return env

    def _non_interactive_ssh_command(self, folder: str) -> str | None:
        if env_cmd := os.environ.get('GIT_SSH_COMMAND'):
            return _with_batch_mode(env_cmd)
        try:
            configured = self._run(folder, 'config', '--get', 'core.sshCommand', allow=(1,)).stdout.strip()
        except GitError:
            configured = ''
        if configured:
            return _with_batch_mode(configured)
        if env_ssh := os.environ.get('GIT_SSH'):
            return _with_batch_mode(env_ssh, single_executable=True)
        return 'ssh -o BatchMode=yes'

    def _resolve_binary(self) -> tuple[str | None, str | None]:
        binary = self.which(self.git_bin or 'git')
        if not binary:
            return None, _MISSING
        if git_env.is_macos_git_stub(
            binary, platform=self.platform, runner=self.runner, env=self._env(), timeout=self.command_timeout
        ):
            return None, git_env.MACOS_MISSING_GIT
        return binary, None

    def _binary(self) -> str:
        binary, error = self._resolve_binary()
        if error is not None or binary is None:
            raise GitError(error or _MISSING)
        return binary

    def _version_error(self, folder: str) -> str | None:
        _, error = self._resolve_binary()
        if error is not None:
            return error
        try:
            text = self._run(folder, '--version').stdout.strip()
        except GitError:
            return 'Could not run git --version. Check your Git installation and refresh.'
        version = git_rules.parse_git_version(text)
        if version is None or version < git_rules.MIN_GIT_VERSION:
            need = '.'.join(str(part) for part in git_rules.MIN_GIT_VERSION[:2])
            found = '.'.join(str(part) for part in version) if version else (text or 'unknown')
            return f'Git {need} or newer is required (found {found}). Update Git and refresh.'
        return None

    def _timeout_message(self, command: str) -> str:
        if command in _NETWORK_COMMANDS:
            return (
                f'git {command} timed out. Check your network connection, sign-in prompt, '
                'or SSH setup in a terminal, then try again.'
            )
        return (
            f'git {command} timed out. Check for a slow Git hook, commit signing prompt, '
            'or running Git process, then try again.'
        )

    def _exec(
        self,
        folder: str,
        command: str,
        *args: str,
        allow: tuple[int, ...] = (),
        index_file: Path | None = None,
        input_bytes: bytes | None = None,
        timeout: float | None = None,
        config: Sequence[str] = (),
        allow_prompts: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        binary = self._binary()
        if timeout is None:
            timeout = (
                self.commit_timeout
                if command == 'commit'
                else (self.network_timeout if command in _NETWORK_COMMANDS else self.command_timeout)
            )
        effective_config = (*config, *_NO_PROMPT_CONFIG) if not allow_prompts else config
        config_args = [item for entry in effective_config for item in ('-c', entry)]
        ssh_command = (
            self._non_interactive_ssh_command(folder) if not allow_prompts and command in _NETWORK_COMMANDS else None
        )
        try:
            result = self.runner(
                [binary, '-C', folder, '-c', 'core.quotepath=false', *config_args, command, *args],
                env=self._env(index_file=index_file, allow_prompts=allow_prompts, ssh_command=ssh_command),
                input_bytes=input_bytes,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(self._timeout_message(command)) from exc
        except (OSError, ValueError) as exc:
            raise GitError(f'Could not run git {command}. Check Git and the folder permissions.') from exc
        if result.returncode and result.returncode not in allow:
            stderr = result.stderr.decode('utf-8', errors='replace')
            # Hooks, filters and remote errors can contain script contents or credentials.
            if any(
                hint in stderr for hint in ('Author identity unknown', 'Committer identity unknown', 'empty ident name')
            ):
                raise GitError('Set user.name and user.email in Git before committing.')
            if lock_detail := _lock_stderr_lines(stderr):
                raise GitError(
                    f'git {command} failed.\n\n{lock_detail}\n\n'
                    'Another Git process may be running, or an earlier Git command stopped unexpectedly. '
                    'Wait for it to finish, or remove that lock file before trying again.'
                )
            raise GitError(f'git {command} failed. Check the repository in Git and try again.')
        return result

    def _run(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        raw = self._exec(folder, command, *args, allow=allow, index_file=index_file)
        return subprocess.CompletedProcess(
            raw.args,
            raw.returncode,
            raw.stdout.decode('utf-8', errors='replace').replace('\r\n', '\n'),
            raw.stderr.decode('utf-8', errors='replace').replace('\r\n', '\n'),
        )

    def _last_commit(self, root: str) -> str:
        return self._run(root, 'log', '-n', '1', '--format=%h%x20%s').stdout.strip()

    def _status(self, repo_root: str, *, index_file: Path | None = None) -> git_rules.ParsedPorcelain:
        raw = self._run(
            repo_root, 'status', '--porcelain=v2', '--branch', '--no-renames', '-uall', '-z', index_file=index_file
        )
        parsed = git_rules.parse_porcelain_v2(raw.stdout)
        if not parsed.stat_check_paths:
            return parsed
        diff_out = self._run(
            repo_root,
            'diff',
            '--no-ext-diff',
            '--no-textconv',
            '--no-renames',
            '--no-color',
            '--ignore-submodules=none',
            '--name-only',
            '-z',
            '--',
            index_file=index_file,
        ).stdout
        diff_paths = {p.replace('\\', '/') for p in diff_out.split('\0') if p}
        unchanged = tuple(p for p in parsed.stat_check_paths if p not in diff_paths)
        if not unchanged:
            return parsed
        return git_rules.parse_porcelain_v2(raw.stdout, unchanged_worktree=unchanged)

    def _refresh_stat_only(self, repo_root: str) -> None:
        status = self._status(repo_root)
        if status.stat_only_paths:
            self._exec_paths(repo_root, 'add', paths=status.stat_only_paths, config=('core.safecrlf=false',))  # dpc-57c

    def inspect(self, folder: str, *, verify_git: bool = False) -> GitStatus:
        if not verify_git and not git_env.may_be_in_git_repo(folder, env=os.environ):
            return (
                GitStatus(GitRepoKind.NOT_REPO)
                if self.which(self.git_bin or 'git')
                else GitStatus(GitRepoKind.UNAVAILABLE, error=_MISSING)
            )
        if error := self._version_error(folder):
            return GitStatus(GitRepoKind.UNAVAILABLE, error=error)
        try:
            top = self._run(folder, 'rev-parse', '--show-toplevel', allow=(128,))
            if top.returncode:
                if 'not a git repository' in top.stderr:
                    return GitStatus(GitRepoKind.NOT_REPO)
                return GitStatus(GitRepoKind.ERROR, error='Git cannot open this working tree. Check folder access.')
            root = top.stdout.rstrip('\n')
            state = self._status(root)
            ahead = self.commit_count(root) if state.upstream_missing else state.ahead
            return GitStatus(
                kind=GitRepoKind.REPO,
                repo_root=root,
                branch=state.branch,
                detached=state.detached,
                unborn=state.unborn,
                upstream=state.upstream,
                ahead=ahead,
                behind=state.behind,
                changed_files=state.changed_files,
                has_conflicts=state.has_conflicts,
                last_commit=None if state.unborn else self._last_commit(root),
            )
        except GitError as exc:
            return GitStatus(GitRepoKind.ERROR, error=str(exc))

    def init(self, folder: str) -> GitStatus:
        if error := self._version_error(folder):
            raise GitError(error)
        self._run(folder, 'init')
        self._ensure_gitignore(folder)
        return self.inspect(folder)

    def _ensure_gitignore(self, repo_root: str) -> None:
        path = Path(repo_root) / '.gitignore'
        try:
            if path.is_symlink():
                raise GitError('Cannot update a symbolic link for .gitignore.')
            existing = text_io.read_text(path) if path.exists() else None
            merged = git_rules.merge_gitignore(existing)
            if merged != existing:
                text_io.write_text(path, merged)
        except (OSError, UnicodeError) as exc:
            raise GitError('Cannot update .gitignore. Check the file and its permissions.') from exc

    def _git_path(self, repo_root: str, *args: str) -> Path:
        raw = self._run(repo_root, 'rev-parse', *args).stdout.strip()
        return Path(raw) if Path(raw).is_absolute() else Path(repo_root) / raw

    def in_progress_operation(self, repo_root: str) -> str | None:
        git_dir = self._git_path(repo_root, '--git-dir')
        return next((label for marker, label in _IN_PROGRESS_MARKERS if (git_dir / marker).exists()), None)

    def _read_index_bytes(self, repo_root: str) -> bytes | None:
        index_path = self._git_path(repo_root, '--git-path', 'index')
        try:
            return index_path.read_bytes() if index_path.exists() else None
        except OSError as exc:
            raise GitError('Could not read the Git index.') from exc

    def head_ref(self, repo_root: str) -> str | None:
        return self._run(repo_root, 'symbolic-ref', '--quiet', 'HEAD', allow=(1,)).stdout.strip() or None

    def head_sha(self, repo_root: str) -> str | None:
        return self.resolve_ref_or_none(repo_root, 'HEAD')

    def commit_count(self, repo_root: str) -> int:
        return int(self._run(repo_root, 'rev-list', '--count', 'HEAD').stdout.strip())

    def _find_lock_path(self, repo_root: str) -> Path | None:
        candidates = ['index.lock', 'HEAD.lock']
        try:
            ref = self.head_ref(repo_root)
        except GitError:
            ref = None
        if ref:
            candidates.append(f'{ref}.lock')
        for rel in candidates:
            try:
                path = self._git_path(repo_root, '--git-path', rel)
            except GitError:
                continue
            if path.exists():
                return path
        return None

    def _make_temp_index(self, previous_index: bytes | None) -> Path:
        fd, raw_temp = tempfile.mkstemp(prefix='dpconfig-git-index-')
        os.close(fd)
        temp_index = Path(raw_temp)
        try:
            if previous_index is not None:
                temp_index.write_bytes(previous_index)
                os.utime(temp_index, (1, 1))
            else:
                temp_index.unlink(missing_ok=True)
        except OSError as exc:
            temp_index.unlink(missing_ok=True)
            raise GitError('Could not prepare a temporary Git index.') from exc
        return temp_index

    def _cached_paths(
        self, repo_root: str, head_sha: str | None, *, diff_filter: str | None = None, index_file: Path | None = None
    ) -> list[str]:
        if head_sha is None:
            raw = self._run(repo_root, 'ls-files', '-z', index_file=index_file).stdout
        else:
            extra = (f'--diff-filter={diff_filter}',) if diff_filter else ()
            raw = self._run(
                repo_root,
                'diff-index',
                '--cached',
                '--no-renames',
                *extra,
                '--name-only',
                '-z',
                head_sha,
                index_file=index_file,
            ).stdout
        return [p for p in raw.split('\0') if p]

    def _staged_script_oids(
        self, repo_root: str, head_sha: str | None, *, index_file: Path | None
    ) -> list[tuple[str, str]]:
        if head_sha is None:
            raw = self._run(repo_root, 'ls-files', '--stage', '-z', index_file=index_file).stdout
            out: list[tuple[str, str]] = []
            for entry in raw.split('\0'):
                if not entry:
                    continue
                meta, _, rel = entry.partition('\t')
                mode, oid, *_ = meta.split()
                if rel and mode != '160000' and git_rules.is_script_path(rel):
                    out.append((rel, oid))
            return out
        raw = self._run(
            repo_root,
            'diff-index',
            '--cached',
            '--no-renames',
            '--diff-filter=AMCT',
            '--raw',
            '-z',
            head_sha,
            index_file=index_file,
        ).stdout
        fields = iter(raw.rstrip('\0').split('\0')) if raw else iter(())
        out = []
        for meta in fields:
            rel = next(fields, '')
            if not meta or not rel:
                continue
            parts = meta.lstrip(':').split()
            new_mode, new_oid = parts[1], parts[3]
            if new_mode != '160000' and git_rules.is_script_path(rel):
                out.append((rel, new_oid))
        return out

    def _cat_file_batch(self, repo_root: str, oids: Sequence[str]) -> dict[str, bytes]:
        unique = list(dict.fromkeys(oids))
        if not unique:
            return {}
        data = self._exec(
            repo_root, 'cat-file', '--batch', input_bytes=('\n'.join(unique) + '\n').encode('ascii')
        ).stdout
        blobs: dict[str, bytes] = {}
        pos = 0
        for expected_oid in unique:
            nl = data.find(b'\n', pos)
            if nl == -1:
                raise GitError('Could not read staged script contents from Git.')
            parts = data[pos:nl].decode('ascii', errors='replace').split(' ')
            if len(parts) != 3 or parts[1] != 'blob':
                raise GitError('Could not read staged script contents from Git.')
            size = int(parts[2])
            start = nl + 1
            end = start + size
            if end > len(data) or data[end : end + 1] != b'\n':
                raise GitError('Could not read staged script contents from Git.')
            blobs[expected_oid] = data[start:end]
            pos = end + 1
        return blobs

    def _read_staged_scripts(
        self, repo_root: str, head_sha: str | None, *, index_file: Path | None
    ) -> dict[str, bytes]:
        script_oids = self._staged_script_oids(repo_root, head_sha, index_file=index_file)
        if not script_oids:
            return {}
        blobs = self._cat_file_batch(repo_root, [oid for _, oid in script_oids])
        return {rel: blobs[oid] for rel, oid in script_oids}

    def _exec_paths(
        self,
        repo_root: str,
        command: str,
        *args: str,
        paths: Sequence[str],
        index_file: Path | None = None,
        config: Sequence[str] = (),
    ) -> None:
        self._exec(
            repo_root,
            command,
            *args,
            '--pathspec-from-file=-',
            '--pathspec-file-nul',
            index_file=index_file,
            input_bytes='\0'.join(paths).encode('utf-8'),
            config=config,
        )

    def _finish_commit(self, repo_root: str, staged: StagedCommit) -> CommitOutcome:
        committed_tree = self._run(repo_root, 'rev-parse', '--verify', 'HEAD^{tree}').stdout.strip()  # dpc-8n6
        return CommitOutcome(self._last_commit(repo_root), tree_changed=committed_tree != staged.tree_sha)

    def _build_only_index(
        self,
        repo_root: str,
        head_sha: str | None,
        staged: tuple[str, ...],
        untracked: tuple[str, ...],
        only_index: Path,
    ) -> str:
        if head_sha is not None:
            self._run(repo_root, 'read-tree', head_sha, index_file=only_index)
        try:
            if untracked:
                self._exec_paths(repo_root, 'add', '-N', paths=untracked, index_file=only_index)
            self._exec_paths(repo_root, 'add', '-f', '-A', paths=staged, index_file=only_index)  # dpc-m9l
        except GitError as exc:
            raise GitError(
                'Some staged changes in Git cannot be committed from the app. Finish that commit in Git first.'
            ) from exc
        return self._run(repo_root, 'write-tree', index_file=only_index).stdout.strip()

    def prepare_commit(self, repo_root: str) -> StagedCommit:
        return self._prepare_commit(repo_root, read_scripts=True)

    def _prepare_commit(self, repo_root: str, *, read_scripts: bool) -> StagedCommit:
        if error := self._version_error(repo_root):
            raise GitError(error)
        if operation := self.in_progress_operation(repo_root):
            raise GitError(f'Finish or abort the in-progress git {operation} before committing.')
        head_ref, head_sha = self.head_ref(repo_root), self.head_sha(repo_root)
        previous_index = self._read_index_bytes(repo_root)
        status = self._status(repo_root)
        if status.partially_staged:
            raise GitError(git_rules.format_partially_staged(status.partially_staged))
        temp_index = self._make_temp_index(previous_index)
        only_index = self._make_temp_index(None)
        try:
            if stageable := git_rules.stageable_paths(status.worktree_changed):
                self._exec_paths(repo_root, 'add', paths=stageable, index_file=temp_index)
            all_cached = self._cached_paths(repo_root, head_sha, index_file=temp_index)
            build_cached = [p for p in all_cached if git_rules.is_ignored_build_output(p)]
            for chunk in batched(build_cached, 50, strict=False):
                self._run(repo_root, 'reset', '-q', '--', *chunk, index_file=temp_index)
            staged = tuple(p for p in all_cached if not git_rules.is_ignored_build_output(p))
            if not staged:
                return StagedCommit((), {}, '', head_ref, head_sha, previous_index)
            intended_tree = self._run(repo_root, 'write-tree', index_file=temp_index).stdout.strip()
            only_tree = self._build_only_index(repo_root, head_sha, staged, status.untracked_files, only_index)
            if only_tree != intended_tree:
                raise GitError(
                    'Some staged changes in Git (such as a cached removal, file mode change, or case-only rename) '
                    'cannot be committed from the app. Finish that commit in Git first.'
                )
            scripts = self._read_staged_scripts(repo_root, head_sha, index_file=only_index) if read_scripts else {}
            return StagedCommit(staged, scripts, only_tree, head_ref, head_sha, previous_index, status.untracked_files)
        finally:
            temp_index.unlink(missing_ok=True)
            only_index.unlink(missing_ok=True)

    def _verify_staged_matches(self, fresh: StagedCommit, staged: StagedCommit) -> None:
        if (fresh.head_ref, fresh.head_sha) != (staged.head_ref, staged.head_sha):
            raise GitError('HEAD changed while waiting for confirmation. Review changes and commit again.')
        if fresh.previous_index != staged.previous_index:
            raise GitError('The Git index changed while waiting for confirmation. Review changes and commit again.')
        if fresh.tree_sha != staged.tree_sha:
            raise GitError('Files changed while waiting for confirmation. Review changes and commit again.')

    def _lock_error(self, repo_root: str, operation: str, exc: GitError) -> GitError | None:
        lock_path = self._find_lock_path(repo_root)
        if lock_path is None:
            return None
        if 'timed out' in str(exc):
            return GitError(
                f'{exc} A Git lock file was left behind: {lock_path}\n\n'
                'Wait for any running Git process to finish, or remove that lock file before trying again.'
            )
        return GitError(
            f'{operation} failed because a lock file exists: {lock_path}\n\n'
            'Another Git process may be running, or an earlier Git command stopped unexpectedly. '
            'Wait for it to finish, or remove that lock file before trying again.'
        )

    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> CommitOutcome:
        if not staged.tree_sha:
            raise GitError('Nothing to commit: working tree is clean.')
        self._verify_staged_matches(self._prepare_commit(repo_root, read_scripts=False), staged)
        try:
            if staged.untracked_paths:
                self._exec_paths(repo_root, 'add', '-N', paths=staged.untracked_paths)  # dpc-1kq
            self._exec_paths(
                repo_root, 'commit', '-m', message, '--only', paths=staged.staged_paths
            )  # dpc-57c, dpc-qwh, dpc-f0q
        except GitError as exc:
            if self.head_sha(repo_root) != staged.head_sha:  # dpc-o75
                return self._finish_commit(repo_root, staged)
            if '.lock' not in str(exc) and (lock_error := self._lock_error(repo_root, 'Git commit', exc)):
                raise lock_error from exc
            raise
        return self._finish_commit(repo_root, staged)

    def fetch(self, repo_root: str) -> None:
        self._run(repo_root, 'fetch')

    def resolve_ref_or_none(self, repo_root: str, ref: str) -> str | None:
        res = self._run(repo_root, 'rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}', allow=(1, 128))  # dpc-8n6
        return res.stdout.strip() or None

    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]:
        result = self._run(repo_root, 'diff', '--name-status', '-z', f'HEAD..{target_sha}', '--')
        return git_rules.parse_name_status(result.stdout)

    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]:
        written = {path.replace('\\', '/').lower() for code, path in changes if code in {'A', 'M', 'T'}}
        if not written:
            return ()
        ignored = self._run(repo_root, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z').stdout
        return tuple(sorted(p for p in ignored.split('\0') if p and p.replace('\\', '/').lower() in written))

    def list_profile_folders(self, folder: str) -> tuple[str, ...]:
        try:
            entries = list(Path(folder).iterdir())
        except OSError as exc:
            raise GitError('Cannot read the profile folder on disk.') from exc
        return tuple(
            sorted(e.name for e in entries if e.is_dir() and git_rules.profile_folder_name(e.name) is not None)
        )

    def list_tree_profile_folders(self, repo_root: str, target_sha: str, scope_prefix: str) -> tuple[str, ...]:
        result = self._run(repo_root, 'ls-tree', '-r', '--name-only', '-z', target_sha, allow=(128,))
        if result.returncode:
            return ()
        folders: set[str] = set()
        for path in result.stdout.split('\0'):
            scoped = git_rules.strip_scope(path, scope_prefix)
            if scoped is None:
                continue
            folder, sep, _ = scoped.partition('/')
            if sep and git_rules.profile_folder_name(folder) is not None:
                folders.add(folder)
        return tuple(sorted(folders))

    def tree_snapshot(self, repo_root: str, commit_sha: str, scope_prefix: str) -> git_layout.TreeSnapshot:
        result = self._run(repo_root, 'ls-tree', '-r', '-z', commit_sha, allow=(128,))
        if result.returncode:
            return git_layout.TreeSnapshot((), unreadable=True)
        entries = git_layout.parse_tree_entries(result.stdout, scope_prefix)
        blobs = self._cat_file_batch(repo_root, git_layout.needed_config_oids(entries))
        script_oids = [oid for oid in git_layout.needed_script_oids(entries, blobs) if oid not in blobs]
        if script_oids:
            blobs.update(self._cat_file_batch(repo_root, script_oids))
        return git_layout.build_tree_snapshot(entries, blobs)

    def merge_ff_only(self, repo_root: str, target_sha: str) -> str:
        try:
            self._refresh_stat_only(repo_root)
            return self._run(repo_root, 'merge', '--ff-only', '--no-overwrite-ignore', target_sha).stdout.strip()
        except GitError as exc:
            if '.lock' not in str(exc) and (lock_error := self._lock_error(repo_root, 'Git pull', exc)):
                raise lock_error from exc
            raise

    def _config_all(self, repo_root: str, key: str) -> tuple[str, ...]:
        out = self._run(repo_root, 'config', '--get-all', key, allow=(1,)).stdout
        return tuple(line for line in out.splitlines() if line)

    def upstream_config(self, repo_root: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        branch = self._run(repo_root, 'symbolic-ref', '--quiet', '--short', 'HEAD', allow=(1,)).stdout.strip()
        if not branch:
            return (), ()
        return self._config_all(repo_root, f'branch.{branch}.remote'), self._config_all(
            repo_root, f'branch.{branch}.merge'
        )

    def _single_upstream(self, repo_root: str) -> tuple[str, str]:
        remotes, merges = self.upstream_config(repo_root)
        if not remotes or not merges:
            raise GitError('Set an upstream branch in Git first.')
        if len(set(remotes)) > 1 or len(set(merges)) > 1:
            raise GitError(
                'This branch has multiple upstream settings in Git config. '
                'Clean up the branch upstream config in Git before syncing.'
            )
        return remotes[0], merges[0]

    def remotes(self, repo_root: str) -> tuple[str, ...]:
        out = self._run(repo_root, 'remote').stdout
        return tuple(dict.fromkeys(line.strip() for line in out.splitlines() if line.strip()))

    def local_remote_branches(self, repo_root: str, remotes: Sequence[str]) -> tuple[str, ...]:
        if not remotes:
            return ()
        patterns = [f'refs/remotes/{remote}' for remote in remotes]
        out = self._run(repo_root, 'for-each-ref', '--format=%(symref)%09%(refname:short)', '--', *patterns).stdout
        branches = []
        for line in out.splitlines():
            symref, _, name = line.partition('\t')
            if not symref and name:
                branches.append(name)
        return tuple(sorted(set(branches)))

    def remote_heads(
        self, repo_root: str, remote: str, *, timeout: float | None = None, allow_prompts: bool = True
    ) -> tuple[str, ...]:
        out = self._exec(
            repo_root, 'ls-remote', '--heads', '--', remote, timeout=timeout, allow_prompts=allow_prompts
        ).stdout.decode('utf-8', errors='replace')
        branches = []
        for line in out.splitlines():
            sha, _, ref = line.partition('\t')
            if sha and ref.startswith('refs/heads/'):
                branches.append(f'{remote}/{ref.removeprefix("refs/heads/")}')
        return tuple(sorted(set(branches)))

    def remote_upstream_sha(
        self, repo_root: str, *, timeout: float | None = None, allow_prompts: bool = True
    ) -> str | None:
        remote, merge = self._single_upstream(repo_root)
        out = self._exec(
            repo_root, 'ls-remote', '--', remote, merge, timeout=timeout, allow_prompts=allow_prompts
        ).stdout.decode('utf-8', errors='replace')
        targets = {merge, f'refs/heads/{merge}'}
        for line in out.splitlines():
            sha, _, ref = line.partition('\t')
            if ref in targets and sha:
                return sha
        return None

    def push(self, repo_root: str) -> str:
        remote, merge = self._single_upstream(repo_root)
        return self._run(repo_root, 'push', '--', remote, f'HEAD:{merge}').stderr.strip()

    def scope_prefix(self, repo_root: str, folder: str) -> str:
        try:
            relative = Path(folder).resolve().relative_to(Path(repo_root).resolve())
        except (OSError, ValueError) as exc:
            raise GitError('The profile folder is outside this repository.') from exc
        return relative.as_posix() + '/' if relative.parts else ''
