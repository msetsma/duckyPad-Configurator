"""Step 7.10: ``ui_app.build_app`` builds the whole main window, and ``AppSlot`` holds it.

The UI snapshots compare the finished window with the goldens. These tests pin
what the snapshots cannot see: the build's order on the session's withdrawn Tk
root (the frames in their old creation order, the startup app-update check called once, after the
app-update label exists and before the firmware label and the resource
buttons do), the root's title and resizability, and the slot's fill-once rule.

Step 8.1 (B11): ``guard_callbacks``, with every callback listed as refused or
allowed while an operation runs.
"""

import inspect
import sys
import tkinter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import Any

import pytest

from dpconfig.entrypoints.tk import ui_app
from dpconfig.entrypoints.tk.ui_app import (
    NOT_CONNECTED_STATUS,
    WINDOW_TITLE_PREFIX,
    App,
    AppCallbacks,
    AppSlot,
    AppSlotError,
    WindowSpec,
    build_app,
    guard_callbacks,
)
from dpconfig.entrypoints.tk.ui_dashboard import DashboardCallbacks
from dpconfig.entrypoints.tk.ui_key_config import KeyConfigCallbacks
from dpconfig.entrypoints.tk.ui_key_grid import KeyGridCallbacks
from dpconfig.entrypoints.tk.ui_profiles import ProfilesCallbacks, TransferCallbacks
from dpconfig.entrypoints.tk.ui_script_editor import ScriptEditorCallbacks
from dpconfig.entrypoints.tk.ui_theme import Theme


pytestmark = pytest.mark.gui

# Tk on Linux has no 'SystemButtonFace', the win32 default button colour.
THEME = Theme.detect(is_dark=False, platform=sys.platform)
SPEC = WindowSpec(version='9.8.7', scale=1.0, theme=THEME)
TOP_LEVEL = [
    ('Labelframe', 'Dashboard'),
    ('Labelframe', 'Profiles'),
    ('Labelframe', 'Rotary Encoders'),
    ('Labelframe', 'Rotary Encoders'),
    ('Labelframe', 'Onboard Switches'),
    ('Labelframe', 'Key Config'),
    ('Labelframe', 'Scripts'),
    ('Labelframe', 'Resources'),
    ('Labelframe', 'Updates'),
    ('Label', '<-- Select a key'),
    ('Labelframe', 'Expansion Modules'),
    ('Labelframe', 'Expansion Modules'),
]
SLOT_COUNT = 68


def _ignore(*args: object) -> None:
    del args


def _record[T](record_type: Callable[..., T]) -> T:
    """A callbacks record of ``record_type`` whose every field does nothing."""
    return record_type(**dict.fromkeys(inspect.signature(record_type).parameters, _ignore))


@dataclass(frozen=True)
class UpdateCheck:
    """What the frames looked like each time ``show_app_update`` ran."""

    seen: list[tuple[tkinter.Label, int, int]] = field(default_factory=list)

    def __call__(self, label: tkinter.Label) -> None:
        updates = label.master
        resources = next(w for w in label.winfo_toplevel().winfo_children() if _text(w) == 'Resources')
        self.seen.append((label, len(updates.winfo_children()), len(resources.winfo_children())))


def _text(widget: tkinter.Misc) -> str:
    try:
        return str(widget.cget('text'))
    except tkinter.TclError:
        return ''


def _callbacks(check: Callable[[tkinter.Label], object]) -> AppCallbacks:
    return AppCallbacks(
        dashboard=_record(DashboardCallbacks),
        profiles=_record(ProfilesCallbacks),
        key_grid=_record(KeyGridCallbacks),
        key_config=_record(KeyConfigCallbacks),
        script_editor=_record(ScriptEditorCallbacks),
        show_app_update=check,
        resource_links={
            name: _ignore for name in ('user_manual', 'autoswitcher', 'discord', 'troubleshooting', 'tindie')
        },
        transfer=_record(TransferCallbacks),
    )


@pytest.fixture
def root(tk_root: tkinter.Tk) -> Iterator[tkinter.Tk]:
    """The session root, given back with its old title and resizable again."""
    title = tk_root.title()
    yield tk_root
    tk_root.title(title)
    tk_root.resizable(width=True, height=True)


def _build(root: tkinter.Tk, check: Callable[[tkinter.Label], object] | None = None) -> App:
    made: list[tkinter.Tk] = []

    def make_root() -> tkinter.Tk:
        made.append(root)
        return root

    app = build_app(make_root, SPEC, _callbacks(check or UpdateCheck()))
    assert made == [root]
    return app


def test_frames_are_built_in_the_old_order(root: tkinter.Tk) -> None:
    app = _build(root)
    assert [(w.winfo_class(), _text(w)) for w in root.winfo_children()] == TOP_LEVEL
    assert app.root is root
    assert app.theme is THEME
    assert len(app.key_grid.slots) == SLOT_COUNT


def test_root_title_and_not_resizable(root: tkinter.Tk) -> None:
    _build(root)
    assert root.title() == WINDOW_TITLE_PREFIX + '9.8.7'
    assert tuple(bool(x) for x in root.resizable()) == (False, False)


def test_window_opens_on_the_press_tab_and_not_connected(root: tkinter.Tk) -> None:
    app = _build(root)
    assert app.script_editor.tab.get() == 0
    assert app.dashboard.status.get() == NOT_CONNECTED_STATUS


def test_update_check_runs_once_between_the_update_labels(root: tkinter.Tk) -> None:
    check = UpdateCheck()
    app = _build(root, check)
    assert len(check.seen) == 1
    label, update_children, resource_children = check.seen[0]
    assert label.master is app.footer.fw_update_label.master
    assert label is not app.footer.fw_update_label
    assert (update_children, resource_children) == (1, 0)


def test_slot_is_empty_until_filled_once(root: tkinter.Tk) -> None:
    slot = AppSlot()
    with pytest.raises(AppSlotError, match='not built'):
        _ = slot.app
    app = _build(root)
    slot.fill(app)
    assert slot.app is app
    with pytest.raises(AppSlotError, match='already built'):
        slot.fill(app)


# A new record or field fails the test until it is listed here. Decide first whether skipping it while an
# operation runs is safe: for a ``<<Modified>>`` handler it is not (``ui_app.UNGUARDED``).
REFUSED_WHILE_BUSY: Mapping[str, tuple[str, ...]] = {
    'dashboard': ('connect', 'save', 'backups', 'edit_header'),
    'profiles': (
        'select',
        'shift_up',
        'remove',
        'shift_down',
        'add',
        'duplicate',
        'rename',
        'bg_color',
        'kd_color',
        'dim_unused',
        'halfstep',
        'kd_checkbox',
    ),
    'key_grid': ('rotate', 'click', 'drag_start', 'drag_release', 'page_minus', 'page_plus', 'open_dpp'),
    'key_config': ('remove', 'custom_color', 'allow_abort', 'dont_repeat', 'color'),
    'script_editor': ('instructions', 'press', 'release'),
    'transfer': ('import_profiles', 'export_profiles'),
}
ALLOWED_WHILE_BUSY = frozenset(
    {'key_config.name_modified', 'script_editor.modified', 'resource_links', 'show_app_update'}
)


def _answer(*args: object) -> object:
    return args


def _answering(value: Any) -> Any:
    """``value`` (a callbacks record, a mapping of callbacks or one callback) with ``_answer`` for every callback."""
    if is_dataclass(value) and not isinstance(value, type):
        return replace(value, **{item.name: _answer for item in fields(value)})
    return dict.fromkeys(value, _answer) if isinstance(value, Mapping) else _answer


def _guarded(busy: Callable[[], bool]) -> AppCallbacks:
    """Guarded callbacks that return their arguments when they run."""
    plain = _callbacks(_ignore)
    answering = replace(plain, **{item.name: _answering(getattr(plain, item.name)) for item in fields(plain)})
    return guard_callbacks(answering, busy)


def _results(callbacks: AppCallbacks) -> dict[str, set[object]]:
    """What each callback returns for the argument 1, by path (``dashboard.save``); a mapping shares one path."""
    found: dict[str, set[object]] = {}
    for item in fields(callbacks):
        value = getattr(callbacks, item.name)
        if is_dataclass(value):
            found.update({f'{item.name}.{sub.name}': {getattr(value, sub.name)(1)} for sub in fields(value)})
        else:
            found[item.name] = {call(1) for call in (value.values() if isinstance(value, Mapping) else [value])}
    return found


def test_guard_refuses_every_callback_while_busy_except_the_listed_ones() -> None:
    results = _results(_guarded(lambda: True))
    refused = {f'{record}.{name}' for record, names in REFUSED_WHILE_BUSY.items() for name in names}
    assert {path for path, seen in results.items() if seen == {None}} == refused
    assert {path for path, seen in results.items() if seen == {(1,)}} == ALLOWED_WHILE_BUSY


def test_guard_lets_every_callback_through_when_idle() -> None:
    results = _results(_guarded(lambda: False))
    assert {path for path, seen in results.items() if seen != {(1,)}} == set()


def test_guard_asks_busy_on_every_call() -> None:
    busy = [False]
    save = _guarded(lambda: busy[0]).dashboard.save
    assert save() == ()
    busy[0] = True
    assert save() is None


def test_tk_fonts_are_scaled_before_the_first_widget(root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    """B52 (fixed): the window scales Tk's own fonts with its UI scale, once."""
    seen: list[tuple[float, int]] = []
    monkeypatch.setattr(
        ui_app, 'scale_tk_fonts', lambda on, scale: seen.append((scale, len(on.winfo_children()))), raising=True
    )
    _build(root)
    assert seen == [(1.0, 0)]
