"""F13 ``push``: today's Connect and Save without a window, with a local profile folder as the model.

``push`` reads the folder first (a folder that does not load stops it before any device
step), then runs ``connect_flow`` as the Connect button does (scan, pick, firmware gate,
the Pro's drive or the 2020's SD dump), puts the folder's profiles in place of the ones
it read from the duckyPad, and runs ``save_flow.save_click``. Every Save rule stays as it
is: the refusals, B4's protected paths, the delete and stale key file questions, the copy
of the device's tree, the eject and the reboot, then the switch to ``--profile`` (F13).

The device then equals the folder, as after a Save in the app: profiles the duckyPad has
and the folder lacks are deleted, after the question ``--yes`` answers. Two exceptions:
the paths the load of the duckyPad skipped stay (B4), and a folder without a
``user_header.txt`` keeps the duckyPad's (an empty one clears it).

A folder whose own load left something out (a key file with no ``z`` line, an unreadable
key, an unlisted profile folder, a line it could not read) is refused before Save, since
Save would delete or drop the duckyPad's copy of it without a question. ``allow_skipped``
pushes anyway; the left-out key files and folders then stay on the duckyPad untouched.
Files the app never reads (``UNRECOGNIZED``) are only logged as not pushed.

With ``to_folder`` the target is a local folder (an SD card in a card reader, a copy of
one) instead of a duckyPad; Save then syncs to it as in the app's local-folder mode.

B185: ``push`` holds the one-core lock (``flash.one_core_lock``, the lock a core of the new app
holds for its whole life) from before its first device step until it ends, as ``flash`` does. While
another session holds it, ``push`` refuses with ``PushError`` and touches no device and no file.

``push`` takes its adapters in ``PushAdapters``, so F8's Deploy can call the same function
and tests run it over the record fakes. It never prints; the console logger does.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from dpconfig.adapters import check_update, ds_stdlib
from dpconfig.adapters.console_log import console
from dpconfig.adapters.load_report import LoadReport, SkippedPath, SkipReason
from dpconfig.adapters.profile_store import LoadedTree
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import DuckypadError, ProfileLoadError
from dpconfig.domain.dp_constants import user_header_dot_txt
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.cli.headless import ConsoleLabel, ConsoleStatus, HeadlessDialogs, HeadlessGrid
from dpconfig.entrypoints.common import device_wiring
from dpconfig.service_layer import connect_flow, drive_wait, fw_gate, save_flow
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.flash import HeldLock, one_core_lock
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import (
    GRID_ERRORS,
    ConnectDeps,
    ConnectPorts,
    DeviceInfo,
    FwGatePorts,
    SaveDeps,
    SavePorts,
)
from dpconfig.service_layer.update_label import LabelColors


__all__ = ['DONE_STATUS', 'MODELS', 'PushAdapters', 'PushError', 'PushOutcome', 'PushRequest', 'cached_stdlib', 'push']

MODELS = {'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD}
DONE_STATUS = 'Done!'  # the status ``save_flow`` shows when a Save ended well
_NO_COLORS = LabelColors(fg='', bg='')
_MAX_LISTED = 12
_KEY_FILE = re.compile(r'(?P<dir>.+/)key(?P<number>\d+)(?:-release)?\.(?:txt|dsb)')
_KEY_SIBLINGS = ('key{n}.txt', 'key{n}.dsb', 'key{n}-release.txt', 'key{n}-release.dsb')


class PushError(DuckypadError):
    """``push`` cannot start: the folder does not load, or an option names nothing."""


@dataclass(frozen=True)
class PushRequest:
    """What to push where.

    ``model`` picks the duckyPad ('pro' or '2020'; with ``to_folder`` it is the target's model and
    required), ``serial`` picks it by serial number. ``folder_model`` is the layout the folder was
    saved in; None means the target's model. ``profile`` is the profile the duckyPad shows after the
    reboot. ``yes`` answers Yes to every question that guards data. ``allow_skipped`` pushes a folder
    whose load left something out (see the module docstring).
    """

    folder: str
    yes: bool = False
    profile: str | None = None
    serial: str | None = None
    model: str | None = None
    folder_model: str | None = None
    to_folder: str | None = None
    allow_skipped: bool = False


@dataclass(frozen=True)
class PushOutcome:
    """How a push ended: ``ok`` only after "Done!"; the questions it refused and the errors it showed."""

    ok: bool
    status: str
    refused: tuple[str, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True)
class PushAdapters:
    """What ``push`` calls besides its headless ports (``operations.Adapters`` of the core, cut down).

    ``connect_deps`` and ``save_deps`` build the ``ui_ports`` records; ``msc_wait(status, pump)`` builds the
    wait for the Pro's drive; ``fw_status`` is the firmware update check; ``load_stdlib`` puts the stdlib
    into the session's settings before the compile; ``lock`` opens the one-core lock for one push (B185).
    """

    connect_deps: Callable[[device_wiring.ConnectUi], ConnectDeps]
    save_deps: Callable[[device_wiring.SaveUi], SaveDeps]
    msc_wait: Callable[[Callable[[str], object], Callable[[], object]], drive_wait.MscWait]
    fw_status: Callable[[DeviceInfo], int]
    load_stdlib: Callable[[Session], object]
    lock: Callable[[], HeldLock]

    @classmethod
    def real(cls, config: AppConfig, lock: Callable[[], HeldLock]) -> 'PushAdapters':
        """The app's adapters (``device_wiring``) and ``lock``, with the cached stdlib and no network call."""
        return cls(
            connect_deps=device_wiring.connect_deps,
            save_deps=partial(device_wiring.save_deps, config=config),
            msc_wait=partial(device_wiring.msc_wait, config),
            fw_status=_no_update_check,
            load_stdlib=cached_stdlib,
            lock=lock,
        )


def _no_update_check(info: DeviceInfo) -> int:
    """A push checks the firmware window, not GitHub for a newer firmware."""
    del info
    return check_update.UpdateStatus.UNKNOWN


def cached_stdlib(session: Session) -> None:
    """The cached stdlib (the embedded one on a first run), as the app starts with; no fetch."""
    ds_stdlib.ensure_dpds_stdlib(ext_lib_path)
    session.settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)


@dataclass(frozen=True)
class _Ui:
    """The headless ports of one push."""

    dialogs: HeadlessDialogs
    status: ConsoleStatus
    grid: HeadlessGrid

    def outcome(self) -> PushOutcome:
        status = self.status.get()
        return PushOutcome(
            ok=status == DONE_STATUS,
            status=status,
            refused=tuple(self.dialogs.refused),
            errors=tuple(self.dialogs.errors),
        )


def _new_session() -> Session:
    return Session(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[],
        root_path='',
        skipped_on_load=SkippedOnLoad(),
    )


def _model_of(name: str | None) -> int | None:
    if name is None:
        return None
    if name not in MODELS:
        raise PushError(f'unknown model {name!r}: use one of {", ".join(MODELS)}')
    return MODELS[name]


def _matching(found: Sequence[DeviceInfo] | None, request: PushRequest) -> Sequence[DeviceInfo] | None:
    """The scanned duckyPads that ``--model`` and ``--serial`` allow; None stays None (the scan failed)."""
    if found is None:
        return None
    model = _model_of(request.model)
    return [
        info
        for info in found
        if (model is None or info['dp_model'] == model) and (request.serial is None or info['serial'] == request.serial)
    ]


def _pick(ui: _Ui, infos: Sequence[DeviceInfo]) -> int:
    """Several duckyPads match: refuse rather than guess."""
    listed = ', '.join(f'{info["serial"]} (model {info["dp_model"]})' for info in infos)
    ui.dialogs.showerror('Error', f'More than one duckyPad matches: {listed}. Pick one with --serial.')
    return -1


def _connect_ports(session: Session, ui: _Ui, adapters: PushAdapters, request: PushRequest) -> ConnectPorts:
    fw_ports = FwGatePorts(
        dialogs=ui.dialogs,
        label=ConsoleLabel(),
        open_url=lambda url: console.info('see %s', url),
        app_update_click=lambda: console.info('see the app releases page for a newer app'),
        fw_status=adapters.fw_status,
        label_colors=_NO_COLORS,
    )

    def msc_drive(info: DeviceInfo) -> str | None:
        return drive_wait.msc_drive_path(info, adapters.msc_wait(ui.status.set, lambda: None))

    connect_ui = device_wiring.ConnectUi(
        pick=partial(_pick, ui),
        fw_compatible=partial(fw_gate.dpp_is_fw_compatible, fw_ports),
        msc_drive=msc_drive,
        progress=ui.status.progress,
        open_mac_linux_instruction=lambda: None,
        has_unsaved_changes=session.has_unsaved_changes,
    )
    deps = adapters.connect_deps(connect_ui)
    scan = deps.scan
    deps = replace(deps, scan=lambda: _matching(scan(), request))
    return ConnectPorts(dialogs=ui.dialogs, status=ui.status, grid=ui.grid, deps=deps, grid_errors=GRID_ERRORS)


def _save_ports(ui: _Ui, adapters: PushAdapters, connect: ConnectPorts) -> SavePorts:
    save_ui = device_wiring.SaveUi(msc_drive=connect.deps.msc_drive, progress=ui.status.progress, pump=lambda: None)
    return SavePorts(dialogs=ui.dialogs, status=ui.status, grid=ui.grid, deps=adapters.save_deps(save_ui))


def _load_folder(ports: ConnectPorts, folder: str, *, is_dir_for_dp24: bool) -> LoadedTree:
    if not Path(folder).is_dir():
        raise PushError(f'not a folder: {folder}')
    try:
        return ports.deps.load_tree(folder, is_dir_for_dp24=is_dir_for_dp24)
    except ProfileLoadError as e:
        raise PushError(f'cannot load {folder}: {e}') from e


def _target_folder_model(request: PushRequest) -> int:
    """The model of a ``to_folder`` target, which only ``--model`` can tell."""
    model = _model_of(request.model)
    if model is None:
        raise PushError('--to-folder needs --model pro or --model 2020')
    return model


def _check_request(request: PushRequest, loaded: LoadedTree) -> None:
    """Refuse options that name nothing, before any device step."""
    _model_of(request.model)
    _model_of(request.folder_model)
    if request.to_folder is not None:
        _target_folder_model(request)
        if not Path(request.to_folder).is_dir():
            raise PushError(f'not a folder: {request.to_folder}')
    if not loaded.profiles:
        raise PushError(f'{request.folder} has no profile to push')
    names = [str(profile.name) for profile in loaded.profiles]
    if request.profile is not None and request.profile not in names:
        raise PushError(f'no profile named {request.profile!r} in {request.folder}')


def _blocking(report: LoadReport) -> list[str]:
    """What the folder's load left out that the duckyPad may hold: Save would delete or drop it."""
    paths = [
        f'{item.path} ({item.reason.value})' for item in report.skipped if item.reason is not SkipReason.UNRECOGNIZED
    ]
    lines = [f'{line.file} line {line.line_number}: {line.text}' for line in report.lost_lines]
    return paths + lines


def _guard_left_out(request: PushRequest, report: LoadReport) -> None:
    """Refuse a folder whose load left out keys, profiles or lines, unless ``allow_skipped``."""
    blocking = _blocking(report)
    if not blocking or request.allow_skipped:
        return
    listed = '; '.join(blocking[:_MAX_LISTED])
    more = f' and {len(blocking) - _MAX_LISTED} more' if len(blocking) > _MAX_LISTED else ''
    raise PushError(
        f'{request.folder} has files or lines the app could not load: {listed}{more}. '
        'Save would delete or drop the duckyPad copy of them. Fix the folder, or run again with --allow-skipped '
        'to push without them (their files then stay on the duckyPad).'
    )


def _kept_paths(report: LoadReport) -> tuple[SkippedPath, ...]:
    """The duckyPad paths to keep for what the folder's load skipped: a key file keeps all four files of its key."""
    kept: list[SkippedPath] = []
    for item in report.skipped:
        if item.reason is SkipReason.UNRECOGNIZED:
            continue
        match = _KEY_FILE.fullmatch(item.path)
        if match is None:
            kept.append(item)
            continue
        kept += [SkippedPath(match['dir'] + name.format(n=match['number']), item.reason) for name in _KEY_SIBLINGS]
    return tuple(kept)


def _protect_left_out(session: Session, report: LoadReport) -> None:
    """Add the folder's skipped keys and folders to the paths Save never deletes (``allow_skipped``)."""
    extra = _kept_paths(report)
    if not extra:
        return
    card = session.skipped_on_load.report
    known = card.protected_paths
    added = tuple(item for item in extra if item.path not in known)
    session.skipped_on_load.loaded(replace(card, skipped=(*card.skipped, *added)))


def _warn_left_out(folder: str, report: LoadReport) -> None:
    """What the folder holds that the app does not read: it is not pushed."""
    for item in report.skipped:
        console.warning('not pushed (%s): %s/%s', item.reason.value, folder, item.path)
    for line in report.lost_lines:
        console.warning('not pushed: %s/%s line %d: %s', folder, line.file, line.line_number, line.text)


def _connect(session: Session, ports: ConnectPorts, request: PushRequest) -> None:
    """Load the target as Connect does: the duckyPad, or with ``to_folder`` that folder as a ``model``."""
    if request.to_folder is None:
        connect_flow.connect_button_click(session, ports)
        return
    device_type = _target_folder_model(request)
    session.device.device_type = device_type
    session.device.connection_type = session.device.local_dir
    session.device.info_dict = None
    connect_flow.select_root_folder(
        session, ports, request.to_folder, is_dir_for_dp24=device_type == DP_MODEL_DUCKYPAD_PRO
    )


def _use_folder(session: Session, folder: str, loaded: LoadedTree) -> None:
    """The folder becomes the model; the target's load report stays, so Save keeps what that load skipped (B4).

    The folder's header replaces the target's when ``user_header.txt`` is there and was read, also when it is
    empty (that clears the header); a missing or unreadable one keeps the target's.
    """
    session.profiles = loaded.profiles
    header_read = (Path(folder) / user_header_dot_txt).is_file() and (
        user_header_dot_txt not in loaded.report.protected_paths
    )
    if loaded.user_header or header_read:
        session.settings.user_header_line_list = loaded.user_header


def push(request: PushRequest, adapters: PushAdapters) -> PushOutcome:
    """Connect, put the folder's profiles in the model, Save; see the module docstring.

    Raises ``PushError`` before any device step when the request cannot run or another session holds the
    one-core lock (B185).
    """
    session = _new_session()
    ui = _Ui(dialogs=HeadlessDialogs(yes=request.yes), status=ConsoleStatus(), grid=HeadlessGrid())
    ports = _connect_ports(session, ui, adapters, request)
    folder_is_pro = request.folder_model != '2020'
    first = _load_folder(ports, request.folder, is_dir_for_dp24=folder_is_pro)
    _check_request(request, first)
    _guard_left_out(request, first.report)
    with one_core_lock(adapters.lock, PushError):
        return _connect_and_save(session, ui, ports, request, adapters)


def _connect_and_save(
    session: Session, ui: _Ui, ports: ConnectPorts, request: PushRequest, adapters: PushAdapters
) -> PushOutcome:
    """Every device step of ``push``, run while it holds the one-core lock."""
    _connect(session, ports, request)
    if not ui.grid.editable:
        console.error('push: nothing was loaded from the target, so nothing was written')
        return ui.outcome()

    folder_model = request.folder_model
    if folder_model is None:
        folder_model = '2020' if session.device.device_type == DP_MODEL_OG_DUCKYPAD else 'pro'
    loaded = _load_folder(ports, request.folder, is_dir_for_dp24=folder_model == 'pro')
    _guard_left_out(request, loaded.report)  # the layout may differ from the first guess (a 2020 target)
    _warn_left_out(request.folder, loaded.report)
    _use_folder(session, request.folder, loaded)
    if request.allow_skipped:
        _protect_left_out(session, loaded.report)
    adapters.load_stdlib(session)
    console.info('pushing %d profiles from %s to %s', len(session.profiles), request.folder, session.root_path)
    save_flow.save_click(session, _save_ports(ui, adapters, ports), profile_name=request.profile)
    return ui.outcome()
