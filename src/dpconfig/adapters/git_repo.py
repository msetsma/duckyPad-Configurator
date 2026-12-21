"""Non-interactive Git operations on a local working tree."""

import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Protocol

from dpconfig.adapters import text_io
from dpconfig.domain import git_rules
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_rules import GitRepoKind, GitStatus


__all__ = ['GitAdapter', 'SystemGit']


class GitAdapter(Protocol):
    def inspect(self, folder: str) -> GitStatus: ...
    def init(self, folder: str) -> GitStatus: ...
    def ensure_gitignore(self, repo_root: str) -> bool: ...
    def read_scripts(self, repo_root: str, rel_paths: Sequence[str]) -> dict[str, str]: ...
    def commit(self, repo_root: str, message: str, paths: Sequence[str]) -> str: ...
    def fetch(self, repo_root: str) -> None: ...
    def incoming_changes(self, repo_root: str) -> tuple[tuple[str, str], ...]: ...
    def merge_ff_only(self, repo_root: str) -> str: ...
    def push(self, repo_root: str) -> str: ...
    def scope_prefix(self, repo_root: str, folder: str) -> str: ...


_MISSING = 'Install Git and make sure git is on your PATH, then refresh.'


@dataclass(frozen=True)
class SystemGit:
    git_bin: str | None = None

    def _run(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = ()
    ) -> subprocess.CompletedProcess[str]:
        binary = shutil.which(self.git_bin or 'git')
        if not binary:
            raise GitError(_MISSING)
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
        try:
            result = subprocess.run(
                [binary, '-C', folder, '-c', 'core.quotepath=false', command, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                env=env,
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

    def read_scripts(self, repo_root: str, rel_paths: Sequence[str]) -> dict[str, str]:
        scripts: dict[str, str] = {}
        root = Path(repo_root)
        for rel in rel_paths:
            if not git_rules.is_script_path(rel):
                continue
            path = root / rel
            try:
                if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve()):
                    with text_io.open_text_reader(path) as source:
                        scripts[rel] = source.read()
            except (OSError, UnicodeError):
                continue
        return scripts

    def commit(self, repo_root: str, message: str, paths: Sequence[str]) -> str:
        self.ensure_gitignore(repo_root)
        # A staged deletion has no index entry left for git add to match.
        deleted = self._run(repo_root, 'diff', '--cached', '--no-renames', '--diff-filter=D', '--name-only', '-z')
        removed = set(deleted.stdout.split('\0'))
        paths = git_rules.stageable_paths([*paths, '.gitignore'])
        additions = (p for p in paths if p not in removed or (Path(repo_root) / p).exists())
        for chunk in batched(additions, 50, strict=False):
            self._run(repo_root, 'add', '--', *chunk)
        staged = self._run(repo_root, 'diff', '--cached', '--no-renames', '--name-only', '-z')
        outputs = (p for p in staged.stdout.split('\0') if git_rules.is_ignored_build_output(p))
        for chunk in batched(outputs, 50, strict=False):
            self._run(repo_root, 'reset', '-q', '--', *chunk)
        if not self._run(repo_root, 'diff', '--cached', '--quiet', allow=(1,)).returncode:
            raise GitError('Nothing to commit: working tree is clean.')
        self._run(repo_root, 'commit', '-m', message)
        return self._last_commit(repo_root)

    def fetch(self, repo_root: str) -> None:
        self._run(repo_root, 'fetch')

    def incoming_changes(self, repo_root: str) -> tuple[tuple[str, str], ...]:
        result = self._run(repo_root, 'diff', '--name-status', '-z', 'HEAD..@{u}', '--')
        return git_rules.parse_name_status(result.stdout)

    def merge_ff_only(self, repo_root: str) -> str:
        return self._run(repo_root, 'merge', '--ff-only', '@{u}').stdout.strip()

    def push(self, repo_root: str) -> str:
        return self._run(repo_root, 'push').stderr.strip()

    def scope_prefix(self, repo_root: str, folder: str) -> str:
        try:
            relative = Path(folder).resolve().relative_to(Path(repo_root).resolve())
        except (OSError, ValueError) as exc:
            raise GitError('The profile folder is outside this repository.') from exc
        return relative.as_posix() + '/' if relative.parts else ''
