"""Round trip: load(save(load(tree))) compared with load(tree).

The golden for each case is the list of differences, so a lossless round trip
is an empty list and every known loss is spelled out:

* ``name None -> ''``: a key created by a bare ``z<N>`` (``malformed_config``) has
  ``name = None`` and, with no other line, is saved as ``z<N> `` (B68 fixed; it was
  ``z<N> None``, read back as ``'None'``), which reads back as the empty name the
  firmware also reads. A key created only by an ``x``/``ab``/``dr``/``SWCOLOR_`` line
  is saved without a ``z<N>`` line and keeps ``name = None`` (B68 fixed).
* 2020 target: Pro column 4, encoders and expansion keys are dropped (B13, B6).
* Pro target from a 2020 tree: ``index`` changes from the stale 2020 slot (B26).
* Legacy layout: folders are renamed ``profile<k>_<name>`` -> ``profile_<name>``.
* ``z0`` (slot 67, index -1, B4 malformed) comes back as ``z68`` with index 67.

Goldens: tests/fixtures/profile/goldens/roundtrip/<tree>__<target>.json.
"""

from pathlib import Path

import pytest
from profile_services import service_save
from profile_support import TARGETS, TREE_SOURCES, TREES, check_golden, load_tree, model_diff, model_snapshot


CASES = [(tree, target) for tree in TREE_SOURCES for target in TARGETS]
LOSSLESS = {
    ('dp20_typical', 'dp20'),
    ('many_profiles_64', 'pro'),
    ('many_profiles_64', 'dp20'),
    ('empty_profiles', 'pro'),
    ('empty_card', 'pro'),
    ('empty_card', 'dp20'),
    ('orphan_keys', 'pro'),
    ('empty_profiles', 'dp20'),
    ('non_ascii', 'pro'),
    ('non_ascii', 'dp20'),
}


def _round_trip_diff(tree: str, target: str, out_dir: Path) -> list[str]:
    root = TREES / tree
    profiles, setting = load_tree(root, TREE_SOURCES[tree])
    before = model_snapshot(profiles, setting, root)
    service_save(profiles, str(out_dir), TARGETS[target], setting)
    reloaded, reloaded_setting = load_tree(out_dir, is_dir_for_dp24=target == 'pro')
    after = model_snapshot(reloaded, reloaded_setting, out_dir)
    return model_diff(before, after)


@pytest.mark.parametrize(('tree', 'target'), CASES)
def test_round_trip_differences_match_golden(tree: str, target: str, tmp_path: Path) -> None:
    diff = _round_trip_diff(tree, target, tmp_path / 'out')
    check_golden(f'roundtrip/{tree}__{target}.json', diff)
    if (tree, target) in LOSSLESS:
        assert diff == []


def test_second_round_trip_is_stable(tmp_path: Path) -> None:
    """After one save, saving again (Pro) changes nothing in the model."""
    first = tmp_path / 'first'
    profiles, setting = load_tree(TREES / 'pro_typical', is_dir_for_dp24=True)
    service_save(profiles, str(first), TARGETS['pro'], setting)
    assert _round_trip_diff_from(first, tmp_path / 'second') == []


def _round_trip_diff_from(root: Path, out_dir: Path) -> list[str]:
    profiles, setting = load_tree(root, is_dir_for_dp24=True)
    before = model_snapshot(profiles, setting, root)
    service_save(profiles, str(out_dir), TARGETS['pro'], setting)
    reloaded, reloaded_setting = load_tree(out_dir, is_dir_for_dp24=True)
    return model_diff(before, model_snapshot(reloaded, reloaded_setting, out_dir))
