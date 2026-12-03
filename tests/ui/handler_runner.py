"""Drive every GUI handler that uses ``APP_STATE`` in the real GUI and write what each step saw.

Run as a script by ``test_app_state_handlers.py``, in one subprocess:

    python handler_runner.py <output json> <work dir>

The caller sets the sandboxed home/app-data variables (``tests/conftest.py``);
``build_gui`` refuses to start when the app-data folder is not under the
system temp folder, so a run by hand cannot write into the real one.
Like ``snapshot_runner.py``, this script stubs the network (stdlib fetch, app
update check) and dark-mode detection, honours ``DUCKYPAD_TEST_WINDOW_POS`` (``window_position``),
imports ``tk_gui`` (that builds nothing) and builds
the window with its ``start_gui``, the call ``main()`` makes, without the
timer and ``mainloop``. The widgets are read through ``WINDOW.app``
(``handler_support.app_of``).

Dialogs are replaced in the GUI's namespace (``messagebox``, ``filedialog``,
``simpledialog``, ``askcolor``): each step scripts the answers it needs, and an
unscripted question fails the step. The device layer is replaced too
(``hid_op``, ``dp20_dumpsd``, ``duckypad_sync_rtc`` in ``device_wiring``), with
stand-ins that only have what Connect needs (and, for Save, eject and reboot
stand-ins that raise), so no step can reach a real
duckyPad. Since step 7.6 Connect is ``connect_flow`` over ports that
``tk_gui.connect_ports`` builds on every click from the GUI's current
globals, so the replaced names reach it; since step 7.7 Save, import and export
go through ``save_flow`` over the ports ``tk_gui.save_ports`` builds the
same way. Fixture trees are only read; every step that saves works on a copy
under the work dir.

The output holds, per step, the observed model (names, colours, flags read
back through ``APP_STATE``) and the dialogs it asked, plus the names of every
function of ``tk_gui.py`` that ran. An exception in a handler, also
one Tk would only print from a button callback, stops the run with a
traceback and a non-zero exit, so a missed rename fails the test.
"""

import importlib
import itertools
import json
import os
import shutil
import sys
import threading
import tkinter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import FrameType, SimpleNamespace

from handler_steps_busy import (
    step_busy_back_up,
    step_busy_compile,
    step_busy_connect,
    step_busy_error,
    step_busy_export,
    step_busy_import,
    step_busy_pick,
    step_busy_queued_click,
    step_busy_save,
    step_stdlib_wait,
)
from handler_steps_close import step_dp20_key_name, step_unsaved_close, step_unsaved_connect
from handler_steps_keys import (
    step_drag_key,
    step_expansion_drag,
    step_expansion_paging,
    step_key_add_remove,
    step_key_edits,
    step_key_name_events,
    step_key_scripts,
    step_key_slot_events,
    step_script_box_events,
)
from handler_steps_profiles import step_profile_list_edits, step_profile_settings, step_profile_toggles
from handler_support import (
    TREES,
    CallbackErrors,
    Context,
    DialogModule,
    Dialogs,
    FixtureWriteError,
    HandlerCallbackError,
    Namespace,
    Observed,
    Step,
    app_of,
    device_info,
    dialog_function,
    finish_startup_checks,
    profile_names,
    require_sandboxed_app_data,
    select_profile,
    state_of,
    stub_network_and_dark_mode,
    ui_state,
    wiring_of,
)
from header_editor_steps import step_header_editor, step_stdlib_fetch
from window_position import place_new_windows


__all__ = ['FLOW_SOURCE', 'GRID_FLOW_SOURCE', 'KEY_FLOW_SOURCE', 'SCRIPT_FLOW_SOURCE', 'STEPS', 'build_gui', 'main']

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'src'
TK_LAYER = SRC / 'dpconfig' / 'entrypoints' / 'tk'
SERVICE_LAYER = SRC / 'dpconfig' / 'service_layer'
GUI_SOURCE = TK_LAYER / 'tk_gui.py'
FLOW_SOURCE = SERVICE_LAYER / 'profile_list_flow.py'
SCRIPT_FLOW_SOURCE = SERVICE_LAYER / 'script_editor_flow.py'
KEY_FLOW_SOURCE = SERVICE_LAYER / 'key_config_flow.py'
GRID_FLOW_SOURCE = SERVICE_LAYER / 'key_grid_flow.py'
CLOCK_START = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _require_sandbox() -> None:
    """Stop before the GUI is built if its app-data folder is the real one (run by hand, outside pytest)."""
    from dpconfig.adapters import shared

    require_sandboxed_app_data(shared.app_save_path)


def load_gui() -> Namespace:
    """Import ``tk_gui`` with the stubs in place; no window yet (step 7.10)."""
    os.environ['DUCKYPAD_UI_SCALE'] = '1'
    sys.path.insert(0, str(SRC))
    _require_sandbox()
    stub_network_and_dark_mode()
    place_new_windows()
    module = importlib.import_module('dpconfig.entrypoints.tk.tk_gui')
    assert module.__file__ is not None
    assert Path(module.__file__) == GUI_SOURCE
    return vars(module)


def app_version() -> str:
    """The version the entry script ``duckypad_config`` passes to the GUI."""
    return importlib.import_module('duckypad_config').THIS_VERSION_NUMBER


def build_gui() -> Namespace:
    """Import the GUI and build its window with ``start_gui``; returns the module's namespace."""
    g = load_gui()
    g['start_gui'](app_version())
    finish_startup_checks(g)
    return g


def _replace_dialogs(g: Namespace, dialogs: Dialogs) -> None:
    from tkinter import filedialog, messagebox, simpledialog

    g['messagebox'] = DialogModule(dialogs, messagebox)
    g['filedialog'] = DialogModule(dialogs, filedialog)
    g['simpledialog'] = DialogModule(dialogs, simpledialog)
    g['askcolor'] = dialog_function(dialogs, 'askcolor')


def _replace_device_layer(g: Namespace) -> None:
    """No step may reach a real duckyPad: the device modules become bare stand-ins."""
    wiring_of(g)['hid_op'] = SimpleNamespace(
        scan_duckypads=_no_device_scan,
        get_duckypad_drive=_no_drive,
        eject_drive=_no_device_write,
        duckypad_hid_sw_reset=_no_device_write,
    )
    wiring_of(g)['dp20_dumpsd'] = SimpleNamespace(dump_sd=_dump_dp20_fixture)
    wiring_of(g)['duckypad_sync_rtc'] = _ignore_rtc
    wiring_of(g)['datetime'] = SteppingClock()


def _require_no_device(g: Namespace) -> None:
    """Stop before the first step when a port builder would hand out a real device call."""
    connect, save, wait = g['connect_ports']().deps, g['save_ports']().deps, g['msc_wait']()
    stand_ins = (
        (connect.scan, _no_device_scan),
        (connect.dump_sd, _dump_dp20_fixture),
        (connect.sync_rtc, _ignore_rtc),
        (save.eject, _no_device_write),
        (save.sw_reset, _no_device_write),
        (wait.get_drive, _no_drive),
        (wait.sw_reset, _no_device_write),
    )
    real = [call for call, stand_in in stand_ins if call is not stand_in]
    if real:
        raise FixtureWriteError(f'the GUI would call the real device: {real!r}')


class SteppingClock:
    """Stands in for ``datetime`` in the GUI: each ``now()`` is one second later, so backup names never collide."""

    def __init__(self) -> None:
        self._ticks = itertools.count()

    def now(self) -> datetime:
        return CLOCK_START + timedelta(seconds=next(self._ticks))


def _no_device_scan() -> list[dict[str, object]]:
    return []


def _no_drive(disk_label: str) -> str | None:
    del disk_label
    return None


def _no_device_write(*args: object, **kwargs: object) -> None:
    """Save's eject and reboot (step 7.7: ``save_ports`` reads them); only a local-folder Save runs here."""
    raise FixtureWriteError(f'a step reached the device: {args!r} {kwargs!r}')


def _ignore_rtc(hid_path: object) -> None:
    del hid_path


def _dump_dp20_fixture(hid_path: object, dump_path: str, backup_path: str, progress: object) -> bool:
    """The 2020 SD dump, from the ``dp20_typical`` fixture instead of a device."""
    del hid_path, backup_path, progress
    shutil.rmtree(dump_path, ignore_errors=True)
    shutil.copytree(TREES / 'dp20_typical', dump_path)
    return True


def _device(g: Namespace) -> Observed:
    device = state_of(g).session.device
    device_names = {device.dp20: 'dp20', device.dp24: 'dp24', device.unknown: 'unknown'}
    connection_names = {
        device.local_dir: 'local_dir',
        device.usbmsc: 'usbmsc',
        device.hidmsg: 'hidmsg',
        device.unknown: 'unknown',
    }
    return {
        'device_type': device_names.get(device.device_type, str(device.device_type)),
        'connection_type': connection_names.get(device.connection_type, str(device.connection_type)),
    }


def _loaded(g: Namespace) -> Observed:
    state = state_of(g)
    return {
        **_device(g),
        'profiles': profile_names(g),
        'root_folder': Path(state.session.root_path).name if state.session.root_path else '',
        'skipped_paths': len(state.session.skipped_on_load.report.skipped),
        'display': app_of(g).dashboard.status.get(),
    }


def _panels(g: Namespace) -> Observed:
    """B13 (step 7.11): which onboard slots are out of the grid, and which frames show (a stand-in on a 2020)."""
    grid = app_of(g).key_grid
    return {
        'hidden_keys': [slot for slot, item in enumerate(grid.slots[:20]) if item.winfo_manager() != 'place'],
        'encoders_shown': grid.onboard.encoders.winfo_manager() == 'place',
        'expansion_shown': grid.expansion.frame.winfo_manager() == 'place',
        'expansion_tease_shown': grid.expansion.tease.winfo_manager() == 'place',
    }


def step_startup(ctx: Context) -> Observed:
    state = state_of(ctx.g)
    return {
        **_loaded(ctx.g),
        'stdlib_loaded': bool(state.session.settings.stdlib_line_list),
        'ui': ui_state(ctx.g),
        'update_texts': _update_texts(ctx.g),
    }


def _update_texts(g: Namespace) -> list[str]:
    """Step 8.5: the app-update label before and after the check's result is applied."""
    label = tkinter.Label(app_of(g).root)
    g['show_app_update'](label, app_of(g).theme.label_colors, '1.2.3')
    before = label.cget('text')
    finish_startup_checks(g)
    texts = [before, label.cget('text')]
    label.destroy()
    return texts


def _click_connect(ctx: Context) -> list[list[object]]:
    """Press Connect; every dialog it opened as ``[name, args, kwargs]``, so tests see what the user read."""
    first = len(ctx.dialogs.calls)
    ctx.g['connect_button_click']()
    return [[name, list(args), kwargs] for name, args, kwargs in ctx.dialogs.calls[first:]]


def _selected_rows(g: Namespace) -> list[int]:
    return list(app_of(g).profiles.listbox.curselection())


def step_connect_not_found_cancel(ctx: Context) -> Observed:
    ctx.dialogs.answer('askokcancel', False)
    return {**_loaded(ctx.g), 'dialog_args': _click_connect(ctx)}


def step_connect_device_error(ctx: Context) -> Observed:
    domain_errors = sys.modules['dpconfig.domain.domain_errors']

    def scan() -> list[dict[str, object]]:
        raise domain_errors.DeviceError('no answer')

    wiring_of(ctx.g)['hid_op'].scan_duckypads = scan
    try:
        dialog_args = _click_connect(ctx)
    finally:
        wiring_of(ctx.g)['hid_op'].scan_duckypads = _no_device_scan
    return {**_loaded(ctx.g), 'dialog_args': dialog_args}


def step_connect_local_folder(ctx: Context) -> Observed:
    """No duckyPad found, OK, pick the 2020 fixture as a local folder and plan to use it on a 2020."""
    ctx.dialogs.answer('askokcancel', True)
    ctx.dialogs.answer('askdirectory', str(TREES / 'dp20_typical'))
    ctx.dialogs.answer('askyesno', False, False)
    dialog_args = _click_connect(ctx)
    limit_text = app_of(ctx.g).key_config.limit_label.cget('text')
    return {
        **_loaded(ctx.g),
        'dp20_key_name_limit': limit_text == ctx.g['ui_key_config'].KEY_NAME_LIMIT_DP20,
        'dialog_args': dialog_args,
        'selected_rows': _selected_rows(ctx.g),
        **_panels(ctx.g),
    }


def step_connect_dp20(ctx: Context) -> Observed:
    wiring_of(ctx.g)['hid_op'].scan_duckypads = lambda: [device_info('DP_MODEL_OG_DUCKYPAD')]
    try:
        ctx.g['connect_button_click']()
    finally:
        wiring_of(ctx.g)['hid_op'].scan_duckypads = _no_device_scan
    is_dump = Path(state_of(ctx.g).session.root_path) == Path(ctx.g['hid_dump_path'])
    return {**_loaded(ctx.g), 'root_is_hid_dump': is_dump, 'selected_rows': _selected_rows(ctx.g), **_panels(ctx.g)}


def step_connect_pro_storage_timeout(ctx: Context) -> Observed:
    """From the 2020 tree, a Pro whose drive never shows up: B6 puts the 2020 back, and B13 its look with it."""
    g = ctx.g
    real_msc_drive = g['put_duckypad_in_msc_mode_and_get_drive_path']
    wiring_of(g)['hid_op'].scan_duckypads = lambda: [device_info('DP_MODEL_DUCKYPAD_PRO')]
    g['put_duckypad_in_msc_mode_and_get_drive_path'] = lambda dp_info_dict: None
    try:
        g['connect_button_click']()
    finally:
        wiring_of(g)['hid_op'].scan_duckypads = _no_device_scan
        g['put_duckypad_in_msc_mode_and_get_drive_path'] = real_msc_drive
    limit_text = app_of(g).key_config.limit_label.cget('text')
    return {**_loaded(g), 'dp20_key_name_limit': limit_text == g['ui_key_config'].KEY_NAME_LIMIT_DP20, **_panels(g)}


def step_connect_pro(ctx: Context) -> Observed:
    """Step 8.4: the scan and the drive lookup run on the worker."""
    on_worker: list[bool] = []

    def scan() -> list[dict[str, object]]:
        on_worker.append(threading.current_thread() is not threading.main_thread())
        return [device_info('DP_MODEL_DUCKYPAD_PRO')]

    def get_drive(disk_label: str) -> str:
        del disk_label
        on_worker.append(threading.current_thread() is not threading.main_thread())
        return str(TREES / 'pro_typical')

    wiring_of(ctx.g)['hid_op'].scan_duckypads = scan
    wiring_of(ctx.g)['hid_op'].get_duckypad_drive = get_drive
    try:
        ctx.g['connect_button_click']()
    finally:
        wiring_of(ctx.g)['hid_op'].scan_duckypads = _no_device_scan
        wiring_of(ctx.g)['hid_op'].get_duckypad_drive = _no_drive
    rows = _selected_rows(ctx.g)
    return {**_loaded(ctx.g), 'on_worker': on_worker, 'selected_rows': rows, **_panels(ctx.g)}


def step_connect_dp20_dump_fails(ctx: Context) -> Observed:
    """From the Pro tree, a 2020 whose SD dump fails: B6 puts the Pro back, and B13 its column 4 with it.

    The 2020 attempt hid column 4 (``hide_relf``) and the restore keeps the reset grid, so only
    ``show_relf`` places the slots again. The Pro is then connected again for the steps after this one.
    """
    g = ctx.g
    real_dumpsd = wiring_of(g)['dp20_dumpsd']
    wiring_of(g)['hid_op'].scan_duckypads = lambda: [device_info('DP_MODEL_OG_DUCKYPAD')]
    wiring_of(g)['dp20_dumpsd'] = SimpleNamespace(dump_sd=lambda *args: False)
    try:
        g['connect_button_click']()
    finally:
        wiring_of(g)['hid_op'].scan_duckypads = _no_device_scan
        wiring_of(g)['dp20_dumpsd'] = real_dumpsd
    observed = {**_device(g), 'profiles': profile_names(g), **_panels(g)}
    step_connect_pro(ctx)
    return observed


def step_export(ctx: Context) -> Observed:
    g = ctx.g
    out = ctx.work / 'export'
    out.mkdir()
    ctx.dialogs.answer('askdirectory', str(out))
    ctx.dialogs.answer('askyesno', False)
    root = app_of(g).root
    root.wait_window = _pick_all_profiles
    try:
        g['export_profile_click']()
    finally:
        del root.wait_window
    return {'zips': sorted(path.name for path in out.iterdir()), 'display': app_of(g).dashboard.status.get()}


def _pick_all_profiles(window: tkinter.Misc) -> None:
    """Instead of waiting for the user: select every profile in the export window and press Select."""
    children = window.winfo_children()
    listbox = next(child for child in children if isinstance(child, tkinter.Listbox))
    button = next(child for child in children if isinstance(child, tkinter.Button))
    listbox.selection_set(0, 'end')
    button.invoke()
    if window.winfo_exists():
        window.destroy()


def step_import(ctx: Context) -> Observed:
    """B12 (step 7.12): importing a name the list holds is refused; after a Rename of the old one it is added."""
    g = ctx.g
    archive = str(ctx.work / 'export' / 'duckyPad_Profile_Coding.zip')
    count_before = len(state_of(g).session.profiles)
    ctx.dialogs.answer('askopenfilename', archive, archive)
    g['import_profile_click']()
    refused = len(state_of(g).session.profiles) - count_before
    select_profile(g, [profile.name for profile in state_of(g).session.profiles].index('Coding'))
    ctx.dialogs.answer('askstring', 'OldCode')
    app_of(g).profiles.buttons.rename.invoke()
    g['import_profile_click']()
    imported = state_of(g).session.profiles[-1]
    return {
        'refused_added': refused,
        'added': len(state_of(g).session.profiles) - count_before,
        'name': imported.name,
        'renamed_key_kept': imported.keylist[5].name if imported.keylist[5] else None,
    }


def step_save_local(ctx: Context) -> Observed:
    """Load a copy of ``skipped_items`` as a local Pro folder, duplicate its profile, Save."""
    g = ctx.g
    card = ctx.work / 'card'
    shutil.copytree(TREES / 'skipped_items', card)
    device = state_of(g).session.device
    device.device_type, device.connection_type = device.unknown, device.local_dir
    ctx.dialogs.answer('askyesno', True)
    assert g['connect_flow'].select_root_folder(
        g['APP_STATE'].session, g['connect_ports'](), str(card), is_dir_for_dp24=True
    )
    select_profile(g, 0)
    ctx.dialogs.answer('askstring', 'Copy2')
    app_of(g).profiles.buttons.duplicate.invoke()
    _save(ctx)
    return {**_loaded(g), **_card_files(card)}


def step_save_declined_delete(ctx: Context) -> Observed:
    """Remove the new profile, Save, answer No to the delete question: the card keeps it."""
    select_profile(ctx.g, 1)
    ctx.dialogs.answer('askyesno', True, False)
    app_of(ctx.g).profiles.buttons.remove.invoke()
    first = len(ctx.dialogs.calls)
    _save(ctx)
    options = [
        {key: value for key, value in kwargs.items() if key not in {'title', 'message'}}
        for _, _, kwargs in ctx.dialogs.calls[first:]
    ]
    return {**_loaded(ctx.g), **_card_files(ctx.work / 'card'), 'dialog_options': options}


def step_save_confirmed_delete(ctx: Context) -> Observed:
    ctx.dialogs.answer('askyesno', True)
    _save(ctx)
    return {**_loaded(ctx.g), **_card_files(ctx.work / 'card')}


def _save(ctx: Context) -> None:
    state = state_of(ctx.g)
    if state.session.device.connection_type != state.session.device.local_dir or not Path(
        state.session.root_path
    ).is_relative_to(ctx.work):
        raise FixtureWriteError(f'refusing to Save to {state.session.root_path}')
    ctx.g['save_click']()


def _card_files(card: Path) -> Observed:
    return {
        'card_has_copy2': (card / 'profile_Copy2').is_dir(),
        'card_has_main': (card / 'profile_Main').is_dir(),
        'skipped_kept': all((card / name).exists() for name in ('profile_Extra', 'dpkm_Custom.txt', 'key9.txt')),
    }


def step_repeat_func(ctx: Context) -> Observed:
    """The check is skipped right after an edit and while an operation runs (step 8.3); each tick re-arms.

    Step 8.5: a tick applies the results of ended startup calls, also right after an edit, but not while an
    operation runs.
    """
    g = ctx.g
    state = state_of(g)
    root = app_of(g).root
    real_check_syntax = g['check_syntax']
    armed: list[tuple[int, str]] = []
    calls: list[None] = []
    checked: list[bool] = []
    applied: list[str | None] = []
    root.after = lambda ms, func: armed.append((ms, func.__name__))
    g['check_syntax'] = lambda: calls.append(None)
    try:
        for last_edit, running in ((datetime.now(UTC).timestamp() + 3600, None), (0.0, None), (0.0, 'Save')):
            state.operation = running
            state.editor = replace(state.editor, last_edit=last_edit)
            before = len(calls)
            ended = threading.Event()
            state.background.start('tick', ended.set, lambda _result, running=running: applied.append(running))
            assert ended.wait(10)
            _join_background_threads()
            g['repeat_func']()
            checked.append(len(calls) > before)
    finally:
        state.operation = None
        del root.after
        g['check_syntax'] = real_check_syntax
    applied_by_ticks = list(applied)
    state.background.apply_finished()
    return {'rearmed': armed, 'checked': checked, 'applied': applied_by_ticks, 'applied_later': applied[2:]}


def _join_background_threads() -> None:
    for thread in threading.enumerate():
        if thread.name == 'duckypad-tick':
            thread.join()


def step_backups(ctx: Context) -> Observed:
    """The Backups button per platform: the opener's name, and whether it got exactly the backup folder."""
    g = ctx.g
    opener = vars(g['backup_folder'])
    real_subprocess = opener['subprocess']
    replaced = {name: g[name] for name in ('sys', 'open_url_safe')}
    opened: list[list[object]] = []

    def popen(argv: list[str]) -> None:
        opened.append([Path(argv[0]).stem, argv[1:] == [g['backup_path']]])

    opener['subprocess'] = SimpleNamespace(Popen=popen)
    g['open_url_safe'] = lambda url: opened.append(['open_url_safe', url == g['backup_path']])
    try:
        for platform in ('darwin', 'linux', 'win32'):
            g['sys'] = SimpleNamespace(platform=platform)
            g['backup_button_click']()
    finally:
        g.update(replaced)
        opener['subprocess'] = real_subprocess
    return {'opened': opened}


STEPS: tuple[tuple[str, Step], ...] = (
    ('startup', step_startup),
    ('connect_not_found_cancel', step_connect_not_found_cancel),
    ('connect_device_error', step_connect_device_error),
    ('connect_local_folder', step_connect_local_folder),
    ('connect_dp20', step_connect_dp20),
    ('connect_pro_storage_timeout', step_connect_pro_storage_timeout),
    ('connect_pro', step_connect_pro),
    ('connect_dp20_dump_fails', step_connect_dp20_dump_fails),
    ('profile_list_edits', step_profile_list_edits),
    ('profile_settings', step_profile_settings),
    ('profile_toggles', step_profile_toggles),
    ('key_edits', step_key_edits),
    ('key_scripts', step_key_scripts),
    ('script_box_events', step_script_box_events),
    ('key_name_events', step_key_name_events),
    ('key_add_remove', step_key_add_remove),
    ('drag_key', step_drag_key),
    ('key_slot_events', step_key_slot_events),
    ('expansion_paging', step_expansion_paging),
    ('expansion_drag', step_expansion_drag),
    ('stdlib_fetch', step_stdlib_fetch),
    ('header_editor', step_header_editor),
    ('export', step_export),
    ('import', step_import),
    ('save_local', step_save_local),
    ('save_declined_delete', step_save_declined_delete),
    ('save_confirmed_delete', step_save_confirmed_delete),
    ('busy_save', step_busy_save),
    ('busy_compile', step_busy_compile),
    ('busy_connect', step_busy_connect),
    ('busy_back_up', step_busy_back_up),
    ('busy_error', step_busy_error),
    ('busy_export', step_busy_export),
    ('busy_import', step_busy_import),
    ('busy_pick', step_busy_pick),
    ('busy_queued_click', step_busy_queued_click),
    ('stdlib_wait', step_stdlib_wait),
    ('unsaved_close', step_unsaved_close),
    ('unsaved_connect', step_unsaved_connect),
    ('dp20_key_name', step_dp20_key_name),
    ('repeat_func', step_repeat_func),
    ('backups', step_backups),
)


@dataclass(frozen=True)
class CallLog:
    """Names of the functions that ran in the watched files (a profile hook on this thread).

    ``filenames`` maps each watched path to the prefix its names get: '' for the GUI
    module, ``'profile_list_flow.'`` for the step 7.9b flow, ``'script_editor_flow.'`` for the step 7.9c one,
    ``'key_config_flow.'`` for the step 7.9d one, ``'key_grid_flow.'`` for the step 7.9e one.
    """

    filenames: Mapping[str, str]
    names: set[str] = field(default_factory=set)

    def hook(self, frame: FrameType, event: str, arg: object) -> None:
        del arg
        if event != 'call':
            return
        prefix = self.filenames.get(frame.f_code.co_filename)
        if prefix is not None:
            self.names.add(prefix + frame.f_code.co_name)


def _run_step(ctx: Context, errors: CallbackErrors, step: Step) -> Observed:
    first_dialog = len(ctx.dialogs.calls)
    observed = step(ctx)
    app_of(ctx.g).root.update()
    if errors.errors:
        raise HandlerCallbackError(repr(errors.errors[0])) from errors.errors[0]
    leftover = {name: list(queue) for name, queue in ctx.dialogs.answers.items() if queue}
    ctx.dialogs.answers.clear()
    observed['dialogs'] = [name for name, _, _ in ctx.dialogs.calls[first_dialog:]]
    observed['unused_answers'] = sorted(leftover)
    return observed


def run(out: Path, work: Path) -> None:
    """Build the GUI, run every step, write ``{"steps": ..., "called": ...}`` to ``out`` (also on failure).

    The call log starts before ``start_gui`` (step 7.10), so the startup functions count as run.
    """
    g = load_gui()
    dialogs = Dialogs()
    _replace_dialogs(g, dialogs)
    _replace_device_layer(g)
    errors = CallbackErrors()
    ctx = Context(g=g, dialogs=dialogs, work=work)
    log = CallLog(
        filenames={
            str(GUI_SOURCE): '',
            str(FLOW_SOURCE): 'profile_list_flow.',
            str(SCRIPT_FLOW_SOURCE): 'script_editor_flow.',
            str(KEY_FLOW_SOURCE): 'key_config_flow.',
            str(GRID_FLOW_SOURCE): 'key_grid_flow.',
        }
    )
    results: dict[str, Observed] = {}
    sys.setprofile(log.hook)
    try:
        g['start_gui'](app_version())
        finish_startup_checks(g)
        _require_no_device(g)
        app_of(g).root.report_callback_exception = errors.report
        for name, step in STEPS:
            results[name] = _run_step(ctx, errors, step)
    finally:
        sys.setprofile(None)
        payload = {'steps': results, 'called': sorted(log.names)}
        out.write_text(json.dumps(payload, indent=1, sort_keys=True), encoding='utf-8', newline='\n')
    app_of(g).root.destroy()


def main(argv: list[str]) -> int:
    run(Path(argv[1]), Path(argv[2]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
