"""Handler-runner steps for closing the window with unsaved changes (B40), Connect with them (B142) and the 2020's one-line key names (B50)."""

import shutil
import tkinter
from collections.abc import Callable

from handler_support import (
    TREES,
    Context,
    Namespace,
    Observed,
    app_of,
    key_at,
    select_profile,
    set_text,
    state_of,
    wiring_of,
)


__all__ = ['step_dp20_key_name', 'step_unsaved_close', 'step_unsaved_connect']


def _load(ctx: Context, tree: str, *, is_dp24: bool) -> None:
    """Load a fresh copy of ``tree`` as a local folder for that model."""
    g = ctx.g
    folder = ctx.work / f'close_{tree}'
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(TREES / tree, folder)
    device = state_of(g).session.device
    device.device_type = device.dp24 if is_dp24 else device.dp20
    device.connection_type = device.local_dir
    assert g['connect_flow'].select_root_folder(
        state_of(g).session, g['connect_ports'](), str(folder), is_dir_for_dp24=is_dp24
    )
    g['show_relf' if is_dp24 else 'hide_relf']()
    app_of(g).root.update()


def _close(g: Namespace) -> bool:
    """Close the window as the window manager does; True when it would be gone."""
    root = app_of(g).root
    destroyed: list[bool] = []
    root.destroy = lambda: destroyed.append(True)
    try:
        root.tk.eval(root.protocol('WM_DELETE_WINDOW'))
    finally:
        del root.destroy
    return bool(destroyed)


def _browse(g: Namespace) -> None:
    """Select every profile, every key and the On Release tab of a key, as a user who only looks."""
    app = app_of(g)
    for index, profile in enumerate(state_of(g).session.profiles):
        select_profile(g, index)
        app.root.update()
        for slot, key in enumerate(profile.keylist):
            if key is None:
                continue
            g['key_button_click'](app.key_grid.slots[slot])
            app.root.update()
            app.script_editor.release_tab.invoke()
            app.root.update()
    select_profile(g, 0)
    app.root.update()


def _with_header_window(g: Namespace, act: Callable[[tkinter.Text], None]) -> None:
    """Open "Edit Headers" and run ``act`` on its text box instead of waiting for the user."""
    root = app_of(g).root

    def drive(window: tkinter.Toplevel) -> None:
        boxes = [w for frame in window.winfo_children() for w in frame.winfo_children() if isinstance(w, tkinter.Text)]
        act(boxes[0])
        window.destroy()

    root.wait_window = drive
    try:
        g['edit_header_button_click']()
    finally:
        del root.wait_window


def _looking_closes(ctx: Context) -> list[str]:
    """The trees whose profiles, keys and header were only looked at and whose window did not close at once."""
    asked = []
    for tree in ('pro_typical', 'non_ascii', 'malformed_config'):
        _load(ctx, tree, is_dp24=True)
        _browse(ctx.g)
        _with_header_window(ctx.g, lambda box: None)
        if not _close(ctx.g):
            asked.append(tree)
    return asked


def _header_typed(g: Namespace, closed: list[bool]) -> None:
    def type_and_close(box: tkinter.Text) -> None:
        box.insert('1.0', 'VAR typed = 1\n')
        closed.append(_close(g))

    _with_header_window(g, type_and_close)


def step_unsaved_close(ctx: Context) -> Observed:
    """Looking asks nothing; text still in a box asks once, No keeps the window; a Save clears it, an Export does not."""
    g = ctx.g
    app = app_of(g)
    seen: Observed = {'asked_after_looking': _looking_closes(ctx)}
    _load(ctx, 'pro_typical', is_dp24=True)
    ctx.dialogs.answer('askyesno', False, True, False, False, False)
    first = len(ctx.dialogs.calls)
    closed: list[bool] = []
    select_profile(g, 0)
    g['key_button_click'](app.key_grid.slots[0])
    app.root.update()
    original = app.key_config.name_box.get('1.0', 'end-1c')
    set_text(app.key_config.name_box, 'Typed')
    closed.append(_close(g))
    seen['name_stored'] = key_at(g, 0, 0).name
    closed.append(_close(g))
    set_text(app.key_config.name_box, original)
    closed.append(_close(g))
    app.script_editor.textbox.insert('1.0', 'REM typed\n')
    closed.append(_close(g))
    seen['script_stored'] = key_at(g, 0, 0).script.startswith('REM typed\n')
    out = ctx.work / 'close_zips'
    out.mkdir()
    g['export_profiles']([0], str(out))
    closed.append(_close(g))
    seen['questions'] = [
        [kwargs.get('title'), kwargs.get('message'), kwargs.get('default')]
        for _, _, kwargs in ctx.dialogs.calls[first:]
    ]
    g['save_click']()
    closed.append(_close(g))
    ctx.dialogs.answer('askyesno', False)
    _header_typed(g, closed)
    seen['header_stored'] = state_of(g).session.settings.user_header_line_list[0]
    return {**seen, 'closed': closed}


def step_unsaved_connect(ctx: Context) -> Observed:
    """B142: text still in the header window or a box makes Connect ask, under the lock and before the scan.

    The first Connect runs while "Edit Headers" is open (Tk's grab keeps a user from that). The last one gets Yes.
    """
    g = ctx.g
    root = app_of(g).root
    hid_op = wiring_of(g)['hid_op']
    real_scan = hid_op.scan_duckypads
    scans: list[str | None] = []
    grabs: list[str] = []
    real_ask = g['TkDialogs'].askyesno_warning

    def scan() -> list[dict[str, object]]:
        scans.append(state_of(g).operation)
        return []

    def ask(dialogs: object, title: str, message: str) -> bool:
        grabs.append(str(root.grab_current()))
        return real_ask(dialogs, title, message)

    def type_and_connect(box: tkinter.Text) -> None:
        box.insert('1.0', 'VAR typed = 1\n')
        g['connect_button_click']()

    _load(ctx, 'pro_typical', is_dp24=True)
    session = state_of(g).session
    profiles, display = session.profiles, app_of(g).dashboard.status.get()
    first = len(ctx.dialogs.calls)
    ctx.dialogs.answer('askyesno', False, False, True)
    ctx.dialogs.answer('askokcancel', False)
    hid_op.scan_duckypads = scan
    g['TkDialogs'].askyesno_warning = ask
    try:
        _with_header_window(g, type_and_connect)
        session.settings.user_header_line_list = session.settings.user_header_line_list[1:]
        select_profile(g, 0)
        g['key_button_click'](app_of(g).key_grid.slots[0])
        root.update()
        app_of(g).script_editor.textbox.insert('1.0', 'REM typed\n')
        g['connect_button_click']()
        kept = [len(scans), session.profiles is profiles, app_of(g).dashboard.status.get() == display]
        g['connect_button_click']()
    finally:
        hid_op.scan_duckypads = real_scan
        g['TkDialogs'].askyesno_warning = real_ask
    return {
        'scans_then_model_and_status_kept': kept,
        'scanned_in': scans,
        'grabs': grabs,
        'script_stored': key_at(g, 0, 0).script.startswith('REM typed\n'),
        'question': list(ctx.dialogs.calls[first][2].values())[:2],
    }


def step_dp20_key_name(ctx: Context) -> Observed:
    """B50: on a 2020 the box shows line 1 only, a typed line 2 is ignored and the key keeps its own."""
    g = ctx.g
    _load(ctx, 'dp20_typical', is_dp24=False)
    select_profile(g, 0)
    slot = next(index for index, key in enumerate(state_of(g).session.profiles[0].keylist) if key is not None)
    key = key_at(g, 0, slot)
    key.name, key.name_line2 = 'One', 'ProLineTwo'
    box = app_of(g).key_config.name_box
    g['key_button_click'](app_of(g).key_grid.slots[slot])
    app_of(g).root.update()
    seen: Observed = {'box': box.get('1.0', 'end-1c'), 'after_click': [key.name, key.name_line2]}
    set_text(box, 'New\nTyped')
    app_of(g).root.update()
    return {**seen, 'after_edit': [key.name, key.name_line2]}
