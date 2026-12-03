"""Step 7.9a: ``ui_dashboard``, the Dashboard frame, its status line, and the Resources and Updates frames.

The widgets used to be built call by call in ``duckypad_config.py``. These tests
build them on the session's withdrawn Tk root and pin what the UI snapshots
also record, per frame: widget order, texts, places at scale 1 and 1.5 (the
legacy values), initial states, and which callback each button calls. The
startup app-update check runs through ``show_app_update`` after the app-update
label exists and before the firmware label does, where it ran before.
"""

import tkinter
from collections.abc import Callable
from dataclasses import dataclass, field

import pytest

from dpconfig.entrypoints.tk import ui_layout
from dpconfig.entrypoints.tk.ui_dashboard import (
    FW_UNKNOWN_TEXT,
    Dashboard,
    DashboardCallbacks,
    TkStatusLine,
    TkUpdateLabel,
    build_dashboard,
    build_footer,
    build_resource_buttons,
)
from dpconfig.entrypoints.tk.ui_theme import Theme
from dpconfig.service_layer.ui_text import edit_header_button_name
from dpconfig.service_layer.update_label import UpdateLabel


pytestmark = pytest.mark.gui

INITIAL_STATUS = '<---- Press to connect'
THEME = Theme.detect(is_dark=False, platform='win32')
Spot = tuple[str, str, str, str]
DASHBOARD_FRAME = {1.0: (('10', '0'), ('1050', '50')), 1.5: (('15', '0'), ('1575', '75'))}
DASHBOARD_CHILDREN: dict[float, list[tuple[str, str, Spot]]] = {
    1.0: [
        ('Button', 'Connect', ('5', '0', '75', '25')),
        ('Label', INITIAL_STATUS, ('90', '0', '', '')),
        ('Button', 'Save', ('800', '0', '65', '25')),
        ('Button', 'Backups', ('870', '0', '65', '25')),
        ('Button', edit_header_button_name, ('940', '0', '100', '25')),
    ],
    1.5: [
        ('Button', 'Connect', ('7', '0', '112', '37')),
        ('Label', INITIAL_STATUS, ('135', '0', '', '')),
        ('Button', 'Save', ('1200', '0', '97', '37')),
        ('Button', 'Backups', ('1305', '0', '97', '37')),
        ('Button', edit_header_button_name, ('1410', '0', '150', '37')),
    ],
}
FOOTER_FRAMES = {
    1.0: [('Resources', ('10', '525'), ('730', '70')), ('Updates', ('750', '525'), ('310', '70'))],
    1.5: [('Resources', ('15', '787'), ('1095', '105')), ('Updates', ('1125', '787'), ('465', '105'))],
}
UPDATE_LABELS = {1.0: [('5', '0'), ('5', '25')], 1.5: [('7', '0'), ('7', '37')]}


@dataclass(frozen=True)
class Calls:
    """Names of the callbacks called, in order."""

    names: list[str] = field(default_factory=list)

    def recorder(self, name: str) -> Callable[[], None]:
        def record() -> None:
            self.names.append(name)

        return record


def _callbacks(calls: Calls) -> DashboardCallbacks:
    return DashboardCallbacks(
        connect=calls.recorder('connect'),
        save=calls.recorder('save'),
        backups=calls.recorder('backups'),
        edit_header=calls.recorder('edit_header'),
    )


def _spot(widget: tkinter.Misc) -> Spot:
    assert isinstance(widget, tkinter.Place)
    info = widget.place_info()
    return (info['x'], info['y'], info['width'], info['height'])


def _frames(root: tkinter.Misc) -> list[tkinter.LabelFrame]:
    return [child for child in root.winfo_children() if isinstance(child, tkinter.LabelFrame)]


def _build(root: tkinter.Tk, scale: float, calls: Calls) -> Dashboard:
    return build_dashboard(root, scale, THEME, _callbacks(calls), INITIAL_STATUS)


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_dashboard_widgets_in_order_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    _build(tk_root, scale, Calls())
    [frame] = _frames(tk_root)
    place, size = DASHBOARD_FRAME[scale]
    assert (str(frame.cget('text')), _spot(frame)[:2], (str(frame.cget('width')), str(frame.cget('height')))) == (
        'Dashboard',
        place,
        size,
    )
    got = [(child.winfo_class(), str(child.cget('text')), _spot(child)) for child in frame.winfo_children()]
    assert got == DASHBOARD_CHILDREN[scale]


def test_dashboard_record_holds_its_widgets(tk_root: tkinter.Tk) -> None:
    dashboard = _build(tk_root, 1.0, Calls())
    [frame] = _frames(tk_root)
    _, _, save, backups, header = frame.winfo_children()
    assert (dashboard.save_button, dashboard.backup_button, dashboard.edit_header_button) == (save, backups, header)


def test_initial_states(tk_root: tkinter.Tk) -> None:
    dashboard = _build(tk_root, 1.0, Calls())
    states = [
        str(button.cget('state')) for button in _frames(tk_root)[0].winfo_children() if button.winfo_class() == 'Button'
    ]
    assert states == ['normal', 'disabled', 'normal', 'disabled']
    assert str(dashboard.save_button.cget('state')) == tkinter.DISABLED
    assert str(dashboard.edit_header_button.cget('state')) == tkinter.DISABLED


def test_status_line_shows_the_initial_text_in_the_link_colour(tk_root: tkinter.Tk) -> None:
    dashboard = _build(tk_root, 1.0, Calls())
    label = _frames(tk_root)[0].winfo_children()[1]
    assert dashboard.status.get() == INITIAL_STATUS
    assert str(label.cget('textvariable')) == str(dashboard.status)
    assert str(label.cget('foreground')) == THEME.link
    dashboard.status.set('connected')
    assert str(label.cget('text')) == 'connected'


def test_buttons_call_their_callbacks(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    _build(tk_root, 1.0, calls)
    for button in _frames(tk_root)[0].winfo_children():
        if isinstance(button, tkinter.Button):
            button.config(state=tkinter.NORMAL)
            button.invoke()
    assert calls.names == ['connect', 'save', 'backups', 'edit_header']


def test_root_updates_once_after_the_frame_is_placed(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[list[tuple[str, str, str]], bool]] = []

    def update() -> None:
        frames = _frames(tk_root)
        placed = [
            (str(frame.cget('text')), frame.place_info().get('x'), frame.place_info().get('y')) for frame in frames
        ]
        seen.append((placed, any(frame.winfo_children() for frame in frames)))

    monkeypatch.setattr(tk_root, 'update', update)
    _build(tk_root, 1.0, Calls())
    assert seen == [([('Dashboard', *DASHBOARD_FRAME[1.0][0])], False)]


def test_status_line_adapter(tk_root: tkinter.Tk) -> None:
    pumped: list[str] = []
    var = tkinter.StringVar(master=tk_root, value='start')
    status = TkStatusLine(var, lambda: pumped.append(var.get()))
    assert status.get() == 'start'
    status.set('Saving...')
    assert (var.get(), status.get()) == ('Saving...', 'Saving...')
    status.update()
    assert pumped == ['Saving...']


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_footer_frames_and_labels_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    footer = build_footer(tk_root, scale, lambda label: label.config(text='This app: Up to date'))
    resources, updates = _frames(tk_root)
    got = [
        (str(frame.cget('text')), _spot(frame)[:2], (str(frame.cget('width')), str(frame.cget('height'))))
        for frame in (resources, updates)
    ]
    assert got == FOOTER_FRAMES[scale]
    labels = updates.winfo_children()
    assert [_spot(label)[:2] for label in labels] == UPDATE_LABELS[scale]
    assert (footer.resources_frame, footer.fw_update_label) == (resources, labels[1])
    assert [str(label.cget('text')) for label in labels] == ['This app: Up to date', FW_UNKNOWN_TEXT]


def test_app_update_check_runs_once_before_the_firmware_label_exists(tk_root: tkinter.Tk) -> None:
    seen: list[tuple[tkinter.Label, int]] = []

    def show_app_update(label: tkinter.Label) -> None:
        seen.append((label, len(label.master.winfo_children())))

    footer = build_footer(tk_root, 1.0, show_app_update)
    app_label, fw_label = _frames(tk_root)[1].winfo_children()
    assert seen == [(app_label, 1)]
    assert fw_label is footer.fw_update_label


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_resource_buttons_in_table_order_with_their_commands(tk_root: tkinter.Tk, scale: float) -> None:
    calls = Calls()
    frame = tkinter.LabelFrame(tk_root)
    table = ui_layout.resource_buttons(scale)
    build_resource_buttons(frame, scale, {button.key: calls.recorder(button.key) for button in table})
    buttons = frame.winfo_children()
    expected = [
        (button.text, (str(button.place.x), str(button.place.y), str(button.place.width), '')) for button in table
    ]
    assert [(str(button.cget('text')), _spot(button)) for button in buttons] == expected
    for button in buttons:
        assert isinstance(button, tkinter.Button)
        button.invoke()
    assert calls.names == [button.key for button in table]


def test_update_label_adapter(tk_root: tkinter.Tk) -> None:
    """The hand cursor and the click go together, also back to a label without a click (B98)."""
    label = tkinter.Label(tkinter.Toplevel(tk_root))  # the root is withdrawn and gets no pointer events
    view = TkUpdateLabel(label)
    clicks: list[str] = []

    def options() -> list[str]:
        return [str(label.cget(name)) for name in ('text', 'fg', 'bg', 'cursor')]

    view.show(UpdateLabel('Update!', 'black', 'orange', clickable=True), lambda: clicks.append('click'))
    assert options() == ['Update!', 'black', 'orange', 'hand2']
    label.pack()
    tk_root.update()
    label.event_generate('<Button-1>')
    assert clicks == ['click']
    view.show(UpdateLabel('Up to date', 'grey', 'white', clickable=False), None)
    assert options() == ['Up to date', 'grey', 'white', '']
    assert not label.bind('<Button-1>')
