"""Handler-runner steps that attack a running Connect, Save or Export from inside (step 8.1, B11).

Connect and Save pump Tk while they work, so before step 8.1 a click could
start a second one or edit the model halfway. Each step runs the attack from a
replaced adapter (the tree write, the SD dump, the device backup) or, since step
8.2, from the pump between two compiled keys, then lets the real work finish and reads back what happened.
Since step 8.3 the dump and the backup run on the worker: the job waits there until the attack came from Tk's pump.

The attack scripts every answer a nested operation would ask for, so an
unguarded one runs to its end and does its damage in the work dir. The step
drops the answers that were not used; its empty ``dialogs`` shows that nothing
asked. ``save_flow`` turns some exceptions into dialogs, so the attack collects
its own errors instead of raising them.
"""

import shutil
import sys
import threading
import tkinter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace, TracebackType
from typing import Any

from handler_support import (
    TREES,
    Context,
    Namespace,
    Observed,
    app_of,
    device_info,
    profile_names,
    select_profile,
    state_of,
    wiring_of,
)


__all__ = [
    'step_busy_back_up',
    'step_busy_compile',
    'step_busy_connect',
    'step_busy_error',
    'step_busy_export',
    'step_busy_import',
    'step_busy_pick',
    'step_busy_queued_click',
    'step_busy_save',
    'step_stdlib_wait',
]

JOB_WAIT_S = 20
ATTACK_ERRORS = (tkinter.TclError, RuntimeError, LookupError, TypeError, ValueError, AttributeError, OSError)
NESTED_YES_ANSWERS = 6


class NoCloseGuardError(RuntimeError):
    """``WM_DELETE_WINDOW`` still has tkinter's own handler, so closing the window would destroy it at once."""


class NoPumpError(RuntimeError):
    """A job ran without Tk being pumped meanwhile, for example on the Tk thread."""


class TreeWriteError(RuntimeError):
    """What ``busy_error``'s tree write raises; no Save handler catches it."""


@dataclass(frozen=True)
class Attack:
    """What the attack saw: the grab when it started, what raised, and the scans and bells it caused."""

    grabs: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    scans: list[int] = field(default_factory=list)
    bells: list[int] = field(default_factory=list)

    def report(self, exc: type[BaseException], value: BaseException, tb: TracebackType | None) -> None:
        """Stands in for ``report_callback_exception``, so an error in a callback is an attack error too."""
        del exc, tb
        self.errors.append(repr(value))

    def run(self, root: tkinter.Misc, actions: Sequence[Callable[[], object]]) -> None:
        """Run every action, also after one raised; only the first call attacks."""
        if self.grabs:
            return
        self.grabs.append(str(root.grab_current()))
        for action in actions:
            self.attempt(action)

    def attempt(self, action: Callable[[], object]) -> None:
        """Run ``action``; the outer operation too, so a run without the gate still reports every field."""
        try:
            action()
        except ATTACK_ERRORS as e:
            self.errors.append(repr(e))

    def outcome(self) -> Observed:
        return {'attacks': self.grabs, 'attack_errors': self.errors, 'scans': len(self.scans), 'bells': len(self.bells)}


def _script_answers(ctx: Context) -> None:
    """What a nested Connect (load the local folder ``other``), Import and the Saves' delete questions would ask."""
    other = ctx.work / 'other'
    shutil.rmtree(other, ignore_errors=True)
    shutil.copytree(TREES / 'dp20_typical', other)
    ctx.dialogs.answer('askokcancel', True)
    ctx.dialogs.answer('askdirectory', str(other))
    ctx.dialogs.answer('askyesno', False, False, *[True] * NESTED_YES_ANSWERS)
    ctx.dialogs.answer('askopenfilename', '')


@contextmanager
def _attacking(ctx: Context, first_scan: Sequence[dict[str, object]] = ()) -> Iterator[Attack]:
    """An ``Attack`` with its answers scripted; the first scan finds ``first_scan``, later ones no duckyPad.

    Afterwards the adapters a step replaced are the real ones again.
    """
    g = ctx.g
    root = app_of(g).root
    attack = Attack()
    _script_answers(ctx)

    def scan() -> list[dict[str, object]]:
        attack.scans.append(1)
        return list(first_scan) if len(attack.scans) == 1 else []

    wiring = wiring_of(g)
    real = {name: wiring[name] for name in ('profile_store', 'dp20_dumpsd', 'device_backup', 'profile_transfer')}
    real_scan, real_report = wiring_of(g)['hid_op'].scan_duckypads, root.report_callback_exception
    wiring_of(g)['hid_op'].scan_duckypads = scan
    root.report_callback_exception = attack.report
    root.bell = lambda: attack.bells.append(1)
    try:
        yield attack
    finally:
        wiring.update(real)
        wiring_of(g)['hid_op'].scan_duckypads = real_scan
        root.report_callback_exception = real_report
        del root.bell
        ctx.dialogs.answers.clear()


def _replace_function(g: Namespace, module: str, name: str, function: Callable[..., object]) -> None:
    """Put a copy of ``device_wiring``'s ``module`` with another ``name`` in its namespace; ``_attacking`` puts it back."""
    wiring = wiring_of(g)
    wiring[module] = SimpleNamespace(**{**vars(wiring[module]), name: function})


def _open_card(ctx: Context, name: str) -> Path:
    """Load a fresh copy of ``pro_typical`` as a local Pro folder and open its first key with the caret in the box."""
    g = ctx.g
    card = ctx.work / name
    shutil.copytree(TREES / 'pro_typical', card)
    device = state_of(g).session.device
    device.device_type, device.connection_type = device.dp24, device.local_dir
    assert g['connect_flow'].select_root_folder(
        state_of(g).session, g['connect_ports'](), str(card), is_dir_for_dp24=True
    )
    g['show_relf']()
    select_profile(g, 0)
    app = app_of(g)
    g['key_button_click'](app.key_grid.slots[0])
    app.script_editor.textbox.focus_force()
    app.root.update()
    return card


def _model(profiles: Sequence[Any]) -> list[object]:
    """Every profile's name and, per slot, its key's name and scripts (None for an empty slot).

    The release script is compared stripped: Save writes no file for a blank one.
    """
    return [
        [str(profile.name), [key and [key.name, key.script, key.script_on_release.strip()] for key in profile.keylist]]
        for profile in profiles
    ]


def _card_is_model(g: Namespace, card: Path) -> bool:
    """The card, read back with the app's own loader, holds the model in memory."""
    loaded = wiring_of(g)['profile_store'].load_tree(str(card), is_dir_for_dp24=True)
    return _model(loaded.profiles) == _model(state_of(g).session.profiles)


def _files(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob('*') if path.is_file()}


def _try_close(root: tkinter.Tk) -> None:
    """Close the window as the window manager does.

    An unguarded close (tkinter's own handler, the root's ``destroy``, whose Tcl command ends in its name) only
    raises: run, it would end the runner before the step can report.
    """
    command = str(root.protocol('WM_DELETE_WINDOW'))
    if command.endswith('destroy'):
        raise NoCloseGuardError
    root.tk.eval(command)


def _drag(slots: Sequence[tkinter.Misc], source: int, target: int) -> None:
    """Press, drag and release the left button from slot ``source`` to slot ``target``."""
    end = slots[target]
    slots[source].event_generate('<Button-1>')
    slots[source].event_generate('<B1-Motion>', rootx=end.winfo_rootx() + 3, rooty=end.winfo_rooty() + 3)
    slots[source].event_generate('<ButtonRelease-1>')


def _everything(g: Namespace) -> tuple[Callable[[], object], ...]:
    """Every way in: buttons, handlers called directly (no widget guard), the mouse, a key, the window's close."""
    app = app_of(g)
    root = app.root
    return (
        app.profiles.buttons.remove.invoke,
        app.profiles.buttons.down.invoke,
        app.dashboard.save_button.invoke,
        g['save_click'],
        g['import_profile_click'],
        g['connect_button_click'],
        lambda: _drag(app.key_grid.slots, 0, 5),
        lambda: (root.focus_get() or root).event_generate('<KeyPress-x>'),
        lambda: _try_close(root),
    )


def _is_free(g: Namespace) -> bool:
    """No operation runs, nothing holds the grab and the lock's frame is gone."""
    root = app_of(g).root
    is_idle = getattr(state_of(g), 'operation', None) is None
    return is_idle and root.grab_current() is None and 'input_lock' not in root.children


def _edits_reach_model(g: Namespace) -> list[bool]:
    """Two edits of the open script through Tk's own ``<<Modified>>``; a flag left set would lose them."""
    app = app_of(g)
    seen: list[bool] = []
    for text in ('REM one\n', 'REM two\n'):
        app.script_editor.textbox.insert('1.0', text)
        app.root.update()
        key = state_of(g).session.profiles[0].keylist[0]
        seen.append(key is not None and key.script.startswith(text))
    return seen


def _attack_during_job(
    g: Namespace, attack: Attack, actions: Sequence[Callable[[], object]]
) -> tuple[Callable[[], None], list[bool]]:
    """What a replaced job calls first (step 8.3): it waits there until Tk's pump ran the attack.

    The list says, per call, whether the job was on a worker thread.
    """
    root = app_of(g).root
    started, attacked = threading.Event(), threading.Event()
    on_worker: list[bool] = []

    def poll() -> None:
        if not started.is_set():
            root.after(5, poll)
            return
        attack.run(root, actions)
        attacked.set()

    def wait_for_attack() -> None:
        on_worker.append(threading.current_thread() is not threading.main_thread())
        started.set()
        if not attacked.wait(JOB_WAIT_S):
            raise NoPumpError

    root.after(5, poll)
    return wait_for_attack, on_worker


def _attack_tree_write(g: Namespace, attack: Attack) -> list[str | None]:
    """Attack with everything at the tree write's first key file; the list gets the operation each write runs in."""
    store = wiring_of(g)['profile_store']
    operations: list[str | None] = []

    def write(profiles: Any, settings: Any, target: Any, hooks: Any) -> None:
        operations.append(getattr(state_of(g), 'operation', None))

        def status(message: str) -> None:
            hooks.status(message)
            if 'key' in message:
                attack.run(app_of(g).root, _everything(g))

        attacked_hooks = store.SaveHooks(status=status)
        store.write_profile_tree(profiles, settings, target, attacked_hooks)

    _replace_function(g, 'profile_store', 'write_profile_tree', write)
    return operations


def step_busy_save(ctx: Context) -> Observed:
    """Everything at once from inside Save's tree write, at its first key file."""
    g = ctx.g
    card = _open_card(ctx, 'busy_save')
    session = state_of(g).session
    profiles, model = session.profiles, _model(session.profiles)
    text = app_of(g).script_editor.textbox.get('1.0', 'end')
    with _attacking(ctx) as attack:
        operations = _attack_tree_write(g, attack)
        attack.attempt(g['save_click'])
    return {
        **attack.outcome(),
        'operations': operations,
        'display': app_of(g).dashboard.status.get(),
        'root_folder': Path(session.root_path).name,
        'same_profiles': session.profiles is profiles,
        'profiles': profile_names(g),
        'same_model': _model(session.profiles) == model,
        'same_text': app_of(g).script_editor.textbox.get('1.0', 'end') == text,
        'card_is_model': _card_is_model(g, card),
        'window_exists': bool(app_of(g).root.winfo_exists()),
        'free': _is_free(g),
        'edits_reach_model': _edits_reach_model(g),
    }


def _attack_compile(g: Namespace, attack: Attack) -> list[list[object]]:
    """Attack with everything from an idle callback queued behind the first compiled key.

    Only a pump inside the compile runs it there: the list gets the operation and how many keys were compiled.
    """
    service: Any = sys.modules['dpconfig.service_layer.compile_service']
    root = app_of(g).root
    compile_key = service.compile_key
    compiled: list[int] = []
    seen: list[list[object]] = []

    def run() -> None:
        seen.append([state_of(g).operation, len(compiled)])
        attack.run(root, _everything(g))

    def compile_and_queue(*args: object) -> bytes:
        press = compile_key(*args)
        compiled.append(1)
        if len(compiled) == 1:
            root.after_idle(run)
        return press

    service.compile_key = compile_and_queue
    try:
        attack.attempt(g['save_click'])
    finally:
        service.compile_key = compile_key
    return seen


def step_busy_compile(ctx: Context) -> Observed:
    """Step 8.2: everything at once from the pump between the first two compiled keys."""
    g = ctx.g
    card = _open_card(ctx, 'busy_compile')
    session = state_of(g).session
    profiles, model = session.profiles, _model(session.profiles)
    with _attacking(ctx) as attack:
        seen = _attack_compile(g, attack)
    return {
        **attack.outcome(),
        'operation_and_compiled': seen,
        'display': app_of(g).dashboard.status.get(),
        'same_profiles': session.profiles is profiles,
        'same_model': _model(session.profiles) == model,
        'card_is_model': _card_is_model(g, card),
        'free': _is_free(g),
        'edits_reach_model': _edits_reach_model(g),
    }


def step_busy_export(ctx: Context) -> Observed:
    """The same attack from Export's tree write: the zip holds the profile that was picked."""
    g = ctx.g
    _open_card(ctx, 'busy_export')
    out = ctx.work / 'busy_export_zips'
    out.mkdir()
    session = state_of(g).session
    profiles, model = session.profiles, _model(session.profiles)
    real_zip = wiring_of(g)['zip_directory']
    zipped_on_worker: list[bool] = []

    def zip_directory(*args: object) -> None:
        zipped_on_worker.append(threading.current_thread() is not threading.main_thread())
        real_zip(*args)

    wiring_of(g)['zip_directory'] = zip_directory
    try:
        with _attacking(ctx) as attack:
            operations = _attack_tree_write(g, attack)
            attack.attempt(lambda: g['export_profiles']([0, 1], str(out)))
    finally:
        wiring_of(g)['zip_directory'] = real_zip
    return {
        **attack.outcome(),
        'zipped_on_worker': zipped_on_worker,
        'operations': operations,
        'display': app_of(g).dashboard.status.get(),
        'same_profiles': session.profiles is profiles,
        'same_model': _model(session.profiles) == model,
        'zips': sorted(path.name for path in out.iterdir()),
        'free': _is_free(g),
    }


def step_busy_import(ctx: Context) -> Observed:
    """Everything but the close from inside Import's unzip, on the worker: one profile is added, nothing else changes."""
    g = ctx.g
    _open_card(ctx, 'busy_import')
    session = state_of(g).session
    session.profiles[0].name = 'OldCode'
    before = _model(session.profiles)
    real_import = wiring_of(g)['profile_transfer'].import_profile_zip
    ctx.dialogs.answer('askopenfilename', str(ctx.work / 'export' / 'duckyPad_Profile_Coding.zip'))
    with _attacking(ctx) as attack:
        wait_for_attack, on_worker = _attack_during_job(g, attack, _everything(g)[:-1])

        def import_zip(*args: object) -> object:
            wait_for_attack()
            return real_import(*args)

        _replace_function(g, 'profile_transfer', 'import_profile_zip', import_zip)
        attack.attempt(g['import_profile_click'])
    return {
        **attack.outcome(),
        'on_worker': on_worker,
        'others_kept': _model(session.profiles[:-1]) == before,
        'added': str(session.profiles[-1].name),
        'free': _is_free(g),
    }


def step_busy_pick(ctx: Context) -> Observed:
    """The device picker has its own grab; the operation's lock takes it back when the picker closes."""
    g = ctx.g
    root = app_of(g).root
    seen: list[object] = []

    def pick() -> None:
        seen.append(g['ask_user_to_select_a_duckypad']([device_info('DP_MODEL_DUCKYPAD_PRO')] * 2))
        seen.append(str(root.grab_current()))

    root.wait_window = lambda window: window.destroy()
    try:
        g['run_exclusive']('Connect', pick)
    finally:
        del root.wait_window
    return {'picked_then_grab': seen, 'free': _is_free(g)}


def step_busy_queued_click(ctx: Context) -> Observed:
    """A click on another profile queued behind the Save click: the list, the grid and the next edit stay together."""
    g = ctx.g
    _open_card(ctx, 'busy_queued_click')
    app = app_of(g)
    listbox = app.profiles.listbox
    others = _model(state_of(g).session.profiles)[1:]
    x, y, _width, height = listbox.bbox(1)
    for event in ('<Button-1>', '<ButtonRelease-1>'):
        listbox.event_generate(event, x=x + 1, y=y + height // 2, when='tail')
    g['save_click']()
    return {
        'selection': list(listbox.curselection()),
        'selected_key': state_of(g).selected_key,
        'edits_reach_model': _edits_reach_model(g),
        'others_kept': _model(state_of(g).session.profiles)[1:] == others,
        'display': app.dashboard.status.get(),
    }


def step_busy_connect(ctx: Context) -> Observed:
    """The same attack during a 2020's SD dump: the nested Connect would load another folder.

    The close asks (the dump is a worker job) and gets a No.
    """
    g = ctx.g
    card = _open_card(ctx, 'busy_connect')
    before = _files(card)
    dump_sd = wiring_of(g)['dp20_dumpsd'].dump_sd
    first_dialog = len(ctx.dialogs.calls)
    with _attacking(ctx, [device_info('DP_MODEL_OG_DUCKYPAD')]) as attack:
        wait_for_attack, on_worker = _attack_during_job(g, attack, _everything(g))

        def dump(*args: object) -> bool:
            wait_for_attack()
            return dump_sd(*args)

        _replace_function(g, 'dp20_dumpsd', 'dump_sd', dump)
        attack.attempt(g['connect_button_click'])
    session = state_of(g).session
    device = session.device
    return {
        **attack.outcome(),
        'on_worker': on_worker,
        'close_question': [kwargs for _, _, kwargs in ctx.dialogs.calls[first_dialog:]],
        'ends_process': g['close_guard']().end_process is g['app_bootstrap'].end_process,
        'profiles': profile_names(g),
        'root_is_hid_dump': Path(session.root_path) == Path(g['hid_dump_path']),
        'is_hid_dp20': (device.device_type, device.connection_type) == (device.dp20, device.hidmsg),
        'old_card_kept': _files(card) == before,
        'free': _is_free(g),
    }


def step_busy_back_up(ctx: Context) -> Observed:
    """Save and Connect between Save's plan and its sync: the target gets the plan the user was asked about."""
    g = ctx.g
    card = _open_card(ctx, 'busy_back_up')
    edits = _edits_reach_model(g)
    real_back_up = wiring_of(g)['device_backup'].back_up_device_tree
    with _attacking(ctx) as attack:
        wait_for_attack, on_worker = _attack_during_job(g, attack, (g['save_click'], g['connect_button_click']))

        def back_up(*args: object) -> None:
            wait_for_attack()
            real_back_up(*args)

        _replace_function(g, 'device_backup', 'back_up_device_tree', back_up)
        attack.attempt(g['save_click'])
    return {
        **attack.outcome(),
        'edits_before': edits,
        'on_worker': on_worker,
        'display': app_of(g).dashboard.status.get(),
        'root_folder': Path(state_of(g).session.root_path).name,
        'card_is_model': _card_is_model(g, card),
        'free': _is_free(g),
    }


def step_busy_error(ctx: Context) -> Observed:
    """A Save that raises past its handlers frees the gate and the grab, and the next Save works."""
    g = ctx.g
    card = _open_card(ctx, 'busy_error')
    edits = _edits_reach_model(g)
    raised = ''
    with _attacking(ctx):

        def write(*args: object) -> None:
            raise TreeWriteError(len(args))

        _replace_function(g, 'profile_store', 'write_profile_tree', write)
        try:
            g['save_click']()
        except TreeWriteError as e:
            raised = type(e).__name__
    is_free_after_error = _is_free(g)
    g['save_click']()
    return {
        'raised': raised,
        'free_after_error': is_free_after_error,
        'edits_before': edits,
        'display': app_of(g).dashboard.status.get(),
        'card_is_model': _card_is_model(g, card),
        'free': _is_free(g),
    }


def _wait_for_fetch(g: Namespace, action: Callable[[], object]) -> list[str | None]:
    """Run ``action`` while a startup fetch runs that only Tk's pump can end; the operation that pumped."""
    state = state_of(g)
    settings = state.session.settings
    real_lines = settings.stdlib_line_list
    ended = threading.Event()
    pumped_in: list[str | None] = []

    def use_fetched(result: bool | None) -> None:
        if result:
            settings.stdlib_line_list = [*real_lines, 'FUN FETCHED()', 'RETURN 1', 'END_FUN']

    def end_fetch() -> None:
        pumped_in.append(state.operation)
        ended.set()

    state.background.start(g['startup_checks'].STDLIB_FETCH, lambda: ended.wait(JOB_WAIT_S), use_fetched)
    app_of(g).root.after(100, end_fetch)
    try:
        action()
    finally:
        settings.stdlib_line_list = real_lines
    return pumped_in


def step_stdlib_wait(ctx: Context) -> Observed:
    """Step 8.5: Save and Export wait for the startup fetch while Tk is pumped, then compile the fetched stdlib.

    The key calls a function that only the fetched stdlib has, so a compile that did not wait fails.
    """
    g = ctx.g
    card = _open_card(ctx, 'stdlib_wait')
    out = ctx.work / 'stdlib_wait_zips'
    out.mkdir()
    state_of(g).session.profiles[0].keylist[0].script = 'USE_STDLIB\nFETCHED()\n'
    saved_in = _wait_for_fetch(g, g['save_click'])
    display = app_of(g).dashboard.status.get()
    ctx.dialogs.answer('askyesno', False)
    exported_in = _wait_for_fetch(g, lambda: g['export_profiles']([0], str(out)))
    return {
        'pumped_in': [*saved_in, *exported_in],
        'display': display,
        'card_is_model': _card_is_model(g, card),
        'zips': len(list(out.iterdir())),
        'free': _is_free(g),
    }
