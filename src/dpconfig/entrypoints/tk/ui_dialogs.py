"""The GUI's own modal windows (step 7.8).

Moved from ``duckypad_config.py`` with their behaviour unchanged. Each window
takes a ``parent`` (the app's root), grabs the input and blocks in
``parent.wait_window`` until it closes, as before. The firmware prompts, the
model question and the other message boxes are not here: they are plain
``messagebox`` calls (in ``fw_gate``, ``connect_flow`` and the GUI's handlers),
not windows of their own. The wait for the Pro's USB drive is ``drive_wait``
(since step 8.4). ``show_root_notice`` is the exception: ``tk_gui`` gives it to
``web_links.open_url_safe``, which knows no toolkit.
"""

from collections.abc import Callable, Sequence
from tkinter import Button, IntVar, Label, Listbox, Misc, TclError, Toplevel, messagebox

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common.web_links import ROOT_BROWSER_NOTICE
from dpconfig.service_layer.app_config import scale_px


__all__ = ['pick_duckypad', 'pick_profiles_to_export', 'show_root_notice']

_FIXED_FONT = 'TkFixedFont'


def show_root_notice() -> None:
    """Say that root cannot open the browser; B70: ``TclError`` and ``RuntimeError`` are printed, others propagate."""
    try:
        messagebox.showinfo(title='Info', message=ROOT_BROWSER_NOTICE)
    except (TclError, RuntimeError) as e:
        console.info('%s', e)


def _modal_window(parent: Misc, title: str, size: tuple[int, int], scale: float) -> Toplevel:
    """A fixed-size window over ``parent`` that takes the input grab and the focus."""
    window = Toplevel(parent)
    window.title(title)
    window.geometry(f'{scale_px(size[0], scale)}x{scale_px(size[1], scale)}')
    window.resizable(width=False, height=False)
    window.grab_set()
    window.focus_set()
    return window


def pick_duckypad(parent: Misc, rows: Sequence[str], scale: float) -> int:
    """Ask which of several duckyPads to use; the picked row's index, -1 when the window is closed."""
    window = _modal_window(parent, 'Select-a-duckyPad', (360, 320), scale)
    heading = Label(master=window, text='Multiple duckyPads detected!\nDouble click to select one')
    heading.place(x=scale_px(90, scale), y=scale_px(10, scale))
    columns = Label(master=window, text=f'{"Model":<16}{"Serial":<10}Firmware', font=_FIXED_FONT)
    columns.place(x=scale_px(50, scale), y=scale_px(50, scale))
    selected = IntVar(master=parent)
    selected.set(-1)

    def on_select(event: object = None) -> None:
        del event
        this_selection = listbox.curselection()
        if len(this_selection) == 0:
            return
        selected.set(this_selection[0])
        window.destroy()

    listbox = Listbox(window, height=16, exportselection=0, font=_FIXED_FONT, selectmode='single')
    listbox.insert('end', *rows)
    listbox.place(x=scale_px(20, scale), y=scale_px(70, scale), width=scale_px(320, scale), height=scale_px(200, scale))
    listbox.bind('<Double-Button>', on_select)
    select_button = Button(window, text='Select', command=on_select)
    select_button.place(x=scale_px(20, scale), y=scale_px(280, scale), width=scale_px(320, scale))
    parent.wait_window(window)
    return selected.get()


def pick_profiles_to_export(
    parent: Misc,
    names: Sequence[str],
    scale: float,
    ask_dir: Callable[[], str],
    export: Callable[[Sequence[int], str], object],
) -> None:
    """Ask which profiles to export and where, then call ``export(rows, folder)`` once the window is closed."""
    window = _modal_window(parent, 'Select-a-Profile', (256, 390), scale)
    heading = Label(master=window, text='Select the Profile(s) to Export:')
    heading.place(x=scale_px(50, scale), y=scale_px(10, scale))

    def on_select() -> None:
        selected_profiles: tuple[int, ...] = tuple(listbox.curselection())
        if not selected_profiles:
            return
        zip_output_dir = ask_dir()
        if len(zip_output_dir) <= 0:
            return
        window.destroy()
        export(selected_profiles, zip_output_dir)

    listbox = Listbox(window, height=16, exportselection=1, selectmode='multiple')
    listbox.insert('end', *names)
    listbox.place(x=scale_px(20, scale), y=scale_px(40, scale), width=scale_px(210, scale), height=scale_px(300, scale))
    select_button = Button(window, text='Select', command=on_select)
    select_button.place(x=scale_px(20, scale), y=scale_px(350, scale), width=scale_px(210, scale))
    parent.wait_window(window)
