"""Characterization of the profile loader (src/duck_objs.py + select_root_folder).

Goldens: tests/fixtures/profile/goldens/load/<tree>__<platform>.json.
"""

import pytest
from profile_support import (
    PLATFORMS,
    TREE_SOURCES,
    TREES,
    check_golden,
    key_at,
    load_tree,
    locale_encoding,
    model_snapshot,
    native_emulation_name,
)

import duck_objs
import key_layout


# The Windows-locale emulation matters where files hold non-ASCII bytes or CRLF.
CP1252_TREES = ('pro_typical', 'malformed_config', 'non_ascii')
LOAD_CASES = [(tree, 'posix_utf8') for tree in TREE_SOURCES] + [(tree, 'windows_cp1252') for tree in CP1252_TREES]
ASCII_TREES = [tree for tree in TREE_SOURCES if tree != 'non_ascii']


@pytest.mark.parametrize(('tree', 'platform_name'), LOAD_CASES)
def test_loaded_model_matches_golden(tree: str, platform_name: str) -> None:
    root = TREES / tree
    profiles, setting = load_tree(root, TREE_SOURCES[tree], PLATFORMS[platform_name])
    check_golden(f'load/{tree}__{platform_name}.json', model_snapshot(profiles, setting, root))


@pytest.mark.parametrize('tree', ASCII_TREES)
def test_native_locale_load_equals_posix_emulation(tree: str) -> None:
    """For ASCII trees the real platform default behaves like the emulation."""
    root = TREES / tree
    native = load_tree(root, TREE_SOURCES[tree], PLATFORMS['native'])
    posix = load_tree(root, TREE_SOURCES[tree], PLATFORMS['posix_utf8'])
    assert model_snapshot(*native, root) == model_snapshot(*posix, root)


def test_native_locale_load_of_non_ascii_matches_its_emulation() -> None:
    """Real platform defaults on non-ASCII bytes load like the matching emulated platform (B4)."""
    emulated = native_emulation_name()
    if emulated is None:
        pytest.skip('this machine matches neither emulated platform')
    root = TREES / 'non_ascii'
    profiles, setting = load_tree(root, TREE_SOURCES['non_ascii'], PLATFORMS['native'])
    check_golden(f'load/non_ascii__{emulated}.json', model_snapshot(profiles, setting, root), writable=False)


def test_64th_profile_is_dropped() -> None:
    """B3: profile_info.txt line '64 p64' is skipped (n >= MAX_PROFILE_COUNT)."""
    profiles, _ = load_tree(TREES / 'many_profiles_64', is_dir_for_dp24=True)
    assert [p.name for p in profiles] == [f'p{n}' for n in range(1, 64)]


def test_read_profile_order_file_quirks() -> None:
    """Unparsable lines skipped, n >= 64 skipped, duplicates keep the last number, negatives sort first."""
    with locale_encoding(PLATFORMS['posix_utf8']):
        order = duck_objs.read_profile_order_file(str(TREES / 'malformed_config' / 'profile_info.txt'))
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
    ]


def _by_name(tree: str) -> dict[str, duck_objs.dp_profile]:
    profiles, _ = load_tree(TREES / tree, TREE_SOURCES[tree])
    return {str(p.name): p for p in profiles}


def test_malformed_config_abandons_rest_of_file() -> None:
    """B4: the first bad line ends read_config; later keys are lost and their files ignored."""
    profiles = _by_name('malformed_config')
    assert 'Unlisted' not in profiles
    assert 'Ghost' not in profiles
    assert 'File' not in profiles
    bad_int = profiles['BadInt']
    assert [i for i, k in enumerate(bad_int.keylist) if k is not None] == [0]
    assert bad_int.bg_color == (84, 22, 180)
    assert all(k is None for k in profiles['XWord'].keylist)


def test_z0_wraps_to_last_slot() -> None:
    """'z0' gives index -1, which lands in slot 67 and reads key0.txt."""
    wraps = _by_name('malformed_config')['Wraps']
    key = key_at(wraps, 67)
    assert (key.index, key.name, key.allow_abort, key.script) == (-1, 'Wrapped', True, 'STRING slot zero\n')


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


def test_legacy_bare_profile_dir_raises() -> None:
    """B34: a directory named exactly 'profile' makes x[7] raise IndexError."""
    with pytest.raises(IndexError):
        load_tree(TREES / 'legacy_bare_profile_dir', is_dir_for_dp24=True)


def test_key_index_is_zero_based_after_load() -> None:
    """B26: dp_key.index is the 0-based slot after load."""
    coding = _by_name('pro_typical')['Coding']
    assert all(k.index == i for i, k in enumerate(coding.keylist) if k is not None)


def test_dp20_conversion_keeps_old_index() -> None:
    """B26: the 2020 -> Pro conversion moves keys but leaves the 2020 index."""
    default = _by_name('dp20_typical')['Default']
    moved = {slot: k.index for slot, k in enumerate(default.keylist) if k is not None}
    assert moved == {
        0: 0,
        1: 1,
        2: 2,
        4: 3,
        5: 4,
        6: 5,
        8: 6,
        9: 7,
        10: 8,
        12: 9,
        13: 10,
        14: 11,
        16: 12,
        17: 13,
        18: 14,
    }


def test_dp20_conversion_drops_unmappable_keys() -> None:
    profile = duck_objs.dp_profile()
    for slot in (0, 14, 15, 20):
        profile.add_key_if_doesnt_exist(slot)
    profile.keylist = key_layout.dp20_keylist_to_dp24(profile.keylist)
    assert [i for i, k in enumerate(profile.keylist) if k is not None] == [0, 18]


def test_load_from_non_profile_folder_leaves_name_none() -> None:
    profile = duck_objs.dp_profile()
    profile.load_from_path(str(TREES / 'pro_typical' / 'keymaps'))
    assert (profile.name, profile.path) == (None, None)


def test_global_settings_default_lists_are_shared() -> None:
    """B35: dp_global_settings() instances share one default list object."""
    first = duck_objs.dp_global_settings()
    second = duck_objs.dp_global_settings()
    assert first.user_header_line_list is second.user_header_line_list
    assert first.stdlib_line_list is second.stdlib_line_list
