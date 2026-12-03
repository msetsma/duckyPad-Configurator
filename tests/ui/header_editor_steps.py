"""Handler-runner steps for the "Edit Headers" window (step 7.8).

The window is modal: ``ui_header_editor.open_header_editor`` blocks in
``root.wait_window``. Each step replaces that wait with a function that acts on
the open window (presses its buttons, types, presses Escape) the way a user
would, then lets the GUI's wrapper finish (``update_header_button_color``).
"""

import sys
import tkinter
from collections.abc import Callable

from handler_support import Context, Namespace, Observed, app_of, finish_startup_checks, set_text, state_of


__all__ = ['step_header_editor', 'step_stdlib_fetch']


def _descendants(widget: tkinter.Misc) -> list[tkinter.Misc]:
    found: list[tkinter.Misc] = []
    for child in widget.winfo_children():
        found.extend([child, *_descendants(child)])
    return found


def _button(window: tkinter.Misc, text: str) -> tkinter.Button:
    return next(w for w in _descendants(window) if isinstance(w, tkinter.Button) and w.cget('text') == text)


def _header_textbox(window: tkinter.Misc) -> tkinter.Text:
    return next(w for w in _descendants(window) if isinstance(w, tkinter.Text))


def _in_header_editor(ctx: Context, act: Callable[[tkinter.Toplevel], None]) -> list[dict[str, object]]:
    """Press "Edit Headers"; instead of waiting for the user, ``act`` on the open window (step 7.8).

    Returns the calls of ``check_syntax`` the window made (its deps read the GUI's ``check_syntax`` per click).
    """
    g = ctx.g
    root = app_of(g).root
    rechecks: list[dict[str, object]] = []
    real_check_syntax = g['check_syntax']

    def drive(window: tkinter.Toplevel) -> None:
        act(window)
        if window.winfo_exists():
            window.destroy()

    root.wait_window = drive
    g['check_syntax'] = lambda **kwargs: rechecks.append(kwargs)
    try:
        app_of(g).dashboard.edit_header_button.invoke()
    finally:
        del root.wait_window
        g['check_syntax'] = real_check_syntax
    return rechecks


def _header_marked(g: Namespace) -> bool:
    """Whether "Edit Headers" shows the green "has content" colour (``highlightbackground`` on macOS)."""
    option = 'highlightbackground' if sys.platform == 'darwin' else 'fg'
    return str(app_of(g).dashboard.edit_header_button.cget(option)) == app_of(g).theme.ok


def step_stdlib_fetch(ctx: Context) -> Observed:
    """Fetch Latest in the header window, its result (the timer applies it in the app), answer No, then Save & Close: the stdlib is reloaded, the header kept."""
    settings = state_of(ctx.g).session.settings
    settings.stdlib_line_list = []
    header_before = list(settings.user_header_line_list)
    ctx.dialogs.answer('askyesno', False)

    def act(window: tkinter.Toplevel) -> None:
        _button(window, 'Fetch Latest').invoke()
        finish_startup_checks(ctx.g)
        window.update()
        _button(window, 'Save & Close').invoke()

    rechecks = _in_header_editor(ctx, act)
    return {
        'stdlib_reloaded': bool(settings.stdlib_line_list),
        'header_kept': settings.user_header_line_list == header_before,
        'rechecks': rechecks,
    }


def step_header_editor(ctx: Context) -> Observed:
    """Blank the header and Save & Close, then type it back and press Escape.

    Each stores the text, re-checks the key script and recolours the button. The
    second edit puts the loaded header back, which later steps' scripts include.
    """
    g = ctx.g
    settings = state_of(g).session.settings
    loaded = '\n'.join(settings.user_header_line_list)
    seen: Observed = {}

    def blank_and_save(window: tkinter.Toplevel) -> None:
        box = _header_textbox(window)
        seen['opened_with_header'] = box.get('1.0', 'end-1c') == loaded
        set_text(box, '  \n')
        _button(window, 'Save & Close').invoke()

    def retype_and_escape(window: tkinter.Toplevel) -> None:
        box = _header_textbox(window)
        set_text(box, loaded)
        box.focus_force()
        window.update()
        box.event_generate('<Escape>')

    seen['save_rechecks'] = _in_header_editor(ctx, blank_and_save)
    seen.update(saved=list(settings.user_header_line_list), marked_after_save=_header_marked(g))
    seen['escape_rechecks'] = _in_header_editor(ctx, retype_and_escape)
    seen.update(header_restored='\n'.join(settings.user_header_line_list) == loaded)
    seen.update(marked_after_escape=_header_marked(g))
    return seen
