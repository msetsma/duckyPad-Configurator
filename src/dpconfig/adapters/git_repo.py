"""Non-interactive Git operations on a local working tree."""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Protocol

from dpconfig.adapters import text_io
from dpconfig.domain import git_rules
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_rules import GitRepoKind, GitStatus


__all__ = ['GitAdapter', 'StagedCommit', 'SystemGit']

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


class GitAdapter(Protocol):
    def inspect(self, folder: str) -> GitStatus: ...
    def init(self, folder: str) -> GitStatus: ...
    def ensure_gitignore(self, repo_root: str) -> bool: ...
    def in_progress_operation(self, repo_root: str) -> str | None: ...
    def prepare_commit(self, repo_root: str) -> StagedCommit: ...
    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> str: ...
    def commit(self, repo_root: str, message: str, paths: Sequence[str] = ()) -> str: ...
    def fetch(self, repo_root: str) -> None: ...
    def resolve_ref(self, repo_root: str, ref: str) -> str: ...
    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]: ...
    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]: ...
    def list_profile_folders(self, folder: str) -> tuple[str, ...]: ...
    def list_tree_profile_folders(self, repo_root: str, target_sha: str, scope_prefix: str) -> tuple[str, ...]: ...
    def merge_ff_only(self, repo_root: str, target_sha: str) -> str: ...
    def push(self, repo_root: str) -> str: ...
    def scope_prefix(self, repo_root: str, folder: str) -> str: ...


_MISSING = 'Install Git and make sure git is on your PATH, then refresh.'


@dataclass(frozen=True)
class SystemGit:
    git_bin: str | None = None

    def _env(self, *, index_file: Path | None = None) -> dict[str, str]:
        env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_LITERAL_PATHSPECS='1', LC_ALL='C')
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
        if index_file is not None:
            env['GIT_INDEX_FILE'] = str(index_file)
        return env

    def _binary(self) -> str:
        binary = shutil.which(self.git_bin or 'git')
        if not binary:
            raise GitError(_MISSING)
        return binary

    def _run(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        binary = self._binary()
        try:
            result = subprocess.run(
                [binary, '-C', folder, '-c', 'core.quotepath=false', command, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                env=self._env(index_file=index_file),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                timeout=60 if command in {'fetch', 'push'} else 15,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f'git {command} timed out.') from exc
        except (OSError, ValueError) as exc:
            raise GitError(f'Could not run git {command}. Check Git and the folder permissions.') from exc
        if result.returncode and result.returncode not in allow:
            # Hooks, filters and remote errors can contain script contents or credentials.
            if 'Author identity unknown' in result.stderr or 'Committer identity unknown' in result.stderr:
                raise GitError('Set user.name and user.email in Git before committing.')
            raise GitError(f'git {command} failed. Check the repository in Git and try again.')
        return result

    def _run_bytes(self, folder: str, command: str, *args: str, index_file: Path | None = None) -> bytes:
        binary = self._binary()
        try:
            result = subprocess.run(
                [binary, '-C', folder, '-c', 'core.quotepath=false', command, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=self._env(index_file=index_file),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                timeout=15,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f'git {command} timed out.') from exc
        except (OSError, ValueError) as exc:
            raise GitError(f'Could not run git {command}. Check Git and the folder permissions.') from exc
        if result.returncode:
            raise GitError(f'git {command} failed. Check the repository in Git and try again.')
        return result.stdout

    def _last_commit(self, root: str) -> str:
        return self._run(root, 'log', '-n', '1', '--format=%h%x20%s').stdout.strip()

    def inspect(self, folder: str) -> GitStatus:
        if not shutil.which(self.git_bin or 'git'):
            return GitStatus(GitRepoKind.UNAVAILABLE, error=_MISSING)
        try:
            top = self._run(folder, 'rev-parse', '--show-toplevel', allow=(128,))
            if top.returncode:
                if 'not a git repository' in top.stderr:
                    return GitStatus(GitRepoKind.NOT_REPO)
                return GitStatus(GitRepoKind.ERROR, error='Git cannot open this working tree. Check folder access.')
            root = top.stdout.rstrip('\n')
            raw = self._run(root, 'status', '--porcelain=v2', '--branch', '-uall', '-z')
            state = git_rules.parse_porcelain_v2(raw.stdout)
            return GitStatus(
                kind=GitRepoKind.REPO,
                repo_root=root,
                branch=state.branch,
                detached=state.detached,
                unborn=state.unborn,
                upstream=state.upstream,
                ahead=state.ahead,
                behind=state.behind,
                changed_files=state.changed_files,
                has_conflicts=state.has_conflicts,
                last_commit=None if state.unborn else self._last_commit(root),
            )
        except GitError as exc:
            return GitStatus(GitRepoKind.ERROR, error=str(exc))

    def init(self, folder: str) -> GitStatus:
        self._run(folder, 'init')
        self.ensure_gitignore(folder)
        return self.inspect(folder)

    def ensure_gitignore(self, repo_root: str) -> bool:
        path = Path(repo_root) / '.gitignore'
        try:
            if path.is_symlink():
                raise GitError('Cannot update a symbolic link for .gitignore.')
            existing = text_io.read_text(path) if path.exists() else None
            merged = git_rules.merge_gitignore(existing)
            if merged == existing:
                return False
            text_io.write_text(path, merged)
        except (OSError, UnicodeError) as exc:
            raise GitError('Cannot update .gitignore. Check the file and its permissions.') from exc
        return True

    def _git_dir(self, repo_root: str) -> Path:
        raw = self._run(repo_root, 'rev-parse', '--git-dir').stdout.strip()
        path = Path(raw)
        return path if path.is_absolute() else Path(repo_root) / path

    def in_progress_operation(self, repo_root: str) -> str | None:
        git_dir = self._git_dir(repo_root)
        for marker, label in _IN_PROGRESS_MARKERS:
            if (git_dir / marker).exists():
                return label
        return None

    def _index_path(self, repo_root: str) -> Path:
        raw = self._run(repo_root, 'rev-parse', '--git-path', 'index').stdout.strip()
        path = Path(raw)
        return path if path.is_absolute() else Path(repo_root) / path

    def _read_index_bytes(self, repo_root: str) -> bytes | None:
        index_path = self._index_path(repo_root)
        try:
            return index_path.read_bytes() if index_path.exists() else None
        except OSError as exc:
            raise GitError('Could not read the Git index.') from exc

    def _restore_index(self, repo_root: str, previous_index: bytes | None) -> None:
        index_path = self._index_path(repo_root)
        try:
            if previous_index is None:
                index_path.unlink(missing_ok=True)
            else:
                index_path.write_bytes(previous_index)
        except OSError as exc:
            raise GitError('Could not restore the Git index.') from exc

    def _head_ref(self, repo_root: str) -> str | None:
        result = self._run(repo_root, 'symbolic-ref', '--quiet', 'HEAD', allow=(1,))
        return result.stdout.strip() or None

    def _head_sha(self, repo_root: str) -> str | None:
        result = self._run(repo_root, 'rev-parse', '--verify', '--quiet', 'HEAD^{commit}', allow=(1, 128))
        return result.stdout.strip() or None

    def _make_temp_index(self, previous_index: bytes | None) -> Path:
        fd, raw_temp = tempfile.mkstemp(prefix='dpconfig-git-index-')
        os.close(fd)
        temp_index = Path(raw_temp)
        try:
            if previous_index is not None:
                temp_index.write_bytes(previous_index)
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
            if diff_filter == 'D':
                return []
            raw = self._run(repo_root, 'ls-files', '-z', index_file=index_file).stdout
        else:
            filter_args = (f'--diff-filter={diff_filter}',) if diff_filter else ()
            raw = self._run(
                repo_root,
                'diff-index',
                '--cached',
                '--no-renames',
                *filter_args,
                '--name-only',
                '-z',
                head_sha,
                index_file=index_file,
            ).stdout
        return [p for p in raw.split('\0') if p]

    def _untrack_build_outputs(self, repo_root: str, *, index_file: Path | None) -> None:
        tracked = self._run(repo_root, 'ls-files', '-z', index_file=index_file).stdout.split('\0')
        outputs = [p for p in tracked if p and git_rules.is_ignored_build_output(p)]
        for chunk in batched(outputs, 50, strict=False):
            self._run(repo_root, 'rm', '--cached', '--ignore-unmatch', '--', *chunk, index_file=index_file)

    def _stage_working_changes(self, repo_root: str, *, head_sha: str | None, index_file: Path | None) -> None:
        self.ensure_gitignore(repo_root)
        self._untrack_build_outputs(repo_root, index_file=index_file)
        raw = self._run(repo_root, 'status', '--porcelain=v2', '--branch', '-uall', '-z', index_file=index_file)
        changed = git_rules.parse_porcelain_v2(raw.stdout).changed_files
        removed = set(self._cached_paths(repo_root, head_sha, diff_filter='D', index_file=index_file))
        paths = git_rules.stageable_paths([*changed, '.gitignore'])
        additions = (p for p in paths if p not in removed or (Path(repo_root) / p).exists())
        for chunk in batched(additions, 50, strict=False):
            self._run(repo_root, 'add', '--', *chunk, index_file=index_file)
        staged_added = self._cached_paths(repo_root, head_sha, diff_filter='AMCT', index_file=index_file)
        extra_outputs = [p for p in staged_added if git_rules.is_ignored_build_output(p)]
        for chunk in batched(extra_outputs, 50, strict=False):
            self._run(repo_root, 'rm', '--cached', '--ignore-unmatch', '--', *chunk, index_file=index_file)

    def _read_staged_scripts(
        self, repo_root: str, head_sha: str | None, *, index_file: Path | None
    ) -> dict[str, bytes]:
        staged = self._cached_paths(repo_root, head_sha, diff_filter='AMCT', index_file=index_file)
        scripts: dict[str, bytes] = {}
        for rel in staged:
            if git_rules.is_script_path(rel):
                scripts[rel] = self._run_bytes(repo_root, 'cat-file', 'blob', f':{rel}', index_file=index_file)
        return scripts

    def _require_no_in_progress(self, repo_root: str, verb: str) -> None:
        operation = self.in_progress_operation(repo_root)
        if operation is not None:
            raise GitError(f'Finish or abort the in-progress git {operation} before {verb}.')

    def prepare_commit(self, repo_root: str) -> StagedCommit:
        self._require_no_in_progress(repo_root, 'committing')
        head_ref = self._head_ref(repo_root)
        head_sha = self._head_sha(repo_root)
        previous_index = self._read_index_bytes(repo_root)
        temp_index = self._make_temp_index(previous_index)
        try:
            self._stage_working_changes(repo_root, head_sha=head_sha, index_file=temp_index)
            staged = self._cached_paths(repo_root, head_sha, index_file=temp_index)
            if not staged:
                return StagedCommit((), {}, '', head_ref, head_sha, previous_index)
            scripts = self._read_staged_scripts(repo_root, head_sha, index_file=temp_index)
            tree_sha = self._run(repo_root, 'write-tree', index_file=temp_index).stdout.strip()
            return StagedCommit(tuple(staged), scripts, tree_sha, head_ref, head_sha, previous_index)
        finally:
            temp_index.unlink(missing_ok=True)

    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> str:
        if not staged.tree_sha:
            raise GitError('Nothing to commit: working tree is clean.')
        self._require_no_in_progress(repo_root, 'committing')
        if self._head_ref(repo_root) != staged.head_ref or self._head_sha(repo_root) != staged.head_sha:
            raise GitError('HEAD changed while waiting for confirmation. Review changes and commit again.')
        if self._read_index_bytes(repo_root) != staged.previous_index:
            raise GitError('The Git index changed while waiting for confirmation. Review changes and commit again.')
        try:
            self._stage_working_changes(repo_root, head_sha=staged.head_sha, index_file=None)
            actual_tree = self._run(repo_root, 'write-tree').stdout.strip()
            if actual_tree != staged.tree_sha:
                raise GitError('Files changed while waiting for confirmation. Review changes and commit again.')
            if self._head_ref(repo_root) != staged.head_ref or self._head_sha(repo_root) != staged.head_sha:
                raise GitError('HEAD changed while waiting for confirmation. Review changes and commit again.')
            self._run(repo_root, 'commit', '-m', message)
        except Exception:
            self._restore_index(repo_root, staged.previous_index)
            raise
        return self._last_commit(repo_root)

    def commit(self, repo_root: str, message: str, paths: Sequence[str] = ()) -> str:
        del paths
        staged = self.prepare_commit(repo_root)
        if not staged.staged_paths:
            raise GitError('Nothing to commit: working tree is clean.')
        return self.finalize_commit(repo_root, message, staged)

    def fetch(self, repo_root: str) -> None:
        self._run(repo_root, 'fetch')

    def resolve_ref(self, repo_root: str, ref: str) -> str:
        return self._run(repo_root, 'rev-parse', '--verify', f'{ref}^{{commit}}').stdout.strip()

    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]:
        result = self._run(repo_root, 'diff', '--name-status', '-z', f'HEAD..{target_sha}', '--')
        return git_rules.parse_name_status(result.stdout)

    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]:
        written = {path for code, path in changes if code in {'A', 'M', 'T'}}
        if not written:
            return ()
        ignored = {
            path
            for path in self._run(
                repo_root, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z'
            ).stdout.split('\0')
            if path
        }
        return tuple(sorted(written & ignored))

    def list_profile_folders(self, folder: str) -> tuple[str, ...]:
        root = Path(folder)
        try:
            entries = list(root.iterdir())
        except OSError as exc:
            raise GitError('Cannot read the profile folder on disk.') from exc
        return tuple(
            sorted(
                entry.name
                for entry in entries
                if entry.is_dir() and git_rules.profile_folder_name(entry.name) is not None
            )
        )

    def list_tree_profile_folders(self, repo_root: str, target_sha: str, scope_prefix: str) -> tuple[str, ...]:
        result = self._run(repo_root, 'ls-tree', '-r', '--name-only', '-z', target_sha, allow=(128,))
        if result.returncode:
            return ()
        folders: set[str] = set()
        folded = scope_prefix.casefold()
        for path in result.stdout.split('\0'):
            if not path:
                continue
            if scope_prefix:
                if len(path) < len(scope_prefix) or path[: len(scope_prefix)].casefold() != folded:
                    continue
                rel = path[len(scope_prefix) :]
            else:
                rel = path
            folder, sep, _ = rel.partition('/')
            if sep and git_rules.profile_folder_name(folder) is not None:
                folders.add(folder)
        return tuple(sorted(folders))

    def merge_ff_only(self, repo_root: str, target_sha: str) -> str:
        return self._run(repo_root, 'merge', '--ff-only', '--no-overwrite-ignore', target_sha).stdout.strip()

    def push(self, repo_root: str) -> str:
        branch = self._run(repo_root, 'symbolic-ref', '--quiet', '--short', 'HEAD', allow=(1,)).stdout.strip()
        if not branch:
            raise GitError('Set an upstream branch in Git first.')
        remotes = [
            line
            for line in self._run(
                repo_root, 'config', '--get-all', f'branch.{branch}.remote', allow=(1,)
            ).stdout.splitlines()
            if line
        ]
        merges = [
            line
            for line in self._run(
                repo_root, 'config', '--get-all', f'branch.{branch}.merge', allow=(1,)
            ).stdout.splitlines()
            if line
        ]
        if not remotes or not merges:
            raise GitError('Set an upstream branch in Git first.')
        if len(set(remotes)) > 1 or len(set(merges)) > 1:
            raise GitError(
                f'Branch {branch} has multiple upstream settings in Git config. '
                'Clean up the branch upstream config in Git before pushing.'
            )
        return self._run(repo_root, 'push', '--', remotes[0], f'HEAD:{merges[0]}').stderr.strip()

    def scope_prefix(self, repo_root: str, folder: str) -> str:
        try:
            relative = Path(folder).resolve().relative_to(Path(repo_root).resolve())
        except (OSError, ValueError) as exc:
            raise GitError('The profile folder is outside this repository.') from exc
        return relative.as_posix() + '/' if relative.parts else ''
