"""Step 7.9d: ``ui_key_config``, the Key Config frame and its Tk adapters.

The widgets used to be built call by call in ``duckypad_config.py``. These tests
build them on the session's withdrawn Tk root and pin what the UI snapshots
also record: widget order, names, texts, places at scale 1 and 1.5 (copied from
``tests/ui/golden/win32/startup*.txt``, with a Profiles-sized frame on the
left), initial states, the order of the variable and Checkbutton names and
which callback each widget calls; plus the three ``root.update()`` points and
the adapters ``key_config_flow`` talks through.
"""

import gc
import re
import tkinter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest

from ui_key_config import (
    KEY_NAME_LIMIT_DP20,
    KEY_NAME_LIMIT_LANDSCAPE,
    KEY_NAME_LIMIT_PORTRAIT,
    KeyConfig,
    KeyConfigCallbacks,
    TkColorPicker,
    TkKeyConfigView,
    build_key_config,
)


pytestmark = pytest.mark.gui

# (class, text, (x, y, width, height)) per child; '' where the place option is not set.
Child = tuple[str, str, tuple[str, str, str, str]]
CHILDREN: dict[float, list[Child]] = {
    1.0: [
        ('Label', '', ('5', '7', '', '')),
        ('Text', '', ('107', '5', '80', '40')),
        ('Button', 'Remove\nKey', ('200', '5', '80', '40')),
        ('Checkbutton', 'Custom Key Color', ('15', '55', '', '')),
        ('Checkbutton', 'Press Any Key to Abort', ('15', '75', '', '')),
        ('Checkbutton', 'Disable Auto-Repeat', ('15', '95', '', '')),
        ('Label', '', ('150', '57', '60', '20')),
    ],
    1.5: [
        ('Label', '', ('7', '10', '', '')),
        ('Text', '', ('160', '7', '120', '60')),
        ('Button', 'Remove\nKey', ('300', '7', '120', '60')),
        ('Checkbutton', 'Custom Key Color', ('22', '82', '', '')),
        ('Checkbutton', 'Press Any Key to Abort', ('22', '112', '', '')),
        ('Checkbutton', 'Disable Auto-Repeat', ('22', '142', '', '')),
        ('Label', '', ('225', '85', '90', '30')),
    ],
}
# The Profiles frame's place and size, then the Key Config frame's place and size.
FRAMES = {
    1.0: ((10, 50, 260, 473), (('280', '380'), ('300', '143'))),
    1.5: ((15, 75, 390, 709), (('420', '570'), ('450', '214'))),
}
NAMES = ['!label', '!text', '!button', '!label2']
CALLBACK_NAMES = ('name_modified', 'remove', 'custom_color', 'allow_abort', 'dont_repeat', 'color')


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


def _callbacks(calls: Calls) -> KeyConfigCallbacks:
    return KeyConfigCallbacks(**{name: calls.recorder(name) for name in CALLBACK_NAMES})


def _left_frame(root: tkinter.Tk, scale: float) -> tkinter.LabelFrame:
    """A frame where the Profiles frame sits, measured by ``build_key_config``."""
    x, y, width, height = FRAMES[scale][0]
    frame = tkinter.LabelFrame(root, text='Profiles', width=width, height=height)
    frame.place(x=x, y=y)
    root.update()
    return frame


def _build(root: tkinter.Tk, scale: float = 1.0, calls: Calls | None = None) -> KeyConfig:
    record = calls if calls is not None else Calls()
    return build_key_config(root, scale, _left_frame(root, scale), _callbacks(record))


def _spot(widget: tkinter.Misc) -> tuple[str, str, str, str]:
    assert isinstance(widget, tkinter.Place)
    info = widget.place_info()
    return (info['x'], info['y'], info['width'], info['height'])


def _text(widget: tkinter.Misc) -> str:
    return '' if widget.winfo_class() == 'Text' else str(widget.cget('text'))


def _suffix(name: str) -> int:
    match = re.search(r'(\d+)$', name)
    assert match is not None, name
    return int(match.group(1))


def _toggles(key_config: KeyConfig) -> list[Any]:
    return [key_config.custom_color, key_config.allow_abort, key_config.dont_repeat]


# ---------------------------------------------------------------- order, places, options


@pytest.mark.parametrize('scale', [1.0, 1.5])
def test_children_in_creation_order_at_their_places(tk_root: tkinter.Tk, scale: float) -> None:
    frame = _build(tk_root, scale).frame
    place, size = FRAMES[scale][1]
    assert (str(frame.cget('text')), _spot(frame)[:2], (str(frame.cget('width')), str(frame.cget('height')))) == (
        'Key Config',
        place,
        size,
    )
    got = [(child.winfo_class(), _text(child), _spot(child)) for child in frame.winfo_children()]
    assert got == CHILDREN[scale]


def test_per_parent_widget_names(tk_root: tkinter.Tk) -> None:
    children = _build(tk_root).frame.winfo_children()
    assert [child.winfo_name() for child in children if child.winfo_class() != 'Checkbutton'] == NAMES


def test_record_holds_the_widgets_in_order(tk_root: tkinter.Tk) -> None:
    key_config = _build(tk_root)
    widgets = [key_config.limit_label, key_config.name_box, key_config.remove_button]
    widgets += [toggle.box for toggle in _toggles(key_config)]
    assert key_config.frame.winfo_children() == [*widgets, key_config.color_swatch]


def test_initial_states_and_options(tk_root: tkinter.Tk) -> None:
    key_config = _build(tk_root)
    for child in key_config.frame.winfo_children():
        if child.winfo_class() in {'Button', 'Checkbutton', 'Text'}:
            assert str(child.cget('state')) == tkinter.DISABLED, _text(child)
    assert str(key_config.limit_label.cget('text')) == ''
    assert str(key_config.name_box.cget('wrap')) == 'word'
    assert str(key_config.remove_button.cget('fg')) == 'red'
    swatch = key_config.color_swatch
    assert (int(swatch.cget('borderwidth')), str(swatch.cget('relief'))) == (1, 'solid')
    for toggle in _toggles(key_config):
        assert toggle.var.get() == 0


def test_root_updates_after_the_frame_the_label_and_the_swatch(
    tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once the frame is placed (empty), once the limit label is placed, once the swatch is bound."""
    left = _left_frame(tk_root, 1.0)
    seen: list[tuple[str, list[str], bool]] = []

    def update() -> None:
        [frame] = [
            child
            for child in tk_root.winfo_children()
            if isinstance(child, tkinter.LabelFrame) and child.cget('text') == 'Key Config'
        ]
        children = frame.winfo_children()
        last = children[-1] if children else None
        bound = last is not None and '<Button-1>' in last.bind()
        seen.append((frame.winfo_manager(), [child.winfo_manager() for child in children], bound))

    monkeypatch.setattr(tk_root, 'update', update)
    build_key_config(tk_root, 1.0, left, _callbacks(Calls()))
    places = ['place'] * 7
    assert seen == [('place', [], False), ('place', ['place'], False), ('place', places, True)]


def test_constants_are_the_old_limit_texts() -> None:
    assert KEY_NAME_LIMIT_PORTRAIT == 'Key Name:\n5 Letters/2 Lines'
    assert KEY_NAME_LIMIT_LANDSCAPE == 'Key Name:\n4 Letters/2 Lines'
    assert KEY_NAME_LIMIT_DP20 == 'Key Name:\n7 Letters/1 Line'


# ---------------------------------------------------------------- variable and Checkbutton names


def test_variables_and_checkbuttons_are_named_in_the_old_order(tk_root: tkinter.Tk) -> None:
    toggles = _toggles(_build(tk_root))
    numbers = [_suffix(str(toggle.var)) for toggle in toggles]
    assert numbers == sorted(numbers)
    assert len(set(numbers)) == len(numbers)
    for toggle in toggles:
        assert str(toggle.box.cget('variable')) == str(toggle.var)
    box_numbers = [_suffix(toggle.box.winfo_name()) for toggle in toggles]
    assert box_numbers == sorted(box_numbers)
    assert len(set(box_numbers)) == len(box_numbers)


def test_each_variable_is_made_right_before_its_checkbutton(tk_root: tkinter.Tk) -> None:
    """The variables are consecutive: no other variable is made between them (so PY_VAR8, 9, 10 stay)."""
    numbers = [_suffix(str(toggle.var)) for toggle in _toggles(_build(tk_root))]
    assert numbers == list(range(numbers[0], numbers[0] + 3))


def test_variables_live_while_the_record_is_held(tk_root: tkinter.Tk) -> None:
    key_config = _build(tk_root)
    gc.collect()
    for toggle in _toggles(key_config):
        assert tk_root.tk.call('info', 'exists', str(toggle.var)) == 1


# ---------------------------------------------------------------- callbacks


def test_button_and_boxes_call_their_callbacks(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    key_config = _build(tk_root, calls=calls)
    for child in key_config.frame.winfo_children():
        if isinstance(child, tkinter.Button | tkinter.Checkbutton):
            child.config(state=tkinter.NORMAL)
            child.invoke()
    assert calls.names == ['remove', 'custom_color', 'allow_abort', 'dont_repeat']


def test_bindings_reach_their_callbacks(tk_root: tkinter.Tk) -> None:
    """Each binding runs a registered Tcl command named ``<digits><callback __name__>`` (see test_ui_profiles)."""
    callbacks = _callbacks(Calls())
    key_config = build_key_config(tk_root, 1.0, _left_frame(tk_root, 1.0), callbacks)
    bound: list[tuple[tkinter.Misc, str, Callable[..., object]]] = [
        (key_config.name_box, '<<Modified>>', callbacks.name_modified),
        (key_config.color_swatch, '<Button-1>', callbacks.color),
    ]
    for widget, sequence, callback in bound:
        match = re.search(r'\[(\d+)(\w+) ', widget.bind(sequence))
        assert match is not None, sequence
        assert match.group(2) == getattr(callback, '__name__', '')
        assert tk_root.tk.call('info', 'commands', match.group(1) + match.group(2))
    assert key_config.name_box.bind() == ('<<Modified>>',)
    assert key_config.color_swatch.bind() == ('<Button-1>',)


def test_an_edit_fires_name_modified(tk_root: tkinter.Tk) -> None:
    calls = Calls()
    key_config = _build(tk_root, calls=calls)
    key_config.name_box.config(state=tkinter.NORMAL)
    key_config.name_box.insert('1.0', 'Hello')
    tk_root.update()
    assert calls.names == ['name_modified']


# ---------------------------------------------------------------- adapters


def test_view_reads_the_name_box(tk_root: tkinter.Tk) -> None:
    key_config = _build(tk_root)
    view = TkKeyConfigView(key_config)
    assert view.name_text() == '\n'
    key_config.name_box.config(state=tkinter.NORMAL)
    key_config.name_box.insert('1.0', 'Ab\nCd')
    assert view.name_text() == 'Ab\nCd\n'


def test_view_reads_the_boxes(tk_root: tkinter.Tk) -> None:
    key_config = _build(tk_root)
    view = TkKeyConfigView(key_config)
    assert (view.custom_color_checked(), view.allow_abort_value(), view.dont_repeat_value()) == (False, 0, 0)
    # Distinct patterns, so a reader that reads another box fails.
    for pattern in [(1, 0, 1), (0, 1, 0)]:
        for toggle, value in zip(_toggles(key_config), pattern, strict=True):
            toggle.var.set(value)
        values = (view.custom_color_checked(), view.allow_abort_value(), view.dont_repeat_value())
        assert values == (bool(pattern[0]), pattern[1], pattern[2])
        assert [type(value) for value in values] == [bool, int, int]


@dataclass(frozen=True)
class Recorder:
    """A dialog function: records its call, returns ``answer``."""

    answer: object
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = field(default_factory=list)

    def __call__(self, *args: object, **kwargs: object) -> Any:
        self.calls.append((args, kwargs))
        return self.answer


def test_color_picker_passes_colour_and_title_and_returns_the_rgb() -> None:
    ask_color = Recorder(((1, 2, 3), '#010203'))
    assert TkColorPicker(ask_color).pick_color((4, 5, 6), 'Key color for Hello') == (1, 2, 3)
    assert ask_color.calls == [((), {'color': (4, 5, 6), 'title': 'Key color for Hello'})]


def test_color_picker_passes_a_cancel_on() -> None:
    assert TkColorPicker(Recorder((None, None))).pick_color((4, 5, 6), 'Pick') is None
