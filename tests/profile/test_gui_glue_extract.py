"""The glue harness itself: stubs must be live globals, read-backs must still be used.

Step 7 moves GUI code out of ``duckypad_config.py``. These guards make a moved
or renamed global fail loudly in the glue tests instead of leaving a dead stub
or a read-back of the test's own injected value.
"""

from pathlib import Path

import pytest
from gui_glue_extract import (
    CONNECT_FUNCTIONS,
    FIRMWARE_FUNCTIONS,
    GLUE_FUNCTIONS,
    GLUE_NAMES,
    SAVE_CLICK_FUNCTIONS,
    app_state_of,
    extract_source,
    glue_global,
    load_connect_module,
    load_firmware_module,
    load_glue_module,
    load_save_click_module,
    make_app_state,
    rebound_global,
    set_globals,
)


def _subdir(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.mkdir()
    return path


def test_set_globals_rejects_unread_stub(tmp_path: Path) -> None:
    glue = load_connect_module(tmp_path)
    with pytest.raises(AssertionError, match='never reads'):
        set_globals(glue, not_a_glue_name=1)
    assert 'not_a_glue_name' not in vars(glue)


def test_set_globals_rejects_a_local_name(tmp_path: Path) -> None:
    # ``previous`` and ``plan`` are locals of the glue, not module globals.
    connect = load_connect_module(_subdir(tmp_path, 'connect'))
    save = load_save_click_module(_subdir(tmp_path, 'save'))
    with pytest.raises(AssertionError, match='never reads'):
        set_globals(connect, previous=1)
    with pytest.raises(AssertionError, match='never reads'):
        set_globals(save, plan=1)
    glue = load_glue_module(_subdir(tmp_path, 'glue'))
    with pytest.raises(AssertionError, match='never reads'):
        set_globals(glue, target=1)


def test_set_globals_rejects_import_time_names(tmp_path: Path) -> None:
    # ``SAVE_HOOKS = SaveHooks(status=_show_save_status, ...)`` runs at import, before
    # any stub; ``dp_type`` is only an annotation. Stubbing them would have no effect.
    glue = load_glue_module(tmp_path)
    for name in ('_show_save_status', 'SaveHooks', 'dp_type'):
        with pytest.raises(AssertionError, match='never reads'):
            set_globals(glue, **{name: None})


def _rebinding_source(tmp_path: Path) -> Path:
    """A stand-in GUI whose firmware glue rebinds ``seed`` with ``global`` but never reads it.

    Since step 7.5a no real glue set rebinds a global (the model is ``APP_STATE``),
    so the rebind guard is checked on this source.
    """
    bodies = {name: '    return None' for name in FIRMWARE_FUNCTIONS}
    bodies['fw_update_click'] = '    global seed\n    seed = 1'
    path = tmp_path / 'rebinding_gui.py'
    path.write_text(''.join(f'def {name}():\n{body}\n\n' for name, body in sorted(bodies.items())), encoding='utf-8')
    return path


def test_set_globals_accepts_a_rebound_only_seed(tmp_path: Path) -> None:
    glue = load_firmware_module(tmp_path, _rebinding_source(tmp_path))
    set_globals(glue, seed='seed')
    assert rebound_global(glue, 'seed') == 'seed'
    with pytest.raises(AssertionError, match='no longer uses'):
        glue_global(glue, 'seed')


def test_set_globals_accepts_a_read_global(tmp_path: Path) -> None:
    glue = load_connect_module(tmp_path)
    marker = object()
    set_globals(glue, ui_reset=marker)
    assert vars(glue)['ui_reset'] is marker


def test_read_back_guards(tmp_path: Path) -> None:
    # Connect, Save and the save glue change ``APP_STATE`` in place: a read, not a rebind.
    for name, load in (('connect', load_connect_module), ('glue', load_glue_module), ('save', load_save_click_module)):
        glue = load(_subdir(tmp_path, name))
        state = make_app_state()
        set_globals(glue, APP_STATE=state)
        assert app_state_of(glue) is state
        with pytest.raises(AssertionError, match='no longer rebinds'):
            rebound_global(glue, 'APP_STATE')
        with pytest.raises(AssertionError, match='no longer uses'):
            glue_global(glue, 'nope')


@pytest.mark.parametrize(
    'name', ['THIS_DUCKYPAD', 'this_global_setting', 'profile_list', 'dp_root_folder_path', 'skipped_on_load']
)
def test_retired_model_globals_are_dead_stubs(tmp_path: Path, name: str) -> None:
    # Step 7.5a moved these into ``APP_STATE``; injecting one now would test nothing.
    for glue_name, load in (
        ('connect', load_connect_module),
        ('glue', load_glue_module),
        ('save', load_save_click_module),
    ):
        glue = load(_subdir(tmp_path, glue_name))
        with pytest.raises(AssertionError, match='never reads'):
            set_globals(glue, **{name: None})


def test_reads_include_lambda_bodies(tmp_path: Path) -> None:
    # ``time`` is read only inside the SAVE_HOOKS lambda.
    glue = load_glue_module(tmp_path)
    assert glue_global(glue, 'time') is not None


def test_extract_source_reads_given_path(tmp_path: Path) -> None:
    source = tmp_path / 'gui.py'
    source.write_text('import os\n\n\ndef save_click():\n    return os.sep\n', encoding='utf-8')
    text = extract_source(frozenset({'save_click'}), frozenset(), source)
    assert text.startswith('import os\n')
    assert 'def save_click():' in text
    with pytest.raises(AssertionError, match='renamed or removed'):
        extract_source(frozenset({'missing'}), frozenset(), source)


@pytest.mark.parametrize(
    ('functions', 'names'),
    [
        (GLUE_FUNCTIONS, GLUE_NAMES),
        (CONNECT_FUNCTIONS, frozenset()),
        (SAVE_CLICK_FUNCTIONS, frozenset()),
        (FIRMWARE_FUNCTIONS, frozenset()),
    ],
    ids=['glue', 'connect', 'save_click', 'firmware'],
)
def test_all_glue_sets_extract(functions: frozenset[str], names: frozenset[str]) -> None:
    text = extract_source(functions, names)
    for name in functions:
        assert f'def {name}(' in text
