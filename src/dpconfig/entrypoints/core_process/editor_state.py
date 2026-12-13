"""The editor's part of ``protocol.State``: the selected profile, key and script as the UI shows them (F2 phase 3).

``state_fields`` turns ``AppState`` and ``EditorView`` into those fields.
"""

from typing import TypedDict, cast

from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.profile_codec import Rgb
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.script_text import is_blank_script
from dpconfig.entrypoints.core_process.editor_view import EditorView, selected_row
from dpconfig.entrypoints.core_process.key_clipboard import clipboard_view
from dpconfig.entrypoints.core_process.key_undo import undo_view, undoable
from dpconfig.entrypoints.core_process.protocol import (
    AppUpdate,
    EditorCheck,
    KeyClipView,
    KeyEditor,
    KeyNameLimitKind,
    KeyUndo,
    KeyView,
    ProfileView,
    ScriptTab,
    StdlibFetch,
)
from dpconfig.service_layer import key_grid_flow
from dpconfig.service_layer.app_state import AppState, has_one_line_labels
from dpconfig.service_layer.script_problems import Imports, key_problems
from dpconfig.service_layer.ui_text import key_button_text, rgb_to_hex, script_text_for


__all__ = ['EditorFields', 'state_fields']


def _hex(color: Rgb | None) -> str | None:
    return None if color is None else rgb_to_hex(color)


def _key_view(app: AppState, profile: dp_profile, slot: int, key: dp_key, imports: Imports) -> KeyView:
    face = key_grid_flow.key_face(profile, slot)
    if face is None:
        raise TypeError(f'slot {slot} holds no key')
    return KeyView(
        slot=slot,
        number=get_appropriate_key_index(slot + 1, app.session.device.device_type),
        name=key.name,
        name_line2=key.name_line2,
        label=face.text,
        background=face.background,
        foreground=face.foreground,
        color=_hex(key.color),
        allow_abort=bool(key.allow_abort),
        dont_repeat=bool(key.dont_repeat),
        has_press_script=not is_blank_script(key.script),
        has_release_script=not is_blank_script(key.script_on_release),
        problems=key_problems(key, imports),
    )


def _profile_view(app: AppState, profile: dp_profile) -> ProfileView:
    imports = Imports.of(app.session.settings)
    keys = tuple(
        _key_view(app, profile, slot, cast('dp_key', key), imports)
        for slot, key in enumerate(profile.keylist)
        if key is not None
    )
    return ProfileView(
        name=str(profile.name),
        bg_color=rgb_to_hex(profile.bg_color),
        kd_color=_hex(profile.kd_color),
        dim_unused=bool(profile.dim_unused),
        landscape=bool(profile.is_landscape),
        upper_halfstep=bool(profile.is_upper_re_halfstep),
        lower_halfstep=bool(profile.is_lower_re_halfstep),
        keys=keys,
    )


def _key_editor(app: AppState, view: EditorView, profile: dp_profile) -> KeyEditor | None:
    """The selected slot as the Key Config and Scripts panes show it (``key_grid_flow._show_key``)."""
    slot = app.selected_key
    if slot is None:
        return None
    key = cast('dp_key | None', profile.keylist[slot])
    if key is None:
        return KeyEditor(
            slot=slot, exists=False, name_text='', script='', check=None
        )  # an empty slot has no scripts to show
    line2 = None if has_one_line_labels(app) else key.name_line2
    script = script_text_for(key, on_release=view.tab is ScriptTab.RELEASE)
    return KeyEditor(
        slot=slot, exists=True, name_text=key_button_text(key.name, line2), script=script, check=view.script_check
    )


class EditorFields(TypedDict):
    """The editor's fields of ``protocol.State``."""

    editable: bool
    max_profiles: int
    selected_profile: int | None
    profile: ProfileView | None
    expansion_page: int
    visible_slots: tuple[int, ...]
    key_name_limit: KeyNameLimitKind | None
    selected_key: int | None
    tab: ScriptTab
    key_editor: KeyEditor | None
    key_undo: KeyUndo | None
    clipboard: KeyClipView | None
    user_header: str
    header_check: EditorCheck | None
    app_update: AppUpdate | None
    stdlib_fetch: StdlibFetch | None


def state_fields(app: AppState, view: EditorView) -> EditorFields:
    """The editor's part of ``protocol.State``. Reads the model, so only the flow thread (or the start) calls it."""
    selection = selected_row(app, view)
    profile = app.session.profiles[selection[0]] if selection else None
    limit = None
    if profile is not None:
        limit = KeyNameLimitKind(key_grid_flow.key_name_limit(app, landscape=bool(profile.is_landscape)).value)
    return EditorFields(
        editable=view.editable,
        max_profiles=max_profile_count(app.session.device.device_type),
        selected_profile=selection[0] if selection else None,
        profile=None if profile is None else _profile_view(app, profile),
        expansion_page=app.expansion_page,
        visible_slots=tuple(sorted(key_grid_flow.shown_slots(app))),
        key_name_limit=limit,
        selected_key=None
        if profile is None
        else app.selected_key,  # ``AppState`` keeps a stale slot with no profile shown
        tab=view.tab,
        key_editor=None if profile is None else _key_editor(app, view, profile),
        key_undo=undo_view(undoable(view.key_undo, profile, key_grid_flow.shown_slots(app))),
        clipboard=clipboard_view(app.session.clipboard),
        user_header='\n'.join(app.session.settings.user_header_line_list),
        header_check=view.header_check,
        app_update=view.app_update,
        stdlib_fetch=view.stdlib_fetch,
    )
