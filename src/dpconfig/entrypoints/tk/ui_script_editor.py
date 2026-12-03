"""The Scripts frame: the script box, the On Press / On Release tabs and the syntax label (step 7.9c).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
widgets, created in the same order with the same options and places, and the
same four ``root.update()`` calls (after the instructions label is made and
before it is placed, after the script box is placed and before its
``<<Modified>>`` binding, after the tabs, after the syntax label). The frame
itself is not placed here: ``key_button_click`` shows it when a key with a
script is selected. The label, the box and the tabs call what
``tk_gui`` passes in ``ScriptEditorCallbacks``; the logic lives in
the Tk-free ``script_editor_flow``. ``TkScriptEditorView`` is the
``ui_ports.ScriptEditorView`` over the built frame. Nothing here builds a
widget at import time.

The ``ScriptEditor`` record holds the tabs' ``IntVar`` with the widgets, because
a ``Variable`` that is garbage collected unsets its Tcl variable. The tab width is measured with one
``font.Font`` made right before the script box, as before.
"""

from collections.abc import Callable
from dataclasses import dataclass
from tkinter import IntVar, Label, LabelFrame, Misc, Radiobutton, Text, font
from typing import Any

from dpconfig.entrypoints.tk.app_config import scale_px
from dpconfig.entrypoints.tk.ui_theme import Theme
from dpconfig.entrypoints.tk.ui_widgets import add_right_click_menu


__all__ = ['ScriptEditor', 'ScriptEditorCallbacks', 'TkScriptEditorView', 'build_script_editor']

ERROR_TAG = 'error'
ERROR_BACKGROUND = '#ffff00'
ERROR_FOREGROUND = 'black'  # a dark window's own text colour is white (B136)
ERROR_TEXT_COLOR = 'red'


@dataclass(frozen=True)
class ScriptEditorCallbacks:
    """What the Scripts frame calls: the instructions link, the box's ``<<Modified>>`` and the two tabs."""

    instructions: Callable[[Any], object]
    modified: Callable[[Any], object]
    press: Callable[[], object]
    release: Callable[[], object]


@dataclass(frozen=True)
class ScriptEditor:
    """The Scripts frame's widgets and the tabs' variable."""

    frame: LabelFrame
    instructions: Label
    textbox: Text
    press_tab: Radiobutton
    release_tab: Radiobutton
    status: Label
    tab: IntVar


@dataclass(frozen=True)
class TkScriptEditorView:
    """``ui_ports.ScriptEditorView`` over the built Scripts frame, in the colours of ``theme``."""

    editor: ScriptEditor
    theme: Theme

    def on_release(self) -> bool:
        """Whether the On Release tab is chosen."""
        return self.editor.tab.get() == 1

    def text(self) -> str:
        """The script box's whole text, with Tk's trailing line break."""
        return self.editor.textbox.get('1.0', 'end')

    def show_text(self, text: str) -> None:
        """Clear the script box, then insert ``text`` at its start."""
        self.editor.textbox.delete('1.0', 'end')
        self.editor.textbox.insert('1.0', text)

    def mark_release_tab(self, *, has_script: bool) -> None:
        """The success colour on the On Release tab when the key has a release script, the text colour if not."""
        self.editor.release_tab.configure(fg=self.theme.ok if has_script else self.theme.text)

    def clear_error(self) -> None:
        """Remove the error highlight from the whole box."""
        self.editor.textbox.tag_remove(ERROR_TAG, '1.0', 'end')

    def highlight_error(self, line: int) -> None:
        """Highlight line ``line`` (from 1) up to its end."""
        self.editor.textbox.tag_add(ERROR_TAG, f'{line}.0', f'{line}.0 lineend')

    def show_status(self, text: str, *, ok: bool) -> None:
        """Show the check's text in the success colour, or in red."""
        self.editor.status.config(text=text, fg=self.theme.ok if ok else ERROR_TEXT_COLOR)


def build_script_editor(root: Misc, scale: float, theme: Theme, callbacks: ScriptEditorCallbacks) -> ScriptEditor:
    """Build the Scripts frame on ``root`` (not placed), with the On Press tab chosen."""
    frame = LabelFrame(root, text='Scripts', width=scale_px(310, scale), height=scale_px(473, scale))
    instructions = Label(master=frame, text='duckyScript Instructions', fg=theme.link, cursor='hand2')
    root.update()
    instructions.place(x=scale_px(85, scale), y=0)
    instructions.bind('<Button-1>', callbacks.instructions)
    textbox = _build_textbox(root, frame, scale, theme, callbacks.modified)
    tab = IntVar(master=frame, value=0)
    press_tab, release_tab = _build_tabs(frame, scale, tab, callbacks)
    root.update()
    status = Label(frame, text='')
    status.place(x=scale_px(10, scale), y=scale_px(417, scale))
    root.update()
    return ScriptEditor(frame, instructions, textbox, press_tab, release_tab, status, tab)


def _build_textbox(
    root: Misc, frame: LabelFrame, scale: float, theme: Theme, on_modified: Callable[[Any], object]
) -> Text:
    """The script box: tab stops two ``0`` characters wide, the error tag and the right-click menu, in the old order."""
    box_font = theme.monospace_font
    char_width = font.Font(root=root, font=box_font).measure('0')
    textbox = Text(
        frame, relief='solid', font=box_font, borderwidth=1, padx=2, pady=2, spacing3=5, wrap='word', undo=True
    )
    textbox.configure(font=box_font, tabs=(char_width * 2))
    textbox.place(x=scale_px(10, scale), y=scale_px(50, scale), width=scale_px(285, scale), height=scale_px(360, scale))
    root.update()
    textbox.bind('<<Modified>>', on_modified)
    textbox.tag_configure(ERROR_TAG, foreground=ERROR_FOREGROUND, background=ERROR_BACKGROUND)
    add_right_click_menu(textbox)
    return textbox


def _build_tabs(
    frame: LabelFrame, scale: float, tab: IntVar, callbacks: ScriptEditorCallbacks
) -> tuple[Radiobutton, Radiobutton]:
    """On Press (value 0) and On Release (value 1), both on ``tab``."""
    press_tab = Radiobutton(frame, text='On Press', variable=tab, value=0, command=callbacks.press)
    press_tab.place(x=scale_px(50, scale), y=scale_px(20, scale))
    release_tab = Radiobutton(frame, text='On Release', variable=tab, value=1, command=callbacks.release)
    release_tab.place(x=scale_px(150, scale), y=scale_px(20, scale))
    return press_tab, release_tab
