"""Ports the GUI flows talk through: dialogs, the status line, the key grid and the device layer.

Step 7.6 moved Connect into ``connect_flow``. Its functions take the session
state (``session.Session``) and one ``ConnectPorts`` record. Step 7.7 did the
same for Save, import and the export's temp save (``save_flow`` over
``SavePorts``) and for the firmware gate (``fw_gate`` over ``FwGatePorts``).
Step 7.9b added the profile-list edits (``profile_list_flow`` over
``ProfileListPorts``), step 7.9c the script editor (``script_editor_flow`` over
``ScriptEditorPorts``), step 7.9d the key config (``key_config_flow`` over
``KeyConfigPorts``), step 7.9e the key grid and the refreshes that span the
frames (``key_grid_flow`` over ``KeyGridPorts``). The core process (and, for
Connect, Save and the firmware gate, the CLI ``push``) builds each record from
its editor state, dialog bridge and device modules on every call; tests pass
fakes. Nothing here imports a UI toolkit.
"""

import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any, Protocol

from dpconfig.adapters.disk_files import DiskFiles
from dpconfig.adapters.profile_store import LoadedTree, SaveHooks, SaveTarget
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.model_fit import FolderSign
from dpconfig.domain.profile_codec import Rgb
from dpconfig.domain.save_scope import SaveScope
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer.update_label import UpdateLabel
from dpconfig.service_layer.worker import FileJob


if TYPE_CHECKING:  # save_changes imports this module (through profile_delete_confirm)
    from dpconfig.service_layer.save_changes import SaveChanges


__all__ = [
    'GRID_ERRORS',
    'Buttons',
    'ChoiceUnansweredError',
    'ColorPicker',
    'ConnectDeps',
    'ConnectPorts',
    'DeviceInfo',
    'Dialogs',
    'FwGatePorts',
    'GridView',
    'KeyConfigPorts',
    'KeyConfigView',
    'KeyGridPorts',
    'KeyGridView',
    'KeyNameLimit',
    'KeyPanelView',
    'LoadTree',
    'OkCancelDialogs',
    'ProfileDialogs',
    'ProfileListPorts',
    'ProfileListView',
    'ProfileLook',
    'ProfilePanelView',
    'ProfileSelection',
    'SaveDeps',
    'SaveDialogs',
    'SavePorts',
    'ScriptEditorPorts',
    'ScriptEditorView',
    'ScriptPanelView',
    'SessionView',
    'SlotBox',
    'StatusLine',
    'UpdateLabelView',
]

DeviceInfo = Mapping[str, Any]


class ChoiceUnansweredError(Exception):
    """A question where No is a choice that goes on got no answer: the UI is gone (core process only).

    A dialog port raises it instead of answering, since neither answer is safe: in Connect's model
    questions (``askyesno``, where No picks the duckyPad 2020) and Save's stale key file question
    (where No keeps the old files and goes on writing). Connect and Open folder then load nothing and
    keep the previous target (B6); Save cancels before any device write (D17).
    """


@dataclass(frozen=True)
class Buttons:
    """What a question's buttons say (F18 R7): ``yes`` does the action, ``no`` declines it.

    ``yes`` is the Yes or OK button (the one button of a message), ``no`` the No or Cancel button.
    ``danger``: ``yes`` deletes or discards data. A UI without buttons (the CLI) ignores them.
    """

    yes: str
    no: str | None = None
    danger: bool = False


class Dialogs(Protocol):
    """The modal questions and messages a flow asks, and its file and folder pickers.

    ``buttons`` names what each answer does; None leaves the UI's Yes and No (OK and Cancel).
    """

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None) -> bool:
        """Yes/No question; True for Yes."""
        ...

    def askokcancel(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> bool:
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

    def askyesno_warning(self, title: str, message: str, *, buttons: Buttons | None = None) -> bool:
        """Yes/No question with the warning icon; No is the default button, so Enter answers No."""
        ...


class StatusLine(Protocol):
    """The root-folder status text under the Connect button."""

    def set(self, text: str, /) -> None:
        """Show ``text``."""
        ...

    def get(self) -> str:
        """The text shown now."""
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
        """Show the rotary-encoder and expansion panels and every onboard slot (a Pro or an unknown model)."""
        ...

    def hide_relf(self) -> None:
        """Show the 2020 stand-ins for the encoder and expansion panels and only the 2020's onboard slots (B13)."""
        ...

    def select_first_profile(self) -> None:
        """Select the first row of the profile list."""
        ...


class LoadTree(Protocol):
    """Reads the profile tree under a folder (``profile_store.load_tree``)."""

    def __call__(self, root_path: str, *, is_dir_for_dp24: bool) -> LoadedTree:
        """The loaded tree; raises ``ProfileLoadError``."""
        ...


@dataclass(frozen=True)
class ConnectDeps:
    """The device layer, tree loader, settings and unsaved-changes check Connect calls."""

    platform: str
    scan: Callable[[], Sequence[DeviceInfo] | None]
    pick: Callable[[Sequence[DeviceInfo]], int]
    fw_compatible: Callable[[DeviceInfo], bool]
    wait_for_start: Callable[[DeviceInfo, ProgressCallback | None], object]
    sync_rtc: Callable[[bytes], object]
    sleep: Callable[[float], object]
    msc_drive: Callable[[DeviceInfo], str | None]
    dump_sd: Callable[[bytes, str, str, ProgressCallback | None], bool]
    progress: ProgressCallback | None
    hid_dump_path: str
    backup_path: str
    open_mac_linux_instruction: Callable[[], object]
    load_tree: LoadTree
    folder_model: Callable[[str], FolderSign | None]  # the model a folder says it is for (F18 R7, dpc-7yv), or None
    has_unsaved_changes: Callable[[], bool]
    open_failed_hint: str | None = None  # a UI that has it shows it when the scan cannot open a duckyPad (F6)


# What showing the first profile may raise without failing the load (step 7.6 decision).
GRID_ERRORS: tuple[type[Exception], ...] = (LookupError, TypeError, ValueError)


@dataclass(frozen=True)
class ConnectPorts:
    """Everything Connect talks to besides the session state."""

    dialogs: Dialogs
    status: StatusLine
    grid: GridView
    deps: ConnectDeps


class SaveDialogs(Dialogs, Protocol):
    """The dialogs Save and import ask besides ``Dialogs``."""

    def showwarning(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> object:
        """Warning message."""
        ...

    def askopenfilename(self, title: str) -> str:
        """File picker; '' when cancelled."""
        ...


def _no_step(step: str, /) -> None:
    del step


@dataclass(frozen=True)
class SaveDeps:
    """The folders, device layer, sync and tree and zip storage Save and import call.

    ``file_job`` runs the flow's own file checks, so ``offload`` can put them on the worker (B11).
    ``read_files(folder)`` lists its profile files, to find what changed on disk outside the app (dpc-267).
    ``prune_backups(backup_path, in_use_paths)`` deletes old backups after a successful Save (F10).
    ``show_profile(device_info, name)`` waits for the rebooted duckyPad and switches it to profile ``name`` (F13).
    ``clock`` gives the seconds Save logs per step (F16, ``step_timer``); ``step_started(step)`` hears each such
    step's name as it starts, so a UI can show Save's progress (F18 R9).
    ``preview(changes)``, when given, sees what the final plan changes on the target, after the last question and
    before the device backup; False cancels Save (F21). None asks nothing, as the CLI ``push`` does.
    """

    backup_path: str
    hid_dump_path: str
    temp_dir_path: str
    msc_drive: Callable[[DeviceInfo], str | None]
    eject: Callable[[str], object]
    sw_reset: Callable[[dict], object]
    linked_profiles: Callable[[str], Sequence[str]]
    linked_files: Callable[[str, SaveScope], Sequence[str]]
    plan_sync: Callable[[str, str, frozenset[str]], SyncPlan]
    read_files: Callable[[str], DiskFiles]
    apply_sync: Callable[[SyncPlan, DuckyPadDevice, ProgressCallback | None], object]
    refresh_hid_mirror: Callable[[str, str, frozenset[str]], object]
    progress: ProgressCallback | None
    now: Callable[[], datetime]
    write_tree: Callable[[Sequence[dp_profile], dp_global_settings, SaveTarget, SaveHooks], object]
    backup_dir_name: Callable[[int, datetime], str]
    free_backup_path: Callable[[str], str]
    back_up_tree: Callable[[str, str, str], object]
    import_zip: Callable[[str, str, int], dp_profile]
    prune_backups: Callable[[str, Sequence[str]], object]
    file_job: FileJob
    show_profile: Callable[[dict, str], object]
    clock: Callable[[], float] = time.monotonic
    step_started: Callable[[str], object] = _no_step
    preview: 'Callable[[SaveChanges], bool] | None' = None


@dataclass(frozen=True)
class SavePorts:
    """Everything Save, import and the export's temp save talk to besides the session state."""

    dialogs: SaveDialogs
    status: StatusLine
    grid: GridView
    deps: SaveDeps


class OkCancelDialogs(Protocol):
    """The one question the firmware gate asks."""

    def askokcancel(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> bool:
        """OK/Cancel question; True for OK."""
        ...


class UpdateLabelView(Protocol):
    """An update label the flows show text on; the UI decides how a clickable one looks."""

    def show(self, style: UpdateLabel) -> object:
        """Show ``style``."""
        ...


@dataclass(frozen=True)
class FwGatePorts:
    """What Connect's firmware gate and the firmware update label talk to."""

    dialogs: OkCancelDialogs
    label: UpdateLabelView
    open_url: Callable[[str], object]
    app_update_click: Callable[[], object]
    fw_status: Callable[[DeviceInfo], int]


class ProfileListView(Protocol):
    """The Profiles frame as the profile-list flow sees it: the listbox selection and the option boxes."""

    def selection(self) -> tuple[int, ...]:
        """The selected rows; empty when none is selected."""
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

    def askyesno_warning(self, title: str, message: str, *, buttons: Buttons | None = None) -> bool:
        """Yes/No question with the warning icon; No is the default button, so Enter answers No."""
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
        """The selected rows; empty when none is selected."""
        ...


class ScriptEditorView(Protocol):
    """The Scripts frame as the script-editor flow sees it: the tab, the script box and the syntax label."""

    def on_release(self) -> bool:
        """Whether the On Release tab is chosen (the radios' variable is 1)."""
        ...

    def text(self) -> str:
        """The script box's whole text, always ending with one extra line break."""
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
    clock: Callable[[], float]


class KeyConfigView(Protocol):
    """The Key Config frame as the key-config flow sees it: the name box and the three option boxes."""

    def name_text(self) -> str:
        """The key name box's whole text, always ending with one extra line break."""
        ...

    def custom_color_checked(self) -> bool:
        """Whether "Custom Key Color" is checked."""
        ...

    def allow_abort_value(self) -> int:
        """The "Press Any Key to Abort" box's variable: 1 when checked, 0 if not."""
        ...

    def dont_repeat_value(self) -> int:
        """The "Disable Auto-Repeat" box's variable: 1 when checked, 0 if not."""
        ...


class ColorPicker(Protocol):
    """A colour dialog."""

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


class KeyNameLimit(Enum):
    """Which key-name limit the Key Config label shows: Pro portrait, Pro landscape or duckyPad 2020."""

    PORTRAIT = 'portrait'
    LANDSCAPE = 'landscape'
    DP20 = 'dp20'


@dataclass(frozen=True)
class SlotBox:
    """A key slot's area on the screen, in root coordinates."""

    left: int
    right: int
    top: int
    bottom: int


@dataclass(frozen=True)
class ProfileLook:
    """What the Profiles frame shows for the selected profile: two colours (``#rrggbb``) and two boxes."""

    bg_color: str
    kd_checked: bool
    kd_color: str
    dim_unused: bool


class KeyGridView(Protocol):
    """The key slots (onboard, rotary encoder, spare, expansion: ``key_slots.SLOT_ORDER``), Rotate and the module name."""

    def reset_relief(self) -> None:
        """Give every slot the plain look: a solid border of 1."""
        ...

    def press(self, slot: int, border: int) -> None:
        """Show ``slot`` sunken with a border of ``border``."""
        ...

    def place_keys(self, *, landscape: bool) -> None:
        """Place the 20 onboard slots in the portrait or the landscape grid."""
        ...

    def hide_keys(self, slots: Sequence[int]) -> None:
        """Take the onboard ``slots`` out of the grid (B13: the slots a duckyPad 2020 does not have)."""
        ...

    def draw(self, slot: int, *, text: str, background: str, foreground: str | None = None) -> None:
        """Set a slot's background and text, and its text colour unless ``foreground`` is None."""
        ...

    def mark_target(self, slot: int, text: str) -> None:
        """Show ``slot`` as a drag's drop target: ``text`` in black on white, a border of 4."""
        ...

    def slot_boxes(self) -> Iterable[SlotBox]:
        """Each slot's area, in slot order; measured lazily, so a search can stop early."""
        ...

    def landscape_checked(self) -> bool:
        """Whether Rotate is checked."""
        ...

    def show_landscape(self, *, checked: bool) -> None:
        """Check or uncheck Rotate."""
        ...

    def show_module(self, text: str) -> None:
        """Show ``text`` as the expansion module's name."""
        ...

    def hide_channels(self) -> None:
        """Take every expansion slot out of its frame and give it the plain look."""
        ...

    def place_channels(self, first_slot: int) -> None:
        """Place the 8 expansion slots from ``first_slot`` on as channels 1 to 8."""
        ...


class ProfilePanelView(Protocol):
    """The Profiles frame as a profile refresh sees it."""

    def selection(self) -> tuple[int, ...]:
        """The selected rows; empty when none is selected."""
        ...

    def show_names(self, names: Sequence[str]) -> None:
        """Show ``names`` as the list's rows."""
        ...

    def show_profile(self, look: ProfileLook) -> None:
        """Show the background swatch, the list, the key-down box and swatch, and "Dim Unused Keys"."""
        ...

    def show_halfsteps(self, *, upper: bool, lower: bool) -> None:
        """Check or uncheck the two half-step boxes."""
        ...

    def paint_swatches(self, color: str) -> None:
        """Paint the background and the key-down swatch ``color``."""
        ...

    def hide_list(self) -> None:
        """Take the profile list off the frame (a refresh with a selection puts it back)."""
        ...


class KeyPanelView(Protocol):
    """The Key Config widgets a key click and a refresh drive."""

    def enable_name(self) -> None:
        """Let the user type in the key name box."""
        ...

    def disable_name(self) -> None:
        """Stop typing in the key name box (a disabled box also ignores ``clear_name``)."""
        ...

    def clear_name(self) -> None:
        """Empty the key name box."""
        ...

    def show_name(self, text: str) -> None:
        """Insert ``text`` at the start of the key name box."""
        ...

    def show_name_limit(self, limit: KeyNameLimit) -> None:
        """Show the key-name limit of the layout or model."""
        ...

    def show_key_color(self, color: str) -> None:
        """Paint the key colour swatch ``color``."""
        ...

    def clear_options(self) -> None:
        """Uncheck "Custom Key Color", then disable it and the abort and no-repeat boxes."""
        ...

    def enable_options(self) -> None:
        """Enable "Custom Key Color" and the abort and no-repeat boxes."""
        ...

    def show_options(self, *, custom_color: bool, color: str, allow_abort: bool, dont_repeat: bool) -> None:
        """Check "Custom Key Color", paint the swatch ``color``, then check the abort and no-repeat boxes."""
        ...


class ScriptPanelView(Protocol):
    """The Scripts frame, its tabs and the "Select a key" hint, as a key click and a refresh drive them."""

    def on_release(self) -> bool:
        """Whether the On Release tab is chosen."""
        ...

    def choose_press_tab(self) -> None:
        """Choose the On Press tab (its variable only; no tab handler runs)."""
        ...

    def show_scripts(self) -> None:
        """Show the Scripts frame instead of the hint."""
        ...

    def hide_scripts(self) -> None:
        """Show the hint instead of the Scripts frame."""
        ...

    def show_text(self, text: str) -> None:
        """Clear the script box, then insert ``text`` at its start."""
        ...

    def clear_text(self) -> None:
        """Empty the script box."""
        ...

    def mark_release_tab(self, *, has_script: bool) -> None:
        """Colour the On Release tab: the success colour when the key has a release script, the text colour if not."""
        ...

    def clear_status(self) -> None:
        """Empty the syntax label (in the success colour)."""
        ...


class SessionView(Protocol):
    """The edit controls a reset disables."""

    def disable_controls(self) -> None:
        """Disable the profile buttons, Save, the four profile boxes, Rotate, Remove Key and the key name box."""
        ...

    def disable_transfer(self) -> None:
        """Disable Import and Export."""
        ...


@dataclass(frozen=True)
class KeyGridPorts:
    """Everything the key grid and the refreshes that span the frames talk to besides the session state.

    ``check_syntax`` re-checks the shown script, ``scale`` is the UI scale and
    ``default_color`` the default button colour (an unset swatch, a dimmed key).
    """

    grid: KeyGridView
    profiles: ProfilePanelView
    keys: KeyPanelView
    scripts: ScriptPanelView
    session: SessionView
    check_syntax: Callable[[], object]
    scale: float
    default_color: str
