"""Handler-runner steps for the keys: Key Config, the script editor, the key grid (click, drag) and the expansion pages.

Moved out of ``handler_runner.py`` in step 7.9e (it had reached the 800-line
limit); ``handler_runner.STEPS`` runs them in the same order as before.
"""

import tkinter
from types import SimpleNamespace
from typing import Any

from handler_support import Context, Observed, app_of, key_at, select_profile, set_text, state_of, ui_state


__all__ = [
    'step_drag_key',
    'step_expansion_drag',
    'step_expansion_paging',
    'step_key_add_remove',
    'step_key_edits',
    'step_key_name_events',
    'step_key_scripts',
    'step_key_slot_events',
    'step_script_box_events',
]


def step_key_edits(ctx: Context) -> Observed:
    g = ctx.g
    select_profile(g, 0)
    key_button_list = app_of(g).key_grid.slots
    g['key_button_click'](key_button_list[0])
    seen: Observed = {'name_before': key_at(g, 0, 0).name, 'selected_key': state_of(g).selected_key}
    set_text(app_of(g).key_config.name_box, 'Hello')
    g['key_rename_click']()
    seen['name_after'] = key_at(g, 0, 0).name
    ctx.dialogs.answer('askcolor', ((7, 8, 9), '#070809'))
    g['KEY_CONFIG_CALLBACKS'].color(None)
    seen['color_picked'] = key_at(g, 0, 0).color
    seen['last_rgb_after_pick'] = list(state_of(g).last_rgb)
    app_of(g).key_config.custom_color.box.invoke()
    seen['color_unchecked'] = key_at(g, 0, 0).color
    app_of(g).key_config.custom_color.box.invoke()
    seen['color_rechecked'] = key_at(g, 0, 0).color
    state_of(g).last_rgb = (1, 1, 1)
    g['key_button_click'](key_button_list[0])
    seen['last_rgb_after_click'] = list(state_of(g).last_rgb)
    app_of(g).key_config.custom_color.box.invoke()
    seen['allow_abort_before'] = bool(key_at(g, 0, 0).allow_abort)
    app_of(g).key_config.allow_abort.box.invoke()
    seen['allow_abort_after'] = bool(key_at(g, 0, 0).allow_abort)
    seen['dont_repeat_before'] = bool(key_at(g, 0, 0).dont_repeat)
    app_of(g).key_config.dont_repeat.box.invoke()
    seen['dont_repeat_after'] = bool(key_at(g, 0, 0).dont_repeat)
    return seen


def step_key_scripts(ctx: Context) -> Observed:
    g = ctx.g
    script_box = app_of(g).script_editor.textbox
    g['key_button_click'](app_of(g).key_grid.slots[0])
    set_text(script_box, 'STRING hi')
    g['script_textbox_modified']()
    edited = state_of(g).editor.last_edit > 0
    onrelease_notice_before = state_of(g).notices.onrelease_shown
    app_of(g).script_editor.release_tab.invoke()
    release_box_before = script_box.get('1.0', 'end-1c')
    set_text(script_box, 'STRING bye')
    g['script_textbox_modified']()
    g['check_syntax'](force=True)
    syntax_text = app_of(g).script_editor.status.cget('text')
    checked_listing = list(state_of(g).editor.last_listing)
    app_of(g).script_editor.status.config(text='not rechecked')
    g['check_syntax']()
    skipped_same_listing = app_of(g).script_editor.status.cget('text') == 'not rechecked'
    app_of(g).script_editor.press_tab.invoke()
    key = key_at(g, 0, 0)
    return {
        'edit_time_set': edited,
        'onrelease_notice': [onrelease_notice_before, state_of(g).notices.onrelease_shown],
        'checked_listing': checked_listing,
        'skipped_same_listing': skipped_same_listing,
        'script': key.script,
        'script_on_release': key.script_on_release,
        'release_box_before': release_box_before,
        'press_box_after': script_box.get('1.0', 'end-1c'),
        'syntax_checked': bool(syntax_text),
    }


def step_script_box_events(ctx: Context) -> Observed:
    """Two edits through the real ``<<Modified>>`` binding: each one reaches ``script_textbox_event``.

    The wrapper stores the edit and clears Tk's modified flag; without the reset
    only the first edit after a key click would fire (step 7.9c review).
    """
    g = ctx.g
    root = app_of(g).root
    script_box = app_of(g).script_editor.textbox
    g['key_button_click'](app_of(g).key_grid.slots[0])
    root.update()
    original = key_at(g, 0, 0).script
    stored: list[str] = []
    flags: list[bool] = []
    for text in ('STRING one', 'STRING two'):
        set_text(script_box, text)
        root.update()
        stored.append(key_at(g, 0, 0).script)
        flags.append(bool(script_box.edit_modified()))
    key_at(g, 0, 0).script = original
    return {'stored': stored, 'modified_flags': flags}


def step_key_name_events(ctx: Context) -> Observed:
    """Two edits through the name box's ``<<Modified>>`` binding: each renames key 0 (step 7.9d).

    ``keyname_textbox_modified_event`` must clear Tk's modified flag, or only the first edit fires.
    """
    g = ctx.g
    root = app_of(g).root
    name_box = app_of(g).key_config.name_box
    g['key_button_click'](app_of(g).key_grid.slots[0])
    root.update()
    key = key_at(g, 0, 0)
    original = (key.name, key.name_line2)
    names: list[list[str]] = []
    flags: list[bool] = []
    for text in ('One', 'Two\nLine'):
        set_text(name_box, text)
        root.update()
        names.append([key.name, key.name_line2])
        flags.append(bool(name_box.edit_modified()))
    key.name, key.name_line2 = original
    return {'names': names, 'modified_flags': flags}


def step_key_add_remove(ctx: Context) -> Observed:
    g = ctx.g
    slot = 2
    seen: Observed = {'empty_before': key_at(g, 0, slot) is None}
    g['key_button_click'](app_of(g).key_grid.slots[slot])
    set_text(app_of(g).key_config.name_box, 'NewKey')
    g['key_rename_click']()
    seen['added_name'] = key_at(g, 0, slot).name
    seen['added_index'] = key_at(g, 0, slot).index
    g['KEY_CONFIG_CALLBACKS'].remove()
    seen['empty_after'] = key_at(g, 0, slot) is None
    return seen


def step_drag_key(ctx: Context) -> Observed:
    """Drag key 0 onto empty slot 5, with the pointer at slot 5's centre."""
    g = ctx.g
    app_of(g).root.update()
    source, target = app_of(g).key_grid.slots[0], app_of(g).key_grid.slots[5]
    event = SimpleNamespace(
        widget=source,
        x_root=target.winfo_rootx() + target.winfo_width() // 2,
        y_root=target.winfo_rooty() + target.winfo_height() // 2,
    )
    seen: Observed = {'slot5_empty_before': key_at(g, 0, 5) is None}
    g['button_drag_start'](event)
    seen['drag_started'] = ui_state(g)['drag']
    g['KEY_GRID_CALLBACKS'].drag_release(event)
    moved = key_at(g, 0, 5)
    seen.update(slot0_empty=key_at(g, 0, 0) is None, slot5_name=moved.name, slot5_index=moved.index)
    seen.update(drag_released=ui_state(g)['drag'], selected_after=state_of(g).selected_key)
    return seen


def _centre(widget: tkinter.Misc) -> tuple[int, int]:
    """A widget's centre in root coordinates."""
    return widget.winfo_rootx() + widget.winfo_width() // 2, widget.winfo_rooty() + widget.winfo_height() // 2


def step_key_slot_events(ctx: Context) -> Observed:
    """A click, then key 5 dragged to slot 6 and back, through the slots' real bindings (step 7.9e).

    ``event_generate`` runs the bound wrappers (``key_button_click_event``,
    ``button_drag_start``, ``key_grid_flow.release_drag``) as Tk would, with the
    pointer at the target slot's centre; the profile ends as it began.
    """
    g = ctx.g
    root = app_of(g).root
    slots = app_of(g).key_grid.slots
    root.update()
    slots[5].event_generate('<Button-1>')
    seen: Observed = {'clicked': state_of(g).selected_key}
    moves: list[object] = []
    for source, target in ((5, 6), (6, 5)):
        x_root, y_root = _centre(slots[target])
        slots[source].event_generate('<B1-Motion>', rootx=x_root, rooty=y_root)
        drag = ui_state(g)['drag']
        slots[source].event_generate('<ButtonRelease-1>', rootx=x_root, rooty=y_root)
        moved = key_at(g, 0, target)
        moves.append([drag, moved.name, key_at(g, 0, source) is None, state_of(g).selected_key])
    seen['moves'] = moves
    seen['drag_after'] = ui_state(g)['drag']
    return seen


def _drag(g: Any, source: int, target: int) -> list[object]:
    """Drag ``source`` onto the middle of ``target`` through the bindings; the drag and the key selected after it."""
    app_of(g).root.update()
    slots = app_of(g).key_grid.slots
    x_root, y_root = _centre(slots[target])
    slots[source].event_generate('<B1-Motion>', rootx=x_root, rooty=y_root)
    drag = ui_state(g)['drag']
    slots[source].event_generate('<ButtonRelease-1>', rootx=x_root, rooty=y_root)
    return [drag, state_of(g).selected_key]


def step_expansion_drag(ctx: Context) -> Observed:
    """Key 5 dragged to the last channel of every expansion module and back (B82)."""
    g = ctx.g
    moves: list[object] = []
    shown: list[list[int]] = []
    slots = app_of(g).key_grid.slots
    for first in (36, 44, 52, 60):
        shown.append([slot for slot in range(36, 68) if slots[slot].winfo_ismapped()])
        moves.extend((_drag(g, 5, first + 7), _drag(g, first + 7, 5)))
        app_of(g).key_grid.expansion.plus_button.invoke()
    return {
        'moves': moves,
        'shown': [[page[0], page[-1], len(page)] for page in shown],
        'key5': key_at(g, 0, 5).name,
        'page': state_of(g).expansion_page,
    }


def step_expansion_paging(ctx: Context) -> Observed:
    """Page the expansion modules down (wraps to the last) and up twice; picking a profile goes back to module 1."""
    g = ctx.g
    g['key_button_click'](app_of(g).key_grid.slots[5])
    pages: list[int] = []
    labels: list[str] = []
    seen: Observed = {'selected_before': state_of(g).selected_key, 'pages': pages, 'labels': labels}
    expansion = app_of(g).key_grid.expansion
    for button in (expansion.minus_button, expansion.plus_button, expansion.plus_button):
        button.invoke()
        pages.append(state_of(g).expansion_page)
        labels.append(expansion.module_label.cget('text'))
    seen['selected_after'] = state_of(g).selected_key
    select_profile(g, 0)
    seen['page_after_select'] = state_of(g).expansion_page
    return seen
