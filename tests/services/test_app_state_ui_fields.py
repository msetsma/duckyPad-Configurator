"""The UI state lives in ``AppState``: no flow keeps a ``global`` or replaces its session.

The AST guard reads the flows in ``FLOW_SOURCES`` as text, without importing them. The unit tests
pin the UI fields' start values and the frozen ``EditorState``.
"""

import ast
import dataclasses

import pytest
from src_paths import module_paths

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.service_layer.app_state import INITIAL_LAST_RGB, AppState, EditorState
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session


FLOW_SOURCES = module_paths(
    (
        'connect_flow',
        'save_flow',
        'fw_gate',
        'profile_list_flow',
        'script_editor_flow',
        'key_config_flow',
        'key_grid_flow',
        'close_flow',
        'device_wiring',
        'export_flow',
        'header_check',
    )
)


@pytest.fixture(scope='module')
def flow_tree() -> ast.Module:
    """Every guarded source as one module (statements in file order)."""
    trees = [ast.parse(path.read_text(encoding='utf-8'), filename=str(path)) for path in FLOW_SOURCES]
    return ast.Module(body=[stmt for tree in trees for stmt in tree.body], type_ignores=[])


def test_no_global_or_nonlocal_statement_is_left(flow_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {", ".join(node.names)}'
        for node in ast.walk(flow_tree)
        if isinstance(node, ast.Global | ast.Nonlocal)
    ]
    assert hits == []


def test_the_session_of_app_state_is_never_rebound(flow_tree: ast.Module) -> None:
    """Connect and Save get ``AppState.session``, so a second ``Session`` would split the model."""
    hits = [
        node.lineno
        for node in ast.walk(flow_tree)
        if isinstance(node, ast.Attribute) and node.attr == 'session' and isinstance(node.ctx, ast.Store | ast.Del)
    ]
    assert hits == []


def _state() -> AppState:
    return AppState(
        session=Session(
            device=DuckyPadDevice(),
            settings=dp_global_settings(),
            profiles=[],
            root_path='',
            skipped_on_load=SkippedOnLoad(),
        )
    )


def test_ui_fields_start_values() -> None:
    state = _state()
    assert state.selected_key is None
    assert state.last_rgb == (238, 130, 238)
    assert state.last_rgb is INITIAL_LAST_RGB
    assert state.expansion_page == 0
    assert state.editor == EditorState(last_listing=())


def test_each_state_gets_its_own_records() -> None:
    first, second = _state(), _state()
    first.editor = EditorState(last_listing=('a',))
    assert second.editor == EditorState()


def test_the_editor_record_is_frozen() -> None:
    field = 'last_listing'
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(EditorState(), field, ())


def test_a_listing_compares_with_the_stored_one_as_a_tuple() -> None:
    """``check_syntax`` compares ``tuple(listing)`` with the stored tuple; a list never equals a tuple."""
    listing = ['STRING hi', '']
    editor = EditorState(last_listing=tuple(listing))
    assert tuple(listing) == editor.last_listing
    assert tuple(['']) != EditorState().last_listing
