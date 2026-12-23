"""The core's editor commands (F2 phase 3): the four editor flows and the header check, driven by ``protocol`` edits.

Each handler runs on the core's flow thread and calls a flow function
(``profile_list_flow``, ``key_grid_flow``, ``key_config_flow``,
``script_editor_flow``, ``header_check``), with ports built per call over a
``CommandView`` (``editor_view``) that answers with the value the command carries.

``EditorView`` (``editor_view``) is the editor's state the core keeps for the UI;
``state_fields`` (``editor_state``) turns it and ``AppState`` into the editor part
of ``protocol.State``. Both are re-exported here.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from dpconfig.adapters.console_log import console
from dpconfig.domain.dp_constants import is_rotary_encoder_button
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.key_clip import KeyClip, KeyClipError, copy_key
from dpconfig.domain.profile_codec import Rgb
from dpconfig.entrypoints.core_process import key_clipboard
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs
from dpconfig.entrypoints.core_process.editor_state import EditorFields, state_fields
from dpconfig.entrypoints.core_process.editor_view import NO_INPUT, CommandInput, CommandView, EditorView, selected_row
from dpconfig.entrypoints.core_process.history import LABELS, NEW_KEY_LABEL, Snapshot, Step, Where, text_slot
from dpconfig.entrypoints.core_process.protocol import (
    CheckScript,
    CopyKey,
    DuplicateKey,
    DuplicateProfile,
    EditorCheck,
    FlushEdit,
    MoveKey,
    MoveProfile,
    MoveProfileTo,
    NewProfile,
    PasteKey,
    Record,
    Redo,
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
    StoreHeader,
    StoreScript,
    TurnPage,
    Undo,
)
from dpconfig.service_layer import header_check, key_config_flow, key_grid_flow, profile_list_flow, script_editor_flow
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.model_snapshot import take_snapshot
from dpconfig.service_layer.ui_ports import KeyConfigPorts, KeyGridPorts, ProfileListPorts, ScriptEditorPorts


__all__ = [
    'NOTHING_TO_EDIT_TEXT',
    'NOTHING_TO_REDO_TEXT',
    'NOTHING_TO_UNDO_TEXT',
    'NO_EMPTY_SLOT_TEXT',
    'NO_PROFILE_TEXT',
    'STALE_TEXT',
    'CommandCancelledError',
    'Editor',
    'EditorFields',
    'EditorView',
    'InvalidCommandError',
    'state_fields',
]

NO_PROFILE_TEXT = 'no profile is selected'
NOTHING_TO_EDIT_TEXT = 'Nothing to edit yet: open a profile folder or connect a duckyPad first.'
NOTHING_TO_UNDO_TEXT = 'nothing to undo'
NOTHING_TO_REDO_TEXT = 'nothing to redo'
NO_EMPTY_SLOT_TEXT = 'no empty key slot to duplicate into'
STALE_TEXT = 'the text was typed for another profile, key or tab; send it before changing the selection'
_NO_COLOR = ''  # the default button colour: the core draws nothing


class InvalidCommandError(Exception):
    """An edit that does not fit the state: nothing is editable, or the profile or slot does not exist."""


class CommandCancelledError(Exception):
    """The user chose not to go on (No to the close question); the command changed nothing."""


def _rgb(color: str) -> Rgb:
    """``#rrggbb`` (checked by ``protocol.HexColor``) as an RGB tuple."""
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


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
            Undo: self._undo,
            Redo: self._redo,
            CopyKey: self._copy_key,
            PasteKey: self._paste_key,
            DuplicateKey: self._duplicate_key,
            SetKeyColor: self._set_key_color,
            SetKeyCustomColor: self._set_key_custom_color,
            SetAllowAbort: self._set_allow_abort,
            SetDontRepeat: self._set_dont_repeat,
            SelectTab: self._select_tab,
            StoreScript: self._store_script,
            CheckScript: self._check_script,
            StoreHeader: self._store_header,
        }
        return {command: self.guarded(handler) for command, handler in handlers.items()}

    def run_flushed(self, edits: Sequence[FlushEdit]) -> None:
        """Run the UI's pending text edits (``Flushed``) as their commands would run; drop one that is ``invalid``."""
        handlers = self.handlers()
        for edit in edits:
            _run_flushed_edit(handlers[type(edit)], edit)

    def recheck(self) -> None:
        """Check the shown script unless its listing was checked last (the idle check)."""
        self._check_syntax()

    def guarded(self, handler: Callable[[Any], object]) -> Callable[[Any], object]:
        """``handler``, refused while the edit controls are off (they are off until a load).

        An edit that can change the model (``history.LABELS``) is recorded for ``undo`` when it did.
        """

        def run(command: Record) -> object:
            if not self.view.editable:
                raise InvalidCommandError(NOTHING_TO_EDIT_TEXT)
            label = LABELS.get(type(command))
            if label is None:
                return handler(command)
            return self._recorded(handler, command, label)

        return run

    def _recorded(self, handler: Callable[[Any], object], command: Record, label: str) -> object:
        """Run ``handler`` and keep the model before it as an undo step when the model changed."""
        session = self.app.session
        history = self.view.history
        history.follow(session.profiles)
        slot = text_slot(command)
        before_model = take_snapshot(session.profiles, session.settings)
        where = self._where()
        if isinstance(command, MoveKey):
            where = replace(where, slot=command.source)  # an undo shows the moved key back in its place
        before = None if history.joins(slot) else Snapshot.take(session.profiles, where)
        made = slot is not None and self._empty(*slot)
        result = handler(command)
        if self.app.session is session:
            step = Step(label=NEW_KEY_LABEL if made else label, before=before, after=self._where(), text_slot=slot)
            history.record(step, before=before_model, after=take_snapshot(session.profiles, session.settings))
        return result

    def _empty(self, row: int, slot: int) -> bool:
        profiles = self.app.session.profiles
        return (
            0 <= row < len(profiles) and 0 <= slot < len(profiles[row].keylist) and profiles[row].keylist[slot] is None
        )

    def _where(self) -> Where:
        return Where(row=self.view.profile, slot=self.app.selected_key, tab=self.view.tab, page=self.app.expansion_page)

    def _undo(self, command: Undo) -> None:
        """Put the model back as it was before the last edit and select where that edit was."""
        del command
        history = self.view.history
        history.follow(self.app.session.profiles)
        step = history.pop_undo()
        if step is None or step.before is None:
            raise InvalidCommandError(NOTHING_TO_UNDO_TEXT)
        now = Snapshot(profiles=tuple(self.app.session.profiles), where=step.after)
        history.push_redo(Step(label=step.label, before=now, after=step.before.where, text_slot=None))
        where = step.before.where
        if where.slot is None and where.row == step.after.row:
            where = replace(where, slot=step.after.slot)  # no key was selected: show the edited one
        self._restore(replace(step.before, where=where))

    def _redo(self, command: Redo) -> None:
        """Do the last undone edit again and select where it was."""
        del command
        history = self.view.history
        history.follow(self.app.session.profiles)
        step = history.pop_redo()
        if step is None or step.before is None:
            raise InvalidCommandError(NOTHING_TO_REDO_TEXT)
        now = Snapshot(profiles=tuple(self.app.session.profiles), where=step.after)
        history.push_undo(Step(label=step.label, before=now, after=step.before.where, text_slot=None))
        self._restore(step.before)

    def _restore(self, snapshot: Snapshot) -> None:
        """The profiles of ``snapshot`` (owned by nobody else now) become the model; its selection is shown."""
        profiles = self.app.session.profiles
        profiles[:] = list(snapshot.profiles)
        where = snapshot.where
        row = where.row if where.row is not None and where.row < len(profiles) else None
        if row is None and profiles:
            row = 0
        self.view.profile = row
        ports = self.grid_ports()
        key_grid_flow.select_profile(self.app, ports)
        if row is None:
            return
        if where.page:
            self.app.expansion_page = where.page
            key_grid_flow.show_page(self.app, ports)
        if where.slot is not None and where.slot in key_grid_flow.shown_slots(self.app):
            key_grid_flow.click_key(self.app, ports, where.slot)
            if where.tab is ScriptTab.RELEASE and profiles[row].keylist[where.slot] is not None:
                self._select_tab(SelectTab(tab='release'))

    # --- the ports, built per call ----------------------------------------------

    def _ui(self, given: CommandInput = NO_INPUT) -> CommandView:
        return CommandView(self.view, self.app, self._dialogs, given)

    def grid_ports(self, given: CommandInput = NO_INPUT) -> KeyGridPorts:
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

    def profile_ports(self, given: CommandInput = NO_INPUT) -> ProfileListPorts:
        ui = self._ui(given)
        return ProfileListPorts(
            view=ui,
            dialogs=ui,
            refresh=lambda: key_grid_flow.refresh_profile(self.app, self.grid_ports()),
            clear_keys=lambda: key_grid_flow.clear_keys(self.app, self.grid_ports()),
        )

    def _key_ports(self, given: CommandInput = NO_INPUT) -> KeyConfigPorts:
        ui = self._ui(given)
        return KeyConfigPorts(
            view=ui,
            profiles=ui,
            dialogs=ui,
            redraw_keys=lambda index: key_grid_flow.redraw_keys(self.app, self.grid_ports(), index),
            renumber_keys=lambda: key_grid_flow.renumber_keys(self.app, self.grid_ports()),
            reselect_key=self._reselect_key,
        )

    def _script_ports(self, given: CommandInput = NO_INPUT) -> ScriptEditorPorts:
        ui = self._ui(given)
        return ScriptEditorPorts(view=ui, profiles=ui, clock=time.time)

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
        selection = selected_row(self.app, self.view)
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
            flow(self.app, self.profile_ports(CommandInput(text=command.new_name)))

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
        profile_list_flow.pick_bg_color(self.app, self.profile_ports(CommandInput(color=_rgb(command.color))))

    def _set_keydown_color(self, command: SetKeydownColor) -> None:
        profile = self.selected_profile()
        checked = profile is not None and profile.kd_color is not None  # the box shows the model
        profile_list_flow.pick_kd_color(
            self.app, self.profile_ports(CommandInput(color=_rgb(command.color), checked=checked))
        )

    def _set_keydown_color_enabled(self, command: SetKeydownColorEnabled) -> None:
        profile_list_flow.set_kd_color_enabled(self.app, self.profile_ports(CommandInput(checked=command.enabled)))

    def _set_dim_unused(self, command: SetDimUnused) -> None:
        profile_list_flow.set_dim_unused(self.app, self.profile_ports(CommandInput(checked=command.value)))

    def _set_halfstep(self, command: SetHalfstep) -> None:
        given = CommandInput(halfstep=(command.upper, command.lower))
        profile_list_flow.set_halfstep(self.app, self.profile_ports(given))

    def _set_landscape(self, command: SetLandscape) -> None:
        key_grid_flow.rotate(self.app, self.grid_ports(CommandInput(checked=command.value)))

    # --- the key grid -----------------------------------------------------------

    def _select_key(self, command: SelectKey) -> None:
        key_grid_flow.click_key(self.app, self.grid_ports(), self._slot(command.slot))

    def _move_key(self, command: MoveKey) -> None:
        """A drag: the key in ``source`` swaps with ``destination``'s and the destination is selected."""
        self._drag(self._slot(command.source), self._slot(command.destination))

    def _drag(self, source: int, destination: int) -> None:
        ports = self.grid_ports(CommandInput(destination=destination))
        key_grid_flow.start_drag(self.app, ports, source, 0, 0)
        key_grid_flow.release_drag(self.app, ports)

    def _turn_page(self, command: TurnPage) -> None:
        turn = key_grid_flow.next_page if command.direction == 'next' else key_grid_flow.previous_page
        turn(self.app, self.grid_ports())

    # --- the key config ---------------------------------------------------------

    def _typed_for(self, profile: int, slot: int, tab: ScriptTab | None = None) -> None:
        """Refuse a text typed for another selection: it must never land on another key or tab."""
        if (
            selected_row(self.app, self.view) != (profile,)
            or self.app.selected_key != slot
            or (tab is not None and self.view.tab is not tab)
        ):
            raise InvalidCommandError(STALE_TEXT)

    def _rename_key(self, command: RenameKey) -> None:
        self._typed_for(command.profile, command.slot)
        key_config_flow.rename_key(self.app, self._key_ports(CommandInput(text=command.text)))

    def _remove_key(self, command: RemoveKey) -> None:
        """Remove Key; ``undo`` brings it back, scripts included."""
        del command
        key_config_flow.remove_key(self.app, self._key_ports())

    def clip_target(self, slot: int) -> tuple[dp_profile, int]:
        """The selected profile and ``slot`` for a copy or paste; ``invalid`` with no profile or an unshown slot."""
        profile = self.selected_profile()
        if profile is None:
            raise InvalidCommandError(NO_PROFILE_TEXT)
        return profile, self._slot(slot)

    def _copy_key(self, command: CopyKey) -> None:
        """Copy key: the key in the slot goes on the in-app clipboard; the model does not change."""
        profile, slot = self.clip_target(command.slot)
        try:
            key_clipboard.copy_slot(self.app.session, profile, slot)
        except KeyClipError as e:
            raise InvalidCommandError(str(e)) from e

    def _paste_key(self, command: PasteKey) -> None:
        """Paste key: the clipboard's key replaces the slot's and is selected; ``undo`` undoes it."""
        self.paste(command.slot, None)

    def _duplicate_key(self, command: DuplicateKey) -> None:
        """The key in ``slot`` again in the next empty shown slot after it (knobs skipped), selected."""
        profile, slot = self.clip_target(command.slot)
        try:
            clip = copy_key(profile, slot)
        except KeyClipError as e:
            raise InvalidCommandError(str(e)) from e
        shown = sorted(key_grid_flow.shown_slots(self.app))
        free = [s for s in shown if profile.keylist[s] is None and not is_rotary_encoder_button(s)]
        after = [s for s in free if s > slot] or free
        if not after:
            raise InvalidCommandError(NO_EMPTY_SLOT_TEXT)
        self.paste(after[0], clip)

    def paste(self, slot: int, clip: KeyClip | None) -> None:
        """Put ``clip`` (None: the clipboard's key) in ``slot`` of the selected profile and select it.

        Paste key and a snippet's insert (F22d) both come here; ``invalid`` when it cannot be done.
        """
        profile, slot = self.clip_target(slot)
        session = self.app.session
        try:
            if clip is None:
                key_clipboard.paste_slot(session, profile, slot)
            else:
                key_clipboard.paste_clip(session, profile, slot, clip)
        except KeyClipError as e:
            raise InvalidCommandError(str(e)) from e
        key_grid_flow.click_key(self.app, self.grid_ports(), slot)

    def _set_key_color(self, command: SetKeyColor) -> None:
        key_config_flow.pick_key_color(self.app, self._key_ports(CommandInput(color=_rgb(command.color))))

    def _set_key_custom_color(self, command: SetKeyCustomColor) -> None:
        key_config_flow.set_custom_color(self.app, self._key_ports(CommandInput(checked=command.enabled)))

    def _set_allow_abort(self, command: SetAllowAbort) -> None:
        key_config_flow.set_allow_abort(self.app, self._key_ports(CommandInput(checked=command.value)))

    def _set_dont_repeat(self, command: SetDontRepeat) -> None:
        key_config_flow.set_dont_repeat(self.app, self._key_ports(CommandInput(checked=command.value)))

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
        script_editor_flow.store_edit(self.app, self._script_ports(CommandInput(text=command.text)))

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
