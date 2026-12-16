"""F13 ``push``: today's Connect and Save without a window, with a local profile folder as the model.

The two stages, ``prepare`` (load and check the folder, Connect, load the folder in the target's
layout) and ``write`` (``save_flow.save_click``), are in ``entrypoints.common.push_stages``, where
F8's Deploy can call them with the core's ports; its docstring says what a push does. This module runs
them with the headless ports (``headless``): the questions answer from ``--yes``, the status goes to
the console, and ``PushOutcome`` says how the push ended.

``push`` takes its adapters in ``PushAdapters``, so tests run it over the record fakes. It never
prints; the console logger does.
"""

from dataclasses import dataclass

from dpconfig.entrypoints.cli.headless import ConsoleLabel, ConsoleStatus, HeadlessDialogs, HeadlessGrid
from dpconfig.entrypoints.common import push_stages
from dpconfig.entrypoints.common.push_stages import (
    DONE_STATUS,
    MODELS,
    PushAdapters,
    PushError,
    PushRequest,
    PushUi,
    cached_stdlib,
)


__all__ = ['DONE_STATUS', 'MODELS', 'PushAdapters', 'PushError', 'PushOutcome', 'PushRequest', 'cached_stdlib', 'push']


@dataclass(frozen=True)
class PushOutcome:
    """How a push ended: ``ok`` only after "Done!"; the questions it refused and the errors it showed."""

    ok: bool
    status: str
    refused: tuple[str, ...]
    errors: tuple[str, ...]


def _outcome(dialogs: HeadlessDialogs, status: ConsoleStatus) -> PushOutcome:
    text = status.get()
    return PushOutcome(
        ok=text == DONE_STATUS, status=text, refused=tuple(dialogs.refused), errors=tuple(dialogs.errors)
    )


def push(request: PushRequest, adapters: PushAdapters) -> PushOutcome:
    """Connect, put the folder's profiles in the model, Save, over the headless ports.

    Raises ``PushError`` before any device step when the request cannot run or another session holds the
    one-core lock (B185).
    """
    dialogs = HeadlessDialogs(yes=request.yes)
    status = ConsoleStatus()
    ui = PushUi(dialogs=dialogs, status=status, grid=HeadlessGrid(), label=ConsoleLabel())
    push_stages.push(request, adapters, ui)
    return _outcome(dialogs, status)
