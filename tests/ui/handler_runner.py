"""Drive every GUI handler that uses ``APP_STATE`` in the real GUI and write what each step saw.

Run as a script by ``test_app_state_handlers.py``, in one subprocess:

    python handler_runner.py <output json> <work dir>

The caller sets the sandboxed home/app-data variables (``tests/conftest.py``).
Like ``snapshot_runner.py``, this script stubs the network (stdlib fetch, app
update check) and dark-mode detection, honours ``DUCKYPAD_TEST_WINDOW_POS``
and executes the GUI source under another module name, so its
``__main__`` blocks (timer, ``mainloop``) stay off.

Dialogs are replaced in the GUI's namespace (``messagebox``, ``filedialog``,
``simpledialog``, ``askcolor``): each step scripts the answers it needs, and an
unscripted question fails the step. The device layer is replaced too
(``hid_op``, ``dp20_dumpsd``, ``duckypad_sync_rtc``, the firmware gate), with
stand-ins that only have what Connect needs (and, for Save, eject and reboot
stand-ins that raise), so no step can reach a real
duckyPad. Since step 7.6 Connect is ``connect_flow`` over ports that
``duckypad_config.connect_ports`` builds on every click from the GUI's current
globals, so the replaced names reach it; since step 7.7 Save, import and export
go through ``save_flow`` over the ports ``duckypad_config.save_ports`` builds the
same way. Fixture trees are only read; every step that saves works on a copy
under the work dir.

The output holds, per step, the observed model (names, colours, flags read
back through ``APP_STATE``) and the dialogs it asked, plus the names of every
function of ``duckypad_config.py`` that ran. An exception in a handler, also
one Tk would only print from a button callback, stops the run with a
traceback and a non-zero exit, so a missed rename fails the test.
"""

import importlib.util
import itertools
import json
import os
import shutil
import sys
import tkinter
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import FrameType, ModuleType, SimpleNamespace, TracebackType
from typing import Any


__all__ = ['STEPS', 'build_gui', 'main']

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'src'
GUI_SOURCE = SRC / 'duckypad_config.py'
TREES = REPO / 'tests' / 'fixtures' / 'profile' / 'trees'
WINDOW_POSITION_ENV = 'DUCKYPAD_TEST_WINDOW_POS'
CLOCK_START = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

Namespace = dict[str, Any]
Observed = dict[str, object]
DialogCall = tuple[str, tuple[object, ...], dict[str, object]]


class UnscriptedDialogError(RuntimeError):
    """A handler asked a question the step did not script an answer for."""


class HandlerCallbackError(RuntimeError):
    """A handler raised inside a Tk callback (Tk would only print it)."""


class FixtureWriteError(RuntimeError):
    """A step would save into a fixture tree instead of a copy."""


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
        return _dialog_function(self._dialogs, name)


def _dialog_function(dialogs: Dialogs, name: str) -> Callable[..., object]:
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


# ---------------------------------------------------------------- build


def _install_stubs() -> None:
    import darkdetect

    import check_update
    import ds_stdlib

    vars(ds_stdlib)['fetch_update'] = lambda *args, **kwargs: ds_stdlib.stdlib_fetch_result.TOO_SOON
    vars(check_update)['get_pc_app_update_status'] = lambda *args, **kwargs: check_update.UpdateStatus(0)
    vars(darkdetect)['isDark'] = lambda: False
    position = os.environ.get(WINDOW_POSITION_ENV)
    if position:
        _open_root_at(position)


def _open_root_at(position: str) -> None:
    class PositionedTk(tkinter.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.geometry(position)

    vars(tkinter)['Tk'] = PositionedTk


def build_gui() -> Namespace:
    os.environ['DUCKYPAD_UI_SCALE'] = '1'
    sys.path.insert(0, str(SRC))
    _install_stubs()
    spec = importlib.util.spec_from_file_location('duckypad_config_handlers', GUI_SOURCE)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return vars(module)


def _replace_dialogs(g: Namespace, dialogs: Dialogs) -> None:
    from tkinter import filedialog, messagebox, simpledialog

    g['messagebox'] = DialogModule(dialogs, messagebox)
    g['filedialog'] = DialogModule(dialogs, filedialog)
    g['simpledialog'] = DialogModule(dialogs, simpledialog)
    g['askcolor'] = _dialog_function(dialogs, 'askcolor')


def _replace_device_layer(g: Namespace) -> None:
    """No step may reach a real duckyPad: the device modules become bare stand-ins."""
    g['hid_op'] = SimpleNamespace(
        scan_duckypads=_no_device_scan,
        get_duckypad_drive=_no_drive,
        eject_drive=_no_device_write,
        duckypad_hid_sw_reset=_no_device_write,
    )
    g['dp20_dumpsd'] = SimpleNamespace(dump_sd=_dump_dp20_fixture)
    g['duckypad_sync_rtc'] = _ignore_rtc
    g['dpp_is_fw_compatible'] = _fw_ok
    g['datetime'] = SteppingClock()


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


def _fw_ok(dp_info_dict: Mapping[str, object]) -> bool:
    del dp_info_dict
    return True


def _dump_dp20_fixture(hid_path: object, dump_path: str, backup_path: str, progress: object) -> bool:
    """The 2020 SD dump, from the ``dp20_typical`` fixture instead of a device."""
    del hid_path, backup_path, progress
    shutil.rmtree(dump_path, ignore_errors=True)
    shutil.copytree(TREES / 'dp20_typical', dump_path)
    return True


# ---------------------------------------------------------------- readers


def _state(g: Namespace) -> Any:
    return g['APP_STATE']


def _names(g: Namespace) -> list[str]:
    return [profile.name for profile in _state(g).profiles]


def _device(g: Namespace) -> Observed:
    device = _state(g).device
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
    state = _state(g)
    return {
        **_device(g),
        'profiles': _names(g),
        'root_folder': Path(state.root_path).name if state.root_path else '',
        'skipped_paths': len(state.skipped_on_load.report.skipped),
        'display': g['dp_root_folder_display'].get(),
    }


def _ui_state(g: Namespace) -> Observed:
    """The step-7.5b UI fields of ``APP_STATE``, as JSON values."""
    state = _state(g)
    return {
        'selected_key': state.selected_key,
        'last_rgb': list(state.last_rgb),
        'drag': [state.drag.source, state.drag.destination],
        'expansion_page': state.expansion_page,
        'notices': [state.notices.halfstep_shown, state.notices.onrelease_shown],
        'editor': [state.editor.last_edit, list(state.editor.last_listing)],
    }


def _key(g: Namespace, profile_index: int, slot: int) -> Any:
    return _state(g).profiles[profile_index].keylist[slot]


def _select_profile(g: Namespace, index: int) -> None:
    listbox = g['profile_lstbox']
    listbox.selection_clear(0, 'end')
    listbox.selection_set(index)
    g['on_profile_lstbox_select'](None)


def _selected_profile(g: Namespace) -> int:
    return g['profile_lstbox'].curselection()[0]


def _set_text(widget: tkinter.Text, text: str) -> None:
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)


def _info(g: Namespace, model: str) -> dict[str, object]:
    """A scan result as ``hid_op.scan_duckypads`` reports it, for the stand-in device."""
    return {
        'dp_model': getattr(sys.modules['hid_common'], model),
        'fw_version': '3.0.0',
        'serial': 'TEST',
        'hid_path': b'no-device',
        'hid_msg': [0] * 16,
    }


# ---------------------------------------------------------------- steps: startup and Connect


def step_startup(ctx: Context) -> Observed:
    state = _state(ctx.g)
    return {**_loaded(ctx.g), 'stdlib_loaded': bool(state.settings.stdlib_line_list), 'ui': _ui_state(ctx.g)}


def _click_connect(ctx: Context) -> list[list[object]]:
    """Press Connect; every dialog it opened as ``[name, args, kwargs]``, so tests see what the user read."""
    first = len(ctx.dialogs.calls)
    ctx.g['connect_button_click']()
    return [[name, list(args), kwargs] for name, args, kwargs in ctx.dialogs.calls[first:]]


def _selected_rows(g: Namespace) -> list[int]:
    return list(g['profile_lstbox'].curselection())


def step_connect_not_found_cancel(ctx: Context) -> Observed:
    ctx.dialogs.answer('askokcancel', False)
    return {**_loaded(ctx.g), 'dialog_args': _click_connect(ctx)}


def step_connect_device_error(ctx: Context) -> Observed:
    domain_errors = sys.modules['domain_errors']

    def scan() -> list[dict[str, object]]:
        raise domain_errors.DeviceError('no answer')

    ctx.g['hid_op'].scan_duckypads = scan
    try:
        dialog_args = _click_connect(ctx)
    finally:
        ctx.g['hid_op'].scan_duckypads = _no_device_scan
    return {**_loaded(ctx.g), 'dialog_args': dialog_args}


def step_connect_local_folder(ctx: Context) -> Observed:
    """No duckyPad found, OK, pick the 2020 fixture as a local folder and plan to use it on a 2020."""
    ctx.dialogs.answer('askokcancel', True)
    ctx.dialogs.answer('askdirectory', str(TREES / 'dp20_typical'))
    ctx.dialogs.answer('askyesno', False, False)
    dialog_args = _click_connect(ctx)
    limit_text = ctx.g['key_char_limit_label'].cget('text')
    return {
        **_loaded(ctx.g),
        'dp20_key_name_limit': limit_text == ctx.g['key_char_limit_dp20'],
        'dialog_args': dialog_args,
        'selected_rows': _selected_rows(ctx.g),
    }


def step_connect_dp20(ctx: Context) -> Observed:
    ctx.g['hid_op'].scan_duckypads = lambda: [_info(ctx.g, 'DP_MODEL_OG_DUCKYPAD')]
    try:
        ctx.g['connect_button_click']()
    finally:
        ctx.g['hid_op'].scan_duckypads = _no_device_scan
    is_dump = Path(_state(ctx.g).root_path) == Path(ctx.g['hid_dump_path'])
    return {**_loaded(ctx.g), 'root_is_hid_dump': is_dump, 'selected_rows': _selected_rows(ctx.g)}


def step_connect_pro(ctx: Context) -> Observed:
    ctx.g['hid_op'].scan_duckypads = lambda: [_info(ctx.g, 'DP_MODEL_DUCKYPAD_PRO')]
    ctx.g['hid_op'].get_duckypad_drive = lambda disk_label: str(TREES / 'pro_typical')
    try:
        ctx.g['connect_button_click']()
    finally:
        ctx.g['hid_op'].scan_duckypads = _no_device_scan
        ctx.g['hid_op'].get_duckypad_drive = _no_drive
    return {
        **_loaded(ctx.g),
        'encoders_shown': ctx.g['re_lf'].winfo_manager() == 'place',
        'selected_rows': _selected_rows(ctx.g),
    }


# ---------------------------------------------------------------- steps: profiles


def step_profile_list_edits(ctx: Context) -> Observed:
    g = ctx.g
    _select_profile(g, 0)
    seen: Observed = {}
    ctx.dialogs.answer('askstring', 'New', 'Dup', 'Ren', 'MEDIA', 'gaming.', 'cODING', 'Coding')
    for label, button in (
        ('add', 'profile_add_button'),
        ('dupe', 'profile_dupe_button'),
        ('rename', 'profile_rename_button'),
        ('up', 'profile_up_button'),
        ('down', 'profile_down_button'),
        ('remove', 'profile_remove_button'),
    ):
        g[button].invoke()
        seen[label] = _names(g)
        seen[label + '_selected'] = _selected_profile(g)
    _select_profile(g, 1)
    g['profile_remove_button'].invoke()
    seen['remove_new'] = _names(g)
    _select_profile(g, 0)
    for label in ('case_clash', 'dot_clash', 'own_case', 'restored'):  # B12: clashes refused, own case allowed
        g['profile_rename_button'].invoke()
        seen['rename_' + label] = _names(g)
    return seen


def step_profile_settings(ctx: Context) -> Observed:
    g = ctx.g
    _select_profile(g, 0)
    ctx.dialogs.answer('askcolor', ((1, 2, 3), '#010203'), ((4, 5, 6), '#040506'))
    g['bg_color_click'](None)
    profile = _state(g).profiles[0]
    seen: Observed = {'bg_color': profile.bg_color, 'kd_color_before': profile.kd_color}
    seen['last_rgb_after_bg'] = list(_state(g).last_rgb)
    g['keydown_color_checkbox'].invoke()
    seen['kd_color_unchecked'] = profile.kd_color
    g['keydown_color_checkbox'].invoke()
    seen['kd_color_rechecked'] = profile.kd_color
    g['kd_color_click'](None)
    seen['kd_color_picked'] = profile.kd_color
    seen['last_rgb_after_kd'] = list(_state(g).last_rgb)
    return seen


def step_profile_toggles(ctx: Context) -> Observed:
    """Dim, the two half-step boxes and Rotate, each read back before and after its click."""
    g = ctx.g
    profile = _state(g).profiles[_selected_profile(g)]
    seen: Observed = {'halfstep_notice_before': _state(g).notices.halfstep_shown}
    for label, checkbox, attribute in (
        ('dim_unused', 'dim_unused_keys_checkbox', 'dim_unused'),
        ('upper_halfstep', 'half_step_upper_checkbox', 'is_upper_re_halfstep'),
        ('lower_halfstep', 'half_step_lower_checkbox', 'is_lower_re_halfstep'),
        ('landscape', 'rotate_keys_checkbox', 'is_landscape'),
    ):
        before = getattr(profile, attribute)
        g[checkbox].invoke()
        seen[label] = [before, getattr(profile, attribute)]
    seen['halfstep_notice_after'] = _state(g).notices.halfstep_shown
    return seen


# ---------------------------------------------------------------- steps: keys


def step_key_edits(ctx: Context) -> Observed:
    g = ctx.g
    _select_profile(g, 0)
    key_button_list = g['key_button_list']
    g['key_button_click'](key_button_list[0])
    seen: Observed = {'name_before': _key(g, 0, 0).name, 'selected_key': _state(g).selected_key}
    _set_text(g['key_name_textbox'], 'Hello')
    g['key_rename_click']()
    seen['name_after'] = _key(g, 0, 0).name
    ctx.dialogs.answer('askcolor', ((7, 8, 9), '#070809'))
    g['key_color_button_click'](None)
    seen['color_picked'] = _key(g, 0, 0).color
    seen['last_rgb_after_pick'] = list(_state(g).last_rgb)
    g['custom_key_color_checkbox'].invoke()
    seen['color_unchecked'] = _key(g, 0, 0).color
    # Re-checking applies the last picked colour; unchecking again leaves the key as it was.
    g['custom_key_color_checkbox'].invoke()
    seen['color_rechecked'] = _key(g, 0, 0).color
    # Clicking a key with its own colour makes that colour the last colour.
    _state(g).last_rgb = (1, 1, 1)
    g['key_button_click'](key_button_list[0])
    seen['last_rgb_after_click'] = list(_state(g).last_rgb)
    g['custom_key_color_checkbox'].invoke()
    seen['allow_abort_before'] = bool(_key(g, 0, 0).allow_abort)
    g['allow_abort_checkbox'].invoke()
    seen['allow_abort_after'] = bool(_key(g, 0, 0).allow_abort)
    seen['dont_repeat_before'] = bool(_key(g, 0, 0).dont_repeat)
    g['dont_repeat_checkbox'].invoke()
    seen['dont_repeat_after'] = bool(_key(g, 0, 0).dont_repeat)
    return seen


def step_key_scripts(ctx: Context) -> Observed:
    g = ctx.g
    script_box = g['script_textbox']
    g['key_button_click'](g['key_button_list'][0])
    _set_text(script_box, 'STRING hi')
    g['script_textbox_modified']()
    edited = _state(g).editor.last_edit > 0
    onrelease_notice_before = _state(g).notices.onrelease_shown
    g['on_release_rb'].invoke()
    release_box_before = script_box.get('1.0', 'end-1c')
    _set_text(script_box, 'STRING bye')
    g['script_textbox_modified']()
    g['check_syntax'](force=True)
    syntax_text = g['check_syntax_label'].cget('text')
    checked_listing = list(_state(g).editor.last_listing)
    # An unforced check of the listing just checked does nothing (the label keeps its text).
    g['check_syntax_label'].config(text='not rechecked')
    g['check_syntax']()
    skipped_same_listing = g['check_syntax_label'].cget('text') == 'not rechecked'
    g['on_press_rb'].invoke()
    key = _key(g, 0, 0)
    return {
        'edit_time_set': edited,
        'onrelease_notice': [onrelease_notice_before, _state(g).notices.onrelease_shown],
        'checked_listing': checked_listing,
        'skipped_same_listing': skipped_same_listing,
        'script': key.script,
        'script_on_release': key.script_on_release,
        'release_box_before': release_box_before,
        'press_box_after': script_box.get('1.0', 'end-1c'),
        'syntax_checked': bool(syntax_text),
    }


def step_key_add_remove(ctx: Context) -> Observed:
    g = ctx.g
    slot = 2
    seen: Observed = {'empty_before': _key(g, 0, slot) is None}
    g['key_button_click'](g['key_button_list'][slot])
    _set_text(g['key_name_textbox'], 'NewKey')
    g['key_rename_click']()
    seen['added_name'] = _key(g, 0, slot).name
    seen['added_index'] = _key(g, 0, slot).index
    g['key_remove_click']()
    seen['empty_after'] = _key(g, 0, slot) is None
    return seen


def step_drag_key(ctx: Context) -> Observed:
    """Drag key 0 onto empty slot 5, with the pointer at slot 5's centre."""
    g = ctx.g
    g['root'].update()
    source, target = g['key_button_list'][0], g['key_button_list'][5]
    event = SimpleNamespace(
        widget=source,
        x_root=target.winfo_rootx() + target.winfo_width() // 2,
        y_root=target.winfo_rooty() + target.winfo_height() // 2,
    )
    seen: Observed = {'slot5_empty_before': _key(g, 0, 5) is None}
    g['button_drag_start'](event)
    seen['drag_started'] = _ui_state(g)['drag']
    g['button_drag_release'](event)
    moved = _key(g, 0, 5)
    seen.update(slot0_empty=_key(g, 0, 0) is None, slot5_name=moved.name, slot5_index=moved.index)
    seen.update(drag_released=_ui_state(g)['drag'], selected_after=_state(g).selected_key)
    return seen


def step_expansion_paging(ctx: Context) -> Observed:
    """Page the expansion modules down (wraps to the last) and up twice; picking a profile goes back to module 1."""
    g = ctx.g
    g['key_button_click'](g['key_button_list'][5])
    pages: list[int] = []
    labels: list[str] = []
    seen: Observed = {'selected_before': _state(g).selected_key, 'pages': pages, 'labels': labels}
    for button in ('exp_page_minus_button', 'exp_page_plus_button', 'exp_page_plus_button'):
        g[button].invoke()
        pages.append(_state(g).expansion_page)
        labels.append(g['current_module_label'].cget('text'))
    seen['selected_after'] = _state(g).selected_key
    _select_profile(g, 0)
    seen['page_after_select'] = _state(g).expansion_page
    return seen


# ---------------------------------------------------------------- steps: header, export, import


def step_stdlib_fetch(ctx: Context) -> Observed:
    settings = _state(ctx.g).settings
    settings.stdlib_line_list = []
    ctx.dialogs.answer('askyesno', False)
    ctx.g['stdlib_fetch_click']()
    return {'stdlib_reloaded': bool(settings.stdlib_line_list)}


def step_export(ctx: Context) -> Observed:
    g = ctx.g
    out = ctx.work / 'export'
    out.mkdir()
    ctx.dialogs.answer('askdirectory', str(out))
    ctx.dialogs.answer('askyesno', False)
    root = g['root']
    root.wait_window = _pick_all_profiles
    try:
        g['export_profile_click']()
    finally:
        del root.wait_window
    return {'zips': sorted(path.name for path in out.iterdir()), 'display': g['dp_root_folder_display'].get()}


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
    count_before = len(_state(ctx.g).profiles)
    ctx.dialogs.answer('askopenfilename', str(ctx.work / 'export' / 'duckyPad_Profile_Coding.zip'))
    ctx.g['import_profile_click']()
    imported = _state(ctx.g).profiles[-1]
    return {
        'added': len(_state(ctx.g).profiles) - count_before,
        'name': imported.name,
        'renamed_key_kept': imported.keylist[5].name if imported.keylist[5] else None,
    }


# ---------------------------------------------------------------- steps: Save to a local folder


def step_save_local(ctx: Context) -> Observed:
    """Load a copy of ``skipped_items`` as a local Pro folder, duplicate its profile, Save."""
    g = ctx.g
    card = ctx.work / 'card'
    shutil.copytree(TREES / 'skipped_items', card)
    device = _state(g).device
    device.device_type, device.connection_type = device.unknown, device.local_dir
    ctx.dialogs.answer('askyesno', True)
    assert g['connect_flow'].select_root_folder(g['APP_STATE'], g['connect_ports'](), str(card), is_dir_for_dp24=True)
    _select_profile(g, 0)
    ctx.dialogs.answer('askstring', 'Copy2')
    g['profile_dupe_button'].invoke()
    _save(ctx)
    return {**_loaded(g), **_card_files(card)}


def step_save_declined_delete(ctx: Context) -> Observed:
    """Remove the new profile, Save, answer No to the delete question: the card keeps it."""
    _select_profile(ctx.g, 1)
    ctx.g['profile_remove_button'].invoke()
    ctx.dialogs.answer('askyesno', False)
    first = len(ctx.dialogs.calls)
    _save(ctx)
    # Step 7.7: the delete question's options, as ``TkDialogs.askyesno_warning`` passes them.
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
    state = _state(ctx.g)
    if state.device.connection_type != state.device.local_dir or not Path(state.root_path).is_relative_to(ctx.work):
        raise FixtureWriteError(f'refusing to Save to {state.root_path}')
    ctx.g['save_click']()


def _card_files(card: Path) -> Observed:
    return {
        'card_has_copy2': (card / 'profile_Copy2').is_dir(),
        'card_has_main': (card / 'profile_Main').is_dir(),
        'skipped_kept': all((card / name).exists() for name in ('profile_Extra', 'dpkm_Custom.txt', 'key9.txt')),
    }


# ---------------------------------------------------------------- steps: timer


def step_repeat_func(ctx: Context) -> Observed:
    """A tick right after an edit skips the syntax check, one long after it runs it; each re-arms the timer."""
    g = ctx.g
    state = _state(g)
    root = g['root']
    real_check_syntax = g['check_syntax']
    armed: list[tuple[int, str]] = []
    calls: list[None] = []
    checked: list[bool] = []
    root.after = lambda ms, func: armed.append((ms, func.__name__))
    g['check_syntax'] = lambda: calls.append(None)
    try:
        for last_edit in (datetime.now(UTC).timestamp() + 3600, 0.0):
            state.editor = replace(state.editor, last_edit=last_edit)
            before = len(calls)
            g['repeat_func']()
            checked.append(len(calls) > before)
    finally:
        del root.after
        g['check_syntax'] = real_check_syntax
    return {'rearmed': armed, 'checked': checked}


STEPS: tuple[tuple[str, Step], ...] = (
    ('startup', step_startup),
    ('connect_not_found_cancel', step_connect_not_found_cancel),
    ('connect_device_error', step_connect_device_error),
    ('connect_local_folder', step_connect_local_folder),
    ('connect_dp20', step_connect_dp20),
    ('connect_pro', step_connect_pro),
    ('profile_list_edits', step_profile_list_edits),
    ('profile_settings', step_profile_settings),
    ('profile_toggles', step_profile_toggles),
    ('key_edits', step_key_edits),
    ('key_scripts', step_key_scripts),
    ('key_add_remove', step_key_add_remove),
    ('drag_key', step_drag_key),
    ('expansion_paging', step_expansion_paging),
    ('stdlib_fetch', step_stdlib_fetch),
    ('export', step_export),
    ('import', step_import),
    ('save_local', step_save_local),
    ('save_declined_delete', step_save_declined_delete),
    ('save_confirmed_delete', step_save_confirmed_delete),
    ('repeat_func', step_repeat_func),
)


# ---------------------------------------------------------------- run


@dataclass(frozen=True)
class CallLog:
    """Names of the GUI module's functions that ran (a profile hook on this thread)."""

    filename: str
    names: set[str] = field(default_factory=set)

    def hook(self, frame: FrameType, event: str, arg: object) -> None:
        del arg
        if event == 'call' and frame.f_code.co_filename == self.filename:
            self.names.add(frame.f_code.co_name)


def _run_step(ctx: Context, errors: CallbackErrors, step: Step) -> Observed:
    first_dialog = len(ctx.dialogs.calls)
    observed = step(ctx)
    ctx.g['root'].update()
    if errors.errors:
        raise HandlerCallbackError(repr(errors.errors[0])) from errors.errors[0]
    leftover = {name: list(queue) for name, queue in ctx.dialogs.answers.items() if queue}
    ctx.dialogs.answers.clear()
    observed['dialogs'] = [name for name, _, _ in ctx.dialogs.calls[first_dialog:]]
    observed['unused_answers'] = sorted(leftover)
    return observed


def run(out: Path, work: Path) -> None:
    """Build the GUI, run every step, write ``{"steps": ..., "called": ...}`` to ``out`` (also on failure)."""
    g = build_gui()
    dialogs = Dialogs()
    _replace_dialogs(g, dialogs)
    _replace_device_layer(g)
    errors = CallbackErrors()
    g['root'].report_callback_exception = errors.report
    ctx = Context(g=g, dialogs=dialogs, work=work)
    log = CallLog(filename=str(GUI_SOURCE))
    results: dict[str, Observed] = {}
    sys.setprofile(log.hook)
    try:
        for name, step in STEPS:
            results[name] = _run_step(ctx, errors, step)
    finally:
        sys.setprofile(None)
        payload = {'steps': results, 'called': sorted(log.names)}
        out.write_text(json.dumps(payload, indent=1, sort_keys=True), encoding='utf-8', newline='\n')
    g['root'].destroy()


def main(argv: list[str]) -> int:
    run(Path(argv[1]), Path(argv[2]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
