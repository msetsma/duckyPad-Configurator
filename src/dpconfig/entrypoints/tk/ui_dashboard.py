"""The Dashboard frame, its status line, and the Resources and Updates frames (step 7.9a).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
widgets, created in the same order with the same options and places, and the
same ``root.update()`` after the Dashboard frame is placed. The buttons call
what ``tk_gui`` passes in ``DashboardCallbacks``. The status line
under the Connect button is a ``StringVar``; ``TkStatusLine`` is the
``ui_ports.StatusLine`` over it, and ``TkUpdateLabel`` the
``ui_ports.UpdateLabelView`` over an update label. Nothing here builds a
widget at import time.

The footer is built in two calls, like before: ``build_footer`` makes the
Resources and Updates frames and both update labels (the startup app-update
check runs between them, through ``show_app_update``), and
``build_resource_buttons`` fills the Resources frame where the old loop ran.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from tkinter import DISABLED, Button, Label, LabelFrame, Misc, StringVar

from dpconfig.entrypoints.tk.ui_layout import resource_buttons
from dpconfig.entrypoints.tk.ui_theme import Theme
from dpconfig.entrypoints.tk.ui_widgets import place_at
from dpconfig.service_layer.app_config import scale_px
from dpconfig.service_layer.ui_text import edit_header_button_name
from dpconfig.service_layer.update_label import UpdateLabel


__all__ = [
    'CLICK_CURSOR',
    'FW_UNKNOWN_TEXT',
    'Dashboard',
    'DashboardCallbacks',
    'Footer',
    'TkStatusLine',
    'TkUpdateLabel',
    'build_dashboard',
    'build_footer',
    'build_resource_buttons',
]

FW_UNKNOWN_TEXT = 'Firmware: Unknown'
CLICK_CURSOR = 'hand2'
_CLICK = '<Button-1>'
_BUTTON_HEIGHT = 25


@dataclass(frozen=True)
class DashboardCallbacks:
    """What the Dashboard buttons call: Connect, Save, Backups and Edit Headers."""

    connect: Callable[[], object]
    save: Callable[[], object]
    backups: Callable[[], object]
    edit_header: Callable[[], object]


@dataclass(frozen=True)
class Dashboard:
    """The Dashboard widgets the rest of the GUI reads or enables."""

    status: StringVar
    save_button: Button
    backup_button: Button
    edit_header_button: Button


@dataclass(frozen=True)
class Footer:
    """The Resources frame (filled by ``build_resource_buttons``) and the firmware update label."""

    resources_frame: LabelFrame
    fw_update_label: Label


@dataclass(frozen=True)
class TkStatusLine:
    """``ui_ports.StatusLine`` over the Dashboard's status ``StringVar``; ``pump`` is ``root.update``."""

    var: StringVar
    pump: Callable[[], object]

    def set(self, text: str, /) -> None:
        """Show ``text``."""
        self.var.set(text)

    def get(self) -> str:
        """The text shown now."""
        return self.var.get()

    def update(self) -> None:
        """Process pending UI events so the new text shows."""
        self.pump()


@dataclass(frozen=True)
class TkUpdateLabel:
    """``ui_ports.UpdateLabelView`` over a Tk ``Label`` (the app-update or firmware label)."""

    widget: Label

    def show(self, style: UpdateLabel, on_click: Callable[[], object] | None) -> None:
        """Show the text and colours; a click calls ``on_click`` (``CLICK_CURSOR`` then), or nothing for None (B98)."""
        cursor = '' if on_click is None else CLICK_CURSOR
        self.widget.config(text=style.text, fg=style.fg, bg=style.bg, cursor=cursor)
        if on_click is None:
            self.widget.unbind(_CLICK)
            return

        def clicked(event: object) -> None:
            del event
            on_click()

        self.widget.bind(_CLICK, clicked)


def _place_button(button: Button, x: int, width: int, scale: float) -> None:
    """Place a Dashboard button on its row: ``x`` and ``width`` unscaled, height 25 unscaled."""
    button.place(x=scale_px(x, scale), y=0, width=scale_px(width, scale), height=scale_px(_BUTTON_HEIGHT, scale))


def build_dashboard(
    root: Misc, scale: float, theme: Theme, callbacks: DashboardCallbacks, initial_status: str
) -> Dashboard:
    """Build the Dashboard frame at the top of ``root``: Connect, the status line, Save, Backups, Edit Headers."""
    status = StringVar(master=root)
    status.set(initial_status)

    frame = LabelFrame(root, text='Dashboard', width=scale_px(1050, scale), height=scale_px(50, scale))
    frame.place(x=scale_px(10, scale), y=0)
    root.update()

    _place_button(Button(frame, text='Connect', command=callbacks.connect), 5, 75, scale)

    path_label = Label(master=frame, textvariable=status, foreground=theme.link)
    path_label.place(x=scale_px(90, scale), y=0)

    save_button = Button(frame, text='Save', command=callbacks.save, state=DISABLED)
    _place_button(save_button, 630 + 170, 65, scale)

    backup_button = Button(frame, text='Backups', command=callbacks.backups)
    _place_button(backup_button, 700 + 170, 65, scale)

    edit_header_button = Button(frame, text=edit_header_button_name, command=callbacks.edit_header, state=DISABLED)
    _place_button(edit_header_button, 770 + 170, 100, scale)
    return Dashboard(status, save_button, backup_button, edit_header_button)


def build_footer(root: Misc, scale: float, show_app_update: Callable[[Label], object]) -> Footer:
    """Build the Resources and Updates frames and the two update labels.

    ``show_app_update`` runs the startup app-update check on the app-update label right after that label
    is placed and before the firmware label exists, where the check ran before.
    """
    resources_frame = LabelFrame(root, text='Resources', width=scale_px(516 + 214, scale), height=scale_px(70, scale))
    resources_frame.place(x=scale_px(10, scale), y=scale_px(525, scale))

    updates_frame = LabelFrame(root, text='Updates', width=scale_px(310, scale), height=scale_px(70, scale))
    updates_frame.place(x=scale_px(750, scale), y=scale_px(525, scale))

    app_update_label = Label(master=updates_frame)
    app_update_label.place(x=scale_px(5, scale), y=scale_px(0, scale))
    show_app_update(app_update_label)

    fw_update_label = Label(master=updates_frame, text=FW_UNKNOWN_TEXT)
    fw_update_label.place(x=scale_px(5, scale), y=scale_px(25, scale))
    return Footer(resources_frame, fw_update_label)


def build_resource_buttons(frame: Misc, scale: float, commands: Mapping[str, Callable[[], object]]) -> None:
    """Fill the Resources frame with the ``ui_layout`` buttons, left to right; ``commands`` maps each key to its link."""
    for resource in resource_buttons(scale):
        place_at(Button(frame, text=resource.text, command=commands[resource.key]), resource.place)
