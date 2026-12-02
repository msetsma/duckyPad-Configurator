"""Characterization of the profile loader (src/duck_objs.py + connect_flow.select_root_folder).

Goldens: tests/fixtures/profile/goldens/load/<tree>.json, one per tree: since
B54 the files are read as UTF-8 whatever the locale, so every emulated locale
(and this machine's own) must load the same model. Only trees with non-ASCII
text run under every locale (``locales_for_tree``); ASCII decodes the same in all.
"""

from pathlib import Path

import pytest
from profile_support import (
    LOCALES,
    TREE_SOURCES,
    TREES,
    add_blank_key,
    check_golden,
    key_at,
    load_tree,
    locale_encoding,
    locales_for_tree,
    model_snapshot,
)

from dpconfig.adapters import profile_reader, profile_store
from dpconfig.domain import duck_objs, key_layout


@pytest.mark.parametrize(
    ('tree', 'locale_name'), [(tree, name) for tree in sorted(TREE_SOURCES) for name in locales_for_tree(tree)]
)
def test_loaded_model_matches_golden(tree: str, locale_name: str) -> None:
    root = TREES / tree
    profiles, setting = load_tree(root, TREE_SOURCES[tree], LOCALES[locale_name])
    check_golden(f'load/{tree}.json', model_snapshot(profiles, setting, root), writable=locale_name == 'utf8')


def test_64th_profile_is_kept() -> None:
    """B3 fixed: profile_info.txt is 1-based, so line '64 p64' (the 64th profile) loads."""
    profiles, _ = load_tree(TREES / 'many_profiles_64', is_dir_for_dp24=True)
    assert [p.name for p in profiles] == [f'p{n}' for n in range(1, 65)]


def test_profile_number_above_max_is_skipped(tmp_path: Path) -> None:
    """B3 fixed: only numbers above MAX_PROFILE_COUNT (64) are skipped."""
    order_file = tmp_path / 'profile_info.txt'
    order_file.write_bytes(b'63 A\n64 B\n65 C\n')
    assert profile_reader.read_profile_order_file(str(order_file)) == [(63, 'A'), (64, 'B')]


def test_read_profile_order_file_quirks() -> None:
    """Unparsable lines skipped, n > 64 skipped, duplicates keep the last number, negatives sort first."""
    with locale_encoding(LOCALES['utf8']):
        order = profile_reader.read_profile_order_file(str(TREES / 'malformed_config' / 'profile_info.txt'))
    assert order == [
        (-1, 'Negative'),
        (0, 'Spacing'),
        (1, 'BadInt'),
        (2, 'ShortColor'),
        (3, 'NoLabelText'),
        (4, 'Wraps'),
        (5, 'TooHigh'),
        (6, 'XWord'),
        (8, 'CaseSens'),
        (12, 'Ghost'),
        (13, 'File'),
        (20, '  Padded'),
        (64, 'TooBig'),
    ]


def _by_name(tree: str) -> dict[str, duck_objs.dp_profile]:
    profiles, _ = load_tree(TREES / tree, TREE_SOURCES[tree])
    return {str(p.name): p for p in profiles}


def test_malformed_config_abandons_rest_of_file() -> None:
    """B4: the first bad line ends the config.txt read; later keys are lost and their files ignored."""
    profiles = _by_name('malformed_config')
    assert 'Unlisted' not in profiles
    assert 'Ghost' not in profiles
    assert 'File' not in profiles
    bad_int = profiles['BadInt']
    assert [i for i, k in enumerate(bad_int.keylist) if k is not None] == [0]
    assert bad_int.bg_color == (84, 22, 180)
    assert all(k is None for k in profiles['XWord'].keylist)


def test_z0_names_no_key() -> None:
    """B55 fixed: 'z0' and 'ab 0' are skipped (they used to wrap to slot 67); later lines still load."""
    wraps = _by_name('malformed_config')['Wraps']
    loaded = {slot: (k.index, k.name) for slot, k in enumerate(wraps.keylist) if k is not None}
    assert loaded == {2: (3, 'Kept')}
    assert wraps.unparsed_config_lines == ((1, 'z0 Wrapped'), (2, 'ab 0'))


def test_orphan_key_files_are_not_loaded() -> None:
    """B4: key3.txt has no config line, so it is not in the model."""
    orphans = _by_name('orphan_keys')['Orphans']
    loaded = {i: (k.name, k.script, k.script_on_release) for i, k in enumerate(orphans.keylist) if k is not None}
    assert loaded == {
        0: ('HasFile', 'STRING has file\n', ''),
        1: ('NoFile', '', ''),
        3: ('RelOnly', '', 'STRING release only\n'),
    }


def test_legacy_layout_order_and_names() -> None:
    profiles, _ = load_tree(TREES / 'legacy_layout', is_dir_for_dp24=True)
    assert [p.name for p in profiles] == ['First', 'Second_Part', 'Tenth']


def test_legacy_bare_profile_dir_is_skipped() -> None:
    """B34 fixed: a directory named exactly 'profile' is skipped instead of raising IndexError."""
    profiles, _ = load_tree(TREES / 'legacy_bare_profile_dir', is_dir_for_dp24=True)
    assert profiles == []


@pytest.mark.parametrize('name', ['profile', 'profile1x_Bad', 'profile_NoNumber', 'profile1', 'Profile1_Case'])
def test_legacy_number_rejects_odd_folder_names(name: str) -> None:
    """B34 fixed: folder names the legacy loader cannot number are skipped."""
    assert profile_reader._legacy_profile_number(name) is None


@pytest.mark.parametrize(('name', 'number'), [('profile1_A', 1), ('profile10_B_C', 10), ('profile2 _Spaced', 2)])
def test_legacy_number_keeps_accepted_names(name: str, number: int) -> None:
    assert profile_reader._legacy_profile_number(name) == number


def test_key_index_is_slot_number_after_load() -> None:
    """B26 fixed: dp_key.index is the 1-based number of the key's slot after load."""
    coding = _by_name('pro_typical')['Coding']
    assert all(k.index == i + 1 for i, k in enumerate(coding.keylist) if k is not None)


def test_dp20_conversion_renumbers_moved_keys() -> None:
    """B26 fixed: the 2020 -> Pro conversion gives each moved key its Pro slot number."""
    default = _by_name('dp20_typical')['Default']
    moved = {slot: k.index for slot, k in enumerate(default.keylist) if k is not None}
    assert sorted(moved) == [0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18]
    assert all(index == slot + 1 for slot, index in moved.items())


def test_dp20_conversion_drops_unmappable_keys() -> None:
    profile = duck_objs.dp_profile()
    for slot in (0, 14, 15, 20):
        add_blank_key(profile, slot)
    profile.keylist = key_layout.dp20_keylist_to_dp24(profile.keylist)
    assert [i for i, k in enumerate(profile.keylist) if k is not None] == [0, 18]


def test_b87_dp20_conversion_leaves_the_given_keys_alone() -> None:
    """B87 (fixed): the converted list holds renumbered copies; every other field is the same."""
    profile = duck_objs.dp_profile()
    add_blank_key(profile, 3)
    given = key_at(profile, 3)
    given.script = 'STRING a'
    given.color = (1, 2, 3)
    before = dict(vars(given))
    moved = key_layout.dp20_keylist_to_dp24(profile.keylist)[4]
    assert vars(given) == before
    assert moved is not None
    assert moved is not given
    assert vars(moved) == {**before, 'index': 5}


def test_load_from_non_profile_folder_leaves_name_none() -> None:
    profile = profile_reader.load_profile(str(TREES / 'pro_typical' / 'keymaps'))
    assert (profile.name, profile.path) == (None, None)


def test_global_settings_default_lists_are_not_shared() -> None:
    """B35 fixed: each dp_global_settings() gets its own empty lists."""
    first = duck_objs.dp_global_settings()
    second = duck_objs.dp_global_settings()
    assert first.user_header_line_list is not second.user_header_line_list
    assert first.stdlib_line_list is not second.stdlib_line_list


@pytest.mark.parametrize('is_dir_for_dp24', [True, False])
def test_negative_key_number_no_longer_claims_a_real_key_file(tmp_path: Path, *, is_dir_for_dp24: bool) -> None:
    """B55 fixed: 'z-67' used to wrap to slot 0, so Save overwrote key1.txt; now both files stay protected."""
    profile_dir = tmp_path / 'profile_A'
    profile_dir.mkdir()
    (profile_dir / 'config.txt').write_bytes(b'z-67 neg\nz3 three\n')
    (profile_dir / 'key-67.txt').write_bytes(b'STRING from_neg\n')
    (profile_dir / 'key1.txt').write_bytes(b'STRING keep_me\n')
    (profile_dir / 'key3.txt').write_bytes(b'STRING three\n')
    (tmp_path / 'profile_info.txt').write_bytes(b'1 A\n')
    loaded_tree = profile_store.load_tree(str(tmp_path), is_dir_for_dp24=is_dir_for_dp24)
    keys = {slot: k.name for slot, k in enumerate(loaded_tree.profiles[0].keylist) if k is not None}
    assert keys == {2 if is_dir_for_dp24 else key_layout.DP20_TO_DP24_LOOKUP_0IDX[2]: 'three'}
    assert {'profile_A/key1.txt', 'profile_A/key-67.txt'} <= loaded_tree.report.protected_paths
