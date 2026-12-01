"""The Key Config frame: the key name box, Remove Key, the key colour and the three option boxes (step 7.9d).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
widgets, created in the same order with the same options and places, and the
same three ``root.update()`` calls (after the frame is placed, after the
key-name limit label is placed, after the colour swatch is bound). The frame
sits right of the Profiles frame, measured from it after the frame is made, as
before. The name box, the button, the boxes and the swatch call what
``duckypad_config`` passes in ``KeyConfigCallbacks``; the logic lives in the
Tk-free ``key_config_flow``. ``TkKeyConfigView`` is the
``ui_ports.KeyConfigView`` over the built frame and ``TkColorPicker`` the
``ui_ports.ColorPicker`` over the ``askcolor`` the GUI looks up per call.
Nothing here builds a widget at import time.

The UI snapshots also record the variable names (``PY_VAR``) and the
process-wide Checkbutton numbers, so each ``IntVar`` is made right before its
Checkbutton, in the old order: custom colour, abort, no repeat. The record
holds every variable, because a ``Variable`` that is garbage collected unsets
its Tcl variable.

The name box starts disabled. ``duckypad_config`` enables it in
``key_button_click`` and disables it in ``ui_reset``, on a profile change and
on an expansion page change; this module does neither.
"""

from collections.abc import Callable
from dataclasses import dataclass
from tkinter import DISABLED, Button, Checkbutton, IntVar, Label, LabelFrame, Misc, Text
from typing import Any

from app_config import scale_px
from profile_codec import Rgb
from ui_profiles import Toggle


__all__ = [
    'KEY_NAME_LIMIT_DP20',
    'KEY_NAME_LIMIT_LANDSCAPE',
    'KEY_NAME_LIMIT_PORTRAIT',
    'KeyConfig',
    'KeyConfigCallbacks',
    'TkColorPicker',
    'TkKeyConfigView',
    'build_key_config',
]

# The key-name limit label's text: Pro portrait, Pro landscape, duckyPad 2020.
KEY_NAME_LIMIT_PORTRAIT = 'Key Name:\n5 Letters/2 Lines'
KEY_NAME_LIMIT_LANDSCAPE = 'Key Name:\n4 Letters/2 Lines'
KEY_NAME_LIMIT_DP20 = 'Key Name:\n7 Letters/1 Line'


@dataclass(frozen=True)
class KeyConfigCallbacks:
    """What the Key Config frame calls: the name box's ``<<Modified>>``, the button, the boxes and the swatch."""

    name_modified: Callable[[Any], object]
    remove: Callable[[], object]
    custom_color: Callable[[], object]
    allow_abort: Callable[[], object]
    dont_repeat: Callable[[], object]
    color: Callable[[Any], object]


@dataclass(frozen=True)
class KeyConfig:
    """The Key Config frame's widgets and variables."""

    frame: LabelFrame
    limit_label: Label
    name_box: Text
    remove_button: Button
    custom_color: Toggle
    allow_abort: Toggle
    dont_repeat: Toggle
    color_swatch: Label


@dataclass(frozen=True)
class TkKeyConfigView:
    """``ui_ports.KeyConfigView`` over the built Key Config frame."""

    key_config: KeyConfig

    def name_text(self) -> str:
        """The name box's whole text, with Tk's trailing line break."""
        return self.key_config.name_box.get('1.0', 'end')

    def custom_color_checked(self) -> bool:
        """Whether "Custom Key Color" is checked."""
        return bool(self.key_config.custom_color.var.get())

    def allow_abort_value(self) -> int:
        """The "Press Any Key to Abort" variable."""
        return self.key_config.allow_abort.var.get()

    def dont_repeat_value(self) -> int:
        """The "Disable Auto-Repeat" variable."""
        return self.key_config.dont_repeat.var.get()


@dataclass(frozen=True)
class TkColorPicker:
    """``ui_ports.ColorPicker`` over Tk's ``askcolor`` (no parent, as before)."""

    ask_color: Callable[..., Any]

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        """The RGB part of ``askcolor``'s answer, None when cancelled."""
        return self.ask_color(color=initial, title=title)[0]


def build_key_config(root: Misc, scale: float, left: Misc, callbacks: KeyConfigCallbacks) -> KeyConfig:
    """Build the Key Config frame on ``root``, placed right of ``left`` (the Profiles frame)."""
    frame = LabelFrame(root, text='Key Config', width=scale_px(300, scale), height=scale_px(143, scale))
    frame.place(x=left.winfo_x() + left.winfo_width() + scale_px(10, scale), y=scale_px(380, scale))
    root.update()
    limit_label = Label(master=frame)
    limit_label.place(x=scale_px(5, scale), y=scale_px(7, scale))
    root.update()
    name_box = Text(frame, state=DISABLED, wrap='word')
    name_box.place(x=scale_px(107, scale), y=scale_px(5, scale), width=scale_px(80, scale), height=scale_px(40, scale))
    name_box.bind('<<Modified>>', callbacks.name_modified)
    remove_button = Button(frame, text='Remove\nKey', command=callbacks.remove, state=DISABLED, fg='red')
    remove_button.place(
        x=scale_px(200, scale), y=scale_px(5, scale), width=scale_px(80, scale), height=scale_px(40, scale)
    )
    custom_color, allow_abort, dont_repeat = _build_toggles(frame, scale, callbacks)
    color_swatch = Label(master=frame, borderwidth=1, relief='solid')
    color_swatch.place(
        x=scale_px(150, scale), y=scale_px(57, scale), width=scale_px(60, scale), height=scale_px(20, scale)
    )
    color_swatch.bind('<Button-1>', callbacks.color)
    root.update()
    return KeyConfig(frame, limit_label, name_box, remove_button, custom_color, allow_abort, dont_repeat, color_swatch)


def _toggle(frame: LabelFrame, text: str, command: Callable[[], object], y: int, scale: float) -> Toggle:
    """An ``IntVar``, then its disabled Checkbutton at ``(15, y)`` (that order keeps the ``PY_VAR`` names)."""
    var = IntVar(master=frame)
    box = Checkbutton(frame, text=text, variable=var, command=command, state=DISABLED)
    box.place(x=scale_px(15, scale), y=scale_px(y, scale))
    return Toggle(var, box)


def _build_toggles(frame: LabelFrame, scale: float, callbacks: KeyConfigCallbacks) -> tuple[Toggle, Toggle, Toggle]:
    """Custom colour, abort, then no repeat: the old creation order."""
    custom_color = _toggle(frame, 'Custom Key Color', callbacks.custom_color, 55, scale)
    allow_abort = _toggle(frame, 'Press Any Key to Abort', callbacks.allow_abort, 75, scale)
    dont_repeat = _toggle(frame, 'Disable Auto-Repeat', callbacks.dont_repeat, 95, scale)
    return custom_color, allow_abort, dont_repeat
