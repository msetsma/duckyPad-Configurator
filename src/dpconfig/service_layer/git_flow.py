"""The Git card's buttons (F5, dpc-x91): Commit, Push and Pull, each run once when the user presses it.

They warn and then do what the user said. Git is a developer's tool: what Git refuses is shown in its own words and
fixed in Git. The app never merges, never guesses the pad model of a pulled folder, and never runs Git by itself except
to read the status.
"""

from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace

from dpconfig.adapters.git_cli import GitCli
from dpconfig.domain.domain_errors import GitError, GitLockedError
from dpconfig.domain.git_status import (
    GitStatus,
    listed,
    parse_url,
    typed_text_lines,
    unseen_text_lines,
    without_secrets,
)
from dpconfig.domain.model_fit import model_name
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import Buttons, SaveDialogs, StatusLine
from dpconfig.service_layer.worker import FileJob


__all__ = ['GitPorts', 'commit', 'init', 'layout_name', 'pull', 'push']

UNSAVED_TITLE = 'Save before committing?'
UNSAVED_TEXT = 'Git commits what is saved in the folder. You have edits that are not saved yet.'
PASSWORDS_TITLE = 'Any passwords in here?'
PASSWORDS_TEXT = (
    'These changed scripts type text. Once pushed, anyone who can see the repository can read them, '
    'and deleting them later does not remove them from its history.'
)
CHANGED_TEXT = 'The scripts changed while this question was open.'
UNSEEN_TITLE = 'Check this commit before you push'
UNSEEN_TEXT = (
    'The commit has lines that type text and that you were not shown. '
    'A commit hook or another program changed the scripts.'
)
UNCHECKED_TEXT = (
    'The commit was made, but the app could not check it for typed text that you were not shown. '
    'Look at it in Git before you push.'
)
NOT_PUSHED_TEXT = (
    'The app has not pushed this commit. Once it is pushed, anyone who can see the repository can read these lines. '
    'If they hold a password, undo the commit in Git before you push.'
)
CONFLICTS_TEXT = 'This folder has merge conflicts. Finish the merge in Git, then open the folder again.'
NO_UPSTREAM_TEXT = 'Git cannot compare this branch with a branch on the remote, so nothing was pulled.'
PARTLY_TEXT = 'Some files were already replaced, so the app loaded the folder again.'
HALF_PULLED_TEXT = 'Git refuses to pull again until these files are as they were before the pull:'
STASH_TEXT = (
    'Open a terminal in the profile folder and run the command below. '
    'It sets all uncommitted changes in the repository aside in a Git stash.'
    '\ngit stash push --include-untracked'
)
DISCARD_TEXT = (
    'In your Git program, discard the changes to only the files listed above. '
    'The other changed files are your own: leave them as they are.'
)
NO_CHANGES_TEXT = 'Nothing to commit'
PULL_TITLE = 'Pull these changes?'
DIVERGED_TITLE = 'Both sides have new commits'
DIVERGED_TEXT = (
    'You have {ahead} commit(s) that are not pushed, and {upstream} has {behind} that you do not have. '
    'Merge or rebase in Git, then open the folder again.'
)
RELOAD_TITLE = 'Pulled, but the folder did not load'
RELOAD_TEXT = (
    'The files on disk changed. Editing and Deploy are off until it loads. Fix the files, then open the folder again.'
)


@dataclass(frozen=True)
class GitPorts:
    """``save`` is the app's Save, ``reload`` loads the folder again (True when it loaded), ``lock`` stops edits and Deploy."""

    dialogs: SaveDialogs
    status: StatusLine
    git: GitCli
    save: Callable[[], object]
    reload: Callable[[], bool]
    lock: Callable[[], object]
    file_job: FileJob


def layout_name(session: Session) -> str:
    """The pad model the open folder is for: the target's (dpc-7yv)."""
    return model_name(session.device.device_type)


def _look(session: Session, ports: GitPorts, folder: str = '') -> GitStatus:
    """The status of ``folder``, or of the open folder."""
    status = ports.file_job(lambda: ports.git.status(folder or session.root_path))
    if status is None:
        raise GitError('This folder is not a Git repository.')
    return status


def init(session: Session, ports: GitPorts) -> None:
    ports.status.set('Creating the repository...')
    ports.file_job(lambda: ports.git.init(session.root_path))
    ports.status.set('Repository created')


def _saved(session: Session, ports: GitPorts) -> bool:
    """Whether everything is saved, after asking to save what is not."""
    if not session.has_unsaved_changes():
        return True
    buttons = Buttons(yes='Save and commit', no='Cancel')
    if ports.dialogs.askyesno_warning(UNSAVED_TITLE, UNSAVED_TEXT, buttons=buttons):
        ports.save()
    return not session.has_unsaved_changes()


def _accepted(session: Session, ports: GitPorts, status: GitStatus) -> tuple[GitStatus, Mapping[str, str]] | None:
    """The status and scripts whose typed text the user accepts, None on Cancel.

    Asked again while the scripts change during the question (dpc-57c).
    """
    shown: Mapping[str, str] | None = None
    while True:
        scripts = ports.file_job(lambda current=status: ports.git.scripts(current))
        typed = typed_text_lines(scripts)
        if not typed or scripts == shown:
            return status, scripts
        buttons = Buttons(yes='Commit anyway', no='Cancel', danger=True)
        intro = PASSWORDS_TEXT if shown is None else f'{CHANGED_TEXT} {PASSWORDS_TEXT}'
        if not ports.dialogs.askyesno_warning(PASSWORDS_TITLE, f'{intro}\n\n{listed(typed)}', buttons=buttons):
            return None
        shown = scripts
        status = _look(session, ports)


def _warn_of_unseen_text(session: Session, ports: GitPorts, head: str | None, shown: Mapping[str, str]) -> None:
    """Name the typed text committed since ``head`` that is not in the ``shown`` scripts: a hook can add some."""
    before, after = ports.file_job(lambda: ports.git.committed_scripts(session.root_path, head))
    unseen = unseen_text_lines(after, (*before, *shown.values()))
    if unseen:
        ports.dialogs.showwarning(UNSEEN_TITLE, f'{UNSEEN_TEXT}\n\n{listed(unseen)}\n\n{NOT_PUSHED_TEXT}')


def commit(session: Session, ports: GitPorts, message: str) -> None:
    """Commit every change in the folder, after the password warning."""
    if _look(session, ports).conflicts:
        # "git add" would mark the conflicts as solved, with their markers in the scripts.
        raise GitError(CONFLICTS_TEXT)
    if not _saved(session, ports):
        ports.status.set('Commit cancelled')
        return
    status = _look(session, ports)
    if not status.changed:
        ports.status.set(NO_CHANGES_TEXT)
        return
    accepted = _accepted(session, ports, status)
    if accepted is None:
        ports.status.set('Commit cancelled')
        return
    ports.status.set('Committing...')
    status, scripts = accepted
    try:
        ports.file_job(lambda: ports.git.commit(session.root_path, message))
    except GitError:
        with suppress(GitError):  # a hook can run out of time after the commit was made
            _warn_of_unseen_text(session, ports, status.head, scripts)
        raise
    ports.status.set('Committed')
    try:
        _warn_of_unseen_text(session, ports, status.head, scripts)
    except GitError as e:
        ports.dialogs.showwarning(UNSEEN_TITLE, f'{UNCHECKED_TEXT}\n\n{e}')


def push(session: Session, ports: GitPorts) -> None:
    """Push the branch; one that was never pushed is published after a question."""
    status = _look(session, ports)
    publish_to = None if status.upstream else status.remote
    names = ' and '.join(parse_url(url)[0] for url in status.remote_urls)
    where = f'{without_secrets(publish_to or "")} ({names})'
    if publish_to and not ports.dialogs.askokcancel(
        'Publish this branch?',
        f'{status.branch or "This commit"} is not on {where} yet. Push puts it there.',
        buttons=Buttons(yes='Publish', no='Cancel'),
    ):
        ports.status.set('Push cancelled')
        return
    ports.status.set('Pushing...')
    ports.file_job(lambda: ports.git.push(session.root_path, publish_to))
    ports.status.set('Pushed')


def _pull_text(session: Session, status: GitStatus, incoming: tuple[str, ...]) -> str:
    warnings = [
        'The pad copy opens again as the model its pad.json names after the pull.'
        if session.pad_copy
        else f'The folder opens again as {layout_name(session)}. Cancel if these files are for another model: '
        "the app does not use one model's profiles on the other."
    ]
    if session.has_unsaved_changes():
        warnings.append('Your unsaved edits in the app will be lost.')
    if status.changed:
        warnings.append(
            f'{len(status.changed)} changed file(s) are not committed. Git stops if a pull would replace one.'
        )
    return '\n\n'.join((listed(incoming), *warnings))


def pull(session: Session, ports: GitPorts) -> None:
    """Fetch, show what changes, fast-forward, then load the folder again."""
    ports.status.set('Checking for changes...')
    ports.file_job(lambda: ports.git.fetch(session.root_path))
    status = _look(session, ports)
    if not status.upstream:
        raise GitError(NO_UPSTREAM_TEXT)
    if not status.behind:
        ports.status.set('Already up to date')
        return
    if status.ahead:
        text = DIVERGED_TEXT.format(ahead=status.ahead, behind=status.behind, upstream=status.upstream)
        ports.dialogs.showwarning(DIVERGED_TITLE, text)
        ports.status.set('Nothing pulled')
        return
    commit_id = ports.file_job(lambda: ports.git.upstream_commit(session.root_path))
    incoming = ports.file_job(lambda: ports.git.incoming(session.root_path, commit_id))
    buttons = Buttons(yes='Pull', no='Cancel', danger=session.has_unsaved_changes())
    if not ports.dialogs.askyesno_warning(PULL_TITLE, _pull_text(session, status, incoming), buttons=buttons):
        ports.status.set('Nothing pulled')
        return
    ports.status.set('Pulling...')
    before = _look(session, ports, status.root)  # a pull also replaces files outside the open folder
    try:
        ports.file_job(lambda: ports.git.fast_forward(session.root_path, commit_id))
    except GitError as e:
        # A file another program holds open can stop Git half way, with some files replaced already.
        after = _look_again(session, ports, status.root)
        if after and replace(after, last_commit=None) == replace(before, last_commit=None):
            raise
        said = _stopped_text(e, before, after, incoming) if after else str(e)
        raise GitError(f'{said}\n\n{PARTLY_TEXT}' if _reload(ports) else said) from e
    if _reload(ports):
        ports.status.set(f'Pulled {len(incoming)} changed file(s)')


def _look_again(session: Session, ports: GitPorts, root: str) -> GitStatus | None:
    try:
        return _look(session, ports, root)
    except GitError:
        return None  # Git cannot tell, so the files on disk may differ


def _stopped_text(error: GitError, before: GitStatus, after: GitStatus, incoming: tuple[str, ...]) -> str:
    """What Git said, then the steps back to where a pull works, in the order that they work.

    No file name goes into a command: a shell runs ``$(...)`` in a name that came from the remote.
    """
    new = set(after.changed) - set(before.changed)
    replaced = tuple(name for name in incoming if name in new or name.removesuffix(' (deleted)') in new)
    if not replaced:
        return str(error)
    only_the_pulls = len(replaced) == len(after.changed)
    names = listed(replaced) if only_the_pulls else '\n'.join(replaced)  # the user must tell them from their own
    locked = isinstance(error, GitLockedError)
    steps = (
        *((f'If no other Git program is running, delete this file:\n{error.lock}',) if locked else ()),
        'Close every program that has files of this folder open.',
        STASH_TEXT if only_the_pulls else DISCARD_TEXT,
        'Press Pull again.',
    )
    numbered = (f'{number}. {step}' for number, step in enumerate(steps, 1))
    reason = error.reason if locked else str(error)
    return '\n\n'.join((reason, f'{HALF_PULLED_TEXT}\n{names}', *numbered))


def _reload(ports: GitPorts) -> bool:
    """Load the pulled files; when that fails, the old profiles stay on screen and must not be saved over them."""
    if ports.reload():
        return True
    ports.lock()
    ports.dialogs.showwarning(RELOAD_TITLE, RELOAD_TEXT)
    ports.status.set(RELOAD_TITLE)
    return False
