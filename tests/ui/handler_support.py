"""What the GUI handler runners share: the scripted dialogs, the step context and small readers.

Split out of ``handler_runner.py`` in step 7.8 (which added the header-editor
steps in ``header_editor_steps.py``), so both can use them. Step 7.9e moved the
profile and key steps into ``handler_steps_profiles.py`` and
``handler_steps_keys.py``, and the readers they share (``profile_names``,
``ui_state``, ``key_at``, ``select_profile``, ``selected_profile``) here. Step 8.1 moved
``TREES`` and ``device_info`` here for ``handler_steps_busy.py``.
"""

import sys
import tempfile
import tkinter
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, TracebackType
from typing import Any
from unittest.mock import patch


__all__ = [
    'TREES',
    'CallbackErrors',
    'Context',
    'DialogModule',
    'Dialogs',
    'FixtureWriteError',
    'HandlerCallbackError',
    'Namespace',
    'Observed',
    'Step',
    'UnsandboxedAppDataError',
    'UnscriptedDialogError',
    'app_of',
    'device_info',
    'dialog_function',
    'finish_startup_checks',
    'key_at',
    'profile_names',
    'require_sandboxed_app_data',
    'select_profile',
    'selected_profile',
    'set_text',
    'state_of',
    'stub_network_and_dark_mode',
    'ui_state',
    'wiring_of',
]

TREES = Path(__file__).resolve().parents[1] / 'fixtures' / 'profile' / 'trees'

Namespace = dict[str, Any]
Observed = dict[str, object]
DialogCall = tuple[str, tuple[object, ...], dict[str, object]]


class UnscriptedDialogError(RuntimeError):
    """A handler asked a question the step did not script an answer for."""


class HandlerCallbackError(RuntimeError):
    """A handler raised inside a Tk callback (Tk would only print it)."""


class FixtureWriteError(RuntimeError):
    """A step would save into a fixture tree instead of a copy."""


class UnsandboxedAppDataError(RuntimeError):
    """The GUI's app-data folder (backups, hid_dump) is not under the system temp folder.

    The runners drive Connect and Save, which write there. ``tests/conftest.py``
    points the home/app-data variables at a temp folder before it starts them;
    run by hand without that, they would write into the real user's folder.
    """


def stub_network_and_dark_mode(*, dark: bool = False, app_update_status: int = 0) -> None:
    """For the rest of this process: no stdlib fetch, no update check, ``dark`` as the OS setting.

    Each stub has the real function's signature (``autospec``), so a call the
    real function would refuse fails here too (B83).
    """
    import darkdetect

    from dpconfig.adapters import check_update, ds_stdlib

    status = check_update.UpdateStatus
    for module, name, result in (
        (ds_stdlib, 'fetch_update', ds_stdlib.stdlib_fetch_result.TOO_SOON),
        (check_update, 'get_pc_app_update_status', status(app_update_status)),
        (check_update, 'get_firmware_update_status', status.NO_UPDATE),
        (darkdetect, 'isDark', dark),
    ):
        patch.object(module, name, autospec=True, return_value=result).start()


def finish_startup_checks(g: Namespace) -> None:
    """Wait for the startup calls (stubs) and apply their results, as the timer does in the app (step 8.5)."""
    state, checks = g['APP_STATE'], g['startup_checks']
    for name in (checks.STDLIB_FETCH, checks.APP_UPDATE_CHECK):
        state.background.finish(name, state.jobs, g['WINDOW'].app.root.update)


def require_sandboxed_app_data(app_save_path: str) -> None:
    """Refuse to build the GUI unless ``app_save_path`` (``shared.app_save_path``) lies under the temp folder."""
    temp_root = Path(tempfile.gettempdir()).resolve()
    if not Path(app_save_path).resolve().is_relative_to(temp_root):
        raise UnsandboxedAppDataError(app_save_path)


@dataclass(frozen=True)
class Dialogs:
    """Scripted answers for the GUI's dialogs, and every dialog the GUI opened."""

    calls: list[DialogCall] = field(default_factory=list)
    answers: dict[str, deque[object]] = field(default_factory=dict)

    def answer(self, name: str, *values: object) -> None:
        self.answers.setdefault(name, deque()).extend(values)

    def ask(self, name: str, args: tuple[object, ...], kwargs: dict[str, object]) -> object:
        self.calls.append((name, args, kwargs))
        queue = self.answers.get(name)
        if queue:
            return queue.popleft()
        if name.startswith('show'):
            return 'ok'
        raise UnscriptedDialogError(f'{name}{args!r} has no scripted answer')


class DialogModule:
    """Stands in for a dialog module: functions go to ``Dialogs``, constants come from the real module."""

    def __init__(self, dialogs: Dialogs, real: ModuleType) -> None:
        self._dialogs = dialogs
        self._real = real

    def __getattr__(self, name: str) -> object:
        value = getattr(self._real, name)
        if not callable(value):
            return value
        return dialog_function(self._dialogs, name)


def dialog_function(dialogs: Dialogs, name: str) -> Callable[..., object]:
    def call(*args: object, **kwargs: object) -> object:
        return dialogs.ask(name, args, kwargs)

    return call


@dataclass(frozen=True)
class CallbackErrors:
    """Collects exceptions raised in Tk callbacks (``Button.invoke`` and friends)."""

    errors: list[BaseException] = field(default_factory=list)

    def report(self, exc: type[BaseException], value: BaseException, tb: TracebackType | None) -> None:
        del exc, tb
        self.errors.append(value)


@dataclass(frozen=True)
class Context:
    """What a step works with: the GUI's globals, the dialogs and a scratch folder."""

    g: Namespace
    dialogs: Dialogs
    work: Path


Step = Callable[[Context], Observed]


def state_of(g: Namespace) -> Any:
    """The GUI's ``APP_STATE``."""
    return g['APP_STATE']


def wiring_of(g: Namespace) -> Namespace:
    """The namespace of ``device_wiring``, where the device, sync and file adapters of the GUI's ports are looked up."""
    return vars(g['device_wiring'])


def app_of(g: Namespace) -> Any:
    """The GUI's built window (step 7.10: ``WINDOW.app``, a ``ui_app.App``); its widgets are no module globals any more."""
    return g['WINDOW'].app


def device_info(model: str) -> dict[str, object]:
    """A scan result as ``hid_op.scan_duckypads`` reports it, for the stand-in device."""
    return {
        'dp_model': getattr(sys.modules['dpconfig.domain.device_model'], model),
        'fw_version': '3.0.0',
        'serial': 'TEST',
        'hid_path': b'no-device',
        'hid_msg': [0] * 11 + [1] + [0] * 4,  # byte 11: the current profile, 0 while a 2020 starts (B158)
    }


def set_text(widget: tkinter.Text, text: str) -> None:
    """Replace the text box's whole text."""
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)


def profile_names(g: Namespace) -> list[str]:
    """The loaded profiles' names, in list order."""
    return [profile.name for profile in state_of(g).session.profiles]


def ui_state(g: Namespace) -> Observed:
    """The step-7.5b UI fields of ``APP_STATE``, as JSON values."""
    state = state_of(g)
    return {
        'selected_key': state.selected_key,
        'last_rgb': list(state.last_rgb),
        'drag': [state.drag.source, state.drag.destination],
        'expansion_page': state.expansion_page,
        'notices': [state.notices.halfstep_shown, state.notices.onrelease_shown],
        'editor': [state.editor.last_edit, list(state.editor.last_listing)],
    }


def key_at(g: Namespace, profile_index: int, slot: int) -> Any:
    """The key in ``slot`` of profile ``profile_index`` (None for an empty slot)."""
    return state_of(g).session.profiles[profile_index].keylist[slot]


def select_profile(g: Namespace, index: int) -> None:
    """Select profile row ``index`` as a click would, then run the listbox's select handler."""
    listbox = app_of(g).profiles.listbox
    listbox.selection_clear(0, 'end')
    listbox.selection_set(index)
    g['PROFILES_CALLBACKS'].select(None)


def selected_profile(g: Namespace) -> int:
    """The selected profile row."""
    return app_of(g).profiles.listbox.curselection()[0]
