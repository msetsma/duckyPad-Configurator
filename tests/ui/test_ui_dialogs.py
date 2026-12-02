"""Step 7.8: ``ui_dialogs``, the device picker and the export picker.

The pickers run on a real (withdrawn) Tk root: each test queues a driver with
``after`` (``dialog_driver.driving``) that acts on the open window (select
rows, press Select, close it) the way a user would, while the picker blocks in
``wait_window``; the driver always closes the window, so a broken picker fails
the test instead of hanging it. The MSC wait is in
``tests/services/test_drive_wait.py`` (step 8.4).
"""

import tkinter
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from dialog_driver import driving

from dpconfig.entrypoints.tk.ui_dialogs import pick_duckypad, pick_profiles_to_export


ROWS = (
    ' duckyPad Pro      AAAA        3.0.0',
    ' duckyPad(2020)    BBBB        3.0.0',
    ' duckyPad Pro      CCCC        3.0.0',
)
NAMES = ('Coding', 'Media', 'Gaming')


def _child(window: tkinter.Misc, kind: type[tkinter.Widget]) -> tkinter.Widget:
    return next(child for child in window.winfo_children() if isinstance(child, kind))


def _listbox(window: tkinter.Misc) -> tkinter.Listbox:
    box = _child(window, tkinter.Listbox)
    assert isinstance(box, tkinter.Listbox)
    return box


def _select_button(window: tkinter.Misc) -> tkinter.Button:
    button = _child(window, tkinter.Button)
    assert isinstance(button, tkinter.Button)
    return button


@pytest.mark.gui
def test_device_picker_returns_the_selected_row(tk_root: tkinter.Tk) -> None:
    seen: dict[str, object] = {}

    def act(window: tkinter.Toplevel) -> None:
        seen.update(title=window.title(), rows=_listbox(window).get(0, 'end'), modal=window.grab_current() is window)
        _listbox(window).selection_set(1)
        _select_button(window).invoke()
        seen['closed'] = not window.winfo_exists()

    with driving(tk_root, act):
        picked = pick_duckypad(tk_root, ROWS, 1.0)
    assert picked == 1
    assert seen == {'title': 'Select-a-duckyPad', 'rows': ROWS, 'modal': True, 'closed': True}


@pytest.mark.gui
def test_device_picker_returns_minus_one_when_closed(tk_root: tkinter.Tk) -> None:
    with driving(tk_root, lambda window: None):
        picked = pick_duckypad(tk_root, ROWS, 1.0)
    assert picked == -1


@pytest.mark.gui
def test_device_picker_select_without_a_row_keeps_the_window(tk_root: tkinter.Tk) -> None:
    still_open: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        _select_button(window).invoke()
        still_open.append(bool(window.winfo_exists()))

    with driving(tk_root, act):
        picked = pick_duckypad(tk_root, ROWS, 1.0)
    assert picked == -1
    assert still_open == [True]


def _record_requested_sizes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record each size string a ``Toplevel`` asks for while the test runs.

    The test reads the requested size, not ``geometry()`` after layout: a tiling
    window manager (e.g. komorebi on Windows) may resize the window it grants.
    """
    requested: list[str] = []
    real_geometry = tkinter.Toplevel.geometry

    def geometry(window: tkinter.Toplevel, new_geometry: str | None = None) -> str | None:
        if new_geometry is not None:
            requested.append(new_geometry)
        return real_geometry(window, new_geometry)

    monkeypatch.setattr(tkinter.Toplevel, 'geometry', geometry)
    return requested


@pytest.mark.gui
def test_device_picker_layout_follows_the_scale(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}
    requested = _record_requested_sizes(monkeypatch)

    def act(window: tkinter.Toplevel) -> None:
        window.update_idletasks()
        seen.update(size=requested, resizable=window.resizable())
        seen['double_click_bound'] = bool(_listbox(window).bind('<Double-Button>'))
        place = _listbox(window).place_info()
        seen['listbox'] = [place[key] for key in ('x', 'y', 'width', 'height')]

    with driving(tk_root, act):
        pick_duckypad(tk_root, ROWS, 1.5)
    assert seen == {
        'size': ['540x480'],
        'resizable': (False, False),
        'double_click_bound': True,
        'listbox': ['30', '105', '480', '300'],
    }


@dataclass(frozen=True)
class ExportRecorder:
    """The export picker's folder dialog answers and the exports it started."""

    folders: list[str]
    asked: list[None] = field(default_factory=list)
    exports: list[tuple[list[int], str]] = field(default_factory=list)

    def ask_dir(self) -> str:
        self.asked.append(None)
        return self.folders.pop(0)

    def export(self, rows: Sequence[int], folder: str) -> None:
        self.exports.append((list(rows), folder))


@pytest.mark.gui
def test_export_picker_exports_the_selected_rows(tk_root: tkinter.Tk) -> None:
    recorder = ExportRecorder(folders=['C:/out'])
    seen: dict[str, object] = {}

    def act(window: tkinter.Toplevel) -> None:
        seen.update(title=window.title(), names=_listbox(window).get(0, 'end'))
        _listbox(window).selection_set(0)
        _listbox(window).selection_set(2)
        _select_button(window).invoke()
        seen['closed'] = not window.winfo_exists()

    with driving(tk_root, act):
        pick_profiles_to_export(tk_root, NAMES, 1.0, recorder.ask_dir, recorder.export)
    assert seen == {'title': 'Select-a-Profile', 'names': NAMES, 'closed': True}
    assert recorder.exports == [([0, 2], 'C:/out')]


@pytest.mark.gui
def test_export_picker_without_a_row_asks_nothing(tk_root: tkinter.Tk) -> None:
    recorder = ExportRecorder(folders=[])
    with driving(tk_root, lambda window: _select_button(window).invoke()):
        pick_profiles_to_export(tk_root, NAMES, 1.0, recorder.ask_dir, recorder.export)
    assert (recorder.asked, recorder.exports) == ([], [])


@pytest.mark.gui
def test_export_picker_closed_exports_nothing(tk_root: tkinter.Tk) -> None:
    recorder = ExportRecorder(folders=[])
    with driving(tk_root, lambda window: None):
        pick_profiles_to_export(tk_root, NAMES, 1.0, recorder.ask_dir, recorder.export)
    assert recorder.exports == []


@pytest.mark.gui
def test_export_after_a_cancelled_folder_exports_only_the_rows_selected_now(tk_root: tkinter.Tk) -> None:
    """B43 (fixed): a cancelled folder dialog kept its rows, so the next Select exported them too."""
    recorder = ExportRecorder(folders=['', 'C:/out'])
    open_after_cancel: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        _listbox(window).selection_set(1)
        _select_button(window).invoke()
        open_after_cancel.append(bool(window.winfo_exists()))
        _listbox(window).selection_clear(1)
        _listbox(window).selection_set(2)
        _select_button(window).invoke()

    with driving(tk_root, act):
        pick_profiles_to_export(tk_root, NAMES, 1.0, recorder.ask_dir, recorder.export)
    assert open_after_cancel == [True]
    assert recorder.exports == [([2], 'C:/out')]
