"""Step 7.5b: the GUI's UI state lives in ``AppState`` too, and no handler keeps a ``global``.

The AST guard reads ``duckypad_config.py`` (and, since step 7.6,
``connect_flow.py``; since step 7.7 ``save_flow.py`` and ``fw_gate.py``; since step 7.8
``ui_widgets.py``, ``ui_dialogs.py`` and ``ui_header_editor.py``; since step 7.9a
``ui_dashboard.py``; since step 7.9b ``ui_profiles.py`` and
``profile_list_flow.py``; since step 7.9c ``ui_script_editor.py`` and
``script_editor_flow.py``; since step 7.9d ``ui_key_config.py`` and
``key_config_flow.py``; since step 7.9e ``ui_key_grid.py`` and
``key_grid_flow.py``; since step 7.10 ``ui_app.py``) as text, without
importing it: no ``global`` statement is left, no code names a retired UI
global, and no module-level ``for`` loop leaks its loop variable into the
module. The unit tests pin the UI fields' start values (the old globals'
values) and the frozen records that hold the grouped fields.
"""

import ast
import dataclasses
from pathlib import Path

import pytest

from app_state import INITIAL_LAST_RGB, AppState, DragState, EditorState, Notices
from duck_objs import dp_global_settings
from hid_common import dp_type
from load_notice import SkippedOnLoad


SRC_DIR = Path(__file__).resolve().parents[2] / 'src'
# Step 7.6: the Connect code moved to connect_flow.py, so the guard reads it too;
# step 7.7 added save_flow.py and fw_gate.py, step 7.8 the three ui_* modules, step 7.9a ui_dashboard.py,
# step 7.9b ui_profiles.py and profile_list_flow.py, step 7.9c ui_script_editor.py and script_editor_flow.py,
# step 7.9d ui_key_config.py and key_config_flow.py, step 7.9e ui_key_grid.py and key_grid_flow.py,
# step 7.10 ui_app.py (the window build; the GUI holds it in WINDOW, an AppSlot, without a global statement).
GUI_SOURCES = tuple(
    SRC_DIR / name
    for name in (
        'duckypad_config.py',
        'connect_flow.py',
        'save_flow.py',
        'fw_gate.py',
        'ui_widgets.py',
        'ui_dialogs.py',
        'ui_header_editor.py',
        'ui_dashboard.py',
        'ui_profiles.py',
        'profile_list_flow.py',
        'ui_script_editor.py',
        'script_editor_flow.py',
        'ui_key_config.py',
        'key_config_flow.py',
        'ui_key_grid.py',
        'key_grid_flow.py',
        'ui_app.py',
    )
)
RETIRED_UI_GLOBALS = frozenset(
    {
        'selected_key',
        'last_rgb',
        'drag_source_button_index',
        'drag_destination_button_index',
        'current_selected_expansion_module',
        'is_halfstep_warning_shown',
        'is_onrelease_warning_shown',
        'last_textbox_edit',
        'last_check_syntax_listing',
    }
)


# ---------------------------------------------------------------- AST guard


@pytest.fixture(scope='module')
def gui_tree() -> ast.Module:
    """Every guarded source as one module (statements in file order)."""
    trees = [ast.parse(path.read_text(encoding='utf-8'), filename=str(path)) for path in GUI_SOURCES]
    return ast.Module(body=[stmt for tree in trees for stmt in tree.body], type_ignores=[])


def test_no_global_or_nonlocal_statement_is_left(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {", ".join(node.names)}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Global | ast.Nonlocal)
    ]
    assert hits == []


def test_no_name_node_uses_a_retired_ui_global(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {node.id}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Name) and node.id in RETIRED_UI_GLOBALS
    ]
    assert hits == []


def _module_level_loops(body: list[ast.stmt]) -> list[ast.stmt]:
    """``for`` loops that run at module level, also inside module-level ``if``/``try``/``with`` blocks."""
    found: list[ast.stmt] = []
    for stmt in body:
        if isinstance(stmt, ast.For | ast.AsyncFor | ast.While):
            found.append(stmt)
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        for name in ('body', 'orelse', 'finalbody'):
            found.extend(_module_level_loops(getattr(stmt, name, [])))
        for handler in getattr(stmt, 'handlers', []):
            found.extend(_module_level_loops(handler.body))
    return found


def test_no_module_level_loop_leaks_a_variable(gui_tree: ast.Module) -> None:
    hits = [f'{stmt.lineno}: {ast.unparse(stmt)[:60]}' for stmt in _module_level_loops(gui_tree.body)]
    assert hits == []


# ---------------------------------------------------------------- AppState UI fields


def _state() -> AppState:
    return AppState(
        device=dp_type(), settings=dp_global_settings(), profiles=[], root_path='', skipped_on_load=SkippedOnLoad()
    )


def test_ui_fields_start_at_the_old_globals_values() -> None:
    state = _state()
    assert state.selected_key is None
    assert state.last_rgb == (238, 130, 238)
    assert state.last_rgb is INITIAL_LAST_RGB
    assert state.drag == DragState(source=None, destination=None)
    assert state.expansion_page == 0
    assert state.keys_landscape is None  # step 7.11: no onboard slot placed yet
    assert state.notices == Notices(halfstep_shown=False, onrelease_shown=False)
    assert state.editor == EditorState(last_edit=0.0, last_listing=())


def test_each_state_gets_its_own_records() -> None:
    first, second = _state(), _state()
    first.notices = dataclasses.replace(first.notices, halfstep_shown=True)
    first.drag = DragState(source=1, destination=2)
    assert second.notices == Notices()
    assert second.drag == DragState()


@pytest.mark.parametrize(
    ('record', 'field'),
    [(DragState(), 'source'), (Notices(), 'halfstep_shown'), (EditorState(), 'last_edit')],
    ids=['drag', 'notices', 'editor'],
)
def test_grouped_ui_records_are_frozen(record: object, field: str) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(record, field, 1)


def test_editor_listing_compares_like_the_old_list() -> None:
    """``check_syntax`` compares ``tuple(listing)`` with the stored tuple; a list never equals a tuple."""
    listing = ['STRING hi', '']
    editor = EditorState(last_listing=tuple(listing))
    assert tuple(listing) == editor.last_listing
    assert tuple(['']) != EditorState().last_listing


def test_replace_keeps_the_other_field() -> None:
    editor = EditorState(last_edit=5.0, last_listing=('a',))
    assert dataclasses.replace(editor, last_edit=9.0) == EditorState(last_edit=9.0, last_listing=('a',))
    notices = Notices(halfstep_shown=True)
    assert dataclasses.replace(notices, onrelease_shown=True) == Notices(halfstep_shown=True, onrelease_shown=True)
