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
    extract_source,
    glue_global,
    load_connect_module,
    load_glue_module,
    load_save_click_module,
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


def test_set_globals_accepts_a_rebound_only_seed(tmp_path: Path) -> None:
    # Connect rebinds ``dp_root_folder_path`` with ``global`` but never reads it.
    glue = load_connect_module(tmp_path)
    set_globals(glue, dp_root_folder_path='seed')
    assert rebound_global(glue, 'dp_root_folder_path') == 'seed'


def test_set_globals_accepts_a_read_global(tmp_path: Path) -> None:
    glue = load_connect_module(tmp_path)
    marker = object()
    set_globals(glue, ui_reset=marker)
    assert vars(glue)['ui_reset'] is marker


def test_read_back_guards(tmp_path: Path) -> None:
    connect = load_connect_module(_subdir(tmp_path, 'connect'))
    set_globals(connect, profile_list=['x'])
    assert rebound_global(connect, 'profile_list') == ['x']
    with pytest.raises(AssertionError, match='no longer rebinds'):
        rebound_global(connect, 'THIS_DUCKYPAD')
    with pytest.raises(AssertionError, match='no longer uses'):
        glue_global(connect, 'nope')
    # The save glue only mutates ``profile_list`` in place, so it is a read, not a rebind.
    glue = load_glue_module(_subdir(tmp_path, 'glue'))
    set_globals(glue, profile_list=['y'])
    assert glue_global(glue, 'profile_list') == ['y']
    with pytest.raises(AssertionError, match='no longer rebinds'):
        rebound_global(glue, 'profile_list')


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
