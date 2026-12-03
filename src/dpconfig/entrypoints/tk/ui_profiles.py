"""The Profiles frame: the profile list, its edit buttons, colour swatches and option boxes (step 7.9b).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
widgets, created in the same order with the same options and places, and the
same ``root.update()`` after the frame is placed (the New and Duplicate width
is measured from the placed frame). The buttons, boxes and bindings call what
``tk_gui`` passes in ``ProfilesCallbacks``; the edits themselves live
in the Tk-free ``profile_list_flow``. ``TkProfileListView`` is the
``ui_ports.ProfileListView`` over the built frame, and ``TkProfileDialogs`` the
``ui_ports.ProfileDialogs`` over the dialog functions the GUI looks up per
click. Nothing here builds a widget at import time.

The frame is built in two calls, like before: ``build_profiles`` makes
everything but Import and Export, and ``build_transfer_buttons`` adds those two
much later, where the old code made them, so the frame's children keep their
order and names. The UI snapshots also record the process-wide Checkbutton
numbers, so the Checkbuttons are made in the old order: dim, upper, lower, key-down. The records hold every variable, because a
``Variable`` that is garbage collected unsets its Tcl variable.
"""

from collections.abc import Callable
from dataclasses import dataclass
from tkinter import DISABLED, Button, Checkbutton, IntVar, Label, LabelFrame, Listbox, Misc, StringVar
from typing import Any

from dpconfig.domain.profile_codec import Rgb
from dpconfig.entrypoints.tk.app_config import scale_px


__all__ = [
    'ProfileButtons',
    'ProfileOptions',
    'Profiles',
    'ProfilesCallbacks',
    'TkProfileDialogs',
    'TkProfileListView',
    'Toggle',
    'TransferButtons',
    'TransferCallbacks',
    'build_profiles',
    'build_transfer_buttons',
]


@dataclass(frozen=True)
class ProfilesCallbacks:
    """What the Profiles frame calls: the listbox selection, the buttons, the swatch clicks and the boxes."""

    select: Callable[[Any], object]
    shift_up: Callable[[], object]
    remove: Callable[[], object]
    shift_down: Callable[[], object]
    add: Callable[[], object]
    duplicate: Callable[[], object]
    rename: Callable[[], object]
    bg_color: Callable[[Any], object]
    kd_color: Callable[[Any], object]
    dim_unused: Callable[[], object]
    halfstep: Callable[[], object]
    kd_checkbox: Callable[[], object]


@dataclass(frozen=True)
class TransferCallbacks:
    """What the Import and Export buttons call."""

    import_profiles: Callable[[], object]
    export_profiles: Callable[[], object]


@dataclass(frozen=True)
class Toggle:
    """A Checkbutton and the ``IntVar`` it writes (held here so it is not collected)."""

    var: IntVar
    box: Checkbutton


@dataclass(frozen=True)
class ProfileButtons:
    """The ↑, X, ↓, New, Duplicate and Rename buttons."""

    up: Button
    remove: Button
    down: Button
    add: Button
    duplicate: Button
    rename: Button


@dataclass(frozen=True)
class ProfileOptions:
    """The two colour swatches and the four option boxes."""

    bg_color_swatch: Label
    kd_color_swatch: Label
    dim_unused: Toggle
    upper_halfstep: Toggle
    lower_halfstep: Toggle
    keydown_color: Toggle


@dataclass(frozen=True)
class Profiles:
    """The Profiles frame's widgets and variables."""

    frame: LabelFrame
    names: StringVar
    listbox: Listbox
    buttons: ProfileButtons
    options: ProfileOptions
    scale: float


@dataclass(frozen=True)
class TransferButtons:
    """The Import and Export buttons (built after the rest of the GUI's frames)."""

    import_button: Button
    export_button: Button


@dataclass(frozen=True)
class TkProfileListView:
    """``ui_ports.ProfileListView`` over the built Profiles frame."""

    profiles: Profiles

    def selection(self) -> tuple[int, ...]:
        """The selected rows."""
        return tuple(self.profiles.listbox.curselection())

    def reselect(self, index: int, row_count: int) -> None:
        """Clear rows ``0..row_count``, then select ``index``."""
        self.profiles.listbox.selection_clear(0, row_count)
        self.profiles.listbox.selection_set(index)

    def dim_unused(self) -> bool:
        """Whether "Dim Unused Keys" is checked."""
        return bool(self.profiles.options.dim_unused.var.get())

    def halfstep(self) -> tuple[bool, bool]:
        """Whether the upper and the lower half-step boxes are checked."""
        options = self.profiles.options
        return bool(options.upper_halfstep.var.get()), bool(options.lower_halfstep.var.get())

    def kd_checked(self) -> bool:
        """Whether "Custom Key-down Color" is checked."""
        return bool(self.profiles.options.keydown_color.var.get())


@dataclass(frozen=True)
class TkProfileDialogs:
    """``ui_ports.ProfileDialogs`` over the GUI's dialog functions; ``askstring`` is modal over ``parent``."""

    parent: Misc
    ask_string: Callable[..., str | None]
    ask_color: Callable[..., Any]
    show_info: Callable[..., object]
    ask_yesno_warning: Callable[[str, str], bool]

    def askstring(self, title: str, prompt: str, initial: str | None = None) -> str | None:
        """Text question; ``initialvalue`` is passed only when ``initial`` is given, as before."""
        if initial is None:
            return self.ask_string(title, prompt, parent=self.parent)
        return self.ask_string(title, prompt, parent=self.parent, initialvalue=initial)

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        """Colour picker: the RGB part of ``askcolor``'s answer, None when cancelled."""
        return self.ask_color(color=initial, title=title)[0]

    def askyesno_warning(self, title: str, message: str) -> bool:
        """Yes/No question with the warning icon, No as the default."""
        return self.ask_yesno_warning(title, message)

    def showinfo(self, title: str, message: str) -> object:
        """Information message."""
        return self.show_info(title, message)


def build_profiles(root: Misc, scale: float, callbacks: ProfilesCallbacks) -> Profiles:
    """Build the Profiles frame on ``root``, everything but Import and Export (``build_transfer_buttons``)."""
    names = StringVar(master=root)
    frame = _build_frame(root, scale)
    listbox = _build_list(frame, names, scale, callbacks)
    up, remove, down = _build_side_buttons(frame, scale, callbacks)
    add, duplicate, rename = _build_edit_buttons(frame, scale, callbacks)
    bg_swatch, kd_swatch = _build_swatches(frame, scale, callbacks)
    dim, upper, lower, keydown = _build_toggles(frame, scale, callbacks)
    return Profiles(
        frame=frame,
        names=names,
        listbox=listbox,
        buttons=ProfileButtons(up, remove, down, add, duplicate, rename),
        options=ProfileOptions(bg_swatch, kd_swatch, dim, upper, lower, keydown),
        scale=scale,
    )


def build_transfer_buttons(profiles: Profiles, callbacks: TransferCallbacks) -> TransferButtons:
    """Add Import and Export to the Profiles frame, on the Rename row."""
    s = profiles.scale
    y = _row2_y(s)
    import_button = Button(profiles.frame, text='Import', command=callbacks.import_profiles, state=DISABLED)
    import_button.place(x=scale_px(10, s) * 2, y=y, width=scale_px(70, s), height=scale_px(25, s))
    export_button = Button(profiles.frame, text='Export', command=callbacks.export_profiles, state=DISABLED)
    export_button.place(x=scale_px(10, s) * 2 + scale_px(71, s), y=y, width=scale_px(70, s), height=scale_px(25, s))
    return TransferButtons(import_button, export_button)


def _build_frame(root: Misc, scale: float) -> LabelFrame:
    frame = LabelFrame(root, text='Profiles', width=scale_px(260, scale), height=scale_px(473, scale))
    frame.place(x=scale_px(10, scale), y=scale_px(50, scale))
    root.update()
    return frame


def _build_list(frame: LabelFrame, names: StringVar, scale: float, callbacks: ProfilesCallbacks) -> Listbox:
    listbox = Listbox(frame, listvariable=names, height=16, exportselection=0)
    listbox.place(x=scale_px(32, scale), y=scale_px(5, scale), width=scale_px(182, scale), height=scale_px(270, scale))
    listbox.bind('<<ListboxSelect>>', callbacks.select)
    return listbox


def _side_button(frame: LabelFrame, text: str, command: Callable[[], object], y: int, scale: float) -> Button:
    button = Button(frame, text=text, command=command, state=DISABLED)
    button.place(x=scale_px(5, scale), y=scale_px(y, scale), width=scale_px(20, scale), height=scale_px(40, scale))
    return button


def _build_side_buttons(frame: LabelFrame, scale: float, callbacks: ProfilesCallbacks) -> tuple[Button, Button, Button]:
    up = _side_button(frame, '↑', callbacks.shift_up, 60, scale)
    remove = _side_button(frame, 'X', callbacks.remove, 110, scale)
    down = _side_button(frame, '↓', callbacks.shift_down, 160, scale)
    return up, remove, down


def _row2_y(scale: float) -> int:
    """The y of the Rename, Import and Export row."""
    return scale_px(285, scale) + scale_px(25, scale) + int(scale_px(10, scale) / 2)


def _build_edit_buttons(frame: LabelFrame, scale: float, callbacks: ProfilesCallbacks) -> tuple[Button, Button, Button]:
    """New, Duplicate and Rename; the width is measured from the placed frame first, as before."""
    width = int(frame.winfo_width() / 2.5)
    padding = scale_px(10, scale)
    height = scale_px(25, scale)
    y = scale_px(285, scale)
    add = Button(frame, text='New', command=callbacks.add, state=DISABLED)
    add.place(x=padding * 2, y=y, width=width, height=height)
    duplicate = Button(frame, text='Duplicate', command=callbacks.duplicate, state=DISABLED)
    # Floats on purpose: Tk rounds them (193.5 to 194 at scale 1.5), int() would not.
    duplicate.place(x=padding * 2.5 + width, y=y, width=width, height=height)
    rename = Button(frame, text='Rename', command=callbacks.rename, state=DISABLED)
    rename.place(
        x=padding * 2.5 + width + scale_px(34, scale), y=_row2_y(scale), width=scale_px(70, scale), height=height
    )
    return add, duplicate, rename


def _swatch(frame: LabelFrame, y: int, scale: float, on_click: Callable[[Any], object]) -> Label:
    swatch = Label(master=frame, borderwidth=1, relief='solid')
    swatch.place(x=scale_px(160, scale), y=scale_px(y, scale), width=scale_px(60, scale), height=scale_px(20, scale))
    swatch.bind('<Button-1>', on_click)
    return swatch


def _build_swatches(frame: LabelFrame, scale: float, callbacks: ProfilesCallbacks) -> tuple[Label, Label]:
    Label(master=frame, text='Background Color:').place(x=scale_px(40, scale), y=scale_px(350, scale))
    bg_swatch = _swatch(frame, 350, scale, callbacks.bg_color)
    kd_swatch = _swatch(frame, 380, scale, callbacks.kd_color)
    return bg_swatch, kd_swatch


def _toggle(frame: LabelFrame, text: str, command: Callable[[], object], *, left_aligned: bool = False) -> Toggle:
    """An ``IntVar``, then its disabled Checkbutton.

    ``left_aligned`` passes ``anchor='w'`` and ``justify='left'`` (the two-line key-down box only).
    """
    var = IntVar(master=frame)
    if left_aligned:
        box = Checkbutton(frame, text=text, variable=var, command=command, state=DISABLED, anchor='w', justify='left')
    else:
        box = Checkbutton(frame, text=text, variable=var, command=command, state=DISABLED)
    return Toggle(var, box)


def _build_toggles(
    frame: LabelFrame, scale: float, callbacks: ProfilesCallbacks
) -> tuple[Toggle, Toggle, Toggle, Toggle]:
    """Dim, the half-step label, Upper, Lower, then key-down: the old creation order."""
    dim = _toggle(frame, 'Dim Unused Keys', callbacks.dim_unused)
    dim.box.place(x=scale_px(20, scale), y=scale_px(425, scale))
    Label(master=frame, text='Increase RE Sensitivity:').place(x=scale_px(40, scale), y=scale_px(405, scale))
    upper = _toggle(frame, 'Upper', callbacks.halfstep)
    upper.box.place(x=scale_px(170, scale), y=scale_px(405, scale))
    lower = _toggle(frame, 'Lower', callbacks.halfstep)
    lower.box.place(x=scale_px(170, scale), y=scale_px(425, scale))
    keydown = _toggle(frame, 'Custom Key-down\nColor', callbacks.kd_checkbox, left_aligned=True)
    keydown.box.place(x=scale_px(20, scale), y=scale_px(370, scale))
    return dim, upper, lower, keydown
