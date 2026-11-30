"""The oracle must behave exactly like the GUI code it was copied from.

The serializer functions are lifted out of ``src/duckypad_config.py`` with
``ast`` (no Tk import, no mainloop), loaded as a module with stubbed Tk objects,
and run side by side with ``legacy_oracle`` on every fixture tree. Both use the
real platform defaults, so this also checks the oracle on each CI OS.
"""

from pathlib import Path
from types import ModuleType

import pytest
from legacy_oracle import OracleError, TextPlatform, clean_input, load_root_folder, make_dp_type, save_everything
from profile_gui_extract import DialogStub, install_stubs, load_gui_module
from profile_support import TARGETS, TREE_SOURCES, TREES, make_setting, model_snapshot, tree_snapshot

import duck_objs


NATIVE = TextPlatform()
LOADABLE_TREES = sorted(TREE_SOURCES)
SAVE_CASES = [(tree, target) for tree in LOADABLE_TREES for target in TARGETS]


@pytest.fixture(scope='module')
def gui(tmp_path_factory: pytest.TempPathFactory) -> ModuleType:
    """The GUI's serializer functions as an importable module with Tk stubbed out."""
    return load_gui_module(tmp_path_factory.mktemp('gui'))


def _gui_load(gui: ModuleType, tree: str) -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    # select_root_folder, duckypad_config.py:424-429, with the GUI's own helpers.
    root = TREES / tree
    setting = make_setting()
    profiles = duck_objs.build_profile(str(root))
    gui.load_user_header(str(root / 'user_header.txt'), setting)
    if TREE_SOURCES[tree] is False:
        gui.convert_key_order_dp20_to_dp24(profiles)
    return profiles, setting


@pytest.mark.parametrize('tree', LOADABLE_TREES)
def test_load_matches_gui(gui: ModuleType, tree: str) -> None:
    root = TREES / tree
    gui_model = _gui_load(gui, tree)
    oracle_setting = make_setting()
    oracle_profiles = load_root_folder(str(root), TREE_SOURCES[tree], oracle_setting, NATIVE)
    assert model_snapshot(oracle_profiles, oracle_setting, root) == model_snapshot(*gui_model, root)


def _gui_save(gui: ModuleType, tree: str, target: str, out: Path) -> dict[str, object]:
    profiles, setting = _gui_load(gui, tree)
    dialogs = DialogStub()
    install_stubs(gui, dialogs, profile_list=profiles, this_global_setting=setting)
    ok = gui.save_everything(str(out), make_dp_type(TARGETS[target]))
    errors = [m.replace(str(out), '<ROOT>') for m in dialogs.errors]
    return {'ok': ok, 'errors': errors, **_outcome(profiles, setting, out)}


def _oracle_save(tree: str, target: str, out: Path) -> dict[str, object]:
    setting = make_setting()
    profiles = load_root_folder(str(TREES / tree), TREE_SOURCES[tree], setting, NATIVE)
    try:
        save_everything(profiles, str(out), make_dp_type(TARGETS[target]), setting, NATIVE)
    except OracleError as e:
        return {'ok': False, 'errors': [str(e).replace(str(out), '<ROOT>')]}
    return {'ok': True, 'errors': [], **_outcome(profiles, setting, out)}


def _outcome(
    profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, out: Path
) -> dict[str, object]:
    if not out.exists():
        return {'files': None}
    return {'files': tree_snapshot(out), 'model': model_snapshot(profiles, setting, out)}


@pytest.mark.parametrize(('tree', 'target'), SAVE_CASES)
def test_save_matches_gui(gui: ModuleType, tree: str, target: str, tmp_path: Path) -> None:
    gui_result = _gui_save(gui, tree, target, tmp_path / 'gui' / 'out')
    oracle_result = _oracle_save(tree, target, tmp_path / 'oracle' / 'out')
    if gui_result['ok'] is False:
        gui_result = {'ok': False, 'errors': gui_result['errors']}
    assert oracle_result == gui_result


@pytest.mark.parametrize(
    'raw', ['My Profile', '  a   b  ', 'a<b>c:d"e/f\\g|h?i*j', 'Café 日本 ok', 'tab\there', '0123456789abcdefXYZ']
)
def test_clean_input_matches_gui(gui: ModuleType, raw: str) -> None:
    for limit in (None, 16):
        for is_filename in (True, False):
            assert clean_input(raw, limit, is_filename) == gui.clean_input(raw, limit, is_filename)
