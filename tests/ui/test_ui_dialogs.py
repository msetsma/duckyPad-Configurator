"""Step 7.8: ``ui_dialogs``, the device picker, the export picker and the MSC wait.

The pickers run on a real (withdrawn) Tk root: each test queues a driver with
``after`` (``dialog_driver.driving``) that acts on the open window (select
rows, press Select, close it) the way a user would, while the picker blocks in
``wait_window``; the driver always closes the window, so a broken picker fails
the test instead of hanging it. The MSC wait
runs over a fake clock, drive lookup, status line, pump and sleep, without Tk.
"""

import tkinter
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from dialog_driver import driving

from dpconfig.entrypoints.tk.ui_dialogs import (
    MSC_POLL_S,
    MscWait,
    msc_disk_label,
    msc_drive_path,
    pick_duckypad,
    pick_profiles_to_export,
)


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
def test_b43_cancelled_folder_then_select_again_exports_duplicates(tk_root: tkinter.Tk) -> None:
    """B43 (kept): the rows are added before the folder dialog, and a cancel keeps them."""
    recorder = ExportRecorder(folders=['', 'C:/out'])
    open_after_cancel: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        _listbox(window).selection_set(1)
        _select_button(window).invoke()
        open_after_cancel.append(bool(window.winfo_exists()))
        _select_button(window).invoke()

    with driving(tk_root, act):
        pick_profiles_to_export(tk_root, NAMES, 1.0, recorder.ask_dir, recorder.export)
    assert open_after_cancel == [True]
    assert recorder.exports == [([1, 1], 'C:/out')]


@dataclass(frozen=True)
class FakeMsc:
    """A drive that shows up at a given clock reading, and a log of every outside call in order."""

    appears_at: float | None
    already_mounted: bool = False
    now: list[float] = field(default_factory=lambda: [100.0])
    calls: list[tuple[object, ...]] = field(default_factory=list)

    def clock(self) -> float:
        return self.now[0]

    def get_drive(self, label: str) -> str | None:
        self.calls.append(('get_drive', label))
        if self.already_mounted or (self.appears_at is not None and self.now[0] >= self.appears_at):
            return 'E:\\'
        return None

    def sw_reset(self, info: object, **kwargs: object) -> None:
        self.calls.append(('sw_reset', kwargs))

    def status(self, text: str) -> None:
        self.calls.append(('status', text))

    def pump(self) -> None:
        self.calls.append(('pump',))

    def sleep(self, seconds: float) -> None:
        self.calls.append(('sleep', seconds))
        self.now[0] += seconds

    def wait(self, timeout_s: float = 2, mountpoint: str | None = None) -> MscWait:
        return MscWait(
            mountpoint=mountpoint,
            timeout_s=timeout_s,
            get_drive=self.get_drive,
            sw_reset=self.sw_reset,
            status=self.status,
            pump=self.pump,
            sleep=self.sleep,
            clock=self.clock,
        )


INFO = {'hid_msg': [0, 0, 0, 0, 0, 0, 24, 0, 0, 0xAB, 0x0C, 0, 0, 0, 0, 0]}
LABEL = 'DP24_AB0C'


def test_disk_label_from_the_device_or_the_mount_point() -> None:
    assert msc_disk_label(INFO, None) == LABEL
    assert msc_disk_label(INFO, '') == LABEL
    assert msc_disk_label(INFO, 'MYPAD') == 'MYPAD'


def test_already_mounted_drive_needs_no_reboot(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeMsc(appears_at=None, already_mounted=True)
    assert msc_drive_path(INFO, fake.wait()) == 'E:\\'
    assert fake.calls == [('get_drive', LABEL)]
    assert capsys.readouterr().out == f'disk label should be {LABEL}\n'


def test_reboots_then_polls_until_the_drive_appears() -> None:
    fake = FakeMsc(appears_at=101.0)
    assert msc_drive_path(INFO, fake.wait(timeout_s=2)) == 'E:\\'
    waiting = [('status', 'duckyPad detected! Waiting for storage... 2'), ('pump',), ('sleep', MSC_POLL_S)]
    assert fake.calls == [
        ('get_drive', LABEL),
        ('sw_reset', {'reboot_into_usb_msc_mode': 1}),
        ('get_drive', LABEL),
        *waiting,
        ('get_drive', LABEL),
        ('status', 'duckyPad detected! Waiting for storage... 1'),
        ('pump',),
        ('sleep', MSC_POLL_S),
        ('get_drive', LABEL),
        ('status', ''),
    ]


def test_gives_up_after_the_timeout_and_clears_the_status() -> None:
    fake = FakeMsc(appears_at=None)
    assert msc_drive_path(INFO, fake.wait(timeout_s=1, mountpoint='MYPAD')) is None
    statuses = [call[1] for call in fake.calls if call[0] == 'status']
    assert statuses == [
        'duckyPad detected! Waiting for storage... 1',
        'duckyPad detected! Waiting for storage... 0',
        'duckyPad detected! Waiting for storage... 0',
        '',
    ]
    assert fake.calls[0] == ('get_drive', 'MYPAD')
    assert sum(1 for call in fake.calls if call[0] == 'get_drive') == 5
