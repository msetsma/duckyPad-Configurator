"""The key grid: the encoder frames, Onboard Switches, the expansion frame and the "Select a key" hint (step 7.9e).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
widgets, created in the same order with the same options and places, and the
same ``root.update()`` calls. The grid is built in three calls, where the old
code built it, so the frames between them keep their names: ``build_onboard``
(the two encoder frames, then Onboard Switches with Rotate, the 20 onboard
slots, the 6 encoder slots and their captions, and the 10 spare slots),
``build_key_hint`` (much later, after Import and Export) and
``build_expansion`` (the expansion frame, its page buttons, captions and 32
slots, then its unplaced 2020 stand-in, step 7.11). ``join_key_grid`` puts the 68 slots in ``ui_layout.SLOT_ORDER``, the
GUI's ``key_button_list``, and checks the count after each part with an explicit
``raise``. The slots, Rotate and the page buttons call what ``duckypad_config``
passes in ``KeyGridCallbacks``; the logic lives in the Tk-free
``key_grid_flow``. Nothing here builds a widget at import time.

The Tk adapters ``key_grid_flow`` talks through are here too:
``TkKeyGridView`` (the slots), ``TkProfilePanel`` (the Profiles frame),
``TkKeyPanel`` (the Key Config frame), ``TkScriptPanel`` (the Scripts frame and
the hint) and ``TkSession`` (the edit controls a reset disables and a load
enables), plus ``TkGridView``, the ``ui_ports.GridView`` Connect and Save use.

B13 (fixed in step 7.11): a duckyPad 2020 shows the "None on this duckyPad"
stand-ins for both the encoder and the expansion frame (``hide_encoders``,
``hide_expansion``), and ``TkKeyGridView.hide_keys`` takes the onboard slots it
does not have out of the grid.

B42 kept: the landscape keys and the expansion channels are not scaled (see
``ui_layout``). The Rotate ``IntVar`` is made right before its Checkbutton, so
the snapshots' ``PY_VAR`` name and Checkbutton number stay; the record holds
it, because a ``Variable`` that is garbage collected unsets its Tcl variable.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from tkinter import DISABLED, NORMAL, Button, Checkbutton, IntVar, Label, LabelFrame, Listbox, Misc, Variable
from typing import Any

from app_config import scale_px
from ui_dashboard import Dashboard
from ui_key_config import KEY_NAME_LIMIT_DP20, KEY_NAME_LIMIT_LANDSCAPE, KEY_NAME_LIMIT_PORTRAIT, KeyConfig
from ui_layout import (
    SLOT_ORDER,
    Placement,
    expansion_captions,
    expansion_placements,
    landscape_placements,
    portrait_placements,
    rotary_rows,
)
from ui_ports import KeyNameLimit, ProfileLook, SlotBox
from ui_profiles import Profiles, Toggle, TransferButtons
from ui_script_editor import TkScriptEditorView
from ui_theme import Theme
from ui_widgets import make_slot_label, place_at


__all__ = [
    'KEY_SLOT_FONT',
    'Expansion',
    'KeyGrid',
    'KeyGridCallbacks',
    'Onboard',
    'SlotCountError',
    'TkGridView',
    'TkKeyGridView',
    'TkKeyPanel',
    'TkProfilePanel',
    'TkScriptPanel',
    'TkSession',
    'build_expansion',
    'build_key_hint',
    'build_onboard',
    'check_slot_count',
    'hide_encoders',
    'hide_expansion',
    'join_key_grid',
    'make_key_slot',
    'show_encoders',
    'show_expansion',
]

# Tk receives the old font=(None, 13) as the string 'None 13': an unknown family, so Tk's default family at size 13.
KEY_SLOT_FONT = 'None 13'
_NAME_LIMITS = {
    KeyNameLimit.PORTRAIT: KEY_NAME_LIMIT_PORTRAIT,
    KeyNameLimit.LANDSCAPE: KEY_NAME_LIMIT_LANDSCAPE,
    KeyNameLimit.DP20: KEY_NAME_LIMIT_DP20,
}
# Where an expansion slot of another page goes (scaled; place_forget did not work for the old code).
_PARKED_AT = 999

SlotHandlers = tuple[tuple[str, Callable[[Any], object]], ...]


class SlotCountError(RuntimeError):
    """``key_button_list`` does not end where a section of ``ui_layout.SLOT_ORDER`` ends (startup stops)."""


@dataclass(frozen=True)
class KeyGridCallbacks:
    """What the key grid calls: Rotate, a slot's click and drag, the page buttons and the "duckyPad Pro" link."""

    rotate: Callable[[], object]
    click: Callable[[Any], object]
    drag_start: Callable[[Any], object]
    drag_release: Callable[[Any], object]
    page_minus: Callable[[], object]
    page_plus: Callable[[], object]
    open_dpp: Callable[[Any], object]


@dataclass(frozen=True)
class Onboard:
    """The two encoder frames, Onboard Switches with Rotate, and the first 36 slots (onboard, encoder, spare)."""

    encoders: LabelFrame
    encoders_tease: LabelFrame
    frame: LabelFrame
    rotate: Toggle
    slots: tuple[Label, ...]
    scale: float


@dataclass(frozen=True)
class Expansion:
    """The expansion frame, its page buttons and module name, its 32 slots, and its 2020 stand-in."""

    frame: LabelFrame
    minus_button: Button
    plus_button: Button
    module_label: Label
    slots: tuple[Label, ...]
    tease: LabelFrame
    scale: float


@dataclass(frozen=True)
class KeyGrid:
    """The whole grid: its parts, the hint, the 68 slots in ``SLOT_ORDER`` and the places at the UI scale."""

    onboard: Onboard
    hint: Label
    expansion: Expansion
    slots: tuple[Label, ...]
    portrait: tuple[Placement, ...]
    landscape: tuple[tuple[int, Placement], ...]
    channels: tuple[Placement, ...]
    scale: float


# ---------------------------------------------------------------- build


def check_slot_count(slots: Sequence[Label], section: range) -> None:
    """Stop startup if ``slots`` does not end where ``section`` of the slot order ends."""
    if len(slots) != section.stop:
        raise SlotCountError(f'key_button_list has {len(slots)} slots, expected {section.stop}')


def make_key_slot(parent: Misc, handlers: SlotHandlers, background: str) -> Label:
    """An onboard or encoder slot: a slot label in the key look."""
    slot_label = make_slot_label(parent, handlers)
    slot_label.config(borderwidth=1, background=background, font=KEY_SLOT_FONT)
    return slot_label


def _slot_handlers(callbacks: KeyGridCallbacks) -> SlotHandlers:
    return (
        ('<Button-1>', callbacks.click),
        ('<B1-Motion>', callbacks.drag_start),
        ('<ButtonRelease-1>', callbacks.drag_release),
    )


def _show_encoders(encoders: LabelFrame, tease: LabelFrame, scale: float) -> None:
    encoders.place(x=scale_px(590, scale), y=scale_px(50, scale))
    tease.place_forget()


def show_encoders(onboard: Onboard) -> None:
    """Show the Rotary Encoders frame (a Pro) instead of the "None on this duckyPad" one."""
    _show_encoders(onboard.encoders, onboard.encoders_tease, onboard.scale)


def hide_encoders(onboard: Onboard) -> None:
    """Show the "None on this duckyPad" frame (a 2020) instead of the Rotary Encoders one."""
    onboard.encoders_tease.place(x=scale_px(590, onboard.scale), y=scale_px(50, onboard.scale))
    onboard.encoders.place_forget()


def _fill_tease(tease: LabelFrame, scale: float, theme: Theme, open_dpp: Callable[[Any], object]) -> None:
    """A 2020 stand-in's text and its "Check out duckyPad Pro" link."""
    Label(master=tease, text='None on this duckyPad :(').place(x=scale_px(2, scale), y=scale_px(60, scale))
    link = Label(master=tease, text='Check out duckyPad Pro', fg=theme.link, cursor='hand2')
    link.place(x=scale_px(5, scale), y=scale_px(80, scale))
    link.bind('<Button-1>', open_dpp)


def _place_expansion_frame(frame: LabelFrame, scale: float) -> None:
    frame.place(x=scale_px(590, scale), y=scale_px(260, scale))


def show_expansion(expansion: Expansion) -> None:
    """Show the Expansion Modules frame (a Pro, an unknown model) instead of its 2020 stand-in."""
    _place_expansion_frame(expansion.frame, expansion.scale)
    expansion.tease.place_forget()


def hide_expansion(expansion: Expansion) -> None:
    """Show the 2020 stand-in instead of the Expansion Modules frame (B13, step 7.11)."""
    _place_expansion_frame(expansion.tease, expansion.scale)
    expansion.frame.place_forget()


def _build_encoder_frames(
    root: Misc, scale: float, theme: Theme, open_dpp: Callable[[Any], object]
) -> tuple[LabelFrame, LabelFrame]:
    """The Rotary Encoders frame and its 2020 stand-in with the "Check out duckyPad Pro" link; the first shown."""
    encoders = LabelFrame(root, text='Rotary Encoders', width=scale_px(150, scale), height=scale_px(205, scale))
    tease = LabelFrame(root, text='Rotary Encoders', width=scale_px(150, scale), height=scale_px(205, scale))
    _fill_tease(tease, scale, theme, open_dpp)
    _show_encoders(encoders, tease, scale)
    root.update()
    return encoders, tease


def _build_switches_frame(
    root: Misc, scale: float, left: Misc, rotate: Callable[[], object]
) -> tuple[LabelFrame, Toggle]:
    """Onboard Switches right of ``left`` (the Profiles frame), Rotate and the instruction."""
    frame = LabelFrame(root, text='Onboard Switches', width=scale_px(300, scale), height=scale_px(330, scale))
    frame.place(x=left.winfo_x() + left.winfo_width() + scale_px(10, scale), y=left.winfo_y())
    root.update()
    var = IntVar(master=frame)
    box = Checkbutton(frame, text='Rotate', variable=var, command=rotate, state=DISABLED)
    box.place(x=scale_px(10, scale), y=scale_px(0, scale))
    Label(master=frame, text='Click to edit, drag to rearrange').place(x=scale_px(100, scale), y=scale_px(0, scale))
    root.update()
    return frame, Toggle(var, box)


def _add_rotary_slots(encoders: LabelFrame, scale: float, handlers: SlotHandlers, background: str) -> list[Label]:
    """The 6 encoder slots, each followed by its caption, as before."""
    slots: list[Label] = []
    for row in rotary_rows(scale):
        rotary_slot = make_key_slot(encoders, handlers, background)
        place_at(rotary_slot, row.slot)
        slots.append(rotary_slot)
        place_at(Label(master=encoders, text=row.caption.text), row.caption.place)
    return slots


def build_onboard(root: Misc, scale: float, theme: Theme, left: Misc, callbacks: KeyGridCallbacks) -> Onboard:
    """The encoder frames, then Onboard Switches right of ``left`` with its slots; the encoder slots, the spares."""
    encoders, tease = _build_encoder_frames(root, scale, theme, callbacks.open_dpp)
    frame, rotate = _build_switches_frame(root, scale, left, callbacks.rotate)
    handlers = _slot_handlers(callbacks)
    background = theme.default_button_color
    slots = [make_key_slot(frame, handlers, background) for _ in SLOT_ORDER.grid]
    check_slot_count(slots, SLOT_ORDER.grid)
    slots.extend(_add_rotary_slots(encoders, scale, handlers, background))
    check_slot_count(slots, SLOT_ORDER.rotary)
    # unused, just to pad it out
    slots.extend(Label(master=frame) for _ in SLOT_ORDER.spare)
    check_slot_count(slots, SLOT_ORDER.spare)
    return Onboard(encoders, tease, frame, rotate, tuple(slots), scale)


def build_key_hint(root: Misc, scale: float) -> Label:
    """The "<-- Select a key" hint where the Scripts frame shows."""
    hint = Label(root, text='<-- Select a key')
    hint.place(x=scale_px(800, scale), y=scale_px(200, scale))
    root.update()
    return hint


def build_expansion(root: Misc, scale: float, theme: Theme, callbacks: KeyGridCallbacks) -> Expansion:
    """The Expansion Modules frame: -, +, the module name, the CH1-CH8 captions and the 32 slots (plain look).

    Its 2020 stand-in is made last and not placed (step 7.11), so every older
    widget keeps its Tk name.
    """
    frame = LabelFrame(root, text='Expansion Modules', width=scale_px(150, scale), height=scale_px(263, scale))
    _place_expansion_frame(frame, scale)
    root.update()
    minus_button = Button(frame, text='-', command=callbacks.page_minus, state=NORMAL)
    minus_button.place(
        x=scale_px(10, scale), y=scale_px(0, scale), width=scale_px(25, scale), height=scale_px(22, scale)
    )
    plus_button = Button(frame, text='+', command=callbacks.page_plus, state=NORMAL)
    plus_button.place(
        x=scale_px(110, scale), y=scale_px(0, scale), width=scale_px(25, scale), height=scale_px(22, scale)
    )
    module_label = Label(master=frame)
    module_label.place(x=scale_px(45, scale), y=scale_px(0, scale))
    root.update()
    for caption in expansion_captions(scale):
        place_at(Label(master=frame, text=caption.text), caption.place)
    handlers = _slot_handlers(callbacks)
    slots = tuple(make_slot_label(frame, handlers) for _ in SLOT_ORDER.expansion)
    tease = LabelFrame(root, text='Expansion Modules', width=scale_px(150, scale), height=scale_px(263, scale))
    _fill_tease(tease, scale, theme, callbacks.open_dpp)
    return Expansion(frame, minus_button, plus_button, module_label, slots, tease, scale)


def join_key_grid(onboard: Onboard, hint: Label, expansion: Expansion) -> KeyGrid:
    """The grid with its 68 slots in ``SLOT_ORDER`` (the count checked) and its places at the UI scale."""
    slots = (*onboard.slots, *expansion.slots)
    check_slot_count(slots, SLOT_ORDER.expansion)
    scale = onboard.scale
    return KeyGrid(
        onboard=onboard,
        hint=hint,
        expansion=expansion,
        slots=slots,
        portrait=portrait_placements(scale),
        landscape=landscape_placements(scale),  # B42: key size not scaled
        channels=expansion_placements(scale),  # B42: channel size not scaled
        scale=scale,
    )


# ---------------------------------------------------------------- adapters


@dataclass(frozen=True)
class TkKeyGridView:
    """``ui_ports.KeyGridView`` over the built grid."""

    grid: KeyGrid

    def reset_relief(self) -> None:
        """Every slot: a solid border of 1."""
        for item in self.grid.slots:
            item.config(borderwidth=1, relief='solid')

    def press(self, slot: int, border: int) -> None:
        """``slot`` sunken, with a border of ``border``."""
        self.grid.slots[slot].config(borderwidth=border, relief='sunken')

    def place_keys(self, *, landscape: bool) -> None:
        """The 20 onboard slots in the landscape or the portrait grid."""
        if landscape:
            for slot, spot in self.grid.landscape:
                place_at(self.grid.slots[slot], spot)
        else:
            for slot, spot in enumerate(self.grid.portrait):
                place_at(self.grid.slots[slot], spot)

    def hide_keys(self, slots: Sequence[int]) -> None:
        """``place_forget`` on each of ``slots`` (B13: the onboard slots a 2020 does not have)."""
        for slot in slots:
            self.grid.slots[slot].place_forget()

    def draw(self, slot: int, *, text: str, background: str, foreground: str | None = None) -> None:
        """Background and text, then the text colour when one is given."""
        self.grid.slots[slot].config(background=background, text=text)
        if foreground is not None:
            self.grid.slots[slot].config(foreground=foreground)

    def mark_target(self, slot: int, text: str) -> None:
        """``text`` in black on white, a border of 4."""
        self.grid.slots[slot].config(text=text, background='white', foreground='black', borderwidth=4)

    def slot_boxes(self) -> Iterator[SlotBox]:
        """Each slot's area in root coordinates, measured when the search reaches it."""
        for item in self.grid.slots:
            left = item.winfo_rootx()
            top = item.winfo_rooty()
            yield SlotBox(left=left, right=left + item.winfo_width(), top=top, bottom=top + item.winfo_height())

    def landscape_checked(self) -> bool:
        """Rotate's variable, as a bool."""
        return bool(self.grid.onboard.rotate.var.get())

    def show_landscape(self, *, checked: bool) -> None:
        """Check or uncheck Rotate."""
        if checked:
            self.grid.onboard.rotate.box.select()
        else:
            self.grid.onboard.rotate.box.deselect()

    def show_module(self, text: str) -> None:
        """The expansion module's name."""
        self.grid.expansion.module_label.config(text=text)

    def park(self, slot: int) -> None:
        """Out of sight (place_forget did not work for the old code), plain look."""
        item = self.grid.slots[slot]
        item.place(x=scale_px(_PARKED_AT, self.grid.scale), y=scale_px(_PARKED_AT, self.grid.scale))
        item.config(relief='solid')
        item.config(borderwidth=1)

    def place_channels(self, first_slot: int) -> None:
        """Slots ``first_slot`` to ``first_slot + 7`` at channels 1 to 8."""
        for channel, spot in enumerate(self.grid.channels):
            place_at(self.grid.slots[first_slot + channel], spot)


@dataclass(frozen=True)
class TkProfilePanel:
    """``ui_ports.ProfilePanelView`` over the built Profiles frame."""

    profiles: Profiles

    def selection(self) -> tuple[int, ...]:
        """The selected rows."""
        return tuple(self.profiles.listbox.curselection())

    def show_names(self, names: Sequence[str]) -> None:
        """The rows, set as a Tcl list through the names variable (``Variable.set`` is ``StringVar.set``)."""
        Variable.set(self.profiles.names, list(names))

    def show_profile(self, look: ProfileLook) -> None:
        """Background swatch, the list at its place, the key-down box and swatch, then "Dim Unused Keys"."""
        options = self.profiles.options
        scale = self.profiles.scale
        options.bg_color_swatch.config(background=look.bg_color)
        self.profiles.listbox.place(
            x=scale_px(32, scale), y=scale_px(5, scale), width=scale_px(182, scale), height=scale_px(270, scale)
        )
        if look.kd_checked:
            options.keydown_color.box.select()
        else:
            options.keydown_color.box.deselect()
        options.kd_color_swatch.config(background=look.kd_color)
        if look.dim_unused:
            options.dim_unused.box.select()
        else:
            options.dim_unused.box.deselect()

    def show_halfsteps(self, *, upper: bool, lower: bool) -> None:
        """The upper, then the lower half-step box."""
        for toggle, checked in (
            (self.profiles.options.upper_halfstep, upper),
            (self.profiles.options.lower_halfstep, lower),
        ):
            if checked:
                toggle.box.select()
            else:
                toggle.box.deselect()

    def paint_swatches(self, color: str) -> None:
        """The background swatch, then the key-down swatch."""
        self.profiles.options.bg_color_swatch.config(background=color)
        self.profiles.options.kd_color_swatch.config(background=color)

    def hide_list(self) -> None:
        """``place_forget`` on the list."""
        self.profiles.listbox.place_forget()


@dataclass(frozen=True)
class TkKeyPanel:
    """``ui_ports.KeyPanelView`` over the built Key Config frame."""

    key_config: KeyConfig

    def enable_name(self) -> None:
        """The name box: normal."""
        self.key_config.name_box.config(state=NORMAL)

    def disable_name(self) -> None:
        """The name box: disabled."""
        self.key_config.name_box.config(state=DISABLED)

    def clear_name(self) -> None:
        """Delete the name box's text (Tk ignores it while the box is disabled)."""
        self.key_config.name_box.delete('1.0', 'end')

    def show_name(self, text: str) -> None:
        """Insert ``text`` at the start of the name box."""
        self.key_config.name_box.insert('1.0', text)

    def show_name_limit(self, limit: KeyNameLimit) -> None:
        """The limit label's text for ``limit``."""
        self.key_config.limit_label.config(text=_NAME_LIMITS[limit])

    def show_key_color(self, color: str) -> None:
        """The colour swatch's background."""
        self.key_config.color_swatch.config(background=color)

    def clear_options(self) -> None:
        """Uncheck "Custom Key Color", then disable the three boxes."""
        self.key_config.custom_color.box.deselect()
        self.key_config.custom_color.box.config(state=DISABLED)
        self.key_config.allow_abort.box.config(state=DISABLED)
        self.key_config.dont_repeat.box.config(state=DISABLED)

    def enable_options(self) -> None:
        """The three boxes: normal."""
        self.key_config.custom_color.box.config(state=NORMAL)
        self.key_config.allow_abort.box.config(state=NORMAL)
        self.key_config.dont_repeat.box.config(state=NORMAL)

    def show_options(self, *, custom_color: bool, color: str, allow_abort: bool, dont_repeat: bool) -> None:
        """ "Custom Key Color" and the swatch, then the abort and no-repeat boxes."""
        if custom_color:
            self.key_config.custom_color.box.select()
        else:
            self.key_config.custom_color.box.deselect()
        self.key_config.color_swatch.config(background=color)
        for toggle, checked in ((self.key_config.allow_abort, allow_abort), (self.key_config.dont_repeat, dont_repeat)):
            if checked:
                toggle.box.select()
            else:
                toggle.box.deselect()


@dataclass(frozen=True)
class TkScriptPanel:
    """``ui_ports.ScriptPanelView`` over the Scripts frame (through its ``TkScriptEditorView``) and the hint."""

    view: TkScriptEditorView
    hint: Label
    scale: float

    def on_release(self) -> bool:
        """Whether the tabs' variable is 1."""
        return self.view.on_release()

    def choose_press_tab(self) -> None:
        """The tabs' variable to 0."""
        self.view.editor.tab.set(0)

    def show_scripts(self) -> None:
        """Place the Scripts frame, then take the hint away."""
        self.view.editor.frame.place(x=scale_px(750, self.scale), y=scale_px(50, self.scale))
        self.hint.place_forget()

    def hide_scripts(self) -> None:
        """Take the Scripts frame away, then place the hint."""
        self.view.editor.frame.place_forget()
        self.hint.place(x=scale_px(800, self.scale), y=scale_px(200, self.scale))

    def show_text(self, text: str) -> None:
        """Clear the script box, then insert ``text``."""
        self.view.show_text(text)

    def clear_text(self) -> None:
        """Delete the script box's text."""
        self.view.editor.textbox.delete('1.0', 'end')

    def mark_release_tab(self, *, has_script: bool) -> None:
        """The On Release tab's colour."""
        self.view.mark_release_tab(has_script=has_script)

    def clear_status(self) -> None:
        """No text, the success colour."""
        self.view.show_status('', ok=True)


@dataclass(frozen=True)
class TkSession:
    """``ui_ports.SessionView`` over the frames' edit controls."""

    dashboard: Dashboard
    profiles: Profiles
    transfer: TransferButtons
    key_config: KeyConfig
    rotate: Toggle

    def _profile_buttons(self) -> tuple[Button, ...]:
        buttons = self.profiles.buttons
        return (buttons.add, buttons.remove, buttons.rename, buttons.up, buttons.down, buttons.duplicate)

    def _profile_boxes(self) -> tuple[Checkbutton, ...]:
        options = self.profiles.options
        return (
            options.keydown_color.box,
            options.dim_unused.box,
            options.upper_halfstep.box,
            options.lower_halfstep.box,
        )

    def disable_controls(self) -> None:
        """Profile buttons, Save, the profile boxes, Rotate, Remove Key, then the name box (Backups stays)."""
        for button in self._profile_buttons():
            button.config(state=DISABLED)
        self.dashboard.save_button.config(state=DISABLED)
        for box in self._profile_boxes():
            box.config(state=DISABLED)
        self.rotate.box.config(state=DISABLED)
        self.key_config.remove_button.config(state=DISABLED)
        self.key_config.name_box.config(state=DISABLED)

    def disable_transfer(self) -> None:
        """Import, then Export."""
        self.transfer.import_button.config(state=DISABLED)
        self.transfer.export_button.config(state=DISABLED)

    def enable_controls(self) -> None:
        """Profile buttons, Save, Backups, the profile boxes, Rotate, Remove Key, Import, Export, Edit Headers."""
        for button in self._profile_buttons():
            button.config(state=NORMAL)
        self.dashboard.save_button.config(state=NORMAL)
        self.dashboard.backup_button.config(state=NORMAL)
        for box in self._profile_boxes():
            box.config(state=NORMAL)
        self.rotate.box.config(state=NORMAL)
        self.key_config.remove_button.config(state=NORMAL)
        self.transfer.import_button.config(state=NORMAL)
        self.transfer.export_button.config(state=NORMAL)
        self.dashboard.edit_header_button.config(state=NORMAL)


@dataclass(frozen=True)
class TkGridView:
    """``ui_ports.GridView`` for Connect and Save: the GUI's reset, refresh and enable, the encoder frames, the list."""

    reset: Callable[[], object]
    refresh: Callable[[], object]
    enable: Callable[[], object]
    show_encoders: Callable[[], object]
    hide_encoders: Callable[[], object]
    listbox: Listbox

    def ui_reset(self) -> None:
        """Clear the selection and disable the edit controls."""
        self.reset()

    def update_profile_display(self) -> None:
        """Redraw the profile list and the selected profile's keys."""
        self.refresh()

    def enable_buttons(self) -> None:
        """Enable the edit controls."""
        self.enable()

    def show_relf(self) -> None:
        """Show the Rotary Encoders frame."""
        self.show_encoders()

    def hide_relf(self) -> None:
        """Show the "None on this duckyPad" frame instead."""
        self.hide_encoders()

    def select_first_profile(self) -> None:
        """Select row 0 of the profile list."""
        self.listbox.select_set(0)
