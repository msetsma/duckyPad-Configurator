"""The whole main window in one call, and the slot that holds it (step 7.10).

``build_app`` makes the Tk root and every frame in the order the old
import-time code of ``duckypad_config.py`` used: the root (title, size, not
resizable), the Scripts tab variable right after it (so it stays ``PY_VAR0``),
Dashboard, Profiles, the encoder frames and Onboard Switches, Key Config,
Scripts, Resources and Updates (the startup app-update check runs in between,
through the injected ``show_app_update``), the resource buttons, Import and
Export, the "<-- Select a key" hint and the Expansion Modules frame. Every
``root.update()`` stays inside the frame builders, where it was. Nothing here
makes a widget at import time; ``tk_gui.start_gui`` calls it once.

``AppSlot`` holds the built ``App`` for the GUI's handlers, which read the
widgets through it. It is empty at import, so importing ``tk_gui``
opens no window.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from tkinter import FALSE, IntVar, Label, Tk
from typing import Any

from dpconfig.entrypoints.tk.app_config import scale_px
from dpconfig.entrypoints.tk.operation import unless_busy
from dpconfig.entrypoints.tk.ui_dashboard import (
    Dashboard,
    DashboardCallbacks,
    Footer,
    build_dashboard,
    build_footer,
    build_resource_buttons,
)
from dpconfig.entrypoints.tk.ui_key_config import KeyConfig, KeyConfigCallbacks, build_key_config
from dpconfig.entrypoints.tk.ui_key_grid import (
    KeyGrid,
    KeyGridCallbacks,
    build_expansion,
    build_key_hint,
    build_onboard,
    join_key_grid,
)
from dpconfig.entrypoints.tk.ui_profiles import (
    Profiles,
    ProfilesCallbacks,
    TransferButtons,
    TransferCallbacks,
    build_profiles,
    build_transfer_buttons,
)
from dpconfig.entrypoints.tk.ui_script_editor import ScriptEditor, ScriptEditorCallbacks, build_script_editor
from dpconfig.entrypoints.tk.ui_theme import Theme


__all__ = [
    'NOT_CONNECTED_STATUS',
    'UNGUARDED',
    'WINDOW_HEIGHT',
    'WINDOW_TITLE_PREFIX',
    'WINDOW_WIDTH',
    'App',
    'AppCallbacks',
    'AppSlot',
    'AppSlotError',
    'WindowSpec',
    'build_app',
    'guard_callbacks',
]

WINDOW_TITLE_PREFIX = 'duckyPad Configurator v'
WINDOW_WIDTH = 1070
WINDOW_HEIGHT = 605
NOT_CONNECTED_STATUS = '<---- Press to connect'


class AppSlotError(RuntimeError):
    """The main window was read before it was built, or built twice."""


@dataclass(frozen=True)
class WindowSpec:
    """What the window looks like: the app version in the title, the UI scale and the colour theme."""

    version: str
    scale: float
    theme: Theme


@dataclass(frozen=True)
class AppCallbacks:
    """What the frames call: the GUI's handler records, the startup update check and the resource links."""

    dashboard: DashboardCallbacks
    profiles: ProfilesCallbacks
    key_grid: KeyGridCallbacks
    key_config: KeyConfigCallbacks
    script_editor: ScriptEditorCallbacks
    show_app_update: Callable[[Label], object]
    resource_links: Mapping[str, Callable[[], object]]
    transfer: TransferCallbacks


# Connect and the key grid write into these boxes while an operation runs, and the handlers clear Tk's modified
# flag. A skipped call would leave the flag set, so the user's next edit would fire no event and be lost.
UNGUARDED = frozenset({'name_modified', 'modified'})


def _guard_record(record: Any, busy: Callable[[], bool]) -> Any:
    names = [item.name for item in fields(record) if item.name not in UNGUARDED]
    return replace(record, **{name: unless_busy(getattr(record, name), busy) for name in names})


def guard_callbacks(callbacks: AppCallbacks, busy: Callable[[], bool]) -> AppCallbacks:
    """``callbacks`` whose handlers do nothing while ``busy()``, except ``UNGUARDED`` and the resource links (B11)."""
    return replace(
        callbacks,
        dashboard=_guard_record(callbacks.dashboard, busy),
        profiles=_guard_record(callbacks.profiles, busy),
        key_grid=_guard_record(callbacks.key_grid, busy),
        key_config=_guard_record(callbacks.key_config, busy),
        script_editor=_guard_record(callbacks.script_editor, busy),
        transfer=_guard_record(callbacks.transfer, busy),
    )


@dataclass(frozen=True)
class App:
    """The built main window: the root, the theme it was drawn with and every frame's record."""

    root: Tk
    theme: Theme
    dashboard: Dashboard
    profiles: Profiles
    key_config: KeyConfig
    script_editor: ScriptEditor
    footer: Footer
    transfer: TransferButtons
    key_grid: KeyGrid


class AppSlot:
    """The one main window of a process: empty until ``fill``, which may run once."""

    def __init__(self) -> None:
        self._apps: list[App] = []

    @property
    def app(self) -> App:
        """The built window; ``AppSlotError`` before ``fill``."""
        if not self._apps:
            raise AppSlotError('the main window is not built yet (duckypad_config.main builds it)')
        return self._apps[0]

    def fill(self, app: App) -> None:
        """Hold ``app``; ``AppSlotError`` when a window is already held."""
        if self._apps:
            raise AppSlotError('the main window is already built')
        self._apps.append(app)


def _make_root(make_root: Callable[[], Tk], spec: WindowSpec) -> Tk:
    root = make_root()
    root.title(WINDOW_TITLE_PREFIX + spec.version)
    root.geometry(f'{scale_px(WINDOW_WIDTH, spec.scale)}x{scale_px(WINDOW_HEIGHT, spec.scale)}')
    root.resizable(width=FALSE, height=FALSE)
    return root


def build_app(make_root: Callable[[], Tk], spec: WindowSpec, callbacks: AppCallbacks) -> App:
    """Make the root with ``make_root`` and build every frame on it in the old order; returns the ``App``."""
    root = _make_root(make_root, spec)
    scale, theme = spec.scale, spec.theme
    tab = IntVar()  # B95
    tab.set(0)
    dashboard = build_dashboard(root, scale, theme, callbacks.dashboard, NOT_CONNECTED_STATUS)
    profiles = build_profiles(root, scale, callbacks.profiles)
    onboard = build_onboard(root, scale, theme, profiles.frame, callbacks.key_grid)
    key_config = build_key_config(root, scale, profiles.frame, callbacks.key_config)
    script_editor = build_script_editor(root, scale, theme, tab, callbacks.script_editor)
    footer = build_footer(root, scale, callbacks.show_app_update)
    build_resource_buttons(footer.resources_frame, scale, callbacks.resource_links)
    transfer = build_transfer_buttons(profiles, callbacks.transfer)
    hint = build_key_hint(root, scale)
    expansion = build_expansion(root, scale, theme, callbacks.key_grid)
    return App(
        root=root,
        theme=theme,
        dashboard=dashboard,
        profiles=profiles,
        key_config=key_config,
        script_editor=script_editor,
        footer=footer,
        transfer=transfer,
        key_grid=join_key_grid(onboard, hint, expansion),
    )
