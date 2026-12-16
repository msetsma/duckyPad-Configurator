"""F8: open, make and rename pad copies, and Connect, which opens the pad's copy (plan §2, §3, §6).

Connect runs today's ``connect_flow`` into a scratch session (P, the pad as loaded), with a grid that
touches no editor, so a Connect that loads nothing changes nothing. A pad then opens its copy:

- No copy, and no unlinked copy of its model chosen (case A): the copy is made from P, L is P.
- P equals C (B) or L (C, the copy ahead): the copy opens.
- Otherwise (D) ``ask_diff`` asks; "Use the duckyPad's profiles" saves P into the copy (a local Save, so
  the copy's old state goes to the backups first) and sets L to P; "Keep my copy" opens the copy and
  marks the pad changed; Cancel changes nothing.

The copy that is open already keeps its model and its unsaved edits. Opening another copy, or replacing
the open one with P, asks about unsaved edits first (B142). A scan that finds nothing still offers Open
folder: the folder it loads becomes the model, as Open folder's does.

The flows raise no ``PadCopyError``: a store that fails shows an error and changes nothing more.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.adapters.pad_copy_store import PadCopy, PadCopyStore, PadModel, deployed
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import PadCopyError
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.domain.model_digest import digest_snapshot
from dpconfig.service_layer import connect_flow, save_flow
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.model_snapshot import ModelSnapshot, take_snapshot
from dpconfig.service_layer.pad_compare import ConnectCase, Diff, connect_case, connect_diff
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import ConnectPorts, DeviceInfo, SavePorts


__all__ = [
    'COPY_ERROR_TITLE',
    'DiffAnswer',
    'PadCopyPorts',
    'ScratchGrid',
    'connect',
    'library_copy',
    'model_of',
    'new_copy',
    'open_copy',
    'rename_copy',
    'scratch_session',
]

COPY_ERROR_TITLE = 'Pad copy'
_PAD_SAVE_FAILED = 'The duckyPad profiles could not be saved into its copy. Nothing else changed.'


class DiffAnswer(StrEnum):
    """Case D's answers."""

    USE_PAD = 'use_pad'
    KEEP_COPY = 'keep_copy'
    CANCEL = 'cancel'


class ScratchGrid:  # gate: mutable: tracks whether the scratch load ended well
    """``ui_ports.GridView`` of a load that is not the editor's: it only notes whether the load ended well."""

    def __init__(self) -> None:
        self.editable = False

    def ui_reset(self) -> None:
        self.editable = False

    def update_profile_display(self) -> None:
        """Nothing shows the scratch model."""

    def enable_buttons(self) -> None:
        self.editable = True

    def show_relf(self) -> None:
        """Nothing shows the scratch model."""

    def hide_relf(self) -> None:
        """Nothing shows the scratch model."""

    def select_first_profile(self) -> None:
        """Nothing shows the scratch model."""


@dataclass(frozen=True)
class PadCopyPorts:
    """What the copy flows call besides the session.

    ``connect`` loads into the editor; ``scratch(session, grid)`` are Connect's ports for a load into a scratch
    session; ``save(session)`` Save's ports for a local Save (no preview); ``ask_diff`` asks case D;
    ``pick_copy(names)`` picks the unlinked copy to link (``len(names)``: make a new one, -1: Cancel);
    ``store`` is the library; ``now`` the time L records.
    """

    connect: ConnectPorts
    scratch: Callable[[Session, ScratchGrid], ConnectPorts]
    save: Callable[[Session], SavePorts]
    ask_diff: Callable[[Diff, str], DiffAnswer]
    pick_copy: Callable[[Sequence[str]], int]
    store: PadCopyStore
    now: Callable[[], datetime]


def model_of(device: DuckyPadDevice) -> PadModel:
    """The copy model of a loaded device: a 2020 or a Pro."""
    return '2020' if device.device_type == device.dp20 else 'pro'


def scratch_session(settings: dp_global_settings) -> Session:
    """An empty session that shares nothing with the editor's but the stdlib lines of ``settings``."""
    fresh = dp_global_settings()
    fresh.stdlib_line_list = settings.stdlib_line_list
    return Session(device=DuckyPadDevice(), settings=fresh, profiles=[], root_path='', skipped_on_load=SkippedOnLoad())


def _error(ports: PadCopyPorts, text: str) -> None:
    ports.connect.dialogs.showerror(COPY_ERROR_TITLE, text)


def _remember(ports: PadCopyPorts, copy: PadCopy) -> None:
    """Record ``copy`` as the one to reopen at launch; a failure is only logged."""
    try:
        ports.store.write_last_open(copy)
    except PadCopyError as e:
        console.warning('last_open: %s', e)


def open_copy(session: Session, ports: PadCopyPorts, copy: PadCopy, *, ask: bool = True) -> bool:
    """Open ``copy`` in the editor (asking about unsaved edits unless ``ask`` is False); True when it opened."""
    if copy.record is None:
        _error(ports, f'{copy.folder / "pad.json"} is missing or unreadable, so this copy cannot be opened.')
        return False
    is_pro = copy.record.model == 'pro'
    if not connect_flow.open_copy_folder(session, ports.connect, str(copy.folder), is_pro=is_pro, ask=ask):
        return False
    session.open_copy(copy)
    _remember(ports, copy)
    return True


def new_copy(session: Session, ports: PadCopyPorts, model: PadModel, name: str | None) -> None:
    """ "New pad copy": an empty copy of ``model`` named ``name`` (the model's name when None), then open it."""
    if not connect_flow.may_replace_model(ports.connect):
        return
    try:
        copy = ports.store.create(model, name)
    except PadCopyError as e:
        _error(ports, str(e))
        return
    open_copy(session, ports, copy, ask=False)


def rename_copy(session: Session, ports: PadCopyPorts, name: str) -> None:
    """ "Rename pad copy": the open copy's name in ``pad.json``; the folder keeps its name."""
    if session.pad_copy is None:
        _error(ports, 'Open a pad copy to rename it.')
        return
    try:
        session.pad_copy = ports.store.rename(session.pad_copy, name)
    except PadCopyError as e:
        _error(ports, str(e))


def _adopt(session: Session, ports: ConnectPorts, scratch: Session) -> None:
    """The folder the not-found fallback loaded becomes the model, as Open folder's does (asks B142 first)."""
    if not connect_flow.may_replace_model(ports):
        return
    session.device.device_type = scratch.device.device_type
    session.device.connection_type = scratch.device.connection_type
    session.device.info_dict = None
    session.root_path = scratch.root_path
    session.profiles = scratch.profiles
    session.settings.user_header_line_list = scratch.settings.user_header_line_list
    session.skipped_on_load = scratch.skipped_on_load
    session.saved = scratch.saved
    session.open_copy(None)
    ports.status.set('Selected: ' + scratch.root_path)
    ports.grid.ui_reset()
    if session.device.device_type == session.device.dp20:
        ports.grid.hide_relf()
    else:
        ports.grid.show_relf()
    ports.grid.update_profile_display()
    ports.grid.enable_buttons()
    ports.grid.select_first_profile()
    ports.grid.update_profile_display()


def _copy_snapshot(session: Session, ports: PadCopyPorts, copy: PadCopy, model: PadModel) -> ModelSnapshot:
    """C: the copy as saved; the open copy's ``saved`` when it is this one, else read from disk."""
    is_open = session.pad_copy is not None and session.pad_copy.folder == copy.folder
    if is_open and isinstance(session.saved, ModelSnapshot):
        return session.saved
    loaded = ports.connect.deps.load_tree(str(copy.folder), is_dir_for_dp24=model == 'pro')
    settings = dp_global_settings()
    settings.user_header_line_list = loaded.user_header
    return take_snapshot(loaded.profiles, settings)


def _save_pad_into(ports: PadCopyPorts, scratch: Session, copy: PadCopy) -> PadCopy | None:
    """Save P into ``copy`` (a local Save) and set L to P; the copy's new record, None (after a dialog) on failure."""
    target = Session(
        device=DuckyPadDevice(),
        settings=scratch.settings,
        profiles=scratch.profiles,
        root_path=str(copy.folder),
        skipped_on_load=SkippedOnLoad(),
    )
    target.device.device_type = scratch.device.device_type
    target.device.connection_type = target.device.local_dir
    target.open_copy(copy)
    save_flow.save_click(target, ports.save(target))
    if not isinstance(target.saved, ModelSnapshot) or copy.record is None:
        _error(ports, _PAD_SAVE_FAILED)
        return None
    last = deployed(digest_snapshot(target.saved), ports.now(), backup=None)
    return ports.store.write_record(copy, copy.record.model_copy(update={'last_deploy': last}))


def _choose_copy(session: Session, ports: PadCopyPorts, model: PadModel, serial: str) -> PadCopy | None:
    """The pad's copy: found, or an unlinked one the owner links now; None for none (make it). Raises on Cancel."""
    copy = ports.store.find(model, serial)
    if copy is not None:
        return copy
    unlinked = ports.store.unlinked(model)
    if not unlinked:
        return None
    names = [c.record.name if c.record is not None else c.folder.name for c in unlinked]
    picked = ports.pick_copy(names)
    if picked < 0:
        raise _CancelledError
    if picked >= len(unlinked):
        return None
    chosen = unlinked[picked]
    linked = ports.store.link(chosen, serial)
    if session.pad_copy is not None and session.pad_copy.folder == chosen.folder:
        session.root_path = str(linked.folder)
        session.pad_copy = linked
    return linked


class _CancelledError(Exception):
    """The owner cancelled a choice of the copy Connect: nothing changes."""


@dataclass(frozen=True)
class _Pad:
    """What Connect loaded from a pad: the scratch session, its info, model and serial."""

    scratch: Session
    info: DeviceInfo
    model: PadModel
    serial: str


def _open_after_connect(session: Session, ports: PadCopyPorts, copy: PadCopy, pad: _Pad, *, ask: bool) -> bool:
    is_open = session.pad_copy is not None and session.pad_copy.folder == copy.folder
    if is_open and ask:
        session.pad_copy = copy
        session.pad = pad.info
        return True
    if not open_copy(session, ports, copy, ask=ask):
        return False
    session.pad = pad.info
    return True


def _case_a(session: Session, ports: PadCopyPorts, pad: _Pad) -> None:
    """No copy: make it from P, set L to P, open it."""
    if not connect_flow.may_replace_model(ports.connect):
        return
    copy = ports.store.create(pad.model, serial=pad.serial)
    saved = _save_pad_into(ports, pad.scratch, copy)
    if saved is not None:
        _open_after_connect(session, ports, saved, pad, ask=False)


def _case_d(session: Session, ports: PadCopyPorts, pad: _Pad, copy: PadCopy, diff: Diff) -> None:
    name = copy.record.name if copy.record is not None else copy.folder.name
    answer = ports.ask_diff(diff, name)
    if answer is DiffAnswer.KEEP_COPY:
        if _open_after_connect(session, ports, copy, pad, ask=True):
            session.pad_changed = True
        return
    if answer is not DiffAnswer.USE_PAD or not connect_flow.may_replace_model(ports.connect):
        return
    if copy.record is None:
        _error(ports, f'{copy.folder / "pad.json"} is unreadable: fix or remove it, then Connect again.')
        return
    saved = _save_pad_into(ports, pad.scratch, copy)
    if saved is not None:
        _open_after_connect(session, ports, saved, pad, ask=False)


def _open_pad(session: Session, ports: PadCopyPorts, pad: _Pad) -> None:
    copy = _choose_copy(session, ports, pad.model, pad.serial)
    if copy is None:
        _case_a(session, ports, pad)
        return
    last = copy.record.last_deploy if copy.record is not None else None
    p_digest = digest_snapshot(take_snapshot(pad.scratch.profiles, pad.scratch.settings))
    c_digest = digest_snapshot(_copy_snapshot(session, ports, copy, pad.model))
    case = connect_case(p_digest, c_digest, last) if copy.record is not None else ConnectCase.PAD_CHANGED
    console.info('connect: %s is %s', copy.folder.name, case.value)
    if case is ConnectCase.PAD_CHANGED:
        _case_d(session, ports, pad, copy, connect_diff(p_digest, c_digest, last))
        return
    if _open_after_connect(session, ports, copy, pad, ask=True):
        session.pad_changed = False


def connect(session: Session, ports: PadCopyPorts) -> None:
    """Connect: load the pad into a scratch session, then open its copy (see the module docstring)."""
    scratch = scratch_session(session.settings)
    grid = ScratchGrid()
    scratch_ports = ports.scratch(scratch, grid)
    connect_flow.connect_button_click(scratch, replace(scratch_ports, grid=grid))
    if not grid.editable:
        return
    info = scratch.device.info_dict
    if info is None or scratch.device.connection_type == scratch.device.local_dir:
        _adopt(session, ports.connect, scratch)
        return
    pad = _Pad(scratch, info, model_of(scratch.device), str(info['serial']).upper())
    try:
        _open_pad(session, ports, pad)
    except _CancelledError:
        console.info('connect: cancelled at the choice of the copy')
    except PadCopyError as e:
        _error(ports, str(e))


def library_copy(store: PadCopyStore, folder: str) -> PadCopy | None:
    """The copy whose folder under ``pads/`` is named ``folder``, or None."""
    if Path(folder).name != folder:  # a name, never a path
        return None
    return next((copy for copy in store.list() if copy.folder.name == folder), None)
