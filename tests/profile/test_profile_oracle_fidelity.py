"""The real services must behave exactly like the oracle on every fixture tree.

The GUI's load and save logic now lives in ``profile_store``,
``compile_service`` and ``profile_transfer`` (``profile_services`` repeats the
GUI's glue). Every fixture tree is loaded and saved by both, with the real
platform defaults (so this also runs on each CI OS), and the services are
checked against the same unchanged save goldens the oracle is.
"""

from pathlib import Path

import pytest
from legacy_oracle import OracleError, TextPlatform, clean_input, load_root_folder, make_dp_type, save_everything
from profile_services import SERVICES, service_load, service_save
from profile_support import (
    TARGETS,
    TREE_SOURCES,
    TREES,
    SaveCase,
    check_golden,
    make_setting,
    model_snapshot,
    save_case_snapshot,
    tree_snapshot,
)

import duck_objs
import profile_store
from domain_errors import DuckypadError


NATIVE = TextPlatform()
LOADABLE_TREES = sorted(TREE_SOURCES)
SAVE_CASES = [(tree, target) for tree in LOADABLE_TREES for target in TARGETS]
GOLDEN_CASES = [SaveCase(tree, target) for tree in TREE_SOURCES for target in TARGETS] + [
    SaveCase(tree, target, 'windows_cp1252') for tree in ('pro_typical', 'non_ascii') for target in TARGETS
]


def _service_load(tree: str) -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    setting = make_setting()
    profiles = service_load(str(TREES / tree), TREE_SOURCES[tree], setting, NATIVE)
    return profiles, setting


@pytest.mark.parametrize('tree', LOADABLE_TREES)
def test_load_matches_oracle(tree: str) -> None:
    root = TREES / tree
    service_model = _service_load(tree)
    oracle_setting = make_setting()
    oracle_profiles = load_root_folder(str(root), TREE_SOURCES[tree], oracle_setting, NATIVE)
    assert model_snapshot(oracle_profiles, oracle_setting, root) == model_snapshot(*service_model, root)


def _service_save(tree: str, target: str, out: Path) -> dict[str, object]:
    profiles, setting = _service_load(tree)
    try:
        service_save(profiles, str(out), TARGETS[target], setting, NATIVE)
    except DuckypadError as e:
        return {'ok': False, 'errors': [str(e).replace(str(out), '<ROOT>')]}
    return {'ok': True, 'errors': [], **_outcome(profiles, setting, out)}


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
def test_save_matches_oracle(tree: str, target: str, tmp_path: Path) -> None:
    service_result = _service_save(tree, target, tmp_path / 'service' / 'out')
    oracle_result = _oracle_save(tree, target, tmp_path / 'oracle' / 'out')
    assert oracle_result == service_result


@pytest.mark.parametrize('case', GOLDEN_CASES, ids=lambda c: f'{c.tree}-{c.target}-{c.platform_name}')
def test_service_save_matches_golden(case: SaveCase, tmp_path: Path) -> None:
    check_golden(case.golden_name, save_case_snapshot(case, tmp_path / 'out', SERVICES), writable=False)


@pytest.mark.parametrize(
    'raw', ['My Profile', '  a   b  ', 'a<b>c:d"e/f\\g|h?i*j', 'Café 日本 ok', 'tab\there', '0123456789abcdefXYZ']
)
def test_clean_input_matches_oracle(raw: str) -> None:
    for limit in (None, 16):
        for is_filename in (True, False):
            assert clean_input(raw, limit, is_filename) == profile_store.clean_input(
                raw, limit, is_filename=is_filename
            )
