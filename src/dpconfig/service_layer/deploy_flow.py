"""F8 §4: Deploy writes the open pad copy to its pad, then records L in ``pad.json``.

The write itself is F13's ``push`` with the caller's UI ports (``DeployPorts.push``), so every Save rule
runs once, in ``save_flow``, as it does today: the refusals, the "Delete profiles?" question, the stale key
file question, the preview, the device backup, the sync, the eject and reboot. This module decides what
runs around it:

1. A copy that is not linked to a pad, whose ``pad.json`` is unreadable, or whose files did not load after a
   pull (``Session.saved`` None), is refused with a message.
2. Unsaved edits are saved into the copy first (``save_copy``); a Save that fails or is cancelled stops Deploy.
3. ``push`` hears ``pad_changed``: given the pad as loaded (P), the profiles that changed on the pad since L
   (empty when P is L), for the first section of the preview.
4. After "Done!" L is the copy's digests, the time and the device backup. A Deploy that stopped after its
   sync started sets L to interrupted, so the next Connect asks; one that stopped before leaves L as it was.

The editor stays on the copy: Deploy never loads the pad into it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from dpconfig.adapters.console_log import console
from dpconfig.adapters.pad_copy_store import LastDeploy, PadCopyStore, PadModel, deployed, interrupted
from dpconfig.domain.domain_errors import PadCopyError
from dpconfig.domain.model_digest import digest_snapshot
from dpconfig.service_layer.model_snapshot import ModelSnapshot
from dpconfig.service_layer.pad_compare import changed_profiles, same_as_last
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import DeviceInfo, Dialogs


__all__ = [
    'DEPLOY_TITLE',
    'NOT_LINKED_TEXT',
    'NO_COPY_TEXT',
    'DeployOrder',
    'DeployPorts',
    'PushEnd',
    'PushResult',
    'Pusher',
    'deploy',
]

DEPLOY_TITLE = 'Deploy'
NO_COPY_TEXT = 'Deploy writes a pad copy to its duckyPad. Open a pad copy, or Connect a duckyPad, first.'
NOT_LINKED_TEXT = 'This copy is not linked to a duckyPad yet. Connect its duckyPad once to link it, then Deploy.'
_NOT_LOADED_TEXT = (
    'The files of this copy changed on disk and did not load, so nothing was deployed. '
    'Fix the files, then Connect to load them.'
)
_UNREADABLE_TEXT = '{path} is missing or unreadable, so this copy cannot be deployed.'


class PushEnd(StrEnum):
    """How the push ended: nothing reached the pad, a Save that ended well, or one that stopped in its sync."""

    NOT_WRITTEN = 'not_written'
    DONE = 'done'
    INTERRUPTED = 'interrupted'


@dataclass(frozen=True)
class PushResult:
    """``end``; the device backup's folder name, when one was made; the pad's info, when the scan found it.

    ``missing``: the push's Connect loaded nothing, so the pad counts as not connected until the next Connect.
    """

    end: PushEnd
    backup: str | None = None
    pad: DeviceInfo | None = None
    missing: bool = False


@dataclass(frozen=True)
class DeployOrder:
    """What to push where: the copy's folder, the pad's model and serial, its name, the profile to show after."""

    folder: str
    model: PadModel
    serial: str
    pad_name: str
    profile: str | None


class Pusher(Protocol):
    """``push`` of the copy: prepare (Connect the pad), then write (``save_flow.save_click``)."""

    def __call__(self, order: DeployOrder, pad_changed: Callable[[ModelSnapshot], tuple[str, ...]]) -> PushResult:
        """Push ``order``; ``pad_changed(P)`` gives the profiles changed on the pad since the last Deploy."""
        ...


@dataclass(frozen=True)
class DeployPorts:
    """What Deploy calls: the dialogs, the Save of the copy, the push, the library and the clock."""

    dialogs: Dialogs
    save_copy: Callable[[], object]
    push: Pusher
    store: PadCopyStore
    now: Callable[[], datetime]


def _pad_changed(last: LastDeploy | None) -> Callable[[ModelSnapshot], tuple[str, ...]]:
    def changed(pad: ModelSnapshot) -> tuple[str, ...]:
        digest = digest_snapshot(pad)
        return () if same_as_last(digest, last) else changed_profiles(digest, last)

    return changed


def _new_last(result: PushResult, copy: ModelSnapshot, now: datetime) -> LastDeploy | None:
    if result.end is PushEnd.DONE:
        return deployed(digest_snapshot(copy), now, result.backup)
    if result.end is PushEnd.INTERRUPTED:
        return interrupted(now)
    return None


def _record(session: Session, ports: DeployPorts, last: LastDeploy) -> None:
    copy = session.pad_copy
    if copy is None or copy.record is None:
        return
    try:
        session.pad_copy = ports.store.write_record(copy, copy.record.model_copy(update={'last_deploy': last}))
    except PadCopyError as e:
        console.exception('deploy: L not recorded: %s', e)
        ports.dialogs.showerror(DEPLOY_TITLE, f'The duckyPad was written, but its record was not: {e}')


def _order(session: Session, profile: str | None) -> DeployOrder | str:
    """The push of the open copy, or why there is none."""
    copy = session.pad_copy
    if copy is None:
        return NO_COPY_TEXT
    if session.saved is None:
        return _NOT_LOADED_TEXT
    record = copy.record
    if record is None:
        return _UNREADABLE_TEXT.format(path=copy.folder / 'pad.json')
    if record.serial is None:
        return NOT_LINKED_TEXT
    return DeployOrder(str(copy.folder), record.model, record.serial, record.name, profile)


def deploy(session: Session, ports: DeployPorts, profile: str | None) -> None:
    """Deploy the open copy (see the module docstring); ``profile`` is the profile the pad shows after."""
    order = _order(session, profile)
    if isinstance(order, str):
        ports.dialogs.showerror(DEPLOY_TITLE, order)
        return
    if session.has_unsaved_changes():
        ports.save_copy()
        if session.has_unsaved_changes():
            console.info('deploy: the copy was not saved, so nothing was deployed')
            return
    copy = session.saved
    if not isinstance(copy, ModelSnapshot) or session.pad_copy is None or session.pad_copy.record is None:
        return
    result = ports.push(order, _pad_changed(session.pad_copy.record.last_deploy))
    if result.pad is not None:
        session.pad = result.pad
    elif result.missing:
        session.pad = None
    last = _new_last(result, copy, ports.now())
    if last is None:
        return
    _record(session, ports, last)
    if result.end is PushEnd.DONE:
        session.pad_changed = False
