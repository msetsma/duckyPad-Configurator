"""Port fakes for ``connect_flow`` (step 7.6): one ``FakeGui`` is the dialogs, the status line and the grid.

``make_connect_run`` wires a ``FakeGui`` and a ``Session`` into ``ui_ports.ConnectPorts``
with the device layer stubbed, so the real Connect code runs and nothing talks to a device.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from profile_support import TREES

from dpconfig.adapters import profile_store
from dpconfig.service_layer import connect_flow
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import ConnectDeps, ConnectPorts


__all__ = ['OLD_DISPLAY', 'ConnectRun', 'FakeGui', 'make_connect_run', 'session_of', 'skipped_global']

OLD_DISPLAY = 'Selected: E:/'


@dataclass(frozen=True)
class FakeGui:
    """Dialogs, status line, key grid and device layer that Connect and ``select_root_folder`` call."""

    scan: list[Mapping[str, object]] | None = None
    platform: str = 'win32'
    yes_no: list[bool] = field(default_factory=list)
    ok_cancel: list[bool] = field(default_factory=list)
    replace_answers: list[bool] = field(default_factory=list)
    folder: str = ''
    picked: int = 0
    fw_ok: bool = True
    drive: str | None = None
    dump_ok: bool = True
    shown: list[str] = field(default_factory=lambda: [OLD_DISPLAY])
    calls: list[str] = field(default_factory=list)
    asked: list[str | None] = field(default_factory=list)

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        del title
        self.asked.append(message)
        return self.yes_no.pop(0)

    def askokcancel(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        del title
        self.asked.append(message)
        return self.ok_cancel.pop(0)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.calls.append(f'warning:{title}:{message}')
        return self.replace_answers.pop(0)

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        del title
        self.calls.append(f'info:{message}')

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        del title
        self.calls.append(f'error:{message}')

    def askdirectory(self) -> str:
        return self.folder

    @property
    def display(self) -> str:
        """The status text last shown."""
        return self.shown[-1]

    def set(self, text: str, /) -> None:
        self.shown.append(text)

    def get(self) -> str:
        return self.display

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

    def scan_duckypads(self) -> list[Mapping[str, object]] | None:
        return self.scan

    def dump_sd(self, hid_path: bytes, dump: str, backup: str, progress: object) -> bool:
        del hid_path, dump, backup, progress
        self.calls.append('dump_sd')
        return self.dump_ok

    def pick(self, dp_list: Sequence[Mapping[str, object]]) -> int:
        del dp_list
        self.calls.append('picker')
        return self.picked

    def msc_drive(self, info: Mapping[str, object]) -> str | None:
        """Like the real wait: it always ends by blanking the status line."""
        del info
        self.set('')
        return self.drive

    def record(self, name: str) -> Callable[..., None]:
        def recorder(*args: object, **kwargs: object) -> None:
            del args, kwargs
            self.calls.append(name)

        return recorder


@dataclass(frozen=True)
class ConnectRun:
    """The state Connect changes and the ports it talks through."""

    state: Session
    ports: ConnectPorts

    def connect_button_click(self) -> None:
        connect_flow.connect_button_click(self.state, self.ports)


def make_connect_run(tmp_path: Path, gui: FakeGui, state: Session, **deps: object) -> ConnectRun:
    """``gui`` as every port, the 2020 dump read from ``dp20_typical``; ``deps`` replaces ``ConnectDeps`` fields."""
    defaults = ConnectDeps(
        platform=gui.platform,
        scan=gui.scan_duckypads,
        pick=gui.pick,
        fw_compatible=lambda info: gui.fw_ok,
        wait_for_start=gui.record('wait_for_start'),
        sync_rtc=gui.record('rtc'),
        sleep=lambda seconds: None,
        msc_drive=gui.msc_drive,
        dump_sd=gui.dump_sd,
        progress=None,
        hid_dump_path=str(TREES / 'dp20_typical'),
        backup_path=str(tmp_path / 'backups'),
        open_mac_linux_instruction=gui.record('instructions'),
        load_tree=profile_store.load_tree,
        backup_is_pro=profile_store.backup_is_pro,
        has_unsaved_changes=state.has_unsaved_changes,
    )
    ports = ConnectPorts(dialogs=gui, status=gui, grid=gui, deps=replace(defaults, **deps))
    return ConnectRun(state=state, ports=ports)


def session_of(run: ConnectRun) -> Session:
    """The ``Session`` Connect changed in place."""
    return run.state


def skipped_global(run: ConnectRun) -> SkippedOnLoad:
    """``state.skipped_on_load`` (changed in place by a load)."""
    return run.state.skipped_on_load
