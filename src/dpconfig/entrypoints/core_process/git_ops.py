from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from dpconfig.adapters.git_repo import GitAdapter
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.domain_errors import ProfileLoadError
from dpconfig.domain.duck_objs import dp_global_settings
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
from dpconfig.service_layer import connect_flow, git_flow, pad_copy_flow
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.model_snapshot import ModelSnapshot, take_snapshot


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
        copy = session.pad_copy
        updated_copy = None
        if copy is not None:
            copy_store = PadCopyStore(copy.folder.parent.parent)
            updated_copy = pad_copy_flow.library_copy(copy_store, copy.folder.name)
            self.pad_copies.refresh_list()
            if updated_copy is None or updated_copy.record is None:
                return False
            target_is_pro = updated_copy.record.model == 'pro'
            source_is_pro = target_is_pro
        else:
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
        if loaded:
            self.editor.view.history.clear()
            if updated_copy is not None and updated_copy.record is not None:
                old_serial = None if copy is None or copy.record is None else copy.record.serial
                session.pad_copy = updated_copy
                if old_serial != updated_copy.record.serial:
                    session.pad = None
                    session.pad_changed = False
        return loaded

    def disk_changed_files(self) -> tuple[str, ...]:
        session = self.app.session
        if not isinstance(session.saved, ModelSnapshot) or not session.root_path:
            return ()
        copy = session.pad_copy
        if copy is not None and copy.record is not None:
            source_is_pro = copy.record.model == 'pro'
        else:
            target_is_pro = session.device.device_type == session.device.dp24
            source_is_pro = target_is_pro if session.source_is_pro is None else session.source_is_pro
        try:
            loaded = self.ops.connect_ports().deps.load_tree(session.root_path, is_dir_for_dp24=source_is_pro)
        except (ProfileLoadError, OSError):
            return ('profile files on disk could not be read',)
        settings = dp_global_settings()
        settings.user_header_line_list = loaded.user_header
        return git_flow.snapshot_diff_paths(
            session.saved, take_snapshot(loaded.profiles, settings), on_disk_is_pro=source_is_pro
        )

    def invalidate_loaded(self) -> None:
        self.app.session.mark_sync_started()
        self.editor.view.history.clear()
        CoreGrid(self.editor).ui_reset()

    def _expected_view(self) -> git_flow.ExpectedGitView | None:
        view = self.editor.view.git
        if view is None or view.kind != 'repo':
            return None
        return git_flow.ExpectedGitView(branch=view.branch, detached=view.detached, upstream=view.upstream)

    def handlers(self) -> Mapping[type[Record], Handler]:
        ports = git_flow.GitPorts(
            self.dialogs,
            self.status,
            self.git,
            lambda: self.ops.save(Save()),
            self.reload_tree,
            self.invalidate_loaded,
            self.disk_changed_files,
            self._file_job,
        )
        session = self.app.session
        actions: dict[type[Record], Callable[[Any], GitStatus | None]] = {
            GitInit: lambda _: git_flow.init_repo(session, ports),
            GitRefresh: lambda _: git_flow.inspect_session(session, self.git, self._file_job),
            GitCommit: lambda cmd: git_flow.commit(session, ports, cmd.message, expected=self._expected_view()),
            GitPull: lambda _: git_flow.pull(session, ports, expected=self._expected_view())[1],
            GitPush: lambda _: git_flow.push(session, ports, expected=self._expected_view())[1],
            GitSync: lambda _: git_flow.sync(session, ports, expected=self._expected_view()),
        }

        def run(command: Record) -> None:
            self.editor.view.git = _view(actions[type(command)](command))

        return dict.fromkeys(actions, self.ops.flushed_first(run))

    def observe_tree_handlers(self, handlers: dict[type[Record], Handler]) -> None:
        def observed(handler: Handler) -> Handler:
            def run(command: Record) -> object:
                try:
                    return handler(command)
                finally:
                    self.refresh_view()

            return run

        for command in (OpenFolder, Save, Connect, OpenPadCopy, NewPadCopy, SetLibraryRoot):
            handlers[command] = observed(handlers[command])
