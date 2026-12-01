"""What the GUI handler runners share: the scripted dialogs, the step context and small readers.

Split out of ``handler_runner.py`` in step 7.8 (which added the header-editor
steps in ``header_editor_steps.py``), so both can use them.
"""

import tempfile
import tkinter
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, TracebackType
from typing import Any


__all__ = [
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
    'dialog_function',
    'require_sandboxed_app_data',
    'set_text',
    'state_of',
]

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


def set_text(widget: tkinter.Text, text: str) -> None:
    """Replace the text box's whole text."""
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)
