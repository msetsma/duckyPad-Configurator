"""Ports the Tk-free GUI flows talk through: dialogs, the status line, the key grid and the device layer.

Step 7.6 moved Connect into ``connect_flow``. Its functions take the session
state (``app_state.AppState``) and one ``ConnectPorts`` record. Step 7.7 did the
same for Save, import and the export's temp save (``save_flow`` over
``SavePorts``) and for the firmware gate (``fw_gate`` over ``FwGatePorts``).
Step 7.9b added the profile-list edits (``profile_list_flow`` over
``ProfileListPorts``), step 7.9c the script editor (``script_editor_flow`` over
``ScriptEditorPorts``), step 7.9d the key config (``key_config_flow`` over
``KeyConfigPorts``). The GUI (``duckypad_config.connect_ports``,
``save_ports``, ``fw_gate_ports``, ``profile_list_ports``,
``script_editor_ports``, ``key_config_ports``) builds
each record from its widgets, Tk dialogs and device modules on every click;
tests pass fakes. Nothing here imports Tk.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from file_sync import SyncPlan
from hid_common import dp_type
from profile_codec import Rgb
from progress_report import ProgressCallback


__all__ = [
    'ColorPicker',
    'ConnectDeps',
    'ConnectPorts',
    'DeviceInfo',
    'Dialogs',
    'FwGatePorts',
    'GridView',
    'KeyConfigPorts',
    'KeyConfigView',
    'OkCancelDialogs',
    'ProfileDialogs',
    'ProfileListPorts',
    'ProfileListView',
    'ProfileSelection',
    'SaveDeps',
    'SaveDialogs',
    'SavePorts',
    'ScriptEditorPorts',
    'ScriptEditorView',
    'StatusLine',
    'UpdateLabelView',
]

# One entry of ``hid_op.scan_duckypads()``: ``dp_model``, ``fw_version``, ``serial``, ``hid_path``, ``hid_msg``.
DeviceInfo = Mapping[str, Any]


class Dialogs(Protocol):
    """The modal questions and messages a flow asks (Tk: ``messagebox`` and ``filedialog``)."""

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        """Yes/No question; True for Yes."""
        ...

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        """OK/Cancel question; True for OK."""
        ...

    def showinfo(self, title: str | None = None, message: str | None = None) -> object:
        """Information message."""
        ...

    def showerror(self, title: str | None = None, message: str | None = None) -> object:
        """Error message."""
        ...

    def askdirectory(self) -> str:
        """Folder picker; '' when cancelled."""
        ...


class StatusLine(Protocol):
    """The root-folder status text under the Connect button (Tk: a ``StringVar``)."""

    def set(self, text: str, /) -> None:
        """Show ``text``."""
        ...

    def get(self) -> str:
        """The text shown now."""
        ...

    def update(self) -> None:
        """Process pending UI events so the new text shows during a long step (Tk: ``root.update``)."""
        ...


class GridView(Protocol):
    """The profile list, key grid and edit controls a load refreshes."""

    def ui_reset(self) -> None:
        """Clear the selection and disable the edit controls."""
        ...

    def update_profile_display(self) -> None:
        """Redraw the profile list and the selected profile's keys."""
        ...

    def enable_buttons(self) -> None:
        """Enable the edit controls."""
        ...

    def show_relf(self) -> None:
        """Show the rotary-encoder panel."""
        ...

    def hide_relf(self) -> None:
        """Hide the rotary-encoder panel."""
        ...

    def select_first_profile(self) -> None:
        """Select the first row of the profile list."""
        ...


@dataclass(frozen=True)
class ConnectDeps:
    """The device layer and settings Connect calls."""

    platform: str
    scan: Callable[[], Sequence[DeviceInfo] | None]
    pick: Callable[[Sequence[DeviceInfo]], int]
    fw_compatible: Callable[[DeviceInfo], bool]
    sync_rtc: Callable[[bytes], object]
    sleep: Callable[[float], object]
    msc_drive: Callable[[DeviceInfo], str | None]
    dump_sd: Callable[[bytes, str, str, ProgressCallback | None], bool]
    progress: ProgressCallback | None
    hid_dump_path: str
    backup_path: str
    open_mac_linux_instruction: Callable[[], object]


@dataclass(frozen=True)
class ConnectPorts:
    """Everything Connect talks to besides the session state."""

    dialogs: Dialogs
    status: StatusLine
    grid: GridView
    deps: ConnectDeps
    grid_errors: tuple[type[Exception], ...]


class SaveDialogs(Dialogs, Protocol):
    """The dialogs Save and import ask besides ``Dialogs``."""

    def showwarning(self, title: str | None = None, message: str | None = None) -> object:
        """Warning message."""
        ...

    def askopenfilename(self, title: str) -> str:
        """File picker; '' when cancelled."""
        ...

    def askyesno_warning(self, title: str, message: str) -> bool:
        """Yes/No question with the warning icon; No is the default button, so Enter answers No."""
        ...


@dataclass(frozen=True)
class SaveDeps:
    """The folders, device layer and sync Save calls."""

    backup_path: str
    hid_dump_path: str
    temp_dir_path: str
    msc_drive: Callable[[DeviceInfo], str | None]
    eject: Callable[[str], object]
    sw_reset: Callable[[dict], object]
    plan_sync: Callable[[str, str, frozenset[str]], SyncPlan]
    apply_sync: Callable[[SyncPlan, dp_type, ProgressCallback | None], object]
    refresh_hid_mirror: Callable[[str, str, frozenset[str]], object]
    progress: ProgressCallback | None
    sleep: Callable[[float], object]
    now: Callable[[], datetime]


@dataclass(frozen=True)
class SavePorts:
    """Everything Save, import and the export's temp save talk to besides the session state."""

    dialogs: SaveDialogs
    status: StatusLine
    grid: GridView
    deps: SaveDeps


class OkCancelDialogs(Protocol):
    """The one question the firmware gate asks."""

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        """OK/Cancel question; True for OK."""
        ...


class UpdateLabelView(Protocol):
    """An update label (Tk: a ``Label``): options, and a click binding."""

    def config(self, **options: str) -> object:
        """Set label options (``text``, ``fg``, ``bg``, ``cursor``)."""
        ...

    def bind(self, sequence: str, func: Callable[[Any], object]) -> object:
        """Call ``func`` on ``sequence``."""
        ...

    def unbind(self, sequence: str) -> None:
        """Drop the binding of ``sequence``."""
        ...


@dataclass(frozen=True)
class FwGatePorts:
    """What Connect's firmware gate and the firmware update label talk to."""

    dialogs: OkCancelDialogs
    label: UpdateLabelView
    open_url: Callable[[str], object]
    app_update_click: Callable[[object], object]
    fw_status: Callable[[DeviceInfo], int]
    default_button_color: str


class ProfileListView(Protocol):
    """The Profiles frame as the profile-list flow sees it: the listbox selection and the option boxes."""

    def selection(self) -> tuple[int, ...]:
        """The selected rows (Tk: ``curselection``); empty when none is selected."""
        ...

    def reselect(self, index: int, row_count: int) -> None:
        """Clear rows ``0..row_count``, then select ``index`` (past the end selects nothing)."""
        ...

    def dim_unused(self) -> bool:
        """Whether "Dim Unused Keys" is checked."""
        ...

    def halfstep(self) -> tuple[bool, bool]:
        """Whether the upper and the lower half-step boxes are checked."""
        ...

    def kd_checked(self) -> bool:
        """Whether "Custom Key-down Color" is checked."""
        ...


class ProfileDialogs(Protocol):
    """The dialogs the profile-list edits open."""

    def askstring(self, title: str, prompt: str, initial: str | None = None) -> str | None:
        """Text question; None when cancelled."""
        ...

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        """Colour picker; None when cancelled."""
        ...

    def showinfo(self, title: str, message: str) -> object:
        """Information message."""
        ...


@dataclass(frozen=True)
class ProfileListPorts:
    """Everything the profile-list edits talk to besides the session state."""

    view: ProfileListView
    dialogs: ProfileDialogs
    refresh: Callable[[], object]
    clear_keys: Callable[[], object]


class ProfileSelection(Protocol):
    """The profile list's selected rows, all the script editor reads of it (``ProfileListView`` has it too)."""

    def selection(self) -> tuple[int, ...]:
        """The selected rows (Tk: ``curselection``); empty when none is selected."""
        ...


class ScriptEditorView(Protocol):
    """The Scripts frame as the script-editor flow sees it: the tab, the script box and the syntax label."""

    def on_release(self) -> bool:
        """Whether the On Release tab is chosen (the radios' variable is 1)."""
        ...

    def text(self) -> str:
        """The script box's whole text; Tk always ends it with one extra line break."""
        ...

    def show_text(self, text: str) -> None:
        """Clear the script box, then insert ``text`` at its start."""
        ...

    def mark_release_tab(self, *, has_script: bool) -> None:
        """Colour the On Release tab: the success colour when the key has a release script, the text colour if not."""
        ...

    def clear_error(self) -> None:
        """Remove the error highlight from every line of the script box."""
        ...

    def highlight_error(self, line: int) -> None:
        """Highlight script line ``line`` (counted from 1) as the error."""
        ...

    def show_status(self, text: str, *, ok: bool) -> None:
        """Show the syntax check's text under the box: the success colour when ``ok``, red if not."""
        ...


@dataclass(frozen=True)
class ScriptEditorPorts:
    """Everything the script editor talks to besides the session state."""

    view: ScriptEditorView
    profiles: ProfileSelection
    show_info: Callable[[str, str], object]
    clock: Callable[[], float]


class KeyConfigView(Protocol):
    """The Key Config frame as the key-config flow sees it: the name box and the three option boxes."""

    def name_text(self) -> str:
        """The key name box's whole text; Tk always ends it with one extra line break."""
        ...

    def custom_color_checked(self) -> bool:
        """Whether "Custom Key Color" is checked."""
        ...

    def allow_abort_value(self) -> int:
        """The "Press Any Key to Abort" box's variable: 1 when checked, 0 if not (stored on the key as is)."""
        ...

    def dont_repeat_value(self) -> int:
        """The "Disable Auto-Repeat" box's variable: 1 when checked, 0 if not (stored on the key as is)."""
        ...


class ColorPicker(Protocol):
    """A colour dialog (Tk: ``askcolor``)."""

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        """Colour picker opened on ``initial``; None when cancelled."""
        ...


@dataclass(frozen=True)
class KeyConfigPorts:
    """Everything the key config talks to besides the session state.

    ``redraw_keys`` redraws the key grid for a profile index, ``renumber_keys``
    renumbers the selected profile's keys and ``reselect_key`` clicks the
    selected key again (which refreshes the Key Config and Scripts frames).
    """

    view: KeyConfigView
    profiles: ProfileSelection
    dialogs: ColorPicker
    redraw_keys: Callable[[int], object]
    renumber_keys: Callable[[], object]
    reselect_key: Callable[[], object]
