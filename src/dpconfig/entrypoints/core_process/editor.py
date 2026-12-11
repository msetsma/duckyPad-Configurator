"""The core's editor commands (F2 phase 3): the four editor flows and the header check, driven by ``protocol`` edits.

Each handler runs on the core's flow thread and calls a flow function
(``profile_list_flow``, ``key_grid_flow``, ``key_config_flow``,
``script_editor_flow``, ``header_check``), with ports built per call.
Where a flow reads a view port, ``_View`` answers with
the value the command carries (``_Input``): a name for ``askstring``, a colour
for the picker, a box's state, the text of a text box. The flows take a text
box's text as ending with one line break, so ``_View`` adds one to the text it
hands over: the model then holds the form it keeps (``model_snapshot``).

``EditorView`` is the editor's state the core keeps for the UI: the selected
profile row, the script tab, whether the edit controls are on, and the last two
syntax checks. The key selection and the expansion page stay in ``AppState``.
``state_fields`` turns both into the editor part of ``protocol.State``.

What the core has no window for (a draw, a relief, a swatch) does nothing: the
``State`` after each command is the redraw.
"""

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TypedDict, cast

from dpconfig.adapters.console_log import console
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.domain.profile_codec import Rgb
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.script_text import is_blank_script
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs
from dpconfig.entrypoints.core_process.fw_label import DeviceLabel
from dpconfig.entrypoints.core_process.key_undo import KeyEdit, KeyRemoval, KeySwap, undo_view, undoable
from dpconfig.entrypoints.core_process.protocol import (
    AppSettings,
    AppUpdate,
    CheckScript,
    ConnectHint,
    DuplicateProfile,
    EditorCheck,
    FlushEdit,
    KeyEditor,
    KeyNameLimitKind,
    KeyUndo,
    KeyView,
    MoveKey,
    MoveProfile,
    MoveProfileTo,
    NewProfile,
    ProfileView,
    Record,
    RemoveKey,
    RemoveProfile,
    RenameKey,
    RenameProfile,
    ScriptTab,
    SelectKey,
    SelectProfile,
    SelectTab,
    SetAllowAbort,
    SetDimUnused,
    SetDontRepeat,
    SetHalfstep,
    SetKeyColor,
    SetKeyCustomColor,
    SetKeydownColor,
    SetKeydownColorEnabled,
    SetLandscape,
    SetProfileColor,
    StdlibFetch,
    StoreHeader,
    StoreScript,
    TurnPage,
    UndoKeyEdit,
)
from dpconfig.service_layer import header_check, key_config_flow, key_grid_flow, profile_list_flow, script_editor_flow
from dpconfig.service_layer.app_config import DEFAULT_BACKUP_KEEP, DEFAULT_UI_SCALE
from dpconfig.service_layer.app_state import AppState, has_one_line_labels
from dpconfig.service_layer.script_problems import Imports, key_problems
from dpconfig.service_layer.ui_ports import (
    Buttons,
    KeyConfigPorts,
    KeyGridPorts,
    KeyNameLimit,
    ProfileListPorts,
    ProfileLook,
    ScriptEditorPorts,
    SlotBox,
)
from dpconfig.service_layer.ui_text import key_button_text, rgb_to_hex, script_text_for


__all__ = [
    'NOTHING_TO_EDIT_TEXT',
    'NOTHING_TO_UNDO_TEXT',
    'STALE_TEXT',
    'CommandCancelledError',
    'Editor',
    'EditorFields',
    'EditorView',
    'InvalidCommandError',
    'state_fields',
]

NOTHING_TO_EDIT_TEXT = 'Nothing to edit yet: open a profile folder or connect a duckyPad first.'
NOTHING_TO_UNDO_TEXT = 'nothing to undo: no key swap or Remove key of the shown profile and slots'
STALE_TEXT = 'the text was typed for another profile, key or tab; send it before changing the selection'
_TRAILING_LINE_BREAK = '\n'  # a loaded script ends with one; the page sends text without it
_NO_COLOR = ''  # the default button colour: the core draws nothing
_HIT = SlotBox(left=-1, right=1, top=-1, bottom=1)  # holds the point (0, 0)
_MISS = SlotBox(left=0, right=0, top=0, bottom=0)  # holds no point


class InvalidCommandError(Exception):
    """An edit that does not fit the state: nothing is editable, or the profile or slot does not exist."""


class CommandCancelledError(Exception):
    """The user chose not to go on (No to the close question); the command changed nothing."""


class EditorView:  # gate: mutable: the editor state the core keeps for the UI; flow thread only
    """The selected profile row, the script tab, the edit controls' state, the last two checks and the two labels.

    ``app_update`` is the app update label, ``stdlib_fetch`` the header editor's "Fetch Latest" button,
    ``fw_label`` the firmware label with the duckyPad it was made for (``fw_label``), ``connect_hint``
    what the last Connect's scan found (``State.connect_hint``).
    ``key_undo`` is the last key swap or Remove key (``key_undo``); ``settings`` the app settings.
    """

    __slots__ = (
        'app_update',
        'connect_hint',
        'editable',
        'error_line',
        'fw_label',
        'header_check',
        'key_undo',
        'profile',
        'script_check',
        'settings',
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
        self.key_undo: KeyEdit | None = None
        self.fw_label: DeviceLabel | None = None
        self.connect_hint: ConnectHint | None = None
        self.settings = AppSettings(backup_keep=DEFAULT_BACKUP_KEEP, ui_scale=DEFAULT_UI_SCALE)


@dataclass(frozen=True)
class _Input:
    """What the UI holds for this command where a flow reads it: the boxes, the text boxes, the dialogs."""

    text: str = ''
    color: Rgb | None = None
    checked: bool = False
    halfstep: tuple[bool, bool] = (False, False)
    destination: int | None = None


_NO_INPUT = _Input()


def _rgb(color: str) -> Rgb:
    """``#rrggbb`` (checked by ``protocol.HexColor``) as an RGB tuple."""
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _selection(app: AppState, view: EditorView) -> tuple[int, ...]:
    """The selected row; a row past the end is not selected."""
    profile = view.profile
    return () if profile is None or profile >= len(app.session.profiles) else (profile,)


class _View:
    """Every ``ui_ports`` view and dialog the editor flows use, over ``EditorView`` and one command's ``_Input``.

    One object serves all of them: the protocols share their method names with one meaning.
    """

    def __init__(self, view: EditorView, app: AppState, dialogs: BridgeDialogs, given: _Input) -> None:
        self._view = view
        self._app = app
        self._dialogs = dialogs
        self._given = given

    # --- the profile list (ProfileListView, ProfilePanelView, ProfileSelection) ---

    def selection(self) -> tuple[int, ...]:
        return _selection(self._app, self._view)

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


class Editor:
    """The handlers of the editor commands over one ``AppState``, one ``EditorView`` and the dialog bridge."""

    def __init__(self, app: AppState, view: EditorView, dialogs: BridgeDialogs) -> None:
        self.app = app
        self.view = view
        self._dialogs = dialogs

    def handlers(self) -> Mapping[type[Record], Callable[[Any], object]]:
        handlers: dict[type[Record], Callable[[Any], object]] = {
            SelectProfile: self._select_profile,
            NewProfile: self._named(profile_list_flow.add_profile),
            DuplicateProfile: self._named(profile_list_flow.duplicate_selected),
            RenameProfile: self._named(profile_list_flow.rename_selected),
            RemoveProfile: self._remove_profile,
            MoveProfile: self._move_profile,
            MoveProfileTo: self._move_profile_to,
            SetProfileColor: self._set_profile_color,
            SetKeydownColor: self._set_keydown_color,
            SetKeydownColorEnabled: self._set_keydown_color_enabled,
            SetDimUnused: self._set_dim_unused,
            SetHalfstep: self._set_halfstep,
            SetLandscape: self._set_landscape,
            SelectKey: self._select_key,
            MoveKey: self._move_key,
            TurnPage: self._turn_page,
            RenameKey: self._rename_key,
            RemoveKey: self._remove_key,
            UndoKeyEdit: self._undo_key_edit,
            SetKeyColor: self._set_key_color,
            SetKeyCustomColor: self._set_key_custom_color,
            SetAllowAbort: self._set_allow_abort,
            SetDontRepeat: self._set_dont_repeat,
            SelectTab: self._select_tab,
            StoreScript: self._store_script,
            CheckScript: self._check_script,
            StoreHeader: self._store_header,
        }
        return {command: self._editable(handler) for command, handler in handlers.items()}

    def run_flushed(self, edits: Sequence[FlushEdit]) -> None:
        """Run the UI's pending text edits (``Flushed``) as their commands would run; drop one that is ``invalid``."""
        handlers = self.handlers()
        for edit in edits:
            _run_flushed_edit(handlers[type(edit)], edit)

    def recheck(self) -> None:
        """Check the shown script unless its listing was checked last (the idle check)."""
        self._check_syntax()

    def _editable(self, handler: Callable[[Any], object]) -> Callable[[Any], object]:
        """``handler``, refused while the edit controls are off (they are off until a load).

        After it, a key edit that can no longer be undone is dropped for good (``key_undo``).
        """

        def run(command: Record) -> object:
            if not self.view.editable:
                raise InvalidCommandError(NOTHING_TO_EDIT_TEXT)
            result = handler(command)
            self.view.key_undo = self._undoable()
            return result

        return run

    def _undoable(self) -> KeyEdit | None:
        return undoable(self.view.key_undo, self.selected_profile(), key_grid_flow.shown_slots(self.app))

    # --- the ports, built per call ----------------------------------------------

    def _ui(self, given: _Input = _NO_INPUT) -> _View:
        return _View(self.view, self.app, self._dialogs, given)

    def grid_ports(self, given: _Input = _NO_INPUT) -> KeyGridPorts:
        ui = self._ui(given)
        return KeyGridPorts(
            grid=ui,
            profiles=ui,
            keys=ui,
            scripts=ui,
            session=ui,
            check_syntax=self._check_syntax,
            scale=1.0,
            default_color=_NO_COLOR,
        )

    def profile_ports(self, given: _Input = _NO_INPUT) -> ProfileListPorts:
        ui = self._ui(given)
        return ProfileListPorts(
            view=ui,
            dialogs=ui,
            refresh=lambda: key_grid_flow.refresh_profile(self.app, self.grid_ports()),
            clear_keys=lambda: key_grid_flow.clear_keys(self.app, self.grid_ports()),
        )

    def _key_ports(self, given: _Input = _NO_INPUT) -> KeyConfigPorts:
        ui = self._ui(given)
        return KeyConfigPorts(
            view=ui,
            profiles=ui,
            dialogs=ui,
            redraw_keys=lambda index: key_grid_flow.redraw_keys(self.app, self.grid_ports(), index),
            renumber_keys=lambda: key_grid_flow.renumber_keys(self.app, self.grid_ports()),
            reselect_key=self._reselect_key,
        )

    def _script_ports(self, given: _Input = _NO_INPUT) -> ScriptEditorPorts:
        ui = self._ui(given)
        return ScriptEditorPorts(view=ui, profiles=ui, show_info=self._dialogs.showinfo, clock=time.time)

    def _reselect_key(self) -> None:
        """Click the selected key again; the flows call it only with a key selected."""
        slot = self.app.selected_key
        if slot is None:
            raise TypeError('no key is selected')
        key_grid_flow.click_key(self.app, self.grid_ports(), slot)

    def _check_syntax(self, *, force: bool = False) -> None:
        script_editor_flow.check_syntax(self.app, self._script_ports(), force=force)

    def selected_profile(self) -> dp_profile | None:
        """The profile of the selected row; None when no row is selected."""
        selection = _selection(self.app, self.view)
        return self.app.session.profiles[selection[0]] if selection else None

    def _slot(self, slot: int) -> int:
        """``slot`` when the grid shows it (only those can be clicked), else the command is invalid."""
        if slot not in key_grid_flow.shown_slots(self.app):
            raise InvalidCommandError(f'slot {slot} is not shown')
        return slot

    # --- the profile list -------------------------------------------------------

    def _select_profile(self, command: SelectProfile) -> None:
        if not 0 <= command.index < len(self.app.session.profiles):
            raise InvalidCommandError(f'there is no profile {command.index}')
        self.view.profile = command.index
        key_grid_flow.select_profile(self.app, self.grid_ports())

    def _named(self, flow: Callable[[AppState, ProfileListPorts], object]) -> Callable[[Any], object]:
        """New, Duplicate and Rename: the command's ``new_name`` is the answer to the flow's ``askstring``."""

        def run(command: NewProfile | DuplicateProfile | RenameProfile) -> None:
            flow(self.app, self.profile_ports(_Input(text=command.new_name)))

        return run

    def _remove_profile(self, command: RemoveProfile) -> None:
        """Remove; after removing the last row the new last row is selected (owner decision, PR-7)."""
        del command
        profiles = self.app.session.profiles
        count = len(profiles)
        profile_list_flow.remove_selected(self.app, self.profile_ports())
        if len(profiles) < count and self.view.profile is None and profiles:
            self._select_profile(SelectProfile(index=len(profiles) - 1))

    def _move_profile(self, command: MoveProfile) -> None:
        move = profile_list_flow.shift_up if command.direction == 'up' else profile_list_flow.shift_down
        move(self.app, self.profile_ports())

    def _move_profile_to(self, command: MoveProfileTo) -> None:
        """Select ``source``, then shift it one row at a time until it reaches ``target``."""
        count = len(self.app.session.profiles)
        for row in (command.source, command.target):
            if not 0 <= row < count:
                raise InvalidCommandError(f'there is no profile {row}')
        if self.view.profile != command.source:
            self._select_profile(SelectProfile(index=command.source))
        move = profile_list_flow.shift_up if command.target < command.source else profile_list_flow.shift_down
        for _ in range(abs(command.target - command.source)):
            move(self.app, self.profile_ports())

    def _set_profile_color(self, command: SetProfileColor) -> None:
        profile_list_flow.pick_bg_color(self.app, self.profile_ports(_Input(color=_rgb(command.color))))

    def _set_keydown_color(self, command: SetKeydownColor) -> None:
        profile = self.selected_profile()
        checked = profile is not None and profile.kd_color is not None  # the box shows the model
        profile_list_flow.pick_kd_color(
            self.app, self.profile_ports(_Input(color=_rgb(command.color), checked=checked))
        )

    def _set_keydown_color_enabled(self, command: SetKeydownColorEnabled) -> None:
        profile_list_flow.set_kd_color_enabled(self.app, self.profile_ports(_Input(checked=command.enabled)))

    def _set_dim_unused(self, command: SetDimUnused) -> None:
        profile_list_flow.set_dim_unused(self.app, self.profile_ports(_Input(checked=command.value)))

    def _set_halfstep(self, command: SetHalfstep) -> None:
        given = _Input(halfstep=(command.upper, command.lower))
        profile_list_flow.set_halfstep(self.app, self.profile_ports(given))

    def _set_landscape(self, command: SetLandscape) -> None:
        key_grid_flow.rotate(self.app, self.grid_ports(_Input(checked=command.value)))

    # --- the key grid -----------------------------------------------------------

    def _select_key(self, command: SelectKey) -> None:
        key_grid_flow.click_key(self.app, self.grid_ports(), self._slot(command.slot))

    def _move_key(self, command: MoveKey) -> None:
        """A drag; a key that moved becomes the edit ``undo_key_edit`` undoes."""
        source, destination = self._slot(command.source), self._slot(command.destination)
        profile = self.selected_profile()
        moved = None if profile is None else profile.keylist[source]
        self._drag(source, destination)
        if (
            profile is not None
            and moved is not None
            and source != destination
            and profile.keylist[destination] is moved
        ):
            self.view.key_undo = KeySwap(
                profile=profile,
                source=source,
                destination=destination,
                at_source=cast('dp_key | None', profile.keylist[source]),
                at_destination=moved,
            )

    def _drag(self, source: int, destination: int) -> None:
        ports = self.grid_ports(_Input(destination=destination))
        key_grid_flow.start_drag(self.app, ports, source, 0, 0)
        key_grid_flow.release_drag(self.app, ports)

    def _turn_page(self, command: TurnPage) -> None:
        turn = key_grid_flow.next_page if command.direction == 'next' else key_grid_flow.previous_page
        turn(self.app, self.grid_ports())

    # --- the key config ---------------------------------------------------------

    def _typed_for(self, profile: int, slot: int, tab: ScriptTab | None = None) -> None:
        """Refuse a text typed for another selection: it must never land on another key or tab."""
        if (
            _selection(self.app, self.view) != (profile,)
            or self.app.selected_key != slot
            or (tab is not None and self.view.tab is not tab)
        ):
            raise InvalidCommandError(STALE_TEXT)

    def _rename_key(self, command: RenameKey) -> None:
        self._typed_for(command.profile, command.slot)
        key_config_flow.rename_key(self.app, self._key_ports(_Input(text=command.text)))

    def _remove_key(self, command: RemoveKey) -> None:
        """Remove Key; the removed key, scripts included, becomes the edit ``undo_key_edit`` undoes."""
        del command
        profile, slot = self.selected_profile(), self.app.selected_key
        key = None if profile is None or slot is None else cast('dp_key | None', profile.keylist[slot])
        key_config_flow.remove_key(self.app, self._key_ports())
        if profile is not None and slot is not None and key is not None and profile.keylist[slot] is None:
            self.view.key_undo = KeyRemoval(profile=profile, slot=slot, key=key)

    def _undo_key_edit(self, command: UndoKeyEdit) -> None:
        """Swap the last swap back, or put the removed key back in its slot and select it; one step only."""
        del command
        edit = self._undoable()
        if edit is None:
            raise InvalidCommandError(NOTHING_TO_UNDO_TEXT)
        match edit:
            case KeySwap(source=source, destination=destination):
                self._drag(destination, source)
            case KeyRemoval(profile=profile, slot=slot, key=key):
                profile.keylist[slot] = key
                key_grid_flow.click_key(self.app, self.grid_ports(), slot)
        self.view.key_undo = None

    def _set_key_color(self, command: SetKeyColor) -> None:
        key_config_flow.pick_key_color(self.app, self._key_ports(_Input(color=_rgb(command.color))))

    def _set_key_custom_color(self, command: SetKeyCustomColor) -> None:
        key_config_flow.set_custom_color(self.app, self._key_ports(_Input(checked=command.enabled)))

    def _set_allow_abort(self, command: SetAllowAbort) -> None:
        key_config_flow.set_allow_abort(self.app, self._key_ports(_Input(checked=command.value)))

    def _set_dont_repeat(self, command: SetDontRepeat) -> None:
        key_config_flow.set_dont_repeat(self.app, self._key_ports(_Input(checked=command.value)))

    # --- the script editor and the header ---------------------------------------

    def _select_tab(self, command: SelectTab) -> None:
        """Set the shown tab, then run the tab's handler."""
        self.view.tab = ScriptTab(command.tab)
        show = (
            script_editor_flow.show_release_script if command.tab == 'release' else script_editor_flow.show_press_script
        )
        show(self.app, self._script_ports())

    def _store_script(self, command: StoreScript) -> None:
        self._typed_for(command.profile, command.slot, ScriptTab(command.tab))
        script_editor_flow.store_edit(self.app, self._script_ports(_Input(text=command.text)))

    def _check_script(self, command: CheckScript) -> None:
        self._check_syntax(force=command.force)

    def _store_header(self, command: StoreHeader) -> None:
        report = header_check.store_and_check(self.app.session.settings, command.text)
        self.view.header_check = EditorCheck(ok=report.is_ok, text=report.text, line=report.highlight_line)


def _run_flushed_edit(handler: Callable[[Any], object], edit: FlushEdit) -> None:
    try:
        handler(edit)
    except InvalidCommandError as e:
        console.info('flushed %s dropped: %s', edit.name, e)


# --- the snapshot ---------------------------------------------------------------


def _hex(color: Rgb | None) -> str | None:
    return None if color is None else rgb_to_hex(color)


def _key_view(app: AppState, profile: dp_profile, slot: int, key: dp_key, imports: Imports) -> KeyView:
    face = key_grid_flow.key_face(profile, slot)
    if face is None:
        raise TypeError(f'slot {slot} holds no key')
    return KeyView(
        slot=slot,
        number=get_appropriate_key_index(slot + 1, app.session.device.device_type),
        name=key.name,
        name_line2=key.name_line2,
        label=face.text,
        background=face.background,
        foreground=face.foreground,
        color=_hex(key.color),
        allow_abort=bool(key.allow_abort),
        dont_repeat=bool(key.dont_repeat),
        has_press_script=not is_blank_script(key.script),
        has_release_script=not is_blank_script(key.script_on_release),
        problems=key_problems(key, imports),
    )


def _profile_view(app: AppState, profile: dp_profile) -> ProfileView:
    imports = Imports.of(app.session.settings)
    keys = tuple(
        _key_view(app, profile, slot, cast('dp_key', key), imports)
        for slot, key in enumerate(profile.keylist)
        if key is not None
    )
    return ProfileView(
        name=str(profile.name),
        bg_color=rgb_to_hex(profile.bg_color),
        kd_color=_hex(profile.kd_color),
        dim_unused=bool(profile.dim_unused),
        landscape=bool(profile.is_landscape),
        upper_halfstep=bool(profile.is_upper_re_halfstep),
        lower_halfstep=bool(profile.is_lower_re_halfstep),
        keys=keys,
    )


def _key_editor(app: AppState, view: EditorView, profile: dp_profile) -> KeyEditor | None:
    """The selected slot as the Key Config and Scripts panes show it (``key_grid_flow._show_key``)."""
    slot = app.selected_key
    if slot is None:
        return None
    key = cast('dp_key | None', profile.keylist[slot])
    if key is None:
        return KeyEditor(
            slot=slot, exists=False, name_text='', script='', check=None
        )  # an empty slot has no scripts to show
    line2 = None if has_one_line_labels(app) else key.name_line2
    script = script_text_for(key, on_release=view.tab is ScriptTab.RELEASE)
    return KeyEditor(
        slot=slot, exists=True, name_text=key_button_text(key.name, line2), script=script, check=view.script_check
    )


class EditorFields(TypedDict):
    """The editor's fields of ``protocol.State``."""

    editable: bool
    max_profiles: int
    selected_profile: int | None
    profile: ProfileView | None
    expansion_page: int
    visible_slots: tuple[int, ...]
    key_name_limit: KeyNameLimitKind | None
    selected_key: int | None
    tab: ScriptTab
    key_editor: KeyEditor | None
    key_undo: KeyUndo | None
    user_header: str
    header_check: EditorCheck | None
    app_update: AppUpdate | None
    stdlib_fetch: StdlibFetch | None


def state_fields(app: AppState, view: EditorView) -> EditorFields:
    """The editor's part of ``protocol.State``. Reads the model, so only the flow thread (or the start) calls it."""
    selection = _selection(app, view)
    profile = app.session.profiles[selection[0]] if selection else None
    limit = None
    if profile is not None:
        limit = KeyNameLimitKind(key_grid_flow.key_name_limit(app, landscape=bool(profile.is_landscape)).value)
    return EditorFields(
        editable=view.editable,
        max_profiles=max_profile_count(app.session.device.device_type),
        selected_profile=selection[0] if selection else None,
        profile=None if profile is None else _profile_view(app, profile),
        expansion_page=app.expansion_page,
        visible_slots=tuple(sorted(key_grid_flow.shown_slots(app))),
        key_name_limit=limit,
        selected_key=None
        if profile is None
        else app.selected_key,  # ``AppState`` keeps a stale slot with no profile shown
        tab=view.tab,
        key_editor=None if profile is None else _key_editor(app, view, profile),
        key_undo=undo_view(undoable(view.key_undo, profile, key_grid_flow.shown_slots(app))),
        user_header='\n'.join(app.session.settings.user_header_line_list),
        header_check=view.header_check,
        app_update=view.app_update,
        stdlib_fetch=view.stdlib_fetch,
    )
