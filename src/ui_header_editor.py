"""The "Edit Headers" window: the user header editor and the stdlib frame (step 7.8).

Moved from ``duckypad_config.py`` with its behaviour unchanged. The window is
modal (``grab_set`` and ``parent.wait_window``). Its text goes into
``settings.user_header_line_list`` when it opens, 500 ms after each edit, and on
"Save & Close" or Escape, which then closes it and re-checks the selected key's
script. "Fetch Latest" is the stdlib fetch with ``force_fetch=True`` (the
startup fetch stays in ``duckypad_config``). What the window calls outside Tk
comes in through ``HeaderEditorDeps``, which ``duckypad_config`` builds per
click.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from tkinter import Button, Frame, Label, LabelFrame, Misc, Text, Toplevel, font
from typing import Protocol

import ds_stdlib
import dsvm_make_bytecode
import web_links
from app_config import scale_px
from dp_constants import USER_HEADER_SOURCE_TAG_NO_SPACE
from dsvm_common import make_list_of_ds_line_obj_from_str_listing
from duck_objs import dp_global_settings
from ui_text import edit_header_button_name
from ui_theme import Theme
from ui_widgets import add_right_click_menu


__all__ = [
    'CHECK_DELAY_MS',
    'HeaderEditor',
    'HeaderEditorDeps',
    'YesNoDialogs',
    'color_header_button',
    'open_header_editor',
    'stdlib_fetch_click',
]

CHECK_DELAY_MS = 500
_ERROR_TAG = 'error_highlight'
# Events after which the header is checked again (once typing pauses for CHECK_DELAY_MS).
_EDIT_EVENTS = ('<KeyRelease>', '<<Paste>>', '<<Cut>>', '<<Undo>>', '<<Redo>>')
_STDLIB_INFO = (
    'duckyPad STDLIB contains many handy helper functions.\nTo include, add "USE_STDLIB" to your script.\n'
    'Click "Docs" button to learn more.  Updates checked daily.'
)


class YesNoDialogs(Protocol):
    """The one dialog the window asks (``duckypad_config.TkDialogs`` provides it)."""

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        """Yes/No question; True for Yes."""
        ...


@dataclass(frozen=True)
class HeaderEditorDeps:
    """What the header window calls outside Tk.

    ``stdlib_path``: the stdlib cache folder; ``open_folder``: shows a folder in the file browser;
    ``recheck_script``: re-checks the selected key's script after Save & Close.
    """

    dialogs: YesNoDialogs
    stdlib_path: str
    open_folder: Callable[[str], object]
    recheck_script: Callable[[], object]
    theme: Theme
    scale: float


def stdlib_fetch_click(settings: dp_global_settings, deps: HeaderEditorDeps) -> None:
    """Fetch the latest stdlib now, reload it, and offer to show the fetched file."""
    fetch_result = ds_stdlib.fetch_update(deps.stdlib_path, force_fetch=True)
    result_string = f'Fetch result: {fetch_result.name}\n\nSee fetched file?'
    settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(deps.stdlib_path)
    if deps.dialogs.askyesno('Info', result_string):
        deps.open_folder(deps.stdlib_path)


def color_header_button(button: Button, header_lines: Sequence[str] | None, theme: Theme, platform: str) -> None:
    """Mark the "Edit Headers" button green when the user header has any non-blank line."""
    has_content = header_lines is not None and any(line.strip() for line in header_lines)
    if platform == 'darwin':
        button.configure(highlightbackground=theme.ok if has_content else theme.default_button_color)
    else:
        button.configure(fg=theme.ok if has_content else 'black')  # B41: 'black' in dark mode too


class HeaderEditor:
    """The open window: checks its text, keeps the one pending check, saves and closes."""

    def __init__(self, window: Toplevel, textbox: Text, status: Label, settings: dp_global_settings) -> None:
        self._window = window
        self._textbox = textbox
        self._status = status
        self._settings = settings
        self._check_after_id: str | None = None

    def check(self, theme: Theme) -> None:
        """Store the text as the user header and show the compile result (the bad line in yellow)."""
        if not self._textbox.winfo_exists():
            return
        self._textbox.tag_remove(_ERROR_TAG, '1.0', 'end')
        program_listing = self._textbox.get('1.0', 'end-1c').replace('\r', '').split('\n')
        self._settings.user_header_line_list = program_listing
        ds_line_obj_list = make_list_of_ds_line_obj_from_str_listing(
            program_listing, source_fn=USER_HEADER_SOURCE_TAG_NO_SPACE
        )
        comp_result = dsvm_make_bytecode.make_dsb_no_exception(ds_line_obj_list, remove_unused_func=False)
        if comp_result.is_success:
            self._status.config(text='Code seems OK...', fg=theme.ok)
            return
        self._status.config(text=comp_result.error_comment, fg='red')
        line_no = abs(comp_result.error_line_number_starting_from_1)
        # The next line's start, so the whole line is highlighted.
        self._textbox.tag_add(_ERROR_TAG, f'{line_no}.0', f'{line_no + 1}.0')

    def schedule_check(self, theme: Theme, event: object = None) -> None:
        """Check CHECK_DELAY_MS after the last edit: a newer edit cancels the pending check."""
        del event
        if self._check_after_id is not None:
            self._window.after_cancel(self._check_after_id)
        self._check_after_id = self._window.after(CHECK_DELAY_MS, partial(self.check, theme))

    def save_and_close(self, deps: HeaderEditorDeps, event: object = None) -> None:
        """Store the text, close the window, re-check the selected key's script."""
        del event
        self.check(deps.theme)
        self._window.destroy()
        deps.recheck_script()


def _build_stdlib_frame(frame: LabelFrame, settings: dp_global_settings, deps: HeaderEditorDeps) -> None:
    stdlib_info_label = Label(frame, text=_STDLIB_INFO, justify='center')
    stdlib_info_label.pack(side='top', pady=(5, 5))
    # Container for buttons to ensure they are next to each other
    stdlib_btn_container = Frame(frame)
    stdlib_btn_container.pack(side='bottom', fill='x', padx=5, pady=5)
    btn_stdlib_docs = Button(stdlib_btn_container, text='StdLib Docs', command=web_links.open_stdlib_doc_url)
    btn_stdlib_docs.pack(side='left', fill='x', expand=True, padx=(0, 2))
    fetch = partial(stdlib_fetch_click, settings, deps)
    btn_fetch_latest = Button(stdlib_btn_container, text='Fetch Latest', command=fetch)
    btn_fetch_latest.pack(side='right', fill='x', expand=True, padx=(2, 0))


def _build_header_frame(frame: LabelFrame, theme: Theme) -> tuple[Button, Label, Text]:
    """The User Header frame's widgets, packed: Save & Close (no command yet), the status label, the text box."""
    top_label = Label(
        frame,
        text=f'To include this header, add  "{USER_HEADER_SOURCE_TAG_NO_SPACE}"  to your script.',
        justify='center',
    )
    top_label.pack(side='top', pady=(0, 0))
    save_btn = Button(frame, text='Save & Close')
    save_btn.pack(side='bottom', fill='x', padx=10, pady=(0, 10))
    bottom_label = Label(frame, text='Initializing...', justify='center')
    bottom_label.pack(side='bottom', pady=(5, 10))
    script_box_font = theme.monospace_font
    char_width = font.Font(root=frame, font=script_box_font).measure('0')
    textbox = Text(
        frame, relief='solid', font=script_box_font, borderwidth=1, padx=2, pady=2, spacing3=5, wrap='word', undo=True
    )
    textbox.configure(font=script_box_font, tabs=(char_width * 2))
    textbox.pack(side='top', fill='both', expand=True, padx=10)
    add_right_click_menu(textbox)
    textbox.tag_config(_ERROR_TAG, background='yellow')
    return save_btn, bottom_label, textbox


def _make_window(parent: Misc, scale: float) -> tuple[Toplevel, LabelFrame, LabelFrame]:
    window = Toplevel(parent)
    window.title(edit_header_button_name)
    window.geometry(f'{scale_px(640, scale)}x{scale_px(600, scale)}')
    # pack the StdLib frame at the BOTTOM first, so it's always visible.
    stdlib_frame = LabelFrame(window, text='duckyPad Standard Library')
    stdlib_frame.pack(side='bottom', fill='x', padx=10, pady=(0, 10))
    # pack the User Header frame to fill the REST of the space.
    user_header_frame = LabelFrame(window, text='User Header')
    user_header_frame.pack(side='top', fill='both', expand=True, padx=10, pady=10)
    return window, stdlib_frame, user_header_frame


def open_header_editor(parent: Misc, settings: dp_global_settings, deps: HeaderEditorDeps) -> None:
    """Show the header window over ``parent`` and return when it is closed."""
    window, stdlib_frame, user_header_frame = _make_window(parent, deps.scale)
    _build_stdlib_frame(stdlib_frame, settings, deps)
    save_btn, status, textbox = _build_header_frame(user_header_frame, deps.theme)
    if settings.user_header_line_list:
        textbox.insert('1.0', '\n'.join(settings.user_header_line_list))
    editor = HeaderEditor(window, textbox, status, settings)
    for sequence in _EDIT_EVENTS:
        textbox.bind(sequence, partial(editor.schedule_check, deps.theme))
    window.bind('<Escape>', partial(editor.save_and_close, deps))
    save_btn.config(command=partial(editor.save_and_close, deps))
    # Run the check immediately on window open
    editor.check(deps.theme)
    window.grab_set()
    textbox.focus_set()
    parent.wait_window(window)
