"""The Git card in the core (F5, dpc-x91): the ``git_*`` handlers over ``git_flow``, and ``State.git``.

``State.git`` is read again after each command that opens or writes the folder; None while no local folder is open.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from dpconfig.adapters.console_log import console
from dpconfig.adapters.git_cli import GitCli
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.git_status import GitStatus, parse_url
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus
from dpconfig.entrypoints.core_process.editor import Editor
from dpconfig.entrypoints.core_process.operations import CoreGrid, Operations
from dpconfig.entrypoints.core_process.pad_copies import refresh_list
from dpconfig.entrypoints.core_process.protocol import (
    Connect,
    Deploy,
    GitCommit,
    GitInit,
    GitPull,
    GitPush,
    GitRefresh,
    GitView,
    NewPadCopy,
    OpenFolder,
    OpenPadCopy,
    Record,
    RenamePadCopy,
    Save,
    SetLibraryRoot,
)
from dpconfig.service_layer import connect_flow, git_flow, pad_copy_flow
from dpconfig.service_layer.app_state import AppState


__all__ = ['GitOps', 'git_view']

type Handler = Callable[[Any], object]
type Handlers = Mapping[type[Record], Handler]

_CHANGES_FOLDER = (OpenFolder, Connect, OpenPadCopy, NewPadCopy, RenamePadCopy, SetLibraryRoot, Save, Deploy)


def git_view(status: GitStatus | None, error: str | None = None) -> GitView:
    """``status`` as the page gets it."""
    shown = status or GitStatus(root='')
    name, on_github = parse_url(shown.remote_urls[0]) if shown.remote_urls else (None, False)
    return GitView(
        repo=status is not None,
        error=error,
        branch=shown.branch,
        upstream=shown.upstream,
        ahead=shown.ahead,
        behind=shown.behind,
        changed=len(shown.changed),
        conflicts=shown.conflicts,
        last_commit=shown.last_commit,
        remote_name=name,
        on_github=on_github,
    )


class GitOps:
    """The Git handlers over the core's operations."""

    def __init__(
        self, ops: Operations, app: AppState, ui: tuple[BridgeDialogs, CoreStatus], git: GitCli, editor: Editor
    ) -> None:
        self._ops = ops
        self._app = app
        self._dialogs, self._status = ui
        self._git = git
        self._editor = editor

    def handlers(self, others: Handlers) -> Handlers:
        """The Git handlers, and those of ``others`` that change the folder, each reading ``State.git`` after it."""
        session = self._app.session
        actions: Handlers = {
            GitInit: lambda _: git_flow.init(session, self._ports()),
            GitCommit: lambda command: git_flow.commit(session, self._ports(), command.message),
            GitPush: lambda _: git_flow.push(session, self._ports()),
            GitPull: lambda _: git_flow.pull(session, self._ports()),
            GitRefresh: lambda _: None,
        }
        own = {command: self._ops.flushed_first(self._refreshed(self._told(run))) for command, run in actions.items()}
        return own | {command: self._refreshed(others[command]) for command in _CHANGES_FOLDER}

    def _is_local(self) -> bool:
        session = self._app.session
        return bool(session.root_path) and session.device.connection_type == session.device.local_dir

    def _told(self, action: Handler) -> Handler:
        """``action``, with Git's refusal shown as a message."""

        def run(command: Record) -> None:
            if not self._is_local():
                return
            try:
                action(command)
            except GitError as e:
                self._status.set('Git stopped')
                self._dialogs.showerror('Git says', str(e))

        return run

    def _refreshed(self, handler: Handler) -> Handler:
        def run(command: Record) -> object:
            try:
                return handler(command)
            finally:
                self._editor.view.git = self._read()

        return run

    def _read(self) -> GitView | None:
        if not self._is_local():
            return None
        folder = self._app.session.root_path
        try:
            return git_view(self._app.jobs.run(lambda _report: self._git.status(folder)))
        except (GitError, OSError) as e:
            console.info('git status: %s', e)
            return git_view(None, str(e))

    def _ports(self) -> git_flow.GitPorts:
        return git_flow.GitPorts(
            dialogs=self._dialogs,
            status=self._status,
            git=self._git,
            save=lambda: self._ops.save(Save()),
            reload=self._reload,
            lock=self._lock,
            file_job=lambda job: self._app.jobs.run(lambda _report: job()),
        )

    def _lock(self) -> None:
        """As before a load: the files are not the profiles in memory, so no edit, Save or Deploy may use either."""
        CoreGrid(self._editor).ui_reset()
        self._app.session.saved = None

    def _reload(self) -> bool:
        """Load the open folder again as the models it was open with; a pad copy as its ``pad.json`` says now."""
        refresh_list(self._editor)
        session = self._app.session
        copy = session.pad_copy
        is_pro = session.device.device_type == session.device.dp24
        folder_is_pro = session.folder_is_pro
        if copy is not None:
            folder = Path(copy.folder)
            copy = pad_copy_flow.library_copy(PadCopyStore(folder.parent.parent), folder.name)
            if copy is None or copy.record is None:
                return False
            is_pro = folder_is_pro = copy.record.model == 'pro'
        loaded = connect_flow.reload_folder(
            session, self._ops.connect_ports(), folder_is_pro=folder_is_pro, target_is_pro=is_pro
        )
        if loaded:
            session.pad_copy = copy
            self._editor.view.history.clear()
        return loaded
