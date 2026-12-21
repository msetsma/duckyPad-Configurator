from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from dpconfig.adapters.git_repo import GitAdapter
from dpconfig.domain.git_rules import GitStatus
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus
from dpconfig.entrypoints.core_process.editor import Editor
from dpconfig.entrypoints.core_process.operations import CoreGrid, Operations
from dpconfig.entrypoints.core_process.pad_copies import PadCopies
from dpconfig.entrypoints.core_process.protocol import (
    Connect,
    GitCommit,
    GitInit,
    GitPull,
    GitPush,
    GitRefresh,
    GitSync,
    GitView,
    NewPadCopy,
    OpenFolder,
    OpenPadCopy,
    Record,
    Save,
    SetLibraryRoot,
)
from dpconfig.service_layer import connect_flow, git_flow
from dpconfig.service_layer.app_state import AppState


__all__ = ['GitOps']

type Handler = Callable[[Any], object]


def _view(state: GitStatus | None) -> GitView | None:
    if state is None:
        return None
    return GitView(
        kind=state.kind.value,
        repo_root=state.repo_root,
        branch=state.branch,
        detached=state.detached,
        unborn=state.unborn,
        upstream=state.upstream,
        ahead=state.ahead,
        behind=state.behind,
        dirty_count=len(state.changed_files),
        has_conflicts=state.has_conflicts,
        last_commit=state.last_commit,
        error=state.error,
    )


@dataclass(frozen=True)
class GitOps:
    app: AppState
    editor: Editor
    ops: Operations
    pad_copies: PadCopies
    dialogs: BridgeDialogs
    status: CoreStatus
    git: GitAdapter

    def _file_job[T](self, job: Callable[[], T], /) -> T:
        return self.app.jobs.run(lambda _report: job())

    def refresh_view(self) -> None:
        self.editor.view.git = _view(git_flow.inspect_session(self.app.session, self.git, self._file_job))

    def reload_tree(self) -> bool:
        session = self.app.session
        target_is_pro = session.device.device_type == session.device.dp24
        source_is_pro = target_is_pro if session.source_is_pro is None else session.source_is_pro
        loaded = connect_flow.reload_folder(
            session,
            self.ops.connect_ports(),
            session.root_path,
            source_is_pro=source_is_pro,
            target_is_pro=target_is_pro,
            ask=False,
        )
        if loaded and session.pad_copy is not None:
            self.pad_copies.refresh_list()
        return loaded

    def invalidate_loaded(self) -> None:
        self.app.session.mark_sync_started()
        CoreGrid(self.editor).ui_reset()

    def handlers(self) -> Mapping[type[Record], Handler]:
        ports = git_flow.GitPorts(
            self.dialogs,
            self.status,
            self.git,
            lambda: self.ops.save(Save()),
            self.reload_tree,
            self.invalidate_loaded,
            self._file_job,
        )
        session = self.app.session
        actions: dict[type[Record], Callable[[Any], GitStatus | None]] = {
            GitInit: lambda _: git_flow.init_repo(session, ports),
            GitRefresh: lambda _: git_flow.inspect_session(session, self.git, self._file_job),
            GitCommit: lambda cmd: git_flow.commit(session, ports, cmd.message),
            GitPull: lambda _: git_flow.pull(session, ports)[1],
            GitPush: lambda _: git_flow.push(session, ports)[1],
            GitSync: lambda _: git_flow.sync(session, ports),
        }

        def run(command: Record) -> None:
            self.editor.view.git = _view(actions[type(command)](command))

        return dict.fromkeys(actions, self.ops.flushed_first(run))

    def observe_tree_handlers(self, handlers: dict[type[Record], Handler]) -> None:
        def observed(command_type: type[Record], handler: Handler) -> Handler:
            def run(command: Record) -> object:
                try:
                    return handler(command)
                finally:
                    session = self.app.session
                    if (
                        command_type is Save
                        and session.device.connection_type == session.device.local_dir
                        and not session.has_unsaved_changes()
                    ):
                        session.source_is_pro = session.device.device_type == session.device.dp24
                    self.refresh_view()

            return run

        for command in (OpenFolder, Save, Connect, OpenPadCopy, NewPadCopy, SetLibraryRoot):
            handlers[command] = observed(command, handlers[command])
