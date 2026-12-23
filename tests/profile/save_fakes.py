"""Port fakes for ``save_flow`` (step 7.7): one recording fake is the dialogs, the status line and the grid.

``make_save_run`` wires a fake and a ``Session`` into ``ui_ports.SavePorts`` with the
device layer stubbed (``plan_sync`` stays the real, pure planner), so the real Save,
import and export code runs and nothing talks to a device. The fakes are records:
every port call lands in a list the test reads, so no stub can go dead.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from dpconfig.adapters import device_backup, disk_files, link_check, profile_store, profile_transfer
from dpconfig.service_layer import file_sync, save_flow
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SaveDeps, SavePorts
from dpconfig.service_layer.worker import run_here


__all__ = ['GuiStub', 'RecordingGui', 'SaveRun', 'make_save_run']


def _unscripted(name: str) -> AssertionError:
    return AssertionError(f'{name}: Save, import and export never ask this here')


@dataclass(frozen=True)
class RecordingGui:
    """Every Save port, recorded in ``calls`` in order: ``status:<text>``, ``error:<text>``, ``info:<text>``, ``warning``.

    ``titles`` records each shown dialog's and file picker's ``(kind, title)``.
    Questions a test does not script fail; subclasses answer the ones they need.
    """

    calls: list[str] = field(default_factory=list)
    titles: list[tuple[str, str | None]] = field(default_factory=list)

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        del title, message
        raise _unscripted('askyesno')

    def askokcancel(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        del title, message
        raise _unscripted('askokcancel')

    def askdirectory(self) -> str:
        raise _unscripted('askdirectory')

    def askopenfilename(self, title: str) -> str:
        self.titles.append(('askopenfilename', title))
        raise _unscripted('askopenfilename')

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        del title, message
        raise _unscripted('askyesno_warning')

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self.titles.append(('info', title))
        self.calls.append(f'info:{message}')

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self.titles.append(('error', title))
        self.calls.append(f'error:{message}')

    def showwarning(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> None:
        del message
        self.titles.append(('warning', title))
        self.calls.append('warning')

    def set(self, text: str, /) -> None:
        self.calls.append(f'status:{text}')

    def get(self) -> str:
        shown = [call for call in self.calls if call.startswith('status:')]
        return shown[-1].removeprefix('status:') if shown else ''

    def ui_reset(self) -> None:
        self.calls.append('ui_reset')

    def update_profile_display(self) -> None:
        self.calls.append('display')

    def enable_buttons(self) -> None:
        self.calls.append('enable_buttons')

    def show_relf(self) -> None:
        self.calls.append('show_relf')

    def hide_relf(self) -> None:
        self.calls.append('hide_relf')

    def select_first_profile(self) -> None:
        self.calls.append('select:0')

    def record(self, name: str) -> Callable[..., None]:
        """A device or sync call that only records ``name``."""

        def recorder(*args: object, **kwargs: object) -> None:
            del args, kwargs
            self.calls.append(name)

        return recorder


@dataclass(frozen=True)
class GuiStub(RecordingGui):
    """The save/import/export glue's view: error and info texts, and status texts in ``events``.

    ``open_path`` is what ``askopenfilename`` returns ('' means Cancel).
    """

    open_path: str = ''
    errors: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        assert title == 'Error'
        self.titles.append(('error', title))
        self.errors.append(str(message))

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self.titles.append(('info', title))
        self.infos.append(str(message))

    def askopenfilename(self, title: str) -> str:
        self.titles.append(('askopenfilename', title))
        return self.open_path

    def set(self, text: str, /) -> None:
        self.events.append(text)

    def update_profile_display(self) -> None:
        return


@dataclass(frozen=True)
class SaveRun:
    """The state Save changes, the ports it talks through and the steps it runs."""

    state: Session
    ports: SavePorts
    steps: SaveSteps = save_flow.DEFAULT_STEPS

    def save_click(self) -> None:
        save_flow.save_click(self.state, self.ports, self.steps)

    def with_deps(self, **deps: Any) -> 'SaveRun':
        """The same run with ``SaveDeps`` fields replaced."""
        return replace(self, ports=replace(self.ports, deps=replace(self.ports.deps, **deps)))

    def with_steps(self, **steps: Any) -> 'SaveRun':
        """The same run with ``SaveSteps`` fields replaced."""
        return replace(self, steps=replace(self.steps, **steps))


def make_save_run(
    tmp_path: Path, gui: RecordingGui, state: Session, steps: SaveSteps = save_flow.DEFAULT_STEPS, **deps: Any
) -> SaveRun:
    """``gui`` as every port; the sync and device calls only record; ``deps`` replaces ``SaveDeps`` fields.

    The default ``msc_drive`` finds the Pro's drive where ``state.root_path`` points (B175: Save always looks it up).
    """
    record = gui.record
    defaults = SaveDeps(
        backup_path=str(tmp_path / 'backups'),
        hid_dump_path=str(tmp_path / 'hid_dump'),
        temp_dir_path=str(tmp_path / 'temp_dir'),
        msc_drive=lambda info: state.root_path,
        eject=record('eject'),
        sw_reset=record('reset'),
        linked_profiles=link_check.linked_profile_dirs,
        linked_files=link_check.linked_files,
        plan_sync=file_sync.plan_sync,
        read_files=disk_files.read_files,
        apply_sync=record('sync'),
        refresh_hid_mirror=record('mirror'),
        progress=None,
        now=datetime.now,
        write_tree=profile_store.write_profile_tree,
        backup_dir_name=profile_store.make_backup_dir_name,
        free_backup_path=device_backup.free_device_backup_path,
        back_up_tree=device_backup.back_up_device_tree,
        import_zip=profile_transfer.import_profile_zip,
        prune_backups=lambda backup_path, current: (),
        file_job=run_here,
        show_profile=record('show_profile'),
    )
    ports = SavePorts(dialogs=gui, status=gui, grid=gui, deps=replace(defaults, **deps))
    return SaveRun(state=state, ports=ports, steps=steps)
