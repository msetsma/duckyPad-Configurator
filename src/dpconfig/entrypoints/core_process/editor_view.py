"""The editor's view state and the ``ui_ports`` view the editor flows draw on (F2 phase 3).

``EditorView`` is the editor's state the core keeps for the UI: the selected
profile row, the script tab, whether the edit controls are on, and the last two
syntax checks. The key selection and the expansion page stay in ``AppState``.

Where a flow reads a view port, ``CommandView`` answers with the value the
command carries (``CommandInput``): a name for ``askstring``, a colour for the
picker, a box's state, the text of a text box. The flows take a text box's text
as ending with one line break, so ``CommandView`` adds one to the text it hands
over: the model then holds the form it keeps (``model_snapshot``).

What the core has no window for (a draw, a relief, a swatch) does nothing: the
``State`` after each command is the redraw.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.domain.profile_codec import Rgb
from dpconfig.domain.snippet import Snippet
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs
from dpconfig.entrypoints.core_process.fw_label import DeviceLabel
from dpconfig.entrypoints.core_process.history import History
from dpconfig.entrypoints.core_process.protocol import (
    AppSettings,
    AppUpdate,
    ConnectHint,
    EditorCheck,
    GitView,
    LibraryCopyView,
    ScriptTab,
    StdlibFetch,
)
from dpconfig.service_layer.app_config import DEFAULT_BACKUP_KEEP, DEFAULT_UI_SCALE, default_library_root
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import Buttons, KeyNameLimit, ProfileLook, SlotBox


__all__ = ['NO_INPUT', 'CommandInput', 'CommandView', 'EditorView', 'selected_row']

_TRAILING_LINE_BREAK = '\n'  # a loaded script ends with one; the page sends text without it
_HIT = SlotBox(left=-1, right=1, top=-1, bottom=1)  # holds the point (0, 0)
_MISS = SlotBox(left=0, right=0, top=0, bottom=0)  # holds no point


class EditorView:  # gate: mutable: the editor state the core keeps for the UI; flow thread only
    """The selected profile row, the script tab, the edit controls' state, the last two checks and the two labels.

    ``app_update`` is the app update label, ``stdlib_fetch`` the header editor's "Fetch Latest" button,
    ``fw_label`` the firmware label with the duckyPad it was made for (``fw_label``), ``connect_hint``
    what the last Connect's scan found (``State.connect_hint``).
    ``history`` is the undo and redo of the model edits (``history``); ``settings`` the app settings.
    ``snippets`` is the snippet library as loaded at start and changed since (F22d, ``snippets``).
    ``pad_copies`` is the pad list as F8's commands last read it (``State.pad_copies``).
    """

    __slots__ = (
        'app_update',
        'connect_hint',
        'editable',
        'error_line',
        'fw_label',
        'git',
        'header_check',
        'history',
        'pad_copies',
        'profile',
        'script_check',
        'settings',
        'snippets',
        'stdlib_fetch',
        'tab',
    )

    def __init__(self) -> None:
        self.profile: int | None = None
        self.tab = ScriptTab.PRESS
        self.editable = False
        self.error_line: int | None = None
        self.script_check: EditorCheck | None = None
        self.header_check: EditorCheck | None = None
        self.app_update: AppUpdate | None = None
        self.stdlib_fetch: StdlibFetch | None = None
        self.history = History()
        self.fw_label: DeviceLabel | None = None
        self.connect_hint: ConnectHint | None = None
        self.snippets: tuple[Snippet, ...] = ()
        self.git: GitView | None = None
        self.pad_copies: tuple[LibraryCopyView, ...] = ()
        self.settings = AppSettings(
            backup_keep=DEFAULT_BACKUP_KEEP,
            ui_scale=DEFAULT_UI_SCALE,
            save_preview=True,
            deploy_preview=True,
            library_root=str(default_library_root()),
        )


@dataclass(frozen=True)
class CommandInput:
    """What the UI holds for this command where a flow reads it: the boxes, the text boxes, the dialogs."""

    text: str = ''
    color: Rgb | None = None
    checked: bool = False
    halfstep: tuple[bool, bool] = (False, False)
    destination: int | None = None


NO_INPUT = CommandInput()


def selected_row(app: AppState, view: EditorView) -> tuple[int, ...]:
    """The selected row; a row past the end is not selected."""
    profile = view.profile
    return () if profile is None or profile >= len(app.session.profiles) else (profile,)


class CommandView:
    """Every ``ui_ports`` view and dialog the editor flows use, over ``EditorView`` and one command's ``CommandInput``.

    One object serves all of them: the protocols share their method names with one meaning.
    """

    def __init__(self, view: EditorView, app: AppState, dialogs: BridgeDialogs, given: CommandInput) -> None:
        self._view = view
        self._app = app
        self._dialogs = dialogs
        self._given = given

    # --- the profile list (ProfileListView, ProfilePanelView, ProfileSelection) ---

    def selection(self) -> tuple[int, ...]:
        return selected_row(self._app, self._view)

    def reselect(self, index: int, row_count: int) -> None:
        self._view.profile = index if 0 <= index < row_count else None

    def dim_unused(self) -> bool:
        return self._given.checked

    def halfstep(self) -> tuple[bool, bool]:
        return self._given.halfstep

    def kd_checked(self) -> bool:
        return self._given.checked

    def show_names(self, names: Sequence[str]) -> None:
        del names

    def show_profile(self, look: ProfileLook) -> None:
        del look

    def show_halfsteps(self, *, upper: bool, lower: bool) -> None:
        del upper, lower

    def paint_swatches(self, color: str) -> None:
        del color

    def hide_list(self) -> None:
        """Nothing to hide: ``State.editable`` tells the UI."""

    # --- the dialogs (ProfileDialogs, ColorPicker) ---

    def askstring(self, title: str, prompt: str, initial: str | None = None) -> str | None:
        del title, prompt, initial
        return self._given.text

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        del initial, title
        return self._given.color

    def askyesno_warning(self, title: str, message: str, *, buttons: Buttons | None = None) -> bool:
        return self._dialogs.askyesno_warning(title, message, buttons=buttons)

    def showinfo(self, title: str, message: str) -> object:
        return self._dialogs.showinfo(title, message)

    # --- the script editor (ScriptEditorView, ScriptPanelView) ---

    def on_release(self) -> bool:
        return self._view.tab is ScriptTab.RELEASE

    def text(self) -> str:
        return self._given.text + _TRAILING_LINE_BREAK

    def show_text(self, text: str) -> None:
        del text  # ``state_fields`` reads the shown script from the model

    def clear_text(self) -> None:
        """Nothing to clear."""

    def mark_release_tab(self, *, has_script: bool) -> None:
        del has_script  # ``KeyView.has_release_script``

    def clear_error(self) -> None:
        self._view.error_line = None

    def highlight_error(self, line: int) -> None:
        self._view.error_line = line

    def show_status(self, text: str, *, ok: bool) -> None:
        self._view.script_check = EditorCheck(ok=ok, text=text, line=self._view.error_line)

    def clear_status(self) -> None:
        self._view.script_check = None
        self._view.error_line = None

    def choose_press_tab(self) -> None:
        self._view.tab = ScriptTab.PRESS

    def show_scripts(self) -> None:
        """Nothing to show: ``KeyEditor.exists`` tells the UI."""

    def hide_scripts(self) -> None:
        """Nothing to hide."""

    # --- the key config (KeyConfigView, KeyPanelView) ---

    def name_text(self) -> str:
        return self._given.text + _TRAILING_LINE_BREAK

    def custom_color_checked(self) -> bool:
        return self._given.checked

    def allow_abort_value(self) -> int:
        return int(self._given.checked)

    def dont_repeat_value(self) -> int:
        return int(self._given.checked)

    def enable_name(self) -> None:
        """Nothing to enable."""

    def disable_name(self) -> None:
        """Nothing to disable."""

    def clear_name(self) -> None:
        """Nothing to clear."""

    def show_name(self, text: str) -> None:
        del text

    def show_name_limit(self, limit: KeyNameLimit) -> None:
        del limit  # ``State.key_name_limit``

    def show_key_color(self, color: str) -> None:
        del color

    def clear_options(self) -> None:
        """Nothing to clear."""

    def enable_options(self) -> None:
        """Nothing to enable."""

    def show_options(self, *, custom_color: bool, color: str, allow_abort: bool, dont_repeat: bool) -> None:
        del custom_color, color, allow_abort, dont_repeat

    # --- the key grid (KeyGridView) ---

    def reset_relief(self) -> None:
        """Nothing to draw."""

    def press(self, slot: int, border: int) -> None:
        del slot, border

    def place_keys(self, *, landscape: bool) -> None:
        del landscape

    def hide_keys(self, slots: Sequence[int]) -> None:
        del slots

    def draw(self, slot: int, *, text: str, background: str, foreground: str | None = None) -> None:
        del slot, text, background, foreground

    def mark_target(self, slot: int, text: str) -> None:
        del slot, text

    def slot_boxes(self) -> Iterator[SlotBox]:
        """A drag's pointer is at (0, 0): only the destination's box holds it."""
        for slot in range(SLOT_ORDER.expansion.stop):
            yield _HIT if slot == self._given.destination else _MISS

    def landscape_checked(self) -> bool:
        return self._given.checked

    def show_landscape(self, *, checked: bool) -> None:
        del checked

    def show_module(self, text: str) -> None:
        del text

    def hide_channels(self) -> None:
        """Nothing to hide."""

    def place_channels(self, first_slot: int) -> None:
        del first_slot

    # --- the edit controls (SessionView) ---

    def disable_controls(self) -> None:
        self._view.editable = False

    def disable_transfer(self) -> None:
        """Import and Export follow ``editable``."""
