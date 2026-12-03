"""Step 7.5a: the GUI keeps its state in one ``AppState``, and prints through ``console``.

The AST guard reads ``duckypad_config.py`` and ``tk_gui.py`` (and, since step 7.6,
``connect_flow.py``; since step 7.7 ``save_flow.py`` and ``fw_gate.py``; since step 7.8
``ui_widgets.py``, ``ui_dialogs.py`` and ``ui_header_editor.py``; since step 7.9a
``ui_dashboard.py``; since step 7.9b ``ui_profiles.py`` and
``profile_list_flow.py``; since step 7.9c ``ui_script_editor.py`` and
``script_editor_flow.py``; since step 7.9d ``ui_key_config.py`` and
``key_config_flow.py``; since step 7.9e ``ui_key_grid.py`` and
``key_grid_flow.py``; since step 7.10 ``ui_app.py``; since step 8.1
``operation.py`` and ``ui_input_lock.py``; since F2 preparation slice 3
``close_flow.py``, ``device_wiring.py``, ``export_flow.py`` and ``header_check.py``) as text, without
importing it: no code names a retired model global, and ``APP_STATE`` is
built once at module level and never rebound. The unit tests pin
``AppState`` and, since step L4b, the ``session.Session`` that holds its model
(slots, keyword-only required fields) and ``console_log.console``
(writes like ``print``, leaves the root logger alone).
"""

import ast
import logging
import subprocess
import sys
from collections.abc import Callable

import pytest
from src_paths import SRC, module_paths

from dpconfig.adapters import console_log
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.service_layer.app_state import AppState, has_selected_key
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session


GUI_SOURCES = module_paths(
    (
        'duckypad_config',
        'tk_gui',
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
        'operation',
        'ui_input_lock',
        'close_flow',
        'device_wiring',
        'export_flow',
        'header_check',
    )
)
RETIRED_GLOBALS = frozenset(
    {'THIS_DUCKYPAD', 'this_global_setting', 'profile_list', 'dp_root_folder_path', 'skipped_on_load'}
)
SESSION_FIELDS = ('device', 'settings', 'profiles', 'root_path', 'skipped_on_load')
UI_FIELDS = (
    'selected_key',
    'last_rgb',
    'drag',
    'expansion_page',
    'keys_landscape',
    'notices',
    'editor',
    'operation',
    'jobs',
    'background',
)


@pytest.fixture(scope='module')
def gui_tree() -> ast.Module:
    """Every guarded source as one module (statements in file order)."""
    trees = [ast.parse(path.read_text(encoding='utf-8'), filename=str(path)) for path in GUI_SOURCES]
    return ast.Module(body=[stmt for tree in trees for stmt in tree.body], type_ignores=[])


def _is_call_of(node: ast.AST, name: str) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name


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


def test_no_keyword_argument_names_a_retired_global_outside_session(gui_tree: ast.Module) -> None:
    hits = [
        f'{node.lineno}: {keyword.arg}'
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Call) and not _is_call_of(node, 'Session')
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
    assert _is_call_of(stmt.value, 'AppState')
    assert isinstance(stmt.value, ast.Call)
    assert stmt.value.args == []
    assert [keyword.arg for keyword in stmt.value.keywords] == ['session']
    session = stmt.value.keywords[0].value
    assert _is_call_of(session, 'Session')
    assert isinstance(session, ast.Call)
    assert session.args == []
    assert sorted(keyword.arg or '**' for keyword in session.keywords) == sorted(SESSION_FIELDS)


def test_the_session_of_app_state_is_never_rebound(gui_tree: ast.Module) -> None:
    """Step L4b: Connect and Save get ``APP_STATE.session``, so a second ``Session`` would split the model."""
    hits = [
        node.lineno
        for node in ast.walk(gui_tree)
        if isinstance(node, ast.Attribute) and node.attr == 'session' and isinstance(node.ctx, ast.Store | ast.Del)
    ]
    assert hits == []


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


def _fields() -> dict[str, object]:
    return {
        'device': DuckyPadDevice(),
        'settings': dp_global_settings(),
        'profiles': [dp_profile()],
        'root_path': '/media/DUCKYPAD',
        'skipped_on_load': SkippedOnLoad(),
    }


def _untyped(cls: Callable[..., object]) -> Callable[..., object]:
    """A class seen as an untyped callable, so a test can make the calls its signature forbids."""
    return cls


def _session() -> Session:
    return Session(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[dp_profile()],
        root_path='/media/DUCKYPAD',
        skipped_on_load=SkippedOnLoad(),
    )


def _state() -> AppState:
    return AppState(session=_session())


def test_session_stores_what_was_passed() -> None:
    fields = _fields()
    session = _untyped(Session)(**fields)
    for name, value in fields.items():
        assert getattr(session, name) is value


def test_app_state_stores_the_session() -> None:
    session = _session()
    assert AppState(session=session).session is session


def test_slots_are_exactly_the_fields() -> None:
    assert sorted(Session.__slots__) == sorted((*SESSION_FIELDS, 'saved'))
    assert sorted(AppState.__slots__) == sorted(('session', *UI_FIELDS))


@pytest.mark.parametrize('make', [_session, _state], ids=['session', 'app_state'])
def test_state_objects_have_no_instance_dict(make: Callable[[], object]) -> None:
    assert not hasattr(make(), '__dict__')


@pytest.mark.parametrize('make', [_session, _state], ids=['session', 'app_state'])
@pytest.mark.parametrize('name', ['connected', 'profile_list', 'THIS_DUCKYPAD'])
def test_state_objects_refuse_an_unknown_attribute(make: Callable[[], object], name: str) -> None:
    state = make()
    with pytest.raises(AttributeError):
        setattr(state, name, True)


@pytest.mark.parametrize('name', SESSION_FIELDS)
def test_app_state_refuses_the_old_model_fields(name: str) -> None:
    """Step L4b: the model fields are on ``AppState.session`` only, so a stale write cannot go unnoticed."""
    state = _state()
    with pytest.raises(AttributeError):
        setattr(state, name, None)


def test_session_fields_can_be_changed_in_place() -> None:
    session = _session()
    session.root_path = 'profiles_dir'
    assert session.root_path == 'profiles_dir'


def test_state_objects_refuse_positional_arguments() -> None:
    with pytest.raises(TypeError):
        _untyped(Session)(*_fields().values())
    with pytest.raises(TypeError):
        _untyped(AppState)(_session())


@pytest.mark.parametrize('missing', SESSION_FIELDS)
def test_session_requires_every_field(missing: str) -> None:
    fields = {name: value for name, value in _fields().items() if name != missing}
    with pytest.raises(TypeError, match=missing):
        _untyped(Session)(**fields)


def test_app_state_requires_the_session() -> None:
    with pytest.raises(TypeError, match='session'):
        _untyped(AppState)()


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
        'from dpconfig.adapters import console_log\n'
        'sys.stdout.write(repr((before, logging.getLogger().handlers, logging.getLogger().level)))\n'
    )
    assert result.stdout == f'([], [], {logging.WARNING})'


def test_other_loggers_info_stays_hidden_with_console_imported() -> None:
    result = _run_in_src(
        'import logging\n'
        'from dpconfig.adapters import check_update, console_log\n'
        "logging.getLogger(check_update.logger.name).info('hidden %s', 1)\n"
        "console_log.console.info('%s', 'shown')\n"
    )
    assert result.stdout == 'shown\n'
    assert result.stderr == ''
