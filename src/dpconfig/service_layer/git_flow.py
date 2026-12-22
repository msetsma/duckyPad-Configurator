"""Manual commits and fast-forward sync for the open local profile tree."""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Protocol

from dpconfig.adapters.git_repo import GitAdapter, StagedCommit
from dpconfig.domain import git_layout, git_rules
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_layout import LayoutVerdict
from dpconfig.domain.git_rules import GitRepoKind, GitStatus
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import Buttons, SaveDialogs, StatusLine
from dpconfig.service_layer.worker import FileJob


__all__ = ['ExpectedGitView', 'GitPorts', 'commit', 'init_repo', 'inspect_session', 'pull', 'push', 'sync']

_UNBORN_REMOTE_TIMEOUT = 5.0
_UNBORN_REMOTE_HAS_COMMITS = (
    'This folder has no commits yet, but the remote branch already has commits. '
    'Run "git pull" once in a terminal, then reopen the folder.'
)


@dataclass(frozen=True)
class ExpectedGitView:
    branch: str | None
    detached: bool
    upstream: str | None


_PULL_LAYOUT_TITLE = 'Confirm key layout after pull'
_PULL_LAYOUT_CHOICES = ('Load as Pro layout', 'Load as 2020 layout')


def _pull_layout_message(*, old_is_pro: bool) -> str:
    previous = 'duckyPad Pro (20 keys)' if old_is_pro else 'duckyPad 2020 (15 keys)'
    return (
        f'Git pull changed profile files in this folder, and the app could not tell which key layout '
        f'the updated files use (previously opened as {previous}).\n\n'
        '- Load as Pro layout: read keys 1 to 20, encoders, and expansion modules as duckyPad Pro.\n'
        '- Load as 2020 layout: read keys 1 to 15 as duckyPad 2020 and map them to the Pro grid.\n'
        '- Cancel: keep the pulled files on disk and leave editing and Save disabled until you reopen the folder.\n\n'
        'Choosing the wrong layout puts keys 4 and above on the wrong slots.'
    )


class ReloadTree(Protocol):
    def __call__(self, *, source_is_pro: bool | None = None) -> bool: ...


@dataclass(frozen=True)
class GitPorts:
    dialogs: SaveDialogs
    status: StatusLine
    git: GitAdapter
    save_copy: Callable[[], object]
    reload_tree: ReloadTree
    invalidate_loaded: Callable[[], object]
    disk_changed_files: Callable[[], tuple[str, ...] | None]
    file_job: FileJob
    ask_choice: Callable[[str, str, Sequence[str]], int]


def inspect_session(
    session: Session, git: GitAdapter, file_job: FileJob, *, verify_git: bool = False
) -> GitStatus | None:
    if session.device.connection_type != session.device.local_dir or not session.root_path:
        return None
    try:
        return file_job(partial(git.inspect, session.root_path, verify_git=verify_git))
    except GitError as exc:
        return GitStatus(GitRepoKind.ERROR, error=str(exc))


def _inspect(session: Session, ports: GitPorts, *, verify_git: bool = False) -> GitStatus:
    state = inspect_session(session, ports.git, ports.file_job, verify_git=verify_git)
    if state is None:
        raise GitError('Open a local profile folder first.')
    if state.kind in {GitRepoKind.ERROR, GitRepoKind.UNAVAILABLE}:
        raise GitError(state.error or 'Git is unavailable. Check the installation and repository.')
    return state


def _repository(state: GitStatus, *, remote: bool = False) -> str:
    if not state.repo_root:
        raise GitError('Initialize a Git repository first.')
    if state.has_conflicts:
        raise GitError('Resolve the conflicts in Git first.')
    if remote and not state.upstream:
        raise GitError('Set an upstream branch in Git first.')
    return state.repo_root


def _failed(
    session: Session, ports: GitPorts, title: str, error: GitError, *, verify_git: bool = False
) -> GitStatus | None:
    ports.dialogs.showerror(title, str(error))
    return inspect_session(session, ports.git, ports.file_job, verify_git=verify_git)


def init_repo(session: Session, ports: GitPorts) -> GitStatus | None:
    try:
        state = _inspect(session, ports, verify_git=True)
        if state.kind == GitRepoKind.REPO:
            ports.dialogs.showinfo('Git init', 'This folder is already in a Git repository.')
            return state
        state = ports.file_job(partial(ports.git.init, session.root_path))
        if state.kind != GitRepoKind.REPO:
            raise GitError(state.error or 'Could not initialize the repository.')
        ports.status.set('Initialized Git repository.')
        return state
    except GitError as exc:
        return _failed(session, ports, 'Git init', exc, verify_git=True)


@dataclass(frozen=True)
class _PinnedHead:
    ref: str | None
    sha: str | None
    upstream: tuple[tuple[str, ...], tuple[str, ...]]


def _verify_expected_view(state: GitStatus, expected: ExpectedGitView | None) -> None:
    if expected is None:
        return
    if (state.branch, state.detached, state.upstream) != (expected.branch, expected.detached, expected.upstream):
        now = 'detached HEAD' if state.detached else f'branch {state.branch}'
        if state.upstream:
            now += f' (upstream {state.upstream})'
        raise GitError(f'The repository is now on {now}. Git status has been refreshed; review it and try again.')


def _capture_head(ports: GitPorts, root: str) -> _PinnedHead:
    return _PinnedHead(
        ports.file_job(partial(ports.git.head_ref, root)),
        ports.file_job(partial(ports.git.head_sha, root)),
        ports.file_job(partial(ports.git.upstream_config, root)),
    )


def _verify_pinned(ports: GitPorts, root: str, pinned: _PinnedHead, *, verb: str | None = None) -> None:
    if verb is not None:
        operation = ports.file_job(partial(ports.git.in_progress_operation, root))
        if operation is not None:
            raise GitError(f'Finish or abort the in-progress git {operation} before {verb}.')
    if (
        ports.file_job(partial(ports.git.head_ref, root)) != pinned.ref
        or ports.file_job(partial(ports.git.head_sha, root)) != pinned.sha
    ):
        raise GitError(
            'The repository changed (HEAD changed) while waiting for confirmation. Review changes and try again.'
        )
    if ports.file_job(partial(ports.git.upstream_config, root)) != pinned.upstream:
        raise GitError(
            'The upstream branch configuration changed while waiting for confirmation. Review changes and try again.'
        )


def _confirm_disk_overwrite(ports: GitPorts, root: str, pinned: _PinnedHead) -> bool:
    changed_on_disk = ports.disk_changed_files()
    if changed_on_disk is not None and not changed_on_disk:
        return True
    if changed_on_disk is None:
        title = 'Files on disk could not be checked'
        message = (
            'Could not tell whether profile files changed on disk since this folder was loaded or saved. '
            'Saving and committing may overwrite changes made outside the app.'
        )
    else:
        title = 'Files changed on disk'
        listed = '\n'.join(changed_on_disk[:12])
        more = f'\nAnd {len(changed_on_disk) - 12} more.' if len(changed_on_disk) > 12 else ''
        message = (
            'These profile files changed on disk since this folder was loaded or saved. '
            f'Saving and committing will overwrite them with the editor contents:\n\n{listed}{more}'
        )
    if not ports.dialogs.askyesno_warning(
        title, message, buttons=Buttons('Overwrite and commit', 'Cancel', danger=True)
    ):
        ports.status.set('Commit cancelled')
        return False
    _verify_pinned(ports, root, pinned, verb='committing')
    _check_commit_preconditions(ports, root)
    return True


def _save_before_commit(session: Session, ports: GitPorts, root: str, pinned: _PinnedHead) -> bool:
    if not session.has_unsaved_changes():
        return True
    if not ports.dialogs.askyesno_warning(
        'Unsaved changes',
        'Save your edits to the profile folder before committing?',
        buttons=Buttons('Save and commit', 'Cancel'),
    ):
        ports.status.set('Commit cancelled')
        return False
    _verify_pinned(ports, root, pinned, verb='committing')
    _check_commit_preconditions(ports, root)
    if not _confirm_disk_overwrite(ports, root, pinned):
        return False
    ports.save_copy()  # dpc-fdl
    return not session.has_unsaved_changes()


def _confirm_staged_scripts(ports: GitPorts, scan: git_rules.ScriptScan) -> bool:
    if not scan.needs_warning:
        return True
    return ports.dialogs.askyesno_warning(
        'Possible typed passwords in scripts',
        git_rules.format_password_warning(scan.hits, unreadable=scan.unreadable),
        buttons=Buttons('Commit anyway', 'Cancel', danger=True),
    )


def _check_commit_preconditions(ports: GitPorts, root: str) -> StagedCommit:
    return ports.file_job(partial(ports.git.prepare_commit, root))


def _confirm_unborn_warning(
    ports: GitPorts, root: str, pinned: _PinnedHead, *, title: str, message: str, check_upstream: bool
) -> bool:
    if not ports.dialogs.askyesno_warning(title, message, buttons=Buttons('Commit anyway', 'Cancel', danger=True)):
        ports.status.set('Commit cancelled')
        return False
    _verify_pinned(ports, root, pinned, verb='committing')
    if check_upstream and ports.file_job(partial(ports.git.resolve_ref_or_none, root, '@{u}')) is not None:
        raise GitError(_UNBORN_REMOTE_HAS_COMMITS)
    return True


def _check_unborn_upstream(ports: GitPorts, state: GitStatus, root: str, pinned: _PinnedHead) -> bool | None:
    if not state.upstream:
        return None
    if ports.file_job(partial(ports.git.resolve_ref_or_none, root, '@{u}')) is not None:
        raise GitError(_UNBORN_REMOTE_HAS_COMMITS)
    try:
        remote_sha = ports.file_job(
            partial(ports.git.remote_upstream_sha, root, timeout=_UNBORN_REMOTE_TIMEOUT, allow_prompts=False)
        )
    except GitError:
        return _confirm_unborn_warning(
            ports,
            root,
            pinned,
            title='Could not check the remote',
            message=(
                f'Could not check the remote branch {state.upstream}. '
                'If it already has commits, committing now will start a separate history. Commit anyway?'
            ),
            check_upstream=True,
        )
    if remote_sha is not None:
        raise GitError(_UNBORN_REMOTE_HAS_COMMITS)
    return None


def _find_unborn_remote_branches(
    ports: GitPorts, root: str, remotes: tuple[str, ...]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    local_branches = ports.file_job(partial(ports.git.local_remote_branches, root, remotes))
    if local_branches:
        return local_branches, ()
    found: list[str] = []
    unchecked: list[str] = []
    deadline = time.monotonic() + _UNBORN_REMOTE_TIMEOUT
    for remote in remotes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            unchecked.append(remote)
            continue
        try:
            found.extend(
                ports.file_job(partial(ports.git.remote_heads, root, remote, timeout=remaining, allow_prompts=False))
            )
        except GitError:
            unchecked.append(remote)
    return tuple(sorted(set(found))), tuple(unchecked)


def _check_unborn_remote(ports: GitPorts, state: GitStatus, root: str, pinned: _PinnedHead) -> bool:
    if not state.unborn:
        return True
    upstream_result = _check_unborn_upstream(ports, state, root, pinned)
    if upstream_result is not None:
        return upstream_result
    remotes = ports.file_job(partial(ports.git.remotes, root))
    if not remotes:
        return True
    branches, unchecked = _find_unborn_remote_branches(ports, root, remotes)
    if branches:
        listed = '\n'.join(branches[:12])
        more = f'\nAnd {len(branches) - 12} more.' if len(branches) > 12 else ''
        return _confirm_unborn_warning(
            ports,
            root,
            pinned,
            title='Remote already has commits',
            message=(
                f'A configured remote already has branches:\n\n{listed}{more}\n\n'
                'Committing now will start a separate history. Commit anyway?'
            ),
            check_upstream=bool(state.upstream),
        )
    if unchecked:
        names = ', '.join(unchecked)
        return _confirm_unborn_warning(
            ports,
            root,
            pinned,
            title='Could not check the remote',
            message=(
                f'Could not check the remote ({names}). '
                'If a remote already has commits, committing now will start a separate history. Commit anyway?'
            ),
            check_upstream=bool(state.upstream),
        )
    return True


def commit(
    session: Session, ports: GitPorts, message: str, *, expected: ExpectedGitView | None = None
) -> GitStatus | None:
    try:
        message = message.strip()
        if not message:
            raise GitError('Enter a commit message.')
        state = _inspect(session, ports)
        root = _repository(state)
        _verify_expected_view(state, expected)
        pinned = _capture_head(ports, root)
        if not _check_unborn_remote(ports, state, root, pinned):  # dpc-oje
            return _inspect(session, ports)
        staged = _check_commit_preconditions(ports, root)
        if session.has_unsaved_changes():
            if not _save_before_commit(session, ports, root, pinned):
                return _inspect(session, ports)
            _verify_pinned(ports, root, pinned, verb='committing')
            staged = ports.file_job(partial(ports.git.prepare_commit, root))
        if not staged.staged_paths:
            ports.dialogs.showinfo('Git commit', 'Nothing to commit: working tree is clean.')
            return _inspect(session, ports)
        if not _confirm_staged_scripts(ports, git_rules.scan_script_blobs(staged.scripts)):
            ports.status.set('Commit cancelled')
            return _inspect(session, ports)
        _verify_pinned(ports, root, pinned, verb='committing')
        outcome = ports.file_job(partial(ports.git.finalize_commit, root, message, staged))
        if outcome.tree_changed:  # dpc-57c
            ports.dialogs.showwarning(
                'Git commit changed by hook',
                'A Git hook changed the committed files after the password check. '
                'Review the commit in Git before pushing.',
            )
        ports.status.set('Committed: ' + outcome.summary)
        return _inspect(session, ports)
    except GitError as exc:
        return _failed(session, ports, 'Git commit', exc)


def _confirm_incoming(
    session: Session,
    ports: GitPorts,
    root: str,
    changes: tuple[tuple[str, str], ...],
    *,
    prefix: str,
    target_folders: tuple[str, ...],
) -> bool:
    ignored = ports.file_job(partial(ports.git.conflicting_ignored_files, root, changes))
    if ignored:
        ports.dialogs.showerror(
            'Git pull',
            'Pull would overwrite ignored local files:\n\n'
            + '\n'.join(ignored)
            + '\n\nMove or remove them before pulling.',
        )
        return False
    protected = session.skipped_on_load.report.protected_paths
    hits = git_rules.incoming_protected_hits(changes, protected, prefix)
    if hits and not ports.dialogs.askyesno_warning(
        'Protected files in pull',
        'Pull will change files skipped when loading this folder.\n\n' + '\n'.join(hits),
        buttons=Buttons('Pull anyway', 'Cancel', danger=True),
    ):
        return False
    disk_folders = ports.file_job(partial(ports.git.list_profile_folders, session.root_path))
    deletes = git_rules.incoming_profile_deletes(changes, disk_folders, prefix, target_folders)
    if not deletes:
        return True
    count = len(deletes)
    return ports.dialogs.askyesno_warning(
        'Delete profiles?',
        'Pull will remove these profiles from the folder.\n\n' + '\n'.join(deletes),
        buttons=Buttons(f'Pull and delete {count} profile{"s" if count > 1 else ""}', 'Cancel', danger=True),
    )


def pull(
    session: Session, ports: GitPorts, *, expected: ExpectedGitView | None = None
) -> tuple[bool, GitStatus | None]:
    ok, state, _ = _pull(session, ports, syncing=False, expected=expected)
    return ok, state


def _may_start_pull(session: Session, ports: GitPorts, state: GitStatus, root: str) -> bool:
    operation = ports.file_job(partial(ports.git.in_progress_operation, root))
    if operation is not None:
        ports.dialogs.showerror('Git pull', f'Finish or abort the in-progress git {operation} before pulling.')
        return False
    if session.has_unsaved_changes() and not ports.dialogs.askyesno_warning(
        'Unsaved changes',
        'If a pull updates this folder, reloading it discards your unsaved edits.',
        buttons=Buttons('Pull without saving', 'Cancel', danger=True),
    ):
        ports.status.set('Pull cancelled')
        return False
    if state.changed_files:  # dpc-k6a
        ports.dialogs.showerror(
            'Git pull', 'There are uncommitted changes in the repository. Commit or discard them before pulling.'
        )
        return False
    return True


def _revalidate_before_merge(
    session: Session, ports: GitPorts, root: str, pinned: _PinnedHead, changes: tuple[tuple[str, str], ...]
) -> None:
    _verify_pinned(ports, root, pinned, verb='pulling')
    current = _inspect(session, ports)
    if current.has_conflicts or current.changed_files:
        raise GitError('The repository changed while waiting for confirmation. Review changes and try again.')
    ignored = ports.file_job(partial(ports.git.conflicting_ignored_files, root, changes))
    if ignored:
        raise GitError('Pull would overwrite ignored local files:\n\n' + '\n'.join(ignored))


def _merge_may_have_changed_tree(session: Session, ports: GitPorts, root: str, pinned: _PinnedHead) -> bool:
    try:
        if ports.file_job(partial(ports.git.head_sha, root)) != pinned.sha:
            return True
        if ports.file_job(partial(ports.git.in_progress_operation, root)) is not None:
            return True
        if ports.disk_changed_files() != ():
            return True
        current = inspect_session(session, ports.git, ports.file_job)
    except GitError:
        return True
    return current is None or current.kind != GitRepoKind.REPO or bool(current.changed_files) or current.has_conflicts


def _apply_fetched_pull(
    session: Session, ports: GitPorts, state: GitStatus, root: str, pinned: _PinnedHead, *, target_sha: str
) -> tuple[bool, GitStatus | None, _PinnedHead]:
    if state.ahead:
        ports.dialogs.showerror('Git pull', 'The branches have diverged. Reconcile them in Git before pulling.')
        return False, state, pinned
    changes = ports.file_job(partial(ports.git.incoming_changes, root, target_sha))
    prefix = ports.file_job(partial(ports.git.scope_prefix, root, session.root_path))
    target_folders = ports.file_job(partial(ports.git.list_tree_profile_folders, root, target_sha, prefix))
    if not _confirm_incoming(session, ports, root, changes, prefix=prefix, target_folders=target_folders):
        ports.status.set('Pull cancelled')
        return False, state, pinned
    _revalidate_before_merge(session, ports, root, pinned, changes)
    try:
        ports.file_job(partial(ports.git.merge_ff_only, root, target_sha))  # dpc-k6a
    except GitError as exc:
        if 'timed out' in str(exc) or _merge_may_have_changed_tree(session, ports, root, pinned):
            ports.invalidate_loaded()
        raise
    may_change_layout = session.pad_copy is None and git_rules.incoming_may_change_layout(
        changes, prefix, [str(profile.name) for profile in session.profiles], target_folders
    )
    source_is_pro: bool | None = None
    if may_change_layout:
        old_is_pro = (
            session.device.device_type == session.device.dp24
            if session.source_is_pro is None
            else session.source_is_pro
        )
        if pinned.sha is not None:
            before_tree = ports.file_job(partial(ports.git.tree_snapshot, root, pinned.sha, prefix))
            after_tree = ports.file_job(partial(ports.git.tree_snapshot, root, target_sha, prefix))
            decision = git_layout.infer_post_pull_layout(before_tree, after_tree, old_is_pro=old_is_pro)
        else:
            decision = git_layout.LayoutDecision(LayoutVerdict.UNCLEAR, None, 'no previous commit')
        if decision.verdict == LayoutVerdict.UNCLEAR:
            picked = ports.ask_choice(
                _PULL_LAYOUT_TITLE, _pull_layout_message(old_is_pro=old_is_pro), _PULL_LAYOUT_CHOICES
            )
            if picked not in {0, 1}:
                ports.invalidate_loaded()
                raise GitError(
                    'Git updated the folder, but the key layout was not confirmed. '
                    'Editing and Save are disabled until you reopen the folder with the right layout.'
                )
            source_is_pro = picked == 0
        else:
            source_is_pro = decision.is_pro
    if not ports.reload_tree(source_is_pro=source_is_pro):
        ports.invalidate_loaded()
        raise GitError(
            'Git updated the folder, but the updated profiles could not be loaded. '
            'Editing and Save are disabled until you fix the files and reopen the folder.'
        )
    updated_pinned = _PinnedHead(pinned.ref, ports.file_job(partial(ports.git.head_sha, root)), pinned.upstream)
    ports.status.set(f'Pulled from {state.upstream}')
    return True, _inspect(session, ports), updated_pinned


def _verify_tracking_matches_remote(ports: GitPorts, root: str, remote_sha: str, *, after_fetch: bool) -> None:
    tracking_sha = ports.file_job(partial(ports.git.resolve_ref_or_none, root, '@{u}'))
    if tracking_sha != remote_sha:
        message = (
            'The remote branch does not match the local tracking ref after fetch. '
            'Check your remote fetch configuration in Git and try again.'
            if after_fetch
            else 'The remote branch does not match the local tracking ref. Pull or refresh in Git first.'
        )
        raise GitError(message)


def _pull(
    session: Session, ports: GitPorts, *, syncing: bool, expected: ExpectedGitView | None = None
) -> tuple[bool, GitStatus | None, _PinnedHead | None]:
    try:
        state = _inspect(session, ports)
        _verify_expected_view(state, expected)
        root = _repository(state, remote=True)
        pinned = _capture_head(ports, root)
        if not _may_start_pull(session, ports, state, root):
            return False, state, pinned
        _verify_pinned(ports, root, pinned, verb='pulling')
        ports.file_job(partial(ports.git.fetch, root))  # dpc-q6t
        state = _inspect(session, ports)
        root = _repository(state, remote=True)
        remote_sha = ports.file_job(partial(ports.git.remote_upstream_sha, root))
        if state.unborn:
            if remote_sha is not None:
                raise GitError(_UNBORN_REMOTE_HAS_COMMITS)
            ports.status.set('Already in sync.' if syncing else 'Already up to date.')
            return True, state, pinned
        if remote_sha is None:
            ahead = ports.file_job(partial(ports.git.commit_count, root))
            if not syncing:
                ports.status.set('Nothing to pull: the remote branch does not exist yet.')
            return True, replace(state, ahead=ahead, behind=0), pinned
        _verify_tracking_matches_remote(ports, root, remote_sha, after_fetch=True)
        if not state.behind:
            if not syncing or not state.ahead:
                ports.status.set('Already in sync.' if syncing else 'Already up to date.')
            return True, state, pinned
        return _apply_fetched_pull(session, ports, state, root, pinned, target_sha=remote_sha)
    except GitError as exc:
        return False, _failed(session, ports, 'Git pull', exc), None


def _push(
    session: Session, ports: GitPorts, *, pinned: _PinnedHead | None = None, expected: ExpectedGitView | None = None
) -> tuple[bool, GitStatus | None]:
    try:
        state = _inspect(session, ports)
        if pinned is None:
            _verify_expected_view(state, expected)
        root = _repository(state, remote=True)
        active = _capture_head(ports, root) if pinned is None else pinned
        _verify_pinned(ports, root, active, verb='pushing')
        remote_sha = ports.file_job(partial(ports.git.remote_upstream_sha, root))
        if state.unborn:
            if remote_sha is not None:
                raise GitError(_UNBORN_REMOTE_HAS_COMMITS)
            ports.dialogs.showinfo('Git push', 'Nothing to push yet: make a commit first.')
            return True, state
        if remote_sha is not None:
            _verify_tracking_matches_remote(ports, root, remote_sha, after_fetch=False)
            if state.behind:
                ports.dialogs.showerror('Git push', 'The remote has newer commits. Pull before pushing.')
                return False, state
            if not state.ahead:
                ports.dialogs.showinfo('Git push', 'Everything is already pushed.')
                return True, state
        ports.file_job(partial(ports.git.push, root))  # dpc-q6t
        ports.status.set(f'Pushed to {state.upstream}')
        return True, _inspect(session, ports)
    except GitError as exc:
        return False, _failed(session, ports, 'Git push', exc)


def push(
    session: Session, ports: GitPorts, *, expected: ExpectedGitView | None = None
) -> tuple[bool, GitStatus | None]:
    return _push(session, ports, expected=expected)


def sync(session: Session, ports: GitPorts, *, expected: ExpectedGitView | None = None) -> GitStatus | None:
    ok, state, pinned = _pull(session, ports, syncing=True, expected=expected)
    if ok and state and state.ahead:  # dpc-b3o
        return _push(session, ports, pinned=pinned)[1]
    return state
