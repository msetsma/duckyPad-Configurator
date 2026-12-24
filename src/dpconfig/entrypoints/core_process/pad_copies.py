"""F8 in the core: Connect opens the pad's copy, Deploy writes it, and the pad copy commands.

``PadCopies`` runs ``connect``, ``deploy``, ``open_pad_copy``, ``new_pad_copy``, ``rename_pad_copy`` and
``set_library_root`` on the flow thread, each after the UI's pending text edits (``Operations.flushed_first``).
The flows are ``service_layer.pad_copy_flow`` and ``service_layer.deploy_flow``; the ports are the core's,
built per call by ``operations.Operations``, with the blocking calls on ``AppState.jobs``.

Deploy is F13's ``push`` (``push_stages``) with the core's dialogs and status, a grid that touches no editor,
and the one-core lock the core holds already (``HeldByCaller``). Its scan looks only for the copy's pad. Its
Save preview shows when Settings "Show Deploy preview" is on or the pad changed since the last Deploy, with that list first.
Both Connect and Deploy wait for a running stdlib fetch first: either may compile for a save.

After each of these commands the pad list (``State.pad_copies``) is read again from the library, since
each may add, link, rename or deploy a copy (F8 S4). ``set_deploy_preview`` is Settings "Show Deploy
preview": off, Deploy shows its preview only when the pad changed since the last Deploy.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceError
from dpconfig.entrypoints.common import device_wiring, push_stages
from dpconfig.entrypoints.core_process import fw_label, save_feedback
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus
from dpconfig.entrypoints.core_process.editor import Editor
from dpconfig.entrypoints.core_process.operations import Adapters, FwLabel, Operations
from dpconfig.entrypoints.core_process.pad_copy_state import library_row
from dpconfig.entrypoints.core_process.protocol import (
    Connect,
    ConnectDiff,
    Deploy,
    NewPadCopy,
    OpenPadCopy,
    Record,
    RenamePadCopy,
    Save,
    SetDeployPreview,
    SetLibraryRoot,
)
from dpconfig.service_layer import deploy_flow, offload, pad_copy_flow, save_flow, startup_checks
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.deploy_flow import DeployOrder, DeployPorts, PushEnd, PushResult
from dpconfig.service_layer.flash import HeldByCaller
from dpconfig.service_layer.model_snapshot import ModelSnapshot
from dpconfig.service_layer.pad_compare import Diff, listed
from dpconfig.service_layer.pad_copy_flow import DiffAnswer, PadCopyPorts, ScratchGrid
from dpconfig.service_layer.save_changes import SaveChanges
from dpconfig.service_layer.session import Session, TargetUnknown
from dpconfig.service_layer.ui_ports import ConnectDeps, ConnectPorts, DeviceInfo, SaveDeps, SavePorts


__all__ = [
    'DIFF_ANSWERS',
    'DIFF_TEXT',
    'DIFF_TITLE',
    'MAKE_NEW_COPY',
    'PICK_COPY_TITLE',
    'PadCopies',
    'PadNotConnectedError',
    'refresh_list',
]

DIFF_TITLE = 'The duckyPad was changed since your last Deploy'
DIFF_TEXT = (
    'The profiles on {name} differ from what your last Deploy left there, and from your copy.\n\n'
    "Use the duckyPad's profiles: your copy gets them (its old state goes to the backups first).\n"
    'Keep my copy: the next Deploy replaces the duckyPad profiles.'
)
NOT_LOADED_TEXT = (
    '\n\nThese files and folders in your copy were not loaded, so the lists below leave them out. '
    '"Use the duckyPad\'s profiles" removes or replaces them too (they go to the backups first):\n{paths}'
)
DIFF_ANSWERS = ("Use the duckyPad's profiles", 'Keep my copy')
PICK_COPY_TITLE = 'Use a pad copy for this duckyPad?'
MAKE_NEW_COPY = 'Make a new copy from the duckyPad'
_MAX_LISTED = 12


class PadNotConnectedError(DeviceError):
    """Deploy's scan found no duckyPad of the copy's model and serial: nothing is written."""


def _cut(names: Sequence[str]) -> tuple[str, ...]:
    return tuple(listed(names, _MAX_LISTED))


def _push_end(session: Session, status: str) -> PushEnd:
    """How the write ended: a sync that did not end well, a Save that ended well, or nothing written."""
    if isinstance(session.saved, TargetUnknown):
        return PushEnd.INTERRUPTED
    if status in {push_stages.DONE_STATUS, save_flow.EJECT_TIMEOUT_STATUS}:
        return PushEnd.DONE
    return PushEnd.NOT_WRITTEN


def _only_pad(scan: Callable[[], Sequence[DeviceInfo] | None], order: DeployOrder) -> Sequence[DeviceInfo]:
    """The scan, refused (``PadNotConnectedError``) unless it found the copy's pad."""
    model = push_stages.MODELS[order.model]
    found = scan() or ()
    if not any(info['dp_model'] == model and info['serial'] == order.serial for info in found):
        raise PadNotConnectedError(f'Connect {order.pad_name} to deploy.', 'Nothing was written.')
    return found


def refresh_list(editor: Editor) -> None:
    """Read the pad list (``State.pad_copies``) from the library folder again."""
    store = PadCopyStore(Path(editor.view.settings.library_root))
    editor.view.pad_copies = tuple(library_row(copy) for copy in store.list())


class PadCopies:
    """The F8 handlers over the core's ``Operations``, ``AppState``, dialogs, status, adapters and editor."""

    def __init__(
        self, ops: Operations, app: AppState, ui: tuple[BridgeDialogs, CoreStatus], adapters: Adapters, editor: Editor
    ) -> None:
        self._ops = ops
        self._app = app
        self._dialogs, self._status = ui
        self._adapters = adapters
        self._editor = editor

    def handlers(self) -> Mapping[type[Record], Callable[[Any], object]]:
        handlers: dict[type[Record], Callable[[Any], object]] = {
            Connect: self.connect,
            Deploy: self.deploy,
            OpenPadCopy: self.open_pad_copy,
            NewPadCopy: self.new_pad_copy,
            RenamePadCopy: self.rename_pad_copy,
            SetLibraryRoot: self.set_library_root,
        }
        return {
            **{command: self._ops.flushed_first(self._listed(handler)) for command, handler in handlers.items()},
            SetDeployPreview: self.set_deploy_preview,
        }

    def _listed(self, handler: Callable[[Any], object]) -> Callable[[Any], object]:
        """``handler``, then the pad list read again, also when it stopped with an error."""

        def run(command: Record) -> object:
            try:
                return handler(command)
            finally:
                refresh_list(self._editor)

        return run

    @property
    def store(self) -> PadCopyStore:
        """The library the settings name (``State.settings.library_root``)."""
        return PadCopyStore(Path(self._editor.view.settings.library_root))

    # --- the commands (flow thread) ---------------------------------------------

    def connect(self, command: Connect) -> None:
        """Connect, then open the pad's copy; the firmware label names the pad, or stays as before when none loaded."""
        del command
        view = self._editor.view
        before = view.fw_label
        session = self._app.session
        startup_checks.finish_stdlib_fetch(self._app, self._status)
        pad_copy_flow.connect(session, self._ports())
        view.fw_label = fw_label.kept_label(before, view.fw_label, session.device, session.pad)

    def deploy(self, command: Deploy) -> None:
        """``deploy_flow.deploy``: Save unsaved edits first, then push the copy to its pad."""
        del command
        profile = self._editor.selected_profile()
        ports = DeployPorts(
            dialogs=self._dialogs, save_copy=lambda: self._ops.save(Save()), push=self._push, store=self.store, now=_now
        )
        deploy_flow.deploy(self._app.session, ports, None if profile is None else str(profile.name))

    def open_pad_copy(self, command: OpenPadCopy) -> None:
        copy = pad_copy_flow.library_copy(self.store, command.folder)
        if copy is None:
            self._dialogs.showerror(pad_copy_flow.COPY_ERROR_TITLE, f'There is no pad copy {command.folder!r}.')
            return
        pad_copy_flow.open_copy(self._app.session, self._ports(), copy)

    def new_pad_copy(self, command: NewPadCopy) -> None:
        pad_copy_flow.new_copy(self._app.session, self._ports(), command.model, command.pad_name)

    def rename_pad_copy(self, command: RenamePadCopy) -> None:
        pad_copy_flow.rename_copy(self._app.session, self._ports(), command.pad_name)

    def set_deploy_preview(self, command: SetDeployPreview) -> None:
        """Settings "Show Deploy preview" (F8 S4); also before a load."""
        view = self._editor.view
        view.settings = view.settings.model_copy(update={'deploy_preview': command.on})

    def set_library_root(self, command: SetLibraryRoot) -> None:
        """The library folder; while nothing is open, reopen the copy edited last there (F8 §8)."""
        root = command.path or str(self._adapters.library_root)
        view = self._editor.view
        view.settings = view.settings.model_copy(update={'library_root': root})
        session = self._app.session
        if session.root_path or session.profiles:
            return
        copy = self.store.read_last_open()
        if copy is not None:
            pad_copy_flow.open_copy(session, self._ports(), copy, ask=False)

    # --- the ports ----------------------------------------------------------------

    def _ports(self) -> PadCopyPorts:
        return PadCopyPorts(
            connect=self._ops.connect_ports(),
            scratch=self._scratch_ports,
            save=self._local_save_ports,
            ask_diff=self._ask_diff,
            pick_copy=self._pick_copy,
            store=self.store,
            now=_now,
        )

    def _scratch_ports(self, session: Session, grid: ScratchGrid) -> ConnectPorts:
        """Connect's ports for a load into ``session``, which has no unsaved edits to ask about."""
        del session
        ports = self._ops.connect_ports()
        return replace(ports, grid=grid, deps=replace(ports.deps, has_unsaved_changes=lambda: False))

    def _local_save_ports(self, session: Session) -> SavePorts:
        del session
        ports = replace(self._ops.save_ports(), grid=ScratchGrid())
        return offload.offload_save(ports, self._app.jobs)

    def _ask_diff(self, diff: Diff, name: str) -> DiffAnswer:
        lists = ConnectDiff(
            changed_on_pad=_cut(diff.changed_on_pad),
            only_on_pad=_cut(diff.only_on_pad),
            only_in_copy=_cut(diff.only_in_copy),
            changed_in_copy=_cut(diff.changed_in_copy),
        )
        text = DIFF_TEXT.format(name=name)
        if diff.not_loaded:  # never cut: each one is named before it goes (dpc-sxx)
            text += NOT_LOADED_TEXT.format(paths='\n'.join(f'- {path}' for path in diff.not_loaded))
        picked = self._dialogs.ask_connect_diff(DIFF_TITLE, text, DIFF_ANSWERS, lists)
        return {0: DiffAnswer.USE_PAD, 1: DiffAnswer.KEEP_COPY}.get(picked, DiffAnswer.CANCEL)

    def _pick_copy(self, names: Sequence[str]) -> int:
        return self._dialogs.pick_row(PICK_COPY_TITLE, [*names, MAKE_NEW_COPY])

    # --- Deploy's push ----------------------------------------------------------

    def _push(self, order: DeployOrder, pad_changed: Callable[[ModelSnapshot], tuple[str, ...]]) -> PushResult:
        startup_checks.finish_stdlib_fetch(self._app, self._status)
        request = push_stages.PushRequest(
            folder=order.folder, model=order.model, serial=order.serial, profile=order.profile
        )
        backups: list[str] = []
        ui = push_stages.PushUi(dialogs=self._dialogs, status=self._status, grid=ScratchGrid(), label=FwLabel())
        try:
            with push_stages.prepare(request, self._push_adapters(order, backups), ui) as prepared:
                if prepared is None:
                    return PushResult(PushEnd.NOT_WRITTEN, missing=True)
                save_deps = partial(
                    self._deploy_save_deps,
                    changed=pad_changed(prepared.loaded),
                    backups=backups,
                    device=prepared.session.device,
                )
                push_stages.write(replace(prepared, adapters=replace(prepared.adapters, save_deps=save_deps)))
                end = _push_end(prepared.session, self._status.get())
                return PushResult(end, backups[-1] if backups else None, prepared.session.device.info_dict)
        except push_stages.PushError as e:
            self._dialogs.showerror(deploy_flow.DEPLOY_TITLE, str(e))
            return PushResult(PushEnd.NOT_WRITTEN)

    def _push_adapters(self, order: DeployOrder, backups: list[str]) -> push_stages.PushAdapters:
        jobs = self._app.jobs
        adapters = self._adapters
        stdlib = self._app.session.settings.stdlib_line_list

        def connect_deps(ui: device_wiring.ConnectUi) -> ConnectDeps:
            deps = adapters.connect_deps(ui)
            ports = offload.offload_connect(ConnectPorts(self._dialogs, self._status, ScratchGrid(), deps), jobs)
            return replace(ports.deps, scan=partial(_only_pad, ports.deps.scan, order))

        def load_stdlib(session: Session) -> None:
            session.settings.stdlib_line_list = stdlib

        return push_stages.PushAdapters(
            connect_deps=connect_deps,
            save_deps=partial(self._deploy_save_deps, changed=(), backups=backups),
            msc_wait=lambda status: offload.offload_drive_wait(adapters.msc_wait(status), jobs),
            fw_status=lambda info: jobs.run(lambda _report: adapters.fw_status(info)),
            load_stdlib=load_stdlib,
            lock=HeldByCaller,
        )

    def _deploy_save_deps(
        self,
        ui: device_wiring.SaveUi,
        *,
        changed: tuple[str, ...],
        backups: list[str],
        device: DuckyPadDevice | None = None,
    ) -> SaveDeps:
        """Save's deps at Deploy: the preview with the pad's changes first, the device backup's name noted, and
        Save's steps and result sent to the UI (F18 R9) once the pad is known (``device``)."""
        settings = self._editor.view.settings
        deps = self._adapters.save_deps(ui, settings.backup_keep)
        preview = partial(self._deploy_preview, changed) if settings.deploy_preview or changed else None
        deps = offload.offload_save(SavePorts(self._dialogs, self._status, ScratchGrid(), deps), self._app.jobs).deps
        back_up_tree = deps.back_up_tree

        def noted(source: str, destination: str, target: str) -> object:
            result = back_up_tree(source, destination, target)
            backups.append(Path(destination).name)
            return result

        deps = replace(deps, preview=preview, back_up_tree=noted)
        if device is None:
            return deps
        feedback = save_feedback.SaveFeedback(self._status.save_feedback, device)
        return feedback.observe(SavePorts(self._dialogs, self._status, ScratchGrid(), deps)).deps

    def _deploy_preview(self, changed: tuple[str, ...], changes: SaveChanges) -> bool:
        return self._dialogs.ask_save_preview(changes, 'duckyPad', _cut(changed))


def _now() -> datetime:
    return datetime.now().astimezone()
