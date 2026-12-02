"""Step 7.5a: the GUI keeps its model in one ``AppState``, and prints through ``console``.

The AST guard reads ``duckypad_config.py`` (and, since step 7.6,
``connect_flow.py``; since step 7.7 ``save_flow.py`` and ``fw_gate.py``; since step 7.8
``ui_widgets.py``, ``ui_dialogs.py`` and ``ui_header_editor.py``; since step 7.9a
``ui_dashboard.py``; since step 7.9b ``ui_profiles.py`` and
``profile_list_flow.py``; since step 7.9c ``ui_script_editor.py`` and
``script_editor_flow.py``; since step 7.9d ``ui_key_config.py`` and
``key_config_flow.py``; since step 7.9e ``ui_key_grid.py`` and
``key_grid_flow.py``; since step 7.10 ``ui_app.py``) as text, without
importing it: no code names a retired model global, and ``APP_STATE`` is
built once at module level and never rebound. The unit tests pin
``AppState`` (slots, keyword-only required fields) and ``console_log.console``
(writes like ``print``, leaves the root logger alone).
"""

import ast
import logging
import subprocess
import sys
from collections.abc import Callable

import pytest
from src_paths import SRC, module_paths

import console_log
from app_state import AppState, has_selected_key
from device_model import DuckyPadDevice
from duck_objs import dp_global_settings, dp_profile
from load_notice import SkippedOnLoad


# Step 7.6: the Connect code moved to connect_flow.py, so the guard reads it too;
# step 7.7 added save_flow.py and fw_gate.py, step 7.8 the three ui_* modules, step 7.9a ui_dashboard.py,
# step 7.9b ui_profiles.py and profile_list_flow.py, step 7.9c ui_script_editor.py and script_editor_flow.py,
# step 7.9d ui_key_config.py and key_config_flow.py, step 7.9e ui_key_grid.py and key_grid_flow.py,
# step 7.10 ui_app.py.
GUI_SOURCES = module_paths(
    (
        'duckypad_config',
        'connect_flow',
        'save_flow',
        'fw_gate',
        'ui_widgets',
        'ui_dialogs',
        'ui_header_editor',
        'ui_dashboard',
        'ui_profiles',
        'profile_list_flow',
        'ui_script_editor',
        'script_editor_flow',
        'ui_key_config',
        'key_config_flow',
        'ui_key_grid',
        'key_grid_flow',
        'ui_app',
    )
)
RETIRED_GLOBALS = frozenset(
    {'THIS_DUCKYPAD', 'this_global_setting', 'profile_list', 'dp_root_folder_path', 'skipped_on_load'}
)
APP_STATE_FIELDS = ('device', 'settings', 'profiles', 'root_path', 'skipped_on_load')
# Step 7.5b: set by AppState itself, not passed in (test_app_state_ui_fields.py).
UI_FIELDS = ('selected_key', 'last_rgb', 'drag', 'expansion_page', 'keys_landscape', 'notices', 'editor')


# ---------------------------------------------------------------- AST guard


@pytest.fixture(scope='module')
def gui_tree() -> ast.Module:
    """Every guarded source as one module (statements in file order)."""
    trees = [ast.parse(path.read_text(encoding='utf-8'), filename=str(path)) for path in GUI_SOURCES]
    return ast.Module(body=[stmt for tree in trees for stmt in tree.body], type_ignores=[])


def _is_app_state_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'AppState'


def _bound_names(target: ast.expr) -> list[str]:
    """The names an assignment target binds: ``a`` and ``a, (b, *c)``, not the base of ``a.x`` or ``a[0]``."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Starred):
        return _bound_names(target.value)
    if isinstance(target, ast.Tuple | ast.List):
        return [name for element in target.elts for name in _bound_names(element)]
    return []


def _module_targets(tree: ast.Module) -> list[tuple[str, ast.stmt]]:
    found: list[tuple[str, ast.stmt]] = []
    for stmt in tree.body:
        targets: list[ast.expr] = []
        if isinstance(stmt, ast.Assign):
            targets = list(stmt.targets)
        elif isinstance(stmt, ast.AnnAssign | ast.AugAssign):
            targets = [stmt.target]
        found.extend((name, stmt) for target in targets for name in _bound_names(target))
    return found


def test_no_name_node_uses_a_retired_global(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {node.id}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Name) and node.id in RETIRED_GLOBALS
    ]
    assert hits == []


def test_no_global_or_nonlocal_statement_names_a_retired_global(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {name}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Global | ast.Nonlocal)
        for name in node.names
        if name in RETIRED_GLOBALS
    ]
    assert hits == []


def test_no_keyword_argument_names_a_retired_global_outside_app_state(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {keyword.arg}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Call) and not _is_app_state_call(node)
        for keyword in node.keywords
        if keyword.arg in RETIRED_GLOBALS
    ]
    assert hits == []


def test_no_module_level_assignment_binds_a_retired_global(gui_tree: ast.Module) -> None:
    hits = [f'{stmt.lineno}: {name}' for name, stmt in _module_targets(gui_tree) if name in RETIRED_GLOBALS]
    assert hits == []


def test_app_state_is_built_once_at_module_level_with_every_field(gui_tree: ast.Module) -> None:
    bindings = [stmt for name, stmt in _module_targets(gui_tree) if name == 'APP_STATE']
    assert len(bindings) == 1
    stmt = bindings[0]
    assert isinstance(stmt, ast.Assign)
    assert [ast.unparse(target) for target in stmt.targets] == ['APP_STATE']
    assert _is_app_state_call(stmt.value)
    assert isinstance(stmt.value, ast.Call)
    assert stmt.value.args == []
    assert sorted(keyword.arg or '**' for keyword in stmt.value.keywords) == sorted(APP_STATE_FIELDS)


def test_app_state_is_never_rebound(gui_tree: ast.Module) -> None:
    global_hits = [
        node.lineno
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Global | ast.Nonlocal) and 'APP_STATE' in node.names
    ]
    store_hits = [
        node.lineno
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Name) and node.id == 'APP_STATE' and isinstance(node.ctx, ast.Store | ast.Del)
    ]
    assert global_hits == []
    assert len(store_hits) == 1


# ---------------------------------------------------------------- AppState


def _fields() -> dict[str, object]:
    return {
        'device': DuckyPadDevice(),
        'settings': dp_global_settings(),
        'profiles': [dp_profile()],
        'root_path': '/media/DUCKYPAD',
        'skipped_on_load': SkippedOnLoad(),
    }


def _untyped_app_state() -> Callable[..., object]:
    """``AppState`` seen as an untyped callable, so a test can make the calls its signature forbids."""
    return AppState


def _state() -> AppState:
    return AppState(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[dp_profile()],
        root_path='/media/DUCKYPAD',
        skipped_on_load=SkippedOnLoad(),
    )


def test_app_state_stores_what_was_passed() -> None:
    fields = _fields()
    state = _untyped_app_state()(**fields)
    for name, value in fields.items():
        assert getattr(state, name) is value


def test_app_state_slots_are_exactly_the_fields() -> None:
    assert sorted(AppState.__slots__) == sorted(APP_STATE_FIELDS + UI_FIELDS)


def test_app_state_has_no_instance_dict() -> None:
    assert not hasattr(_state(), '__dict__')


@pytest.mark.parametrize('name', ['connected', 'profile_list', 'THIS_DUCKYPAD'])
def test_app_state_refuses_an_unknown_attribute(name: str) -> None:
    state = _state()
    with pytest.raises(AttributeError):
        setattr(state, name, True)


def test_app_state_fields_can_be_changed_in_place() -> None:
    state = _state()
    state.root_path = 'profiles_dir'
    assert state.root_path == 'profiles_dir'


def test_app_state_refuses_positional_arguments() -> None:
    with pytest.raises(TypeError):
        _untyped_app_state()(*_fields().values())


@pytest.mark.parametrize('missing', APP_STATE_FIELDS)
def test_app_state_requires_every_field(missing: str) -> None:
    fields = {name: value for name, value in _fields().items() if name != missing}
    with pytest.raises(TypeError, match=missing):
        _untyped_app_state()(**fields)


@pytest.mark.parametrize(
    ('profile_selection', 'selected_key', 'expected'),
    [((), None, False), ((), 3, False), ((0,), None, False), ((0,), 0, True), ((2,), 19, True)],
    ids=['nothing', 'key-without-profile', 'profile-without-key', 'both', 'other-rows'],
)
def test_has_selected_key_needs_a_profile_row_and_a_key(
    profile_selection: tuple[int, ...], selected_key: int | None, expected: bool
) -> None:
    """Step 7.9c: the one "is a key selected" rule of the flows (7.9c-7.9e; the GUI's ``is_key_selected`` went in 7.9e)."""
    state = _state()
    state.selected_key = selected_key
    assert has_selected_key(state, profile_selection) is expected


# ---------------------------------------------------------------- console


class _Shown:
    def __str__(self) -> str:
        return 'shown <obj>'


@pytest.mark.parametrize(
    'value',
    ['plain text', '100% done', '', 42, 3.5, None, [1, 'a'], {'k': (1, 2)}, _Shown()],
    ids=['text', 'percent', 'empty', 'int', 'float', 'none', 'list', 'dict', 'str-method'],
)
def test_console_writes_like_print(value: object, capsys: pytest.CaptureFixture[str]) -> None:
    console_log.console.info('%s', value)
    captured = capsys.readouterr()
    assert captured.out == f'{value}\n'
    assert captured.err == ''


def test_console_writes_a_message_without_args_verbatim(capsys: pytest.CaptureFixture[str]) -> None:
    console_log.console.info('line one\nline two')
    assert capsys.readouterr().out == 'line one\nline two\n'


def test_console_is_at_info_and_does_not_propagate() -> None:
    console = console_log.console
    assert console.level == logging.INFO
    assert console.isEnabledFor(logging.INFO)
    assert not console.isEnabledFor(logging.DEBUG)
    assert console.propagate is False


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def test_console_records_do_not_reach_the_root_logger(capsys: pytest.CaptureFixture[str]) -> None:
    root = logging.getLogger()
    collect = _Collect()
    root.addHandler(collect)
    try:
        console_log.console.info('%s', 'not for root')
    finally:
        root.removeHandler(collect)
    assert collect.records == []
    assert capsys.readouterr().out == 'not for root\n'


def _run_in_src(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, '-c', code], cwd=SRC, capture_output=True, text=True, timeout=60, check=True)


def test_importing_console_log_adds_no_root_handler() -> None:
    result = _run_in_src(
        'import logging, sys\n'
        'before = list(logging.getLogger().handlers)\n'
        'import console_log\n'
        'sys.stdout.write(repr((before, logging.getLogger().handlers, logging.getLogger().level)))\n'
    )
    assert result.stdout == f'([], [], {logging.WARNING})'


def test_other_loggers_info_stays_hidden_with_console_imported() -> None:
    result = _run_in_src(
        'import logging\n'
        'import check_update\n'
        'import console_log\n'
        # The module's own logger, so the check follows the module when step L moves it.
        "logging.getLogger(check_update.logger.name).info('hidden %s', 1)\n"
        "console_log.console.info('%s', 'shown')\n"
    )
    assert result.stdout == 'shown\n'
    assert result.stderr == ''
