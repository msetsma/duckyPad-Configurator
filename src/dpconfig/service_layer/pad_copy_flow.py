"""F8: open, make and rename pad copies, and Connect, which opens the pad's copy (plan §2, §3, §6).

Connect runs today's ``connect_flow`` into a scratch session (P, the pad as loaded), with a grid that
touches no editor, so a Connect that loads nothing changes nothing. A pad then opens its copy:

- No copy, and no unlinked copy of its model chosen (case A): the copy is made from P, L is P.
- P equals C (B) or L (C, the copy ahead): the copy opens.
- Otherwise (D) ``ask_diff`` asks; "Use the duckyPad's profiles" writes P into the copy (the copy's old
  state goes to the backups first) and sets L to P; "Keep my copy" opens the copy and marks the pad
  changed; Cancel changes nothing. The question names the copy's files that its load left out (dpc-sxx).

Filling the copy from P (cases A and D) is a plain tree write and a local sync, not a Save: nothing
compiles and none of Save's refusals run, so a pad that would not Save still opens, to be fixed in its
copy. A copy case A made and could not fill is removed again. An unlinked copy picked for the pad is
linked (its folder renamed, the serial written) only once Connect opens it or fills it. A copy whose files
do not load, or whose ``pad.json`` is missing or unreadable, stops Connect with a message before ``ask_diff``,
and is left as it is. The files of the open copy stop it only in case D, while its saved model is known: the
other cases do not read them. An open copy with a broken ``pad.json`` that was not linked yet and could be this
pad's stops Connect too: ``unlinked`` no longer lists it, and Connect would make a second copy beside it.

The copy that is open already keeps its model and its unsaved edits, unless a pull changed its files and they
did not load (``Session.saved`` None): Connect then loads it again. Opening another copy, or replacing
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
from dpconfig.adapters.pad_copy_store import PAD_FILE, LastDeploy, PadCopy, PadCopyStore, PadModel, PadRecord, deployed
from dpconfig.adapters.profile_store import LoadedTree, SaveTarget
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DuckypadError, PadCopyError, ProfileLoadError
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.domain.model_digest import ModelDigest, digest_snapshot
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
_BROKEN_COPY_TEXT = (
    'The pad copy on this computer did not load, so Connect stopped. No profiles were changed.\n\n{error}\n\n'
    '{repair}Fix the files, then Connect again. Or, to start over from the duckyPad, move this folder somewhere else, '
    'then Connect to make a new copy:\n\n{folder}'
)
_TRY_SAVE_TEXT = (
    'This pad copy is open in the app, so try Save first: '
    'it writes your profiles and unsaved edits over files that do not load.\n\n'
)
_PAD_SAVE_FAILED = 'The duckyPad profiles could not be written into its copy. Nothing else changed.'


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
    session; ``save(session)`` Save's ports for the write that fills a copy from the pad; ``ask_diff`` asks case D;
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
    session.loads += 1
    session.profiles = scratch.profiles
    session.settings.user_header_line_list = scratch.settings.user_header_line_list
    session.skipped_on_load = scratch.skipped_on_load
    session.saved = scratch.saved
    session.disk = scratch.disk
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


def _broken(copy: PadCopy, error: object, repair: str = '') -> PadCopyError:
    return PadCopyError(_BROKEN_COPY_TEXT.format(error=error, repair=repair, folder=copy.folder))


def _record_of(copy: PadCopy) -> PadRecord:
    if copy.record is None:
        raise _broken(copy, f'{copy.folder / PAD_FILE} is missing or unreadable.')
    return copy.record


def _load_copy(session: Session, ports: PadCopyPorts, copy: PadCopy, model: PadModel) -> LoadedTree:
    """The copy's files as they are on disk now; ``PadCopyError`` when they do not load."""
    try:
        loaded = ports.connect.deps.load_tree(str(copy.folder), is_dir_for_dp24=model == 'pro')
        loaded.require_profile_list(str(copy.folder))
    except (ProfileLoadError, OSError) as e:
        console.exception('connect: %s did not load: %s', copy.folder.name, e)
        is_open = session.pad_copy is not None and session.pad_copy.folder == copy.folder
        repair = _TRY_SAVE_TEXT if is_open and session.saved is not None else ''
        raise _broken(copy, e, repair) from e
    return loaded


def _snapshot_of(loaded: LoadedTree) -> ModelSnapshot:
    settings = dp_global_settings()
    settings.user_header_line_list = loaded.user_header
    return take_snapshot(loaded.profiles, settings)


def _copy_snapshot(session: Session, ports: PadCopyPorts, copy: PadCopy, model: PadModel) -> ModelSnapshot:
    """C: the copy as saved; the open copy's ``saved`` when it is this one, else read from disk (``_load_copy``)."""
    is_open = session.pad_copy is not None and session.pad_copy.folder == copy.folder
    if is_open and isinstance(session.saved, ModelSnapshot):
        return session.saved
    return _snapshot_of(_load_copy(session, ports, copy, model))


def _diff_on_disk(loaded: LoadedTree, pad: ModelDigest, last: LastDeploy | None) -> Diff:
    """Case D's lists from the copy's files now, since those are what the pad's profiles would replace (dpc-sxx)."""
    diff = connect_diff(pad, digest_snapshot(_snapshot_of(loaded)), last)
    return replace(diff, not_loaded=tuple(item.path for item in loaded.report.skipped))


def _copy_session(scratch: Session, copy: PadCopy) -> Session:
    """A session whose target is ``copy``'s folder, in the pad's layout."""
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
    return target


def _fill_copy(ports: PadCopyPorts, scratch: Session, copy: PadCopy) -> PadCopy | None:
    """Write P into ``copy`` and set L to P; the copy's new record, None (after a dialog) on failure.

    A plain tree write, not a Save: no compile and none of Save's refusals, since the copy is the app's own
    store, so a pad whose keys do not compile or whose names Save refuses still opens, to be fixed there (the
    next Save or Deploy compiles and checks). P's sources go to a new backup folder, as Save's tree write does,
    with ``user_header.txt`` also when it is empty; the copy's old files go to its folder backup; then a local
    sync makes the copy equal to P.
    """
    record = _record_of(copy)
    pad = digest_snapshot(take_snapshot(scratch.profiles, scratch.settings))
    target = _copy_session(scratch, copy)
    save = ports.save(target)
    deps = save.deps
    staging = str(Path(deps.backup_path) / save_flow.make_backup_dir_name(target, save))
    tree = SaveTarget(staging, target.device.device_type, compiled=False, header_file=True)
    try:
        deps.write_tree(scratch.profiles, scratch.settings, tree, save_flow.make_save_hooks(save.status))
        plan = deps.plan_sync(str(copy.folder), staging, frozenset())
        if not save_flow.back_up_device(target, save, plan):
            return None
        deps.apply_sync(plan, target.device, deps.progress)
    except (DuckypadError, OSError) as e:
        console.exception('connect: the pad was not written into %s: %s', copy.folder.name, e)
        _error(ports, f'{_PAD_SAVE_FAILED}\n\n{e}')
        return None
    save_flow.prune_backups(target, save, staging)
    last = deployed(pad, ports.now(), backup=None)
    return ports.store.write_record(copy, record.model_copy(update={'last_deploy': last}))


def _check_open_unlinked(session: Session, ports: PadCopyPorts, model: PadModel) -> None:
    """Raise ``PadCopyError`` when the open copy is of ``model``, not linked, and its ``pad.json`` is unreadable now.

    Its folder moved away, or another copy or folder opened, ends that.
    """
    opened = session.pad_copy
    if opened is None or opened.record is None or opened.record.serial is not None or opened.record.model != model:
        return
    for copy in ports.store.list():
        if copy.folder == opened.folder:
            _record_of(copy)


def _choose_copy(session: Session, ports: PadCopyPorts, model: PadModel, serial: str) -> PadCopy | None:
    """The pad's copy: found, or the unlinked one the owner picks; None for none (make it). Raises on Cancel.

    A picked copy is linked only once Connect goes on with it (``_linked``), so a later Cancel changes nothing.
    """
    copy = ports.store.find(model, serial)
    if copy is not None:
        return copy
    _check_open_unlinked(session, ports, model)
    unlinked = ports.store.unlinked(model)
    if not unlinked:
        return None
    names = [c.record.name if c.record is not None else c.folder.name for c in unlinked]
    picked = ports.pick_copy(names)
    if picked < 0:
        raise _CancelledError
    if picked >= len(unlinked):
        return None
    return unlinked[picked]


def _linked(session: Session, ports: PadCopyPorts, copy: PadCopy, serial: str) -> PadCopy:
    """``copy`` linked to the pad of ``serial`` (its folder renamed); the open copy follows it."""
    if copy.record is None or copy.record.serial is not None:
        return copy
    linked = ports.store.link(copy, serial)
    if session.pad_copy is not None and session.pad_copy.folder == copy.folder:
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
    """Link ``copy`` and open it, asking about unsaved edits first unless ``ask`` is False; True when open.

    The copy open already stays as it is, with its unsaved edits, when ``ask`` is True and its files loaded.
    """
    is_open = session.pad_copy is not None and session.pad_copy.folder == copy.folder and session.saved is not None
    if ask and not is_open and not connect_flow.may_replace_model(ports.connect):
        return False
    copy = _linked(session, ports, copy, pad.serial)
    if is_open and ask:
        session.pad_copy = copy
        _remember(ports, copy)
    elif not open_copy(session, ports, copy, ask=False):
        return False
    session.pad = pad.info
    return True


def _discard(ports: PadCopyPorts, copy: PadCopy) -> None:
    """Remove the copy case A made and could not fill; a failure is only logged."""
    try:
        ports.store.discard(copy)
    except PadCopyError as e:
        console.warning('connect: %s', e)


def _case_a(session: Session, ports: PadCopyPorts, pad: _Pad) -> None:
    """No copy: make it from P, set L to P, open it; a copy that could not be filled is removed again."""
    if not connect_flow.may_replace_model(ports.connect):
        return
    copy = ports.store.create(pad.model, serial=pad.serial)
    filled = _fill_copy(ports, pad.scratch, copy)
    if filled is None:
        _discard(ports, copy)
        return
    _open_after_connect(session, ports, filled, pad, ask=False)


def _case_d(session: Session, ports: PadCopyPorts, pad: _Pad, copy: PadCopy, diff: Diff) -> None:
    name = copy.record.name if copy.record is not None else copy.folder.name
    answer = ports.ask_diff(diff, name)
    if answer is DiffAnswer.KEEP_COPY:
        if _open_after_connect(session, ports, copy, pad, ask=True):
            session.pad_changed = True
        return
    if answer is not DiffAnswer.USE_PAD or not connect_flow.may_replace_model(ports.connect):
        return
    filled = _fill_copy(ports, pad.scratch, _linked(session, ports, copy, pad.serial))
    if filled is not None:
        _open_after_connect(session, ports, filled, pad, ask=False)


def _open_pad(session: Session, ports: PadCopyPorts, pad: _Pad) -> None:
    copy = _choose_copy(session, ports, pad.model, pad.serial)
    if copy is None:
        _case_a(session, ports, pad)
        return
    last = _record_of(copy).last_deploy
    p_digest = digest_snapshot(take_snapshot(pad.scratch.profiles, pad.scratch.settings))
    c_digest = digest_snapshot(_copy_snapshot(session, ports, copy, pad.model))
    case = connect_case(p_digest, c_digest, last)
    console.info('connect: %s is %s', copy.folder.name, case.value)
    if case is ConnectCase.PAD_CHANGED:
        loaded = _load_copy(session, ports, copy, pad.model)
        _case_d(session, ports, pad, copy, _diff_on_disk(loaded, p_digest, last))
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
