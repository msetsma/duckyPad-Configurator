"""B40: which changes of the model count as unsaved (``model_snapshot`` over ``session.Session``)."""

from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_session

from dpconfig.adapters import profile_store
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.entrypoints.tk.ui_text import clean_key_name_2lines, key_button_text, script_text_for
from dpconfig.service_layer import compile_service
from dpconfig.service_layer.session import Session


TREES = Path(__file__).resolve().parents[1] / 'fixtures' / 'profile' / 'trees'


def _loaded(tree: str = 'pro_typical') -> Session:
    loaded = profile_store.load_tree(str(TREES / tree), is_dir_for_dp24=True)
    state = make_session(profiles=loaded.profiles)
    state.settings.user_header_line_list = loaded.user_header
    state.mark_saved()
    return state


def _first_key(state: Session) -> dp_key:
    return next(key for key in state.profiles[0].keylist if key is not None)


def _keys(state: Session) -> list[dp_key]:
    return [key for profile in state.profiles for key in profile.keylist if key is not None]


def test_nothing_loaded_is_never_unsaved() -> None:
    state = make_session()
    state.settings.user_header_line_list = ['VAR a = 1']
    state.profiles.append(dp_profile())
    assert state.has_unsaved_changes() is False


def _move_key(state: Session) -> None:
    keylist = state.profiles[0].keylist
    slot = next(index for index, key in enumerate(keylist) if key is not None)
    keylist[slot], keylist[60] = keylist[60], keylist[slot]


def _set_key(**values: object) -> Callable[[Session], None]:
    def change(state: Session) -> None:
        for name, value in values.items():
            setattr(_first_key(state), name, value)

    return change


def _set_profile(**values: object) -> Callable[[Session], None]:
    def change(state: Session) -> None:
        for name, value in values.items():
            setattr(state.profiles[0], name, value)

    return change


CHANGES: dict[str, Callable[[Session], None]] = {
    'profile removed': lambda state: state.profiles.clear(),
    'profiles reordered': lambda state: state.profiles.reverse(),
    'profile name': _set_profile(name='Other'),
    'bg_color': _set_profile(bg_color=(1, 2, 3)),
    'kd_color': _set_profile(kd_color=(1, 2, 3)),
    'dim_unused': lambda state: setattr(state.profiles[0], 'dim_unused', not state.profiles[0].dim_unused),
    'is_landscape': lambda state: setattr(state.profiles[0], 'is_landscape', not state.profiles[0].is_landscape),
    'upper': lambda state: setattr(
        state.profiles[0], 'is_upper_re_halfstep', not state.profiles[0].is_upper_re_halfstep
    ),
    'lower': lambda state: setattr(
        state.profiles[0], 'is_lower_re_halfstep', not state.profiles[0].is_lower_re_halfstep
    ),
    'key moved': _move_key,
    'key name': _set_key(name='Other'),
    'key line 2': _set_key(name_line2='Other'),
    'key color': _set_key(color=(1, 2, 3)),
    'abort': lambda state: setattr(_first_key(state), 'allow_abort', not _first_key(state).allow_abort),
    'repeat': lambda state: setattr(_first_key(state), 'dont_repeat', not _first_key(state).dont_repeat),
    'script': _set_key(script='STRING other'),
    'release script': _set_key(script_on_release='STRING other'),
    'user header': lambda state: state.settings.user_header_line_list.append('VAR other = 1'),
}


@pytest.mark.parametrize('name', list(CHANGES))
def test_an_edit_is_unsaved(name: str) -> None:
    state = _loaded()
    assert state.has_unsaved_changes() is False
    CHANGES[name](state)
    assert state.has_unsaved_changes() is True
    state.mark_saved()
    assert state.has_unsaved_changes() is False


def test_an_edit_that_is_taken_back_is_not_unsaved() -> None:
    state = _loaded()
    key = _first_key(state)
    name = key.name
    key.name = 'Other'
    key.name = name
    state.profiles.append(dp_profile())
    state.profiles.pop()
    assert state.has_unsaved_changes() is False


def test_what_a_save_sets_and_the_stdlib_are_not_changes(tmp_path: Path) -> None:
    state = _loaded()
    state.settings.stdlib_line_list = ['FUNCTION MAX(a, b)', 'RETURN a', 'END_FUNCTION']
    compile_service.compile_all_scripts(state.profiles, state.settings)
    target = profile_store.SaveTarget(str(tmp_path / 'out'), DP_MODEL_DUCKYPAD_PRO)
    profile_store.write_profile_tree(state.profiles, state.settings, target, profile_store.SaveHooks())
    assert str(_first_key(state).path).startswith(str(tmp_path))
    assert _first_key(state).binary_array is not None
    assert state.has_unsaved_changes() is False


@pytest.mark.parametrize('tree', ['pro_typical', 'non_ascii', 'malformed_config', 'legacy_layout'])
def test_what_the_text_boxes_store_back_is_not_a_change(tree: str) -> None:
    """Selecting a key shows its name and scripts; the boxes' handlers store them as ``get('1.0', 'end')`` returns them."""
    state = _loaded(tree)
    _first_key(state).script = ' \tSTRING x\n\n'
    _first_key(state).name = 'Much too long'
    state.mark_saved()
    for key in _keys(state):
        line1, line2 = clean_key_name_2lines(key_button_text(key.name, key.name_line2) + '\n')
        if line1:
            key.name, key.name_line2 = line1, line2
        key.script = script_text_for(key, on_release=False).lstrip(' \t') + '\n'
        release = script_text_for(key, on_release=True)
        key.script_on_release = release + '\n' if release.strip() else ''
    assert state.has_unsaved_changes() is False


def test_an_empty_header_window_is_not_a_change() -> None:
    state = make_session()
    state.mark_saved()
    state.settings.user_header_line_list = ['']
    assert state.has_unsaved_changes() is False
