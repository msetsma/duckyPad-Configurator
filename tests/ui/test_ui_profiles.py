"""Step 7.9b: ``ui_profiles``, the Profiles frame, its Import and Export buttons and its Tk adapters.

The widgets used to be built call by call in ``duckypad_config.py``. These tests
build them on the session's withdrawn Tk root and pin what the UI snapshots
also record: widget order, texts, places at scale 1 and 1.5 (copied from
``tests/ui/golden/win32/startup*.txt``), initial states, the order of the
variable and Checkbutton names, and which callback each widget calls.
"""

import gc
import re
import tkinter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest

from ui_profiles import (
    Profiles,
    ProfilesCallbacks,
    TkProfileDialogs,
    TkProfileListView,
    TransferCallbacks,
    build_profiles,
    build_transfer_buttons,
)


pytestmark = pytest.mark.gui

# (class, text, (x, y, width, height)) per child; '' where the place option is not set.
Child = tuple[str, str, tuple[str, str, str, str]]
CHILDREN: dict[float, list[Child]] = {
    1.0: [
        ('Listbox', '', ('32', '5', '182', '270')),
        ('Button', '↑', ('5', '60', '20', '40')),
        ('Button', 'X', ('5', '110', '20', '40')),
        ('Button', '↓', ('5', '160', '20', '40')),
        ('Button', 'New', ('20', '285', '104', '25')),
        ('Button', 'Duplicate', ('129', '285', '104', '25')),
        ('Button', 'Rename', ('163', '315', '70', '25')),
        ('Label', 'Background Color:', ('40', '350', '', '')),
        ('Label', '', ('160', '350', '60', '20')),
        ('Label', '', ('160', '380', '60', '20')),
        ('Checkbutton', 'Dim Unused Keys', ('20', '425', '', '')),
        ('Label', 'Increase RE Sensitivity:', ('40', '405', '', '')),
        ('Checkbutton', 'Upper', ('170', '405', '', '')),
        ('Checkbutton', 'Lower', ('170', '425', '', '')),
        ('Checkbutton', 'Custom Key-down\nColor', ('20', '370', '', '')),
        ('Button', 'Import', ('20', '315', '70', '25')),
        ('Button', 'Export', ('91', '315', '70', '25')),
    ],
    1.5: [
        ('Listbox', '', ('48', '7', '273', '405')),
        ('Button', '↑', ('7', '90', '30', '60')),
        ('Button', 'X', ('7', '165', '30', '60')),
        ('Button', '↓', ('7', '240', '30', '60')),
        ('Button', 'New', ('30', '427', '156', '37')),
        ('Button', 'Duplicate', ('194', '427', '156', '37')),
        ('Button', 'Rename', ('245', '471', '105', '37')),
        ('Label', 'Background Color:', ('60', '525', '', '')),
        ('Label', '', ('240', '525', '90', '30')),
        ('Label', '', ('240', '570', '90', '30')),
        ('Checkbutton', 'Dim Unused Keys', ('30', '637', '', '')),
        ('Label', 'Increase RE Sensitivity:', ('60', '607', '', '')),
        ('Checkbutton', 'Upper', ('255', '607', '', '')),
        ('Checkbutton', 'Lower', ('255', '637', '', '')),
        ('Checkbutton', 'Custom Key-down\nColor', ('30', '555', '', '')),
        ('Button', 'Import', ('30', '471', '105', '37')),
        ('Button', 'Export', ('136', '471', '105', '37')),
    ],
}
FRAME = {1.0: (('10', '50'), ('260', '473')), 1.5: (('15', '75'), ('390', '709'))}
BUTTON_NAMES = ['!button', *(f'!button{index}' for index in range(2, 9))]
LABEL_NAMES = ['!label', '!label2', '!label3', '!label4']


@dataclass(frozen=True)
class Calls:
    """Names of the callbacks called, in order."""

    names: list[str] = field(default_factory=list)

    def recorder(self, name: str) -> Callable[..., None]:
        def record(*args: object) -> None:
            del args
            self.names.append(name)

        record.__name__ = f'record_{name}'
        return record


def _callbacks(calls: Calls) -> ProfilesCallbacks:
    names = ['select', 'shift_up', 'remove', 'shift_down', 'add', 'duplicate', 'rename']
    names += ['bg_color', 'kd_color', 'dim_unused', 'halfstep', 'kd_checkbox']
    return ProfilesCallbacks(**{name: calls.recorder(name) for name in names})


def _transfer(calls: Calls) -> TransferCallbacks:
    return TransferCallbacks(import_profiles=calls.recorder('import'), export_profiles=calls.recorder('export'))


def _build(root: tkinter.Tk, scale: float = 1.0, calls: Calls | None = None) -> Profiles:
    record = calls if calls is not None else Calls()
    profiles = build_profiles(root, scale, _callbacks(record))
    build_transfer_buttons(profiles, _transfer(record))
    return profiles


def _spot(widget: tkinter.Misc) -> tuple[str, str, str, str]:
    assert isinstance(widget, tkinter.Place)
    info = widget.place_info()
    return (info['x'], info['y'], info['width'], info['height'])


def _text(widget: tkinter.Misc) -> str:
    return '' if widget.winfo_class() == 'Listbox' else str(widget.cget('text'))


def _suffix(name: str) -> int:
    match = re.search(r'(\d+)$', name)
    assert match is not None, name
    return int(match.group(1))


# ---------------------------------------------------------------- order, places, options


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_children_in_creation_order_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    profiles = _build(tk_root, scale)
    frame = profiles.frame
    place, size = FRAME[scale]
    assert (str(frame.cget('text')), _spot(frame)[:2], (str(frame.cget('width')), str(frame.cget('height')))) == (
        'Profiles',
        place,
        size,
    )
    got = [(child.winfo_class(), _text(child), _spot(child)) for child in frame.winfo_children()]
    assert got == CHILDREN[scale]
    assert int(profiles.buttons.add.place_info()['width']) == int(frame.winfo_width() / 2.5)


def test_measured_button_width_at_scale_1(tk_root: tkinter.Tk) -> None:
    assert int(_build(tk_root).buttons.add.place_info()['width']) == 104


def test_import_and_export_come_last(tk_root: tkinter.Tk) -> None:
    profiles = build_profiles(tk_root, 1.0, _callbacks(Calls()))
    assert len(profiles.frame.winfo_children()) == 15
    transfer = build_transfer_buttons(profiles, _transfer(Calls()))
    assert profiles.frame.winfo_children()[-2:] == [transfer.import_button, transfer.export_button]


def test_per_parent_widget_names(tk_root: tkinter.Tk) -> None:
    children = _build(tk_root).frame.winfo_children()
    assert [child.winfo_name() for child in children if child.winfo_class() == 'Button'] == BUTTON_NAMES
    assert [child.winfo_name() for child in children if child.winfo_class() == 'Label'] == LABEL_NAMES


def test_record_holds_the_widgets_in_order(tk_root: tkinter.Tk) -> None:
    profiles = _build(tk_root)
    children = profiles.frame.winfo_children()
    buttons, options = profiles.buttons, profiles.options
    assert children[0] is profiles.listbox
    assert children[1:7] == [buttons.up, buttons.remove, buttons.down, buttons.add, buttons.duplicate, buttons.rename]
    assert children[8:10] == [options.bg_color_swatch, options.kd_color_swatch]
    boxes = [options.dim_unused.box, options.upper_halfstep.box, options.lower_halfstep.box]
    assert [children[10], children[12], children[13], children[14]] == [*boxes, options.keydown_color.box]


def test_initial_states_and_options(tk_root: tkinter.Tk) -> None:
    profiles = _build(tk_root)
    children = profiles.frame.winfo_children()
    for child in children:
        if child.winfo_class() in {'Button', 'Checkbutton'}:
            assert str(child.cget('state')) == tkinter.DISABLED, _text(child)
    listbox = profiles.listbox
    assert (int(listbox.cget('height')), int(listbox.cget('exportselection'))) == (16, 0)
    assert str(listbox.cget('listvariable')) == str(profiles.names)
    for swatch in (profiles.options.bg_color_swatch, profiles.options.kd_color_swatch):
        assert (int(swatch.cget('borderwidth')), str(swatch.cget('relief'))) == (1, 'solid')
    keydown = profiles.options.keydown_color.box
    assert (str(keydown.cget('anchor')), str(keydown.cget('justify'))) == ('w', 'left')
    dim = profiles.options.dim_unused.box
    assert (str(dim.cget('anchor')), str(dim.cget('justify'))) == ('center', 'center')


def test_root_updates_once_before_any_child_exists(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[int]] = []

    def update() -> None:
        frames = [child for child in tk_root.winfo_children() if isinstance(child, tkinter.LabelFrame)]
        seen.append([len(frame.winfo_children()) for frame in frames])

    monkeypatch.setattr(tk_root, 'update', update)
    build_profiles(tk_root, 1.0, _callbacks(Calls()))
    assert seen == [[0]]


# ---------------------------------------------------------------- variable and Checkbutton names


def test_variables_and_checkbuttons_are_named_in_the_old_order(tk_root: tkinter.Tk) -> None:
    profiles = _build(tk_root)
    options = profiles.options
    toggles = [options.dim_unused, options.upper_halfstep, options.lower_halfstep, options.keydown_color]
    variables = [str(profiles.names), *(str(toggle.var) for toggle in toggles)]
    numbers = [_suffix(name) for name in variables]
    assert numbers == sorted(numbers)
    assert len(set(numbers)) == len(numbers)
    for toggle in toggles:
        assert str(toggle.box.cget('variable')) == str(toggle.var)
    box_numbers = [_suffix(toggle.box.winfo_name()) for toggle in toggles]
    assert box_numbers == sorted(box_numbers)
    assert len(set(box_numbers)) == len(box_numbers)


def test_variables_live_while_the_record_is_held(tk_root: tkinter.Tk) -> None:
    profiles = _build(tk_root)
    gc.collect()
    options = profiles.options
    variables = [profiles.names, *(t.var for t in (options.dim_unused, options.upper_halfstep))]
    variables += [options.lower_halfstep.var, options.keydown_color.var]
    for var in variables:
        assert tk_root.tk.call('info', 'exists', str(var)) == 1


# ---------------------------------------------------------------- callbacks


def test_buttons_and_boxes_call_their_callbacks(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    profiles = _build(tk_root, calls=calls)
    for child in profiles.frame.winfo_children():
        if isinstance(child, tkinter.Button | tkinter.Checkbutton):
            child.config(state=tkinter.NORMAL)
            child.invoke()
    expected = ['shift_up', 'remove', 'shift_down', 'add', 'duplicate', 'rename']
    expected += ['dim_unused', 'halfstep', 'halfstep', 'kd_checkbox', 'import', 'export']
    assert calls.names == expected


def test_bindings_reach_their_callbacks(tk_root: tkinter.Tk) -> None:
    """Each binding runs a registered Tcl command named ``<digits><callback __name__>``.

    The digits are the id of tkinter's wrapper, not of the callback, so the name is what
    tells the callbacks apart (it catches a background / key-down swap).
    """
    callbacks = _callbacks(Calls())
    profiles = build_profiles(tk_root, 1.0, callbacks)
    bound: list[tuple[tkinter.Misc, str, Any]] = [
        (profiles.listbox, '<<ListboxSelect>>', callbacks.select),
        (profiles.options.bg_color_swatch, '<Button-1>', callbacks.bg_color),
        (profiles.options.kd_color_swatch, '<Button-1>', callbacks.kd_color),
    ]
    for widget, sequence, callback in bound:
        match = re.search(r'\[(\d+)(\w+) ', widget.bind(sequence))
        assert match is not None, sequence
        assert match.group(2) == callback.__name__
        assert tk_root.tk.call('info', 'commands', match.group(1) + match.group(2))


# ---------------------------------------------------------------- adapters


def test_list_view_reads_the_selection_and_the_boxes(tk_root: tkinter.Tk) -> None:
    profiles = _build(tk_root)
    view = TkProfileListView(profiles)
    profiles.listbox.insert('end', 'a', 'b', 'c')
    assert view.selection() == ()
    view.reselect(1, 3)
    assert view.selection() == (1,)
    view.reselect(3, 3)
    assert view.selection() == ()
    options = profiles.options
    assert (view.dim_unused(), view.halfstep(), view.kd_checked()) == (False, (False, False), False)
    for toggle in (options.dim_unused, options.lower_halfstep, options.keydown_color):
        toggle.var.set(1)
    assert (view.dim_unused(), view.halfstep(), view.kd_checked()) == (True, (False, True), True)


@dataclass(frozen=True)
class Recorder:
    """A dialog function: records its call, returns ``answer``."""

    answer: object
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = field(default_factory=list)

    def __call__(self, *args: object, **kwargs: object) -> Any:
        self.calls.append((args, kwargs))
        return self.answer


def test_dialogs_adapter(tk_root: tkinter.Tk) -> None:
    ask_string, ask_color, show_info = Recorder('typed'), Recorder(((1, 2, 3), '#010203')), Recorder('ok')
    dialogs = TkProfileDialogs(tk_root, ask_string, ask_color, show_info)
    assert dialogs.askstring('Input', 'New profile name?') == 'typed'
    assert dialogs.askstring('Input', 'New name?', initial='Old') == 'typed'
    assert ask_string.calls == [
        (('Input', 'New profile name?'), {'parent': tk_root}),
        (('Input', 'New name?'), {'parent': tk_root, 'initialvalue': 'Old'}),
    ]
    assert dialogs.pick_color((4, 5, 6), 'Pick') == (1, 2, 3)
    assert ask_color.calls == [((), {'color': (4, 5, 6), 'title': 'Pick'})]
    assert dialogs.showinfo('howdy!', 'text') == 'ok'
    assert show_info.calls == [(('howdy!', 'text'), {})]


def test_dialogs_adapter_passes_a_cancelled_colour_on(tk_root: tkinter.Tk) -> None:
    dialogs = TkProfileDialogs(tk_root, Recorder(None), Recorder((None, None)), Recorder(None))
    assert dialogs.pick_color(None, 'Pick') is None
    assert dialogs.askstring('Input', 'New name?') is None
