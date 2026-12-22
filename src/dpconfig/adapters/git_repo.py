"""Non-interactive Git operations on a local working tree."""

import contextlib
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


@dataclass(frozen=True)
class CommitOutcome:
    summary: str
    tree_changed: bool = False


class GitAdapter(Protocol):
    def inspect(self, folder: str) -> GitStatus: ...
    def init(self, folder: str) -> GitStatus: ...
    def in_progress_operation(self, repo_root: str) -> str | None: ...
    def head_ref(self, repo_root: str) -> str | None: ...
    def head_sha(self, repo_root: str) -> str | None: ...
    def upstream_config(self, repo_root: str) -> tuple[tuple[str, ...], tuple[str, ...]]: ...
    def partially_staged_paths(self, repo_root: str) -> tuple[str, ...]: ...
    def prepare_commit(self, repo_root: str) -> StagedCommit: ...
    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> CommitOutcome: ...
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
    commit_timeout: float = 180.0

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

    def _exec(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        binary = self._binary()
        timeout = self.commit_timeout if command == 'commit' else (60 if command in {'fetch', 'push'} else 15)
        try:
            result = subprocess.run(
                [binary, '-C', folder, '-c', 'core.quotepath=false', command, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=self._env(index_file=index_file),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f'git {command} timed out.') from exc
        except (OSError, ValueError) as exc:
            raise GitError(f'Could not run git {command}. Check Git and the folder permissions.') from exc
        if result.returncode and result.returncode not in allow:
            stderr = result.stderr.decode('utf-8', errors='replace')
            # Hooks, filters and remote errors can contain script contents or credentials.
            if any(
                hint in stderr for hint in ('Author identity unknown', 'Committer identity unknown', 'empty ident name')
            ):
                raise GitError('Set user.name and user.email in Git before committing.')
            raise GitError(f'git {command} failed. Check the repository in Git and try again.')
        return result

    def _run(
        self, folder: str, command: str, *args: str, allow: tuple[int, ...] = (), index_file: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        raw = self._exec(folder, command, *args, allow=allow, index_file=index_file)
        stdout = raw.stdout.decode('utf-8', errors='replace').replace('\r\n', '\n')
        stderr = raw.stderr.decode('utf-8', errors='replace').replace('\r\n', '\n')
        return subprocess.CompletedProcess(raw.args, raw.returncode, stdout, stderr)

    def _run_bytes(self, folder: str, command: str, *args: str, index_file: Path | None = None) -> bytes:
        return self._exec(folder, command, *args, index_file=index_file).stdout

    def _last_commit(self, root: str) -> str:
        return self._run(root, 'log', '-n', '1', '--format=%h%x20%s').stdout.strip()

    def _status(self, repo_root: str, *, index_file: Path | None = None) -> git_rules.ParsedPorcelain:
        raw = self._run(
            repo_root, 'status', '--porcelain=v2', '--branch', '--no-renames', '-uall', '-z', index_file=index_file
        )
        return git_rules.parse_porcelain_v2(raw.stdout)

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
            state = self._status(root)
            ahead = (
                int(self._run(root, 'rev-list', '--count', 'HEAD').stdout.strip())
                if state.upstream_missing
                else state.ahead
            )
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

    def _git_dir(self, repo_root: str) -> Path:
        raw = self._run(repo_root, 'rev-parse', '--git-dir').stdout.strip()
        path = Path(raw)
        return path if path.is_absolute() else Path(repo_root) / path

    def in_progress_operation(self, repo_root: str) -> str | None:
        git_dir = self._git_dir(repo_root)
        return next((label for marker, label in _IN_PROGRESS_MARKERS if (git_dir / marker).exists()), None)

    def _read_index_bytes(self, repo_root: str) -> bytes | None:
        raw = self._run(repo_root, 'rev-parse', '--git-path', 'index').stdout.strip()
        index_path = Path(raw) if Path(raw).is_absolute() else Path(repo_root) / raw
        try:
            return index_path.read_bytes() if index_path.exists() else None
        except OSError as exc:
            raise GitError('Could not read the Git index.') from exc

    def head_ref(self, repo_root: str) -> str | None:
        return self._run(repo_root, 'symbolic-ref', '--quiet', 'HEAD', allow=(1,)).stdout.strip() or None

    def head_sha(self, repo_root: str) -> str | None:
        return (
            self._run(repo_root, 'rev-parse', '--verify', '--quiet', 'HEAD^{commit}', allow=(1, 128)).stdout.strip()
            or None
        )

    def partially_staged_paths(self, repo_root: str) -> tuple[str, ...]:
        return self._status(repo_root).partially_staged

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

    def _require_clean_preconditions(self, repo_root: str, verb: str) -> None:
        operation = self.in_progress_operation(repo_root)
        if operation is not None:
            raise GitError(f'Finish or abort the in-progress git {operation} before {verb}.')
        partial = self._status(repo_root).partially_staged
        if partial:
            raise GitError(git_rules.format_partially_staged(partial))

    def _stage_working_changes(
        self, repo_root: str, *, head_sha: str | None, index_file: Path | None, newly_staged: list[str] | None = None
    ) -> None:
        status = self._status(repo_root, index_file=index_file)
        if status.partially_staged:
            raise GitError(git_rules.format_partially_staged(status.partially_staged))
        already_staged = set(self._cached_paths(repo_root, head_sha, index_file=index_file))
        tracked = self._run(repo_root, 'ls-files', '-z', index_file=index_file).stdout.split('\0')
        outputs = [p for p in tracked if p and git_rules.is_ignored_build_output(p)]
        for chunk in batched(outputs, 50, strict=False):
            if newly_staged is not None:
                newly_staged.extend(p for p in chunk if p not in already_staged)
            self._run(repo_root, 'rm', '--cached', '--ignore-unmatch', '--', *chunk, index_file=index_file)
        to_stage = git_rules.stageable_paths(status.worktree_changed)
        for chunk in batched(to_stage, 50, strict=False):
            if newly_staged is not None:
                newly_staged.extend(chunk)
            self._run(repo_root, 'add', '--', *chunk, index_file=index_file)

    def _read_staged_scripts(
        self, repo_root: str, head_sha: str | None, *, index_file: Path | None
    ) -> dict[str, bytes]:
        staged = self._cached_paths(repo_root, head_sha, diff_filter='AMCT', index_file=index_file)
        return {
            rel: self._run_bytes(repo_root, 'cat-file', 'blob', f':{rel}', index_file=index_file)
            for rel in staged
            if git_rules.is_script_path(rel)
        }

    def _unstage(self, repo_root: str, paths: Sequence[str]) -> None:
        for chunk in batched(dict.fromkeys(paths), 50, strict=False):
            with contextlib.suppress(GitError):
                self._run(repo_root, 'reset', '-q', '--', *chunk)

    def _write_tree_or_none(self, repo_root: str) -> str | None:
        with contextlib.suppress(GitError):
            return self._run(repo_root, 'write-tree').stdout.strip()
        return None

    def _finish_commit(self, repo_root: str, staged: StagedCommit) -> CommitOutcome:
        committed_tree = self._run(repo_root, 'rev-parse', '--verify', 'HEAD^{tree}').stdout.strip()
        return CommitOutcome(self._last_commit(repo_root), tree_changed=committed_tree != staged.tree_sha)

    def prepare_commit(self, repo_root: str) -> StagedCommit:
        self._require_clean_preconditions(repo_root, 'committing')
        head_ref = self.head_ref(repo_root)
        head_sha = self.head_sha(repo_root)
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

    def _require_head_unchanged(self, repo_root: str, staged: StagedCommit) -> None:
        if self.head_ref(repo_root) != staged.head_ref or self.head_sha(repo_root) != staged.head_sha:
            raise GitError('HEAD changed while waiting for confirmation. Review changes and commit again.')

    def _verify_staged_matches(self, fresh: StagedCommit, staged: StagedCommit) -> None:
        if (fresh.head_ref, fresh.head_sha) != (staged.head_ref, staged.head_sha):
            raise GitError('HEAD changed while waiting for confirmation. Review changes and commit again.')
        if fresh.previous_index != staged.previous_index:
            raise GitError('The Git index changed while waiting for confirmation. Review changes and commit again.')
        if fresh.tree_sha != staged.tree_sha:
            raise GitError('Files changed while waiting for confirmation. Review changes and commit again.')

    def finalize_commit(self, repo_root: str, message: str, staged: StagedCommit) -> CommitOutcome:
        if not staged.tree_sha:
            raise GitError('Nothing to commit: working tree is clean.')
        self._verify_staged_matches(self.prepare_commit(repo_root), staged)
        newly_staged: list[str] = []
        commit_started = False
        try:
            self._stage_working_changes(repo_root, head_sha=staged.head_sha, index_file=None, newly_staged=newly_staged)
            if self._run(repo_root, 'write-tree').stdout.strip() != staged.tree_sha:
                raise GitError('Files changed while waiting for confirmation. Review changes and commit again.')
            self._require_head_unchanged(repo_root, staged)
            commit_started = True
            self._run(repo_root, 'commit', '-m', message)
        except Exception:
            if commit_started and self.head_sha(repo_root) != staged.head_sha:
                return self._finish_commit(repo_root, staged)
            if self._write_tree_or_none(repo_root) == staged.tree_sha:
                self._unstage(repo_root, newly_staged)
            raise
        return self._finish_commit(repo_root, staged)

    def commit(self, repo_root: str, message: str, paths: Sequence[str] = ()) -> str:
        del paths
        staged = self.prepare_commit(repo_root)
        if not staged.staged_paths:
            raise GitError('Nothing to commit: working tree is clean.')
        return self.finalize_commit(repo_root, message, staged).summary

    def fetch(self, repo_root: str) -> None:
        self._run(repo_root, 'fetch')

    def resolve_ref(self, repo_root: str, ref: str) -> str:
        return self._run(repo_root, 'rev-parse', '--verify', f'{ref}^{{commit}}').stdout.strip()

    def incoming_changes(self, repo_root: str, target_sha: str) -> tuple[tuple[str, str], ...]:
        result = self._run(repo_root, 'diff', '--name-status', '-z', f'HEAD..{target_sha}', '--')
        return git_rules.parse_name_status(result.stdout)

    def conflicting_ignored_files(self, repo_root: str, changes: Sequence[tuple[str, str]]) -> tuple[str, ...]:
        written = {path.replace('\\', '/').casefold() for code, path in changes if code in {'A', 'M', 'T'}}
        if not written:
            return ()
        ignored = self._run(repo_root, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z').stdout.split(
            '\0'
        )
        return tuple(sorted(path for path in ignored if path and path.replace('\\', '/').casefold() in written))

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

    def upstream_config(self, repo_root: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        branch = self._run(repo_root, 'symbolic-ref', '--quiet', '--short', 'HEAD', allow=(1,)).stdout.strip()
        if not branch:
            return (), ()
        remotes = tuple(
            line
            for line in self._run(
                repo_root, 'config', '--get-all', f'branch.{branch}.remote', allow=(1,)
            ).stdout.splitlines()
            if line
        )
        merges = tuple(
            line
            for line in self._run(
                repo_root, 'config', '--get-all', f'branch.{branch}.merge', allow=(1,)
            ).stdout.splitlines()
            if line
        )
        return remotes, merges

    def push(self, repo_root: str) -> str:
        remotes, merges = self.upstream_config(repo_root)
        if not remotes or not merges:
            raise GitError('Set an upstream branch in Git first.')
        if len(set(remotes)) > 1 or len(set(merges)) > 1:
            raise GitError(
                'This branch has multiple upstream settings in Git config. '
                'Clean up the branch upstream config in Git before pushing.'
            )
        return self._run(repo_root, 'push', '--', remotes[0], f'HEAD:{merges[0]}').stderr.strip()

    def scope_prefix(self, repo_root: str, folder: str) -> str:
        try:
            relative = Path(folder).resolve().relative_to(Path(repo_root).resolve())
        except (OSError, ValueError) as exc:
            raise GitError('The profile folder is outside this repository.') from exc
        return relative.as_posix() + '/' if relative.parts else ''
