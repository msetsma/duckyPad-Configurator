"""The core's operations over the flows, with the dialog bridge as their UI (F2 phase 3).

Open folder, Connect, Save, Import, Export, the close request and F17's firmware
update (``FlashFirmware``, in ``firmware``). Each first asks
the UI for its pending text edits (``bridge.Questions.flush``) and runs them, so
the operation sees the text the UI holds; no answer
cancels the operation. "Fetch Latest" and the app update check run as background
calls whose results the flow thread applies between commands (``core.Core``).
The links and the app-data folders (``OpenLink``, ``OpenAppFolder``) are edits that
need nothing loaded; the core opens them, so the Linux root notice stays one rule.

Each handler runs on the core's flow thread, builds its ports per call,
puts the blocking calls on ``AppState.jobs`` with ``offload``,
and calls the operation's flow function. The adapters come from
``device_wiring`` through ``Adapters``; tests build an ``Adapters`` from the
record fakes of ``tests/profile`` instead, so no test reaches a device.

Connect and Save drive the editor's state through ``CoreGrid``: the reset
before a load, the refresh, the first profile's selection and the edit controls
(``editor.Editor``); the ``State`` the core sends after the command is the
redraw. The firmware update label (``FwLabel``) goes to ``EditorView.fw_label``
with the duckyPad it was made for (``fw_label``); a Connect that loads nothing
keeps the label before it.
"""

import sys
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any

from dpconfig.adapters import check_update, ds_stdlib, session_lock
from dpconfig.adapters.console_log import console
from dpconfig.adapters.git_cli import GitCli, SystemGit
from dpconfig.adapters.shared import app_save_path, backup_path, ensure_dir, ext_lib_path, hid_dump_path, snippet_path
from dpconfig.entrypoints.common import backup_folder, device_wiring, flash_device, log_setup, web_links
from dpconfig.entrypoints.core_process import firmware, fw_label, save_feedback
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus
from dpconfig.entrypoints.core_process.editor import CommandCancelledError, Editor, EditorView, InvalidCommandError
from dpconfig.entrypoints.core_process.protocol import (
    AppUpdate,
    CloseRequest,
    ConnectHint,
    ExportProfiles,
    FetchStdlib,
    FirmwareUpdate,
    FlashFirmware,
    ImportProfile,
    OpenAppFolder,
    OpenFolder,
    OpenLink,
    Record,
    Save,
    SetBackupKeep,
    SetSavePreview,
    StdlibFetch,
)
from dpconfig.entrypoints.core_process.snippet_store import SnippetStore
from dpconfig.service_layer import (
    close_flow,
    connect_flow,
    connect_prompts,
    drive_wait,
    export_flow,
    fw_gate,
    key_grid_flow,
    offload,
    save_flow,
    startup_checks,
    update_label,
)
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.flash import FlashAdapters, HeldByCaller
from dpconfig.service_layer.profile_delete_confirm import target_name
from dpconfig.service_layer.save_changes import SaveChanges
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import ConnectDeps, ConnectPorts, DeviceInfo, FwGatePorts, SaveDeps, SavePorts
from dpconfig.service_layer.ui_text import dp_info_str
from dpconfig.service_layer.update_label import UpdateLabel


__all__ = [
    'BACKUPS_TEXT',
    'BACKUPS_TITLE',
    'CORE_LOCK_PATH',
    'EXPORT_TITLE',
    'LINKS',
    'NOTHING_LOADED_TEXT',
    'NOTHING_TO_TRANSFER_TEXT',
    'NOT_SAVABLE_TEXT',
    'NOT_TRANSFERABLE_TEXT',
    'WELCOME_LINES',
    'Adapters',
    'CoreGrid',
    'FwLabel',
    'Operations',
    'prepare_app_data',
    'save_refusal_text',
    'start_app_update_check',
    'transfer_refusal_text',
]

NOTHING_LOADED_TEXT = 'Nothing to save yet: open a profile folder or connect a duckyPad first.'
# Save while ``editable`` is False with profiles loaded: after a failed Connect or a firmware update.
NOT_SAVABLE_TEXT = (
    'Save is off until the next Connect: the duckyPad changed since its profiles were loaded '
    '(a firmware update, or a Connect that did not finish). Press Connect, or open a profile folder.'
)
NOTHING_TO_TRANSFER_TEXT = 'Nothing to import into or export yet: open a profile folder or connect a duckyPad first.'
# Import or Export while ``editable`` is False with profiles loaded: the same two cases as ``NOT_SAVABLE_TEXT``.
NOT_TRANSFERABLE_TEXT = (
    'Import and Export are off until the next Connect: the duckyPad changed since its profiles were loaded '
    '(a firmware update, or a Connect that did not finish). Press Connect, or open a profile folder.'
)
EXPORT_TITLE = 'Export Location'  # the title of Export's folder question
BACKUPS_TITLE = 'Backups'  # the title of the info box before the backup folder opens
BACKUPS_TEXT = 'All your backups are here!\n\nCopy back to SD card to restore'
# The welcome lines, the last one for a log: the core's console is its stderr,
# which the shell appends to core.log, so they mark where each run starts.
WELCOME_LINES = (
    '\n\n--------------------------',
    '\n\nWelcome to duckyPad Configurator!\n',
    'This log holds debug information.',
)

# What each ``OpenLink.link`` opens.
LINKS: Mapping[str, Callable[[web_links.OpenUrl], None]] = {
    'user_manual': web_links.open_duckypad_user_manual_url,
    'autoswitcher': web_links.open_profile_autoswitcher_url,
    'discord': web_links.open_discord_link,
    'troubleshooting': web_links.open_duckypad_troubleshooting_url,
    'store': web_links.open_tindie_store,
    'duckypad_pro': web_links.open_dpp_page,
    'duckyscript_docs': web_links.script_instruction_click,
    'stdlib_docs': web_links.open_stdlib_doc_url,
    'releases': web_links.app_update_click,
}

logger = console  # the name ruff knows for a logger: a logged catch-all is not a blind one

# The one-core lock (phase 6.1): each core holds it for its whole life (``core.serve_stdio``).
CORE_LOCK_PATH = Path(app_save_path) / session_lock.LOCK_NAME


def _no_label(style: UpdateLabel) -> None:
    """``FwLabel``'s default: the label goes nowhere but the log."""
    del style


@dataclass(frozen=True)
class Adapters:
    """What the operations call besides the UI.

    ``connect_deps`` and ``save_deps`` build the ``ui_ports`` records from the
    core's own calls (``save_deps(ui, keep)``: Save keeps ``keep`` model backups, F10); ``msc_wait(status)`` builds the wait for the Pro's
    drive; ``fw_status`` is the firmware update check; ``open_url(url, notice)``
    opens a page, ``notice`` tells the user when it cannot (Linux as root);
    ``load_stdlib`` puts the cached stdlib into the settings and starts its fetch;
    ``export_deps(ask_yesno)`` builds what Export calls after its temp save;
    ``fetch_stdlib(app, show)`` starts "Fetch Latest"; ``open_folder(path)`` shows a folder in the
    OS file browser; ``flash(status)`` builds F17's flash adapters, ``status`` showing the drive wait;
    ``snippets`` is the snippet library's folder (F22d, ``<app data>/snippets``); ``library_root`` the pad copies'
    folder at start (F8, ``AppConfig.library_root``), which ``set_library_root`` with null goes back to; ``git`` runs
    the user's Git (F5).
    """

    connect_deps: Callable[[device_wiring.ConnectUi], ConnectDeps]
    save_deps: Callable[[device_wiring.SaveUi, int], SaveDeps]
    msc_wait: Callable[[Callable[[str], object]], drive_wait.MscWait]
    fw_status: Callable[[DeviceInfo], int]
    open_url: Callable[[str, Callable[[], object]], object]
    load_stdlib: Callable[[AppState], object]
    export_deps: Callable[[Callable[[str, str], bool]], export_flow.ExportDeps]
    fetch_stdlib: Callable[[AppState, Callable[[ds_stdlib.stdlib_fetch_result], object]], object]
    open_folder: Callable[[str], object]
    flash: Callable[[Callable[[str], object]], FlashAdapters]
    snippets: SnippetStore
    library_root: Path
    git: GitCli = field(default_factory=SystemGit)

    @classmethod
    def real(cls, config: AppConfig) -> 'Adapters':
        """The app's real adapters (``device_wiring``)."""

        def open_url(url: str, notice: Callable[[], object]) -> None:
            web_links.open_url_safe(url, show_root_notice=notice)

        def fetch_stdlib(app: AppState, show: Callable[[ds_stdlib.stdlib_fetch_result], object]) -> None:
            startup_checks.fetch_latest_stdlib(app, ext_lib_path, show)

        def save_deps(ui: device_wiring.SaveUi, keep: int) -> SaveDeps:
            return device_wiring.save_deps(ui, replace(config, backup_keep=keep))

        def flash(status: Callable[[str], object]) -> FlashAdapters:
            # The core holds the one-core lock already (``core.serve_stdio``): a second open of it would fail.
            return flash_device.real_adapters(config, HeldByCaller, status)

        return cls(
            connect_deps=device_wiring.connect_deps,
            save_deps=save_deps,
            msc_wait=partial(device_wiring.msc_wait, config),
            fw_status=check_update.get_firmware_update_status,
            open_url=open_url,
            load_stdlib=partial(startup_checks.load_stdlib, lib_path=ext_lib_path),
            export_deps=device_wiring.export_deps,
            fetch_stdlib=fetch_stdlib,
            open_folder=_show_folder,
            flash=flash,
            snippets=SnippetStore(snippet_path),
            library_root=config.library_root,
        )


def save_refusal_text(session: Session) -> str:
    """Why a Save is refused while ``editable`` is False: nothing loaded yet, or Save is off until a Connect."""
    return NOT_SAVABLE_TEXT if session.profiles else NOTHING_LOADED_TEXT


def transfer_refusal_text(session: Session) -> str:
    """Why Import and Export are refused while ``editable`` is False: nothing loaded yet, or off until a Connect."""
    return NOT_TRANSFERABLE_TEXT if session.profiles else NOTHING_TO_TRANSFER_TEXT


def _show_folder(path: str) -> None:
    """Show ``path`` in the OS file browser: ``open`` on macOS, ``xdg-open`` on Linux, else the browser call."""
    backup_folder.open_backup_folder(path, sys.platform, webbrowser.open)


def start_app_update_check(app: AppState, view: EditorView, version: str) -> None:
    """Show "Checking..." and start the app update check; the flow thread shows its result later."""

    def show(style: update_label.UpdateLabel, tag: str | None = None) -> None:
        view.app_update = AppUpdate(
            text=style.text, update_available=style.clickable, tag=tag if style.clickable else None
        )

    show(update_label.app_checking_label(version))
    startup_checks.start_app_update_check(
        app, version, lambda result: show(update_label.app_update_label(result.status, version), result.newest_tag)
    )


def prepare_app_data() -> None:
    """The app-data folders, then the welcome lines; the lock file goes in the first.

    ``dpds_libs`` comes with the stdlib load (``startup_checks.load_stdlib``).
    """
    ensure_dir(app_save_path)
    ensure_dir(backup_path)
    ensure_dir(hid_dump_path)
    for line in WELCOME_LINES:
        console.info('%s', line)


class CoreGrid:
    """``ui_ports.GridView`` for Connect and Save over the core's editor."""

    def __init__(self, editor: Editor) -> None:
        self._editor = editor

    def ui_reset(self) -> None:
        """``key_grid_flow.reset_ui``: no key selected, the edit controls off; the header check is old now."""
        self._editor.view.header_check = None
        key_grid_flow.reset_ui(self._editor.app, self._editor.grid_ports())

    def update_profile_display(self) -> None:
        """``key_grid_flow.refresh_profile``."""
        key_grid_flow.refresh_profile(self._editor.app, self._editor.grid_ports())

    def enable_buttons(self) -> None:
        """The edit controls on."""
        self._editor.view.editable = True

    def show_relf(self) -> None:
        """``key_grid_flow.show_model``: ``State.device_model`` tells the UI the rest."""
        key_grid_flow.show_model(self._editor.app, self._editor.grid_ports())

    def hide_relf(self) -> None:
        """``key_grid_flow.show_model``: ``State.device_model`` tells the UI the rest."""
        key_grid_flow.show_model(self._editor.app, self._editor.grid_ports())

    def select_first_profile(self) -> None:
        """Select row 0; an empty list selects nothing."""
        self._editor.view.profile = 0 if self._editor.app.session.profiles else None


class FwLabel:
    """``ui_ports.UpdateLabelView`` for the firmware label: logs the text and hands the label to ``shown`` (D8).

    The click is the page's ``open_link`` ``firmware_update`` (``Operations.open_link``).
    """

    def __init__(self, shown: Callable[[UpdateLabel], object] = _no_label) -> None:
        self._shown = shown

    def show(self, style: UpdateLabel) -> None:
        console.info('firmware label: %s', style.text)
        self._shown(style)


class Operations:
    """The handlers of ``OpenFolder``, ``Save`` and the other operations over one ``AppState`` and one UI.

    Connect and F8's pad copy commands are ``pad_copies.PadCopies``, over the ports built here.
    """

    def __init__(
        self, app: AppState, dialogs: BridgeDialogs, status: CoreStatus, adapters: Adapters, editor: Editor
    ) -> None:
        self._app = app
        self._dialogs = dialogs
        self._status = status
        self._adapters = adapters
        self._editor = editor

    def handlers(self) -> Mapping[type[Record], Callable[[Any], object]]:
        operations: dict[type[Record], Callable[[Any], object]] = {
            OpenFolder: self.open_folder,
            Save: self.save,
            ImportProfile: self.import_profile,
            ExportProfiles: self.export_profiles,
            CloseRequest: self.close_request,
            FlashFirmware: self.flash_firmware,
        }
        return {
            **{command: self.flushed_first(handler) for command, handler in operations.items()},
            FetchStdlib: self.fetch_stdlib,
            OpenLink: self.open_link,
            OpenAppFolder: self.open_app_folder,
            SetBackupKeep: self.set_backup_keep,
            SetSavePreview: self.set_save_preview,
        }

    def flushed_first(self, handler: Callable[[Any], object]) -> Callable[[Any], object]:
        """``handler`` after the UI's pending text edits ran; no answer cancels it."""

        def run(command: Record) -> object:
            # The shell's close may come with no page attached: then no page holds text, and the
            # unsaved question gets no answer (No), so unsaved changes keep the window open.
            if not (isinstance(command, CloseRequest) and not self._dialogs.attached):
                self._editor.run_flushed(self._dialogs.flush())
            return handler(command)

        return run

    # --- the commands (flow thread) ---------------------------------------------

    def open_folder(self, command: OpenFolder) -> None:
        """Open folder; an opened folder is no pad copy (F8): Save writes it in place, and it has no Deploy."""
        session = self._app.session
        before = session.profiles
        connect_flow.open_folder(session, self.connect_ports(), command.path)
        if session.profiles is not before:  # a new tree loaded
            session.open_copy(None)

    def import_profile(self, command: ImportProfile) -> None:
        """Import (refused until a load): ``save_flow.import_profile``, a step of its own for ``undo``."""
        if not self._editor.view.editable:
            self._dialogs.showerror('Error', transfer_refusal_text(self._app.session))
            return
        ports = offload.offload_save(self.save_ports(), self._app.jobs)
        self._editor.recorded(lambda _command: save_flow.import_profile(self._app.session, ports), command)

    def export_profiles(self, command: ExportProfiles) -> None:
        """Export, once the profiles are picked: the folder, then ``export_flow.save_and_zip``."""
        if not self._editor.view.editable:
            self._dialogs.showerror('Error', transfer_refusal_text(self._app.session))
            return
        count = len(self._app.session.profiles)
        if any(not 0 <= row < count for row in command.profiles):
            raise InvalidCommandError(f'the profile rows {command.profiles} are not all in 0..{count - 1}')
        if not command.profiles:  # no profile picked: nothing to export
            return
        folder = command.folder if command.folder is not None else self._dialogs.askdirectory(EXPORT_TITLE)
        if not folder:
            return
        ports = offload.offload_save(self.save_ports(), self._app.jobs)
        deps = self._adapters.export_deps(self._dialogs.askyesno_or_no)
        export_flow.save_and_zip(self._app, ports, deps, command.profiles, folder)

    def close_request(self, command: CloseRequest) -> None:
        """The window's close: with unsaved changes, ask first.

        Returns to close; raises ``CommandCancelledError`` to keep the window. A check that
        raises counts as unsaved, so Yes always closes.
        """
        del command
        unsaved = True
        try:
            unsaved = self._app.session.has_unsaved_changes()
        except Exception:  # gate: catch-all: Yes must always close the window (close_flow._close_idle)
            logger.exception('close_request: the unsaved check failed')
        if unsaved and not self._dialogs.askyesno_warning(
            close_flow.UNSAVED_TITLE, close_flow.UNSAVED_TEXT, buttons=close_flow.UNSAVED_BUTTONS
        ):
            raise CommandCancelledError('the window stays open')

    def fetch_stdlib(self, command: FetchStdlib) -> None:
        """The header editor's "Fetch Latest": nothing while one runs."""
        del command
        view = self._editor.view
        if view.stdlib_fetch is not None and view.stdlib_fetch.running:
            return
        view.stdlib_fetch = StdlibFetch(running=True, result=None)

        def show(result: ds_stdlib.stdlib_fetch_result) -> None:
            view.stdlib_fetch = StdlibFetch(running=False, result=result.name)

        self._adapters.fetch_stdlib(self._app, show)

    def open_link(self, command: OpenLink) -> None:
        """A link of the window (the resource buttons, the doc labels, the update labels); also before a load.

        ``firmware_update`` is the firmware label's click: the connected duckyPad's update page while
        ``State.fw_update`` offers one, else nothing.
        """
        if command.link != 'firmware_update':
            LINKS[command.link](self._open_url)
            return
        url = fw_label.update_url(self._editor.view.fw_label, self._app.session.device, self._app.session.pad)
        if url is not None:
            self._open_url(url)

    def open_app_folder(self, command: OpenAppFolder) -> None:
        """The backup folder (an info box, then the folder), the stdlib cache or the log folder."""
        if command.folder == 'backups':
            self._dialogs.showinfo(BACKUPS_TITLE, BACKUPS_TEXT)
            self._adapters.open_folder(backup_path)
        elif command.folder == 'stdlib':
            self._adapters.open_folder(ext_lib_path)
        else:
            self._adapters.open_folder(str(log_setup.LOG_DIR))

    def flash_firmware(self, command: FlashFirmware) -> None:
        """F17's button (``firmware.flash_firmware``), after the flush: its unsaved question must see every edit.

        Once the copy to a duckyPad's card started (``FlashOutcome.pad_changed``), whether the flash then ended
        well or not, the label made for its old firmware goes ("Firmware: Unknown"). When that duckyPad is the
        connected one, the grid resets as after a failed Connect (``CoreGrid.ui_reset``): ``editable`` goes
        False, so Save, Import, Export and every edit are refused until the next Connect or folder load, and
        a Save never writes bytecode for the old firmware to it. The model stays loaded; the flash asked
        ``firmware.UNSAVED_TITLE`` before its first write when it had unsaved changes. A flash that wrote
        nothing, or no pad while none is connected, leaves the session as it was.
        """
        session = self._app.session
        connected = firmware.connected_info(session.device) is not None
        adapters = self._adapters.flash(self._status.set)
        outcome = firmware.flash_firmware(command, session, self._dialogs, self._status.progress, adapters)
        if outcome is None or not outcome.pad_changed:
            return
        self._editor.view.fw_label = None
        if connected:
            CoreGrid(self._editor).ui_reset()
            console.info('firmware update: Save is off until the next Connect')

    def set_backup_keep(self, command: SetBackupKeep) -> None:
        """The new app's setting for the backups Save keeps (F10); also before a load."""
        view = self._editor.view
        view.settings = view.settings.model_copy(update={'backup_keep': command.keep})
        console.info('backups to keep: %d', command.keep)

    def set_save_preview(self, command: SetSavePreview) -> None:
        """The new app's setting for Save's preview question (F21); also before a load."""
        view = self._editor.view
        view.settings = view.settings.model_copy(update={'save_preview': command.on})
        console.info('save preview: %s', 'on' if command.on else 'off')

    def save(self, command: Save) -> None:
        """``save_flow.save_click``: wait for a running stdlib fetch, then Save; the duckyPad then shows the selected profile.

        Until a load and after a failed Connect, a Save gets an
        error and writes nothing. The selected profile's name goes to Save (F13). Its steps and
        result go to the UI (``save_feedback``, F18 R9).
        """
        del command
        if not self._editor.view.editable:
            self._dialogs.showerror('Error', save_refusal_text(self._app.session))
            return
        ports = offload.offload_save(self.save_ports(), self._app.jobs)
        feedback = save_feedback.SaveFeedback(self._status.save_feedback, self._app.session.device)
        ports = feedback.observe(ports)
        startup_checks.finish_stdlib_fetch(self._app, ports.status)
        profile = self._editor.selected_profile()
        save_flow.save_click(self._app.session, ports, profile_name=None if profile is None else str(profile.name))

    # --- the ports, built per call ----------------------------------------------

    def connect_ports(self) -> ConnectPorts:
        ui = device_wiring.ConnectUi(
            pick=self._pick,
            fw_compatible=self._fw_compatible,
            msc_drive=self._msc_drive,
            progress=self._status.progress,
            open_mac_linux_instruction=partial(web_links.open_mac_linux_instruction, self._open_url),
            has_unsaved_changes=self._app.session.has_unsaved_changes,
        )
        deps = self._adapters.connect_deps(ui)
        # F6: a failed open on macOS shows the Input Monitoring hint, not a sudo question.
        deps = replace(deps, open_failed_hint=connect_prompts.open_failed_hint(deps.platform))
        ports = ConnectPorts(dialogs=self._dialogs, status=self._status, grid=CoreGrid(self._editor), deps=deps)
        ports = offload.offload_connect(ports, self._app.jobs)
        return replace(ports, deps=replace(ports.deps, scan=self._noting_hint(ports.deps)))

    def _noting_hint(self, deps: ConnectDeps) -> Callable[[], Sequence[DeviceInfo] | None]:
        """``deps.scan`` that also keeps what it found as ``State.connect_hint``; on the flow thread, after the job."""

        def scan() -> Sequence[DeviceInfo] | None:
            found = deps.scan()
            hint = connect_prompts.scan_hint(found, deps.open_failed_hint)
            self._editor.view.connect_hint = None if hint is None else ConnectHint(title=hint.title, text=hint.text)
            return found

        return scan

    def save_ports(self) -> SavePorts:
        ui = device_wiring.SaveUi(msc_drive=self._msc_drive, progress=self._status.progress)
        grid = CoreGrid(self._editor)
        settings = self._editor.view.settings
        deps = self._adapters.save_deps(ui, settings.backup_keep)
        if settings.save_preview:  # F21: off, Save asks what it asked before the preview
            deps = replace(deps, preview=self._save_preview)
        return SavePorts(dialogs=self._dialogs, status=self._status, grid=grid, deps=deps)

    def _save_preview(self, changes: SaveChanges) -> bool:
        return self._dialogs.ask_save_preview(changes, target_name(self._app.session.device))

    def _pick(self, infos: Sequence[DeviceInfo]) -> int:
        rows = [dp_info_str(info) for info in infos]
        return self._dialogs.pick_device(rows, [fw_label.device_choice(info) for info in infos])

    def _fw_compatible(self, info: DeviceInfo) -> bool:
        """The firmware gate (``fw_gate``), with the label held for ``info``; a model this app does not know gets a message (DV-9)."""
        view = self._editor.view

        def shown(style: UpdateLabel) -> None:
            view.fw_label = fw_label.DeviceLabel(
                info, FirmwareUpdate(text=style.text, update_available=style.clickable)
            )

        ports = FwGatePorts(
            dialogs=self._dialogs,
            label=FwLabel(shown),
            open_url=self._open_url,
            app_update_click=partial(web_links.app_update_click, self._open_url),
            fw_status=self._adapters.fw_status,
        )
        compatible = fw_gate.dpp_is_fw_compatible(offload.offload_fw_gate(ports, self._app.jobs), info)
        if not compatible and fw_label.is_unknown_model(info):
            text = fw_label.UNKNOWN_MODEL_TEXT.format(firmware=info['fw_version'])
            self._dialogs.showerror(fw_label.UNKNOWN_MODEL_TITLE, text)
        return compatible

    def _msc_drive(self, info: DeviceInfo) -> str | None:
        wait = self._adapters.msc_wait(self._status.set)  # the wait shows in the status line too
        return drive_wait.msc_drive_path(info, offload.offload_drive_wait(wait, self._app.jobs))

    def _open_url(self, url: str) -> None:
        notice = partial(self._dialogs.showinfo, 'Info', web_links.ROOT_BROWSER_NOTICE)
        self._adapters.open_url(url, notice)
