"""Non-interactive Git operations on a local working tree."""

import os
import shutil
import subprocess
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


@dataclass(frozen=True)
class StagedCommit:
    staged_paths: tuple[str, ...]
    scripts: Mapping[str, bytes]
    previous_index: bytes | None


class GitAdapter(Protocol):
    def inspect(self, folder: str) -> GitStatus: ...
    def init(self, folder: str) -> GitStatus: ...
    def ensure_gitignore(self, repo_root: str) -> bool: ...
    def prepare_commit(self, repo_root: str) -> StagedCommit: ...
    def finalize_commit(self, repo_root: str, message: str, previous_index: bytes | None) -> str: ...
    def abort_commit(self, repo_root: str, previous_index: bytes | None) -> None: ...
    def commit(self, repo_root: str, message: str, paths: Sequence[str] = ()) -> str: ...
    def fetch(self, repo_root: str) -> None: ...
    def resolve_ref(self, repo_root: str, ref: str) -> str: ...
    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]: ...
    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]: ...
    def list_profile_folders(self, folder: str) -> tuple[str, ...]: ...
    def merge_ff_only(self, repo_root: str, target_sha: str) -> str: ...
    def push(self, repo_root: str) -> str: ...
    def scope_prefix(self, repo_root: str, folder: str) -> str: ...


_MISSING = 'Install Git and make sure git is on your PATH, then refresh.'


@dataclass(frozen=True)
class SystemGit:
    git_bin: str | None = None

    def _env(self) -> dict[str, str]:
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
        return env

    def _binary(self) -> str:
        binary = shutil.which(self.git_bin or 'git')
        if not binary:
            raise GitError(_MISSING)
        return binary

    def _run(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = ()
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
                env=self._env(),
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
            if 'Author identity unknown' in result.stderr:
                raise GitError('Set user.name and user.email in Git before committing.')
            raise GitError(f'git {command} failed. Check the repository in Git and try again.')
        return result

    def _run_bytes(self, folder: str, command: str, *args: str) -> bytes:
        binary = self._binary()
        try:
            result = subprocess.run(
                [binary, '-C', folder, '-c', 'core.quotepath=false', command, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=self._env(),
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

    def _index_path(self, repo_root: str) -> Path:
        raw = self._run(repo_root, 'rev-parse', '--git-path', 'index').stdout.strip()
        path = Path(raw)
        return path if path.is_absolute() else Path(repo_root) / path

    def _restore_index(self, repo_root: str, previous_index: bytes | None) -> None:
        index_path = self._index_path(repo_root)
        try:
            if previous_index is None:
                index_path.unlink(missing_ok=True)
            else:
                index_path.write_bytes(previous_index)
        except OSError as exc:
            raise GitError('Could not restore the Git index after cancelling commit.') from exc

    def _untrack_build_outputs(self, repo_root: str) -> None:
        tracked = self._run(repo_root, 'ls-files', '-z').stdout.split('\0')
        outputs = [p for p in tracked if p and git_rules.is_ignored_build_output(p)]
        for chunk in batched(outputs, 50, strict=False):
            self._run(repo_root, 'rm', '--cached', '--ignore-unmatch', '--', *chunk)

    def _stage_working_changes(self, repo_root: str) -> None:
        self.ensure_gitignore(repo_root)
        self._untrack_build_outputs(repo_root)
        raw = self._run(repo_root, 'status', '--porcelain=v2', '--branch', '-uall', '-z')
        changed = git_rules.parse_porcelain_v2(raw.stdout).changed_files
        deleted = self._run(repo_root, 'diff', '--cached', '--no-renames', '--diff-filter=D', '--name-only', '-z')
        removed = set(deleted.stdout.split('\0'))
        paths = git_rules.stageable_paths([*changed, '.gitignore'])
        additions = (p for p in paths if p not in removed or (Path(repo_root) / p).exists())
        for chunk in batched(additions, 50, strict=False):
            self._run(repo_root, 'add', '--', *chunk)
        staged_added = self._run(
            repo_root, 'diff', '--cached', '--no-renames', '--diff-filter=AMCT', '--name-only', '-z'
        )
        extra_outputs = [p for p in staged_added.stdout.split('\0') if p and git_rules.is_ignored_build_output(p)]
        for chunk in batched(extra_outputs, 50, strict=False):
            self._run(repo_root, 'rm', '--cached', '--ignore-unmatch', '--', *chunk)

    def _read_staged_scripts(self, repo_root: str) -> dict[str, bytes]:
        staged = self._run(repo_root, 'diff', '--cached', '--no-renames', '--diff-filter=AMCT', '--name-only', '-z')
        scripts: dict[str, bytes] = {}
        for rel in staged.stdout.split('\0'):
            if rel and git_rules.is_script_path(rel):
                scripts[rel] = self._run_bytes(repo_root, 'cat-file', 'blob', f':{rel}')
        return scripts

    def prepare_commit(self, repo_root: str) -> StagedCommit:
        index_path = self._index_path(repo_root)
        previous_index = index_path.read_bytes() if index_path.exists() else None
        try:
            self._stage_working_changes(repo_root)
            staged = [
                p
                for p in self._run(repo_root, 'diff', '--cached', '--no-renames', '--name-only', '-z').stdout.split(
                    '\0'
                )
                if p
            ]
            if not staged:
                self._restore_index(repo_root, previous_index)
                return StagedCommit((), {}, previous_index)
            scripts = self._read_staged_scripts(repo_root)
            return StagedCommit(tuple(staged), scripts, previous_index)
        except Exception:
            self._restore_index(repo_root, previous_index)
            raise

    def finalize_commit(self, repo_root: str, message: str, previous_index: bytes | None) -> str:
        try:
            if not self._run(repo_root, 'diff', '--cached', '--quiet', allow=(1,)).returncode:
                raise GitError('Nothing to commit: working tree is clean.')
            self._run(repo_root, 'commit', '-m', message)
        except Exception:
            self._restore_index(repo_root, previous_index)
            raise
        return self._last_commit(repo_root)

    def abort_commit(self, repo_root: str, previous_index: bytes | None) -> None:
        self._restore_index(repo_root, previous_index)

    def commit(self, repo_root: str, message: str, paths: Sequence[str] = ()) -> str:
        del paths
        staged = self.prepare_commit(repo_root)
        if not staged.staged_paths:
            raise GitError('Nothing to commit: working tree is clean.')
        return self.finalize_commit(repo_root, message, staged.previous_index)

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

    def merge_ff_only(self, repo_root: str, target_sha: str) -> str:
        return self._run(repo_root, 'merge', '--ff-only', '--no-overwrite-ignore', target_sha).stdout.strip()

    def push(self, repo_root: str) -> str:
        branch = self._run(repo_root, 'symbolic-ref', '--quiet', '--short', 'HEAD', allow=(1,)).stdout.strip()
        if not branch:
            raise GitError('Set an upstream branch in Git first.')
        remote = self._run(repo_root, 'config', '--get', f'branch.{branch}.remote', allow=(1,)).stdout.strip()
        merge_ref = self._run(repo_root, 'config', '--get', f'branch.{branch}.merge', allow=(1,)).stdout.strip()
        if not remote or not merge_ref:
            raise GitError('Set an upstream branch in Git first.')
        return self._run(repo_root, 'push', '--', remote, f'HEAD:{merge_ref}').stderr.strip()

    def scope_prefix(self, repo_root: str, folder: str) -> str:
        try:
            relative = Path(folder).resolve().relative_to(Path(repo_root).resolve())
        except (OSError, ValueError) as exc:
            raise GitError('The profile folder is outside this repository.') from exc
        return relative.as_posix() + '/' if relative.parts else ''
